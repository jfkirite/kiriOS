"""grub.cfg -> recovery entry rewrite with UEFI, BIOS and LUKS fixtures, checked
with grub-script-check when it is available (it is a checkdepend, so it always
is inside the package build; KIRI_REQUIRE_GRUB_SCRIPT_CHECK=1 makes it
mandatory). Design §8.2."""

import os
import shutil
import subprocess
import tempfile
import unittest

from kutest import RootTest, fixture
from kiri_update import grubrecovery as gr
from kiri_update.codes import KiriError
from kiri_update.paths import P

CHECK = shutil.which("grub-script-check")
REQUIRE = os.environ.get("KIRI_REQUIRE_GRUB_SCRIPT_CHECK") == "1"


def script_ok(text):
    with tempfile.NamedTemporaryFile("w", suffix=".cfg", delete=False) as f:
        f.write(text)
        name = f.name
    try:
        r = subprocess.run([CHECK, name], capture_output=True, text=True)
        return r.returncode == 0, r.stderr + r.stdout
    finally:
        os.unlink(name)


class TestRewrite(unittest.TestCase):
    def render(self, name, n=7):
        return gr.render(fixture(name), n)

    def common(self, out, n=7):
        self.assertIn("set default=kiri-recovery", out)
        self.assertIn("set timeout=10", out)
        self.assertIn("set timeout_style=menu", out)
        self.assertIn("menuentry 'kiriOS safety copy (from before the update)'", out)
        self.assertIn("--id kiri-recovery {", out)
        self.assertNotIn("/@/boot/", out)
        self.assertIn("/@snapshots/%d/snapshot/boot/vmlinuz-linux-lts" % n, out)
        self.assertIn("/@snapshots/%d/snapshot/boot/initramfs-linux-lts.img" % n, out)
        self.assertIn("/@snapshots/%d/snapshot/boot/intel-ucode.img" % n, out)
        linux = [ln for ln in out.splitlines() if ln.strip().startswith("linux")]
        self.assertEqual(len(linux), 1, "only the main entry, not the submenu")
        self.assertTrue(linux[0].rstrip().endswith("kiri.safe=1"))
        self.assertIn("rootflags=subvol=@snapshots/%d/snapshot" % n, linux[0])
        self.assertNotIn("fallback", out)
        self.assertEqual(out.count("{"), out.count("}"))

    def test_uefi(self):
        out = self.render("grub-uefi.cfg")
        self.common(out)
        self.assertIn("search --no-floppy --fs-uuid --set=root 1f2e3d4c", out)

    def test_bios(self):
        out = self.render("grub-bios.cfg", 12)
        self.common(out, 12)
        self.assertIn("set root='hd0,msdos1'", out)
        self.assertIn("--hint-bios=hd0,msdos1", out)
        # subvol=/@ plus other options: only the subvol option changes.
        self.assertIn("rootflags=subvol=@snapshots/12/snapshot,compress=zstd:1", out)
        self.assertNotIn("savedefault", out)

    def test_luks(self):
        out = self.render("grub-luks.cfg")
        self.common(out)
        self.assertIn("cryptomount -u 0a1b2c3d4e5f4a6b8c7d9e0f1a2b3c4d", out)
        self.assertIn("insmod luks2", out)
        self.assertIn("cryptdevice=UUID=0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d:luks-", out)
        self.assertIn("root=/dev/mapper/luks-", out)

    def test_kernel_outside_at_refused(self):
        with self.assertRaises(KiriError) as c:
            self.render("grub-separate-boot.cfg")
        self.assertEqual(c.exception.code, "recovery-entry-failed")
        self.assertEqual(c.exception.detail["reason"], "kernel-not-in-@")

    def test_no_subvol_refused(self):
        cfg = fixture("grub-uefi.cfg").replace("rootflags=subvol=@ ", "")
        with self.assertRaises(KiriError) as c:
            gr.render(cfg, 3)
        self.assertEqual(c.exception.detail["reason"], "no-subvol-rootflag")

    def test_bad_inputs(self):
        for bad in ("", "set timeout=5\n"):
            with self.assertRaises(KiriError):
                gr.render(bad, 3)
        for n in (0, -1, "3"):
            with self.assertRaises(KiriError):
                gr.render(fixture("grub-uefi.cfg"), n)

    def test_brace_scanner(self):
        self.assertEqual(gr._scan_braces("echo '{' \"}\" { # }"), (1, 0))
        entries = gr.top_level_entries(fixture("grub-uefi.cfg"))
        titles = [h.split("'")[1] for h, _b in entries]
        self.assertEqual(titles[0], "kiriOS")
        self.assertNotIn("kiriOS, with Linux linux-lts (fallback initramfs)", titles)

    @unittest.skipUnless(CHECK or REQUIRE, "grub-script-check not installed")
    def test_grub_script_check(self):
        self.assertTrue(CHECK, "grub-script-check required but missing")
        for name in ("grub-uefi.cfg", "grub-bios.cfg", "grub-luks.cfg"):
            ok, err = script_ok(fixture(name))
            self.assertTrue(ok, "fixture %s: %s" % (name, err))
            ok, err = script_ok(gr.render(fixture(name), 7))
            self.assertTrue(ok, "recovery from %s: %s" % (name, err))


class TestWriteRemove(RootTest):
    def test_write_atomic_and_remove(self):
        self.write(P.GRUB_CFG, fixture("grub-uefi.cfg"))
        self.assertTrue(gr.hooked())
        if CHECK:
            gr.write(5)
            self.assertTrue(gr.present())
            self.assertFalse(os.path.exists(P.RECOVERY_CFG + ".tmp"))
            with open(P.RECOVERY_CFG) as f:
                self.assertIn("@snapshots/5/snapshot", f.read())
        else:
            self.write(P.RECOVERY_CFG, "x")
        self.assertTrue(gr.remove())
        self.assertFalse(gr.present())
        self.assertFalse(gr.remove())

    def test_not_hooked(self):
        self.write(P.GRUB_CFG, "set timeout=5\n")
        self.assertFalse(gr.hooked())


if __name__ == "__main__":
    unittest.main()
