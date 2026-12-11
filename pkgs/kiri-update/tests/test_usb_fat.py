"""USB sticks with FAT32/exFAT (VM test 2026-12-09, kiri-update 2026.12.09-12).

Export to a FAT32 stick failed with EINVAL ("Invalid argument") on the first
package file with an epoch, because FAT and exFAT refuse ":" in file names
("mesa-1:26.3.1-3-x86_64.pkg.tar.zst"). The stick now stores ":" as "%3A";
the import copies the files (sha256-checked, no symlinks) into a root-only dir
under their real names before pacman sees them.
"""

import hashlib
import json
import os
import shutil
import unittest
from unittest import mock

from kiri_update.codes import KiriError
from kiri_update.paths import P
from kiri_update import usb

from kutest import RootTest

EPOCH = "mesa-1:26.3.1-3-x86_64.pkg.tar.zst"
PLAIN = "glibc-2.44+r78-1-x86_64.pkg.tar.zst"


class _NoColonCopy:
    """shutil.copy2 that fails like a FAT32 file system on ':' in the target name."""
    def __init__(self):
        self.real = shutil.copy2

    def __call__(self, src, dst, **kw):
        target = dst if not os.path.isdir(dst) else os.path.join(dst, os.path.basename(src))
        if ":" in os.path.basename(target):
            raise OSError(22, "Invalid argument", target)
        return self.real(src, dst, **kw)


class TestStickNames(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(usb.stick_name(EPOCH), "mesa-1%3A26.3.1-3-x86_64.pkg.tar.zst")
        self.assertEqual(usb.real_name(usb.stick_name(EPOCH)), EPOCH)
        self.assertEqual(usb.stick_name(PLAIN), PLAIN)
        self.assertNotIn(":", usb.stick_name(EPOCH + ".sig"))
        self.assertTrue(usb.valid_file_name(usb.stick_name(EPOCH)))
        self.assertTrue(usb.valid_file_name(usb.stick_name(EPOCH) + ".sig"))


class TestExportToFat(RootTest):
    def setUp(self):
        super().setUp()
        self.add_local("mesa", "1:26.3.1-3")
        self.add_local("glibc", "2.44+r78-1")
        for n in usb.DB_NAMES:
            self.write(os.path.join(P.PACMAN_SYNC, n), "db " + n)
        for n in (EPOCH, EPOCH + ".sig", PLAIN):
            self.write(os.path.join(P.PKG_CACHE, n), "data " + n)
        self.stick = os.path.join(self.tmp, "run", "media", "kim", "STICK")
        os.makedirs(self.stick)

    def test_export_writes_no_colon(self):
        with mock.patch.object(usb.shutil, "copy2", _NoColonCopy()), \
                mock.patch.object(usb, "outdated_packages", return_value=[]):
            r = usb.export(self.stick)
        pkg = os.path.join(self.stick, usb.DIRNAME, "pkg")
        names = sorted(os.listdir(pkg))
        self.assertEqual(names, sorted([PLAIN, usb.stick_name(EPOCH), usb.stick_name(EPOCH) + ".sig"]))
        with open(os.path.join(self.stick, usb.DIRNAME, "manifest.json")) as f:
            m = json.load(f)
        self.assertIn("pkg/" + usb.stick_name(EPOCH), m["files"])
        self.assertFalse(any(":" in k for k in m["files"]))
        self.assertEqual(r["files"], len(m["files"]))
        # the manifest check passes on what was written
        self.assertEqual(usb.check_manifest(os.path.join(self.stick, usb.DIRNAME))["format"], 1)


class TestCopyStickPackages(RootTest):
    def make_stick(self):
        d = os.path.join(self.tmp, "run", "media", "kim", "STICK", usb.DIRNAME)
        os.makedirs(os.path.join(d, "pkg"))
        files = {}
        for name in (usb.stick_name(EPOCH), usb.stick_name(EPOCH) + ".sig", PLAIN):
            data = ("data " + name).encode()
            with open(os.path.join(d, "pkg", name), "wb") as f:
                f.write(data)
            files["pkg/" + name] = hashlib.sha256(data).hexdigest()
        files["sync/core.db"] = "0" * 64          # not a package: ignored here
        return d, {"format": 1, "arch": "x86_64", "files": files}

    def run_copy(self, d, m, free=1 << 40):
        incoming = os.path.join(P.STAGING, "usb-pkg")
        with mock.patch("kiri_update.disk.free_bytes", return_value=free):
            usb.copy_stick_packages(d, m, incoming)
        return incoming

    def test_real_names_in_incoming(self):
        d, m = self.make_stick()
        incoming = self.run_copy(d, m)
        self.assertEqual(sorted(os.listdir(incoming)), sorted([EPOCH, EPOCH + ".sig", PLAIN]))
        self.assertEqual(os.stat(incoming).st_mode & 0o777, 0o700)

    def test_changed_after_manifest_check_is_refused(self):
        d, m = self.make_stick()
        with open(os.path.join(d, "pkg", PLAIN), "wb") as f:
            f.write(b"tampered after the manifest check")
        with self.assertRaises(KiriError) as c:
            self.run_copy(d, m)
        self.assertEqual(c.exception.code, "usb-bad")
        self.assertEqual(c.exception.detail["files"], ["pkg/" + PLAIN])

    def test_symlink_on_stick_is_refused(self):
        d, m = self.make_stick()
        p = os.path.join(d, "pkg", PLAIN)
        os.remove(p)
        os.symlink("/etc/shadow", p)
        with self.assertRaises(KiriError) as c:
            self.run_copy(d, m)
        self.assertEqual(c.exception.detail["reason"], "not-a-file")

    def test_disk_too_small(self):
        d, m = self.make_stick()
        with self.assertRaises(KiriError) as c:
            self.run_copy(d, m, free=1000)
        self.assertEqual(c.exception.code, "disk")
        self.assertFalse(os.path.exists(os.path.join(P.STAGING, "usb-pkg")))


if __name__ == "__main__":
    unittest.main()
