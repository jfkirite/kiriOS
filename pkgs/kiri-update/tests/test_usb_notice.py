"""Design §7: when a USB stick with kiriOS updates is mounted, the user's tray
offers "Updates found on this USB stick" (Phase 6 review, kiri-update -15).

* uimodel: finding the sticks, the tray attention, "seen" sticks (pure, no Qt).
* uimain: --usb-wait waits for the stick without loading Qt.
* The window marks sticks as seen (import page; a stick made on this PC).
* The tray opens the window on the USB page.
* Static files: the udev rule starts the user unit, which runs no root code.
"""

import json
import os
import re
import unittest

from kutest import HERE, RootTest, fake_drive
from kiri_update import uimain, uimodel, uitext

import test_gui as tg

PKG = os.path.dirname(HERE)


def read(name):
    with open(os.path.join(PKG, name), encoding="utf-8") as f:
        return f.read()


def make_stick(label="KIRI-USB", created="2026-12-08T22:00:00+00:00"):
    fake_drive(os.path.join(uimodel.media_dir(), label))
    d = os.path.join(uimodel.media_dir(), label, "kiriOS-updates")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "manifest.json"), "w") as f:
        json.dump({"created": created, "files": {}}, f)
    return d


class TestUsbAttention(RootTest):
    def setUp(self):
        super().setUp()
        tg.plain_formatting()

    def test_sticks_found_only_with_a_manifest(self):
        fake_drive(os.path.join(uimodel.media_dir(), "HOLIDAY-PHOTOS"))
        self.assertEqual(uimodel.sticks_with_updates(), [])
        d = make_stick()
        self.assertEqual(uimodel.sticks_with_updates(),
                         [("KIRI-USB", d, "2026-12-08T22:00:00+00:00")])
        self.assertEqual(uimodel.read_files()["usb"], uimodel.sticks_with_updates())

    def test_attention_offers_the_stick_once(self):
        make_stick()
        s = tg.snapshot(plan=tg.make_plan(count=0, apps=False), usb=uimodel.sticks_with_updates())
        key, title, msg = uimodel.attention(s, {}, tg.NOW)
        self.assertTrue(key.startswith("usb-"), key)
        self.assertEqual(title, "Updates found on this USB stick")
        self.assertEqual(msg, "Open Updates to install them from the stick.")
        user = {}
        self.assertTrue(uimodel.mark_sticks_seen(user, s["usb"]))
        self.assertFalse(uimodel.mark_sticks_seen(user, s["usb"]))
        self.assertIsNone(uimodel.attention(s, user, tg.NOW))
        # The same stick made again later is new.
        make_stick(created="2026-12-20T01:00:00+00:00")
        s["usb"] = uimodel.sticks_with_updates()
        self.assertTrue(uimodel.attention(s, user, tg.NOW)[0].startswith("usb-"))

    def test_never_in_the_live_session_and_jobs_come_first(self):
        make_stick()
        usb = uimodel.sticks_with_updates()
        self.assertIsNone(uimodel.attention(tg.snapshot(live=True, usb=usb,
                                                        plan=tg.make_plan(count=0, apps=False)),
                                            {}, tg.NOW))
        a = uimodel.attention(tg.snapshot(running=["kiri-update-install.service"], usb=usb),
                              {}, tg.NOW)
        self.assertEqual(a[0], "job-installing")

    def test_seen_list_is_bounded(self):
        user = {}
        for i in range(uimodel.USB_SEEN_MAX + 5):
            uimodel.mark_sticks_seen(user, [("S", "/run/media/kim/S/kiriOS-updates", str(i))])
        self.assertEqual(len(user["usb_seen"]), uimodel.USB_SEEN_MAX)


class TestUsbWait(RootTest):
    def test_parse(self):
        self.assertEqual(uimain.parse_args(["--tray-if-needed", "--usb-wait=60"])["usb_wait"], 60)
        self.assertEqual(uimain.parse_args(["--usb-wait=99999"])["usb_wait"], 300)
        self.assertEqual(uimain.parse_args([])["usb_wait"], 0)
        with self.assertRaises(SystemExit):
            uimain.parse_args(["--usb-wait=soon"])

    def test_waits_until_the_stick_is_mounted(self):
        clock = [0.0]
        calls = []

        def sleep(sec):
            calls.append(sec)
            clock[0] += sec
            if len(calls) == 3:
                make_stick()            # udisks mounted it after 3 seconds
        self.assertTrue(uimain.wait_for_stick(60, sleep=sleep, now=lambda: clock[0]))
        self.assertEqual(len(calls), 3)

    def test_gives_up(self):
        clock = [0.0]

        def sleep(sec):
            clock[0] += sec
        fake_drive(os.path.join(uimodel.media_dir(), "HOLIDAY-PHOTOS"))
        self.assertFalse(uimain.wait_for_stick(5, sleep=sleep, now=lambda: clock[0]))
        self.assertGreaterEqual(clock[0], 5)

    def test_already_seen_stick_does_not_count(self):
        make_stick()
        user = {}
        uimodel.mark_sticks_seen(user, uimodel.sticks_with_updates())
        uimodel.save_user(user)
        clock = [0.0]

        def sleep(sec):
            clock[0] += sec
        self.assertFalse(uimain.wait_for_stick(3, sleep=sleep, now=lambda: clock[0]))


