"""Phase 7 walkthrough: the USB pages offer only USB drives and memory cards.

Plasma also mounts internal disks under /run/media/<user> (a Windows NTFS
partition, a second hard disk). Those were offered as "update sticks". Now the
window (uimodel.mounted_sticks) and the root helper (usb-import) both use
usb.removable(): the kernel's removable flag, a USB connection, or an SD card,
read from /proc/self/mountinfo and /sys. The SATA "hotplug" flag is not used.
"""

import json
import os
import unittest

from kutest import HERE, RootTest, fake_drive
from kiri_update import uimodel, usb
from kiri_update.codes import KiriError
from kiri_update.paths import P

import test_gui as tg


def media(label, user=None):
    return os.path.join(P.MEDIA, user, label) if user else os.path.join(uimodel.media_dir(), label)


def put_updates(root):
    d = os.path.join(root, usb.DIRNAME)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "manifest.json"), "w") as f:
        json.dump({"created": "2026-12-09T00:00:00+00:00", "files": {}}, f)
    return d


class TestRemovable(RootTest):
    def test_kinds(self):
        want = {"usb-stick": True, "usb-disk": True, "card-reader": True, "sd": True,
                "internal": False, "emmc": False}
        for kind, ok in want.items():
            path = fake_drive(media(kind.upper(), "kim"), kind)
            self.assertEqual(usb.removable(path), ok, kind)
            self.assertEqual(usb.removable(os.path.join(path, "a", "b")), ok, kind)

    def test_btrfs_and_encrypted(self):
        for kind, ok in (("usb-stick", True), ("internal", False)):
            self.assertEqual(usb.removable(fake_drive(media("B-" + kind, "kim"), kind,
                                                      btrfs=True)), ok, kind)
            self.assertEqual(usb.removable(fake_drive(media("L-" + kind, "kim"), kind,
                                                      luks=True)), ok, kind)

    def test_not_mounted_or_unknown(self):
        os.makedirs(media("NOTHING", "kim"))
        self.assertFalse(usb.removable(media("NOTHING", "kim")))       # no mount at all
        os.makedirs(os.path.dirname(P.MOUNTINFO), exist_ok=True)
        with open(P.MOUNTINFO, "a") as f:
            f.write("90 30 0:99 / /run/media/kim/NET rw - cifs //server/share rw\n")
            f.write("bad line\n")
        os.makedirs(media("NET", "kim"))
        self.assertFalse(usb.removable(media("NET", "kim")))           # no block device

    def test_deepest_mount_wins_and_escapes(self):
        win = fake_drive(media("Windows", "kim"), "internal")
        stick = fake_drive(os.path.join(win, "stick"), "usb-stick")
        self.assertTrue(usb.removable(os.path.join(stick, usb.DIRNAME)))
        self.assertFalse(usb.removable(os.path.join(win, "Users")))
        spaced = fake_drive(media("MY STICK", "kim"), "usb-stick")
        self.assertTrue(usb.removable(spaced))
        with open(P.MOUNTINFO) as f:
            self.assertIn(r"/run/media/kim/MY\040STICK ", f.read())
        self.assertFalse(usb.removable(media("MY", "kim")))

    def test_uses_no_hotplug_flag_or_programs(self):
        with open(os.path.join(os.path.dirname(HERE), "usb.py"), encoding="utf-8") as f:
            src = f.read()
        body = src[src.index("def removable("):src.index("def _open_nofollow")]
        self.assertNotIn("HOTPLUG", body)
        self.assertNotIn("util.run", body)


class TestWindowLists(RootTest):
    def test_internal_disks_are_not_offered(self):
        fake_drive(media("KIRI-USB"), "usb-stick")
        fake_drive(media("SDCARD"), "sd")
        put_updates(fake_drive(media("Windows"), "internal"))     # even with updates on it
        fake_drive(media("DATA"), "internal", btrfs=True)
        self.assertEqual([lab for lab, _p in uimodel.mounted_sticks()], ["KIRI-USB", "SDCARD"])
        self.assertEqual(uimodel.sticks_with_updates(), [])
        d = put_updates(media("KIRI-USB"))
        self.assertEqual([s[1] for s in uimodel.sticks_with_updates()], [d])


class TestImportChecksTheDrive(RootTest):
    def test_internal_disk_refused_before_reading_it(self):
        d = put_updates(fake_drive(media("Windows", "kim"), "internal"))
        with self.assertRaises(KiriError) as c:
            usb.import_(d, "kim", None)
        self.assertEqual((c.exception.code, c.exception.detail.get("reason")),
                         ("invalid", "not-removable"))

    def test_usb_stick_passes_the_drive_check(self):
        d = put_updates(fake_drive(media("STICK", "kim"), "usb-stick"))
        with self.assertRaises(KiriError) as c:          # the next check: the manifest
            usb.import_(d, "kim", None)
        self.assertEqual(c.exception.code, "usb-bad")


@tg.need_qt
class TestPagesOfferOnlyRemovable(tg.GuiTest):
    def test_export_and_import_pages(self):
        from PyQt6.QtWidgets import QComboBox, QLabel
        fake_drive(media("KIRI-USB"), "usb-stick")
        fake_drive(media("Windows"), "internal")
        self.win.refresh(tg.snapshot(plan=tg.make_plan(count=0, apps=False)))
        self.win.backend.in_thread = lambda fn, cb: None
        self.win.go("usb-export")
        combo = self.win.page.findChildren(QComboBox)[0]
        self.assertEqual([combo.itemText(i) for i in range(combo.count())], ["KIRI-USB"])
        self.win.go("usb-import")
        texts = [lab.text() for lab in self.win.page.findChildren(QLabel)]
        self.assertIn("There are no kiriOS updates on: KIRI-USB.", texts)

    def test_only_an_internal_disk(self):
        from PyQt6.QtWidgets import QLabel
        fake_drive(media("Windows"), "internal")
        self.win.refresh(tg.snapshot(plan=tg.make_plan(count=0, apps=False)))
        self.win.go("usb-export")
        texts = " ".join(lab.text() for lab in self.win.page.findChildren(QLabel))
        self.assertIn("Plug in a USB stick", texts)
        self.assertNotIn("Windows", texts)


if __name__ == "__main__":
    unittest.main()