@tg.need_qt
class TestUsbNoticeGui(tg.GuiTest):
    def test_import_page_marks_sticks_seen(self):
        make_stick()
        usb = uimodel.sticks_with_updates()
        self.win.refresh(tg.snapshot(usb=usb))
        self.assertIsNotNone(uimodel.unseen_sticks({"usb": usb}, self.win.user))
        self.win.open_page("usb")
        self.assertEqual(self.win.page_id, "usb-import")
        self.assertEqual(uimodel.unseen_sticks({"usb": usb}, self.win.user), [])
        self.assertEqual(uimodel.load_user(self.user_path).get("usb_seen"),
                         [uimodel.stick_key(usb[0])])

    def test_tray_notifies_and_opens_the_usb_page(self):
        from kiri_update import uitray
        make_stick()
        opened = []
        t = uitray.Tray(self.uiwindow.app_icon(), opened.append, user_path=self.user_path)
        user = {}
        s = tg.snapshot(plan=tg.make_plan(count=0, apps=False), usb=uimodel.sticks_with_updates())
        self.assertTrue(t.refresh(s, user))
        self.assertTrue(user["notified"].startswith("usb-"))
        self.assertEqual(t.page_for_click(), "usb")
        self.assertTrue(t.icon.toolTip().startswith("Updates found on this USB stick"))
        uimodel.mark_sticks_seen(user, s["usb"])
        self.assertFalse(t.refresh(s, user))
        t.icon.hide()

    def test_stick_made_here_is_not_offered(self):
        fake_drive(os.path.join(uimodel.media_dir(), "OFFICE"))
        from kiri_update import usb

        def fake_export(path, news_file=None):
            make_stick("OFFICE")
            return {"files": 0, "bytes": 0}
        real = usb.export
        usb.export = fake_export
        try:
            self.win.refresh(tg.snapshot(plan=tg.make_plan(count=0, apps=False)))
            self.win.go("usb-export")
            self.win.backend.in_thread = lambda fn, cb: cb(fn(), None)
            tg.find_button(self.win.page, "Make the stick").setEnabled(True)
            tg.find_button(self.win.page, "Make the stick").click()
        finally:
            usb.export = real
        self.assertEqual(uimodel.unseen_sticks({"usb": uimodel.sticks_with_updates()},
                                               self.win.user), [])

    def test_install_texts_no_duplicate_warning(self):
        from kiri_update import uitray
        p = self.show("installing", {"unit": "kiri-update-install.service"},
                      progress={"stage": "install", "n": 12, "of": 37},
                      journal={"phase": "installing"},
                      running=["kiri-update-install.service"])
        texts = [lab.text() for lab in p.findChildren(tg.QLabel)]
        self.assertEqual(sum("Do not switch off the computer" in t for t in texts), 1, texts)
        self.assertIn("Installing 12 of 37 updates", texts)
        p = self.show("installing", {"unit": "kiri-update-install.service"},
                      progress={"stage": "prepare", "step": "keyrings"},
                      journal={"phase": "installing"},
                      running=["kiri-update-install.service"])
        texts = [lab.text() for lab in p.findChildren(tg.QLabel)]
        self.assertIn("Getting ready: updating the security keys…", texts)
        self.assertFalse(any("1 of 1" in t for t in texts), texts)
        tip = uitray.progress_tooltip(tg.snapshot(running=["kiri-update-install.service"],
                                                  progress={"stage": "prepare",
                                                            "step": "keyrings"}))
        self.assertEqual(tip, "Getting ready: updating the security keys…\n"
                              "Do not switch off the computer.")


class TestUsbStaticFiles(unittest.TestCase):
    def test_udev_rule_starts_the_user_unit(self):
        rules = [ln for ln in read("70-kiri-update-usb.rules").splitlines()
                 if ln.strip() and not ln.startswith("#")]
        self.assertTrue(rules)
        for ln in rules:
            self.assertIn('ACTION=="add"', ln)
            self.assertIn('SUBSYSTEM=="block"', ln)
            self.assertIn('ENV{SYSTEMD_USER_WANTS}+="kiri-update-usb.service"', ln)
            self.assertNotIn("RUN", ln)            # nothing runs as root

    def test_user_unit(self):
        u = read("kiri-update-usb.service")
        self.assertIn("ConditionPathExists=!/run/archiso", u)
        m = re.search(r"^ExecStart=/usr/bin/kiri-update (.*)$", u, re.M)
        self.assertIsNotNone(m)
        opts = uimain.parse_args(m.group(1).split())
        self.assertTrue(opts["tray"])
        self.assertEqual(opts["usb_wait"], 60)
        pkgbuild = read("PKGBUILD")
        self.assertIn("usr/lib/systemd/user/kiri-update-usb.service", pkgbuild)
        self.assertIn("usr/lib/udev/rules.d/70-kiri-update-usb.rules", pkgbuild)

    def test_texts_are_translatable(self):
        msgids = tg.source_msgids()
        for t in ("Updates found on this USB stick",
                  "Open Updates to install them from the stick.",
                  "Getting ready: updating the security keys…",
                  "The computer needs to restart"):
            self.assertIn(t, msgids)
        self.assertIn(("The computer restarts in {n} second.",
                       "The computer restarts in {n} seconds."), msgids)
        self.assertEqual(uitext.install_progress(3, 5), "Installing 3 of 5 updates")


if __name__ == "__main__":
    unittest.main()
