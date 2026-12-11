"""Size, installed-size (disk), restart and keyring rules (design §4.1 step 6, §4.2)."""

import unittest

from kiri_update import plan as pl
from kiri_update import pacmanparse as pp

GIB = 1024 ** 3


class TestRules(unittest.TestCase):
    def test_keyrings_first_order(self):
        self.assertEqual(pl.keyrings_first(["firefox", "kiri-keyring", "archlinux-keyring"]),
                         ["archlinux-keyring", "kiri-keyring"])
        self.assertEqual(pl.keyrings_first(["firefox"]), [])

    def test_restart(self):
        for n in ("linux-lts", "linux-lts-headers", "intel-ucode", "linux-firmware-qcom",
                  "systemd-libs", "glibc", "mesa", "nvidia-580xx-dkms", "qt6-base", "kwin",
                  "plasma-workspace", "dbus-broker"):
            self.assertTrue(pl.restart_needed([n]), n)
        self.assertFalse(pl.restart_needed(["firefox", "libreoffice-fresh", "mesa-utils"]))

    def test_kernel(self):
        self.assertTrue(pl.kernel_in_plan(["firefox", "linux-lts"]))
        self.assertFalse(pl.kernel_in_plan(["linux-firmware", "linux-lts-headers", "linux-api-headers"]))
        self.assertTrue(pl.needs_initramfs(["mkinitcpio"]))
        self.assertFalse(pl.needs_initramfs(["firefox"]))


class TestDisk(unittest.TestCase):
    def test_full_installed_size_not_difference(self):
        # 300 MB left to download, 2 GiB of packages: the FULL installed size counts.
        need = pl.disk_required(300 * 1024 ** 2, 2 * GIB, False)
        self.assertEqual(need, 300 * 1024 ** 2 + 2 * GIB + int(1.5 * GIB))

    def test_kernel_adds_one_gib(self):
        self.assertEqual(pl.disk_required(0, 0, True) - pl.disk_required(0, 0, False), GIB)

    def test_decision(self):
        ok, info = pl.disk_decision(free=2 * GIB, required=4 * GIB)
        self.assertFalse(ok)
        self.assertEqual(info["missing"], 2 * GIB)
        self.assertTrue(pl.disk_decision(5 * GIB, 4 * GIB)[0])
        self.assertTrue(pl.disk_decision(4 * GIB, 4 * GIB)[0])


class TestBuild(unittest.TestCase):
    def test_build(self):
        pkgs = pp.parse_print(
            "core|archlinux-keyring|20261205-1|1000|https://m/a.pkg.tar.zst\n"
            "extra|valkey|8.1.0-1|2000|https://m/v.pkg.tar.zst\n"
            "core|linux-lts|6.18.70-1|0|file:///var/cache/pacman/pkg/l.pkg.tar.zst\n")
        p = pl.build(pkgs, {"archlinux-keyring": 10, "valkey": 20, "linux-lts": 30},
                     {"archlinux-keyring": ("20261101-1", "20261205-1"),
                      "linux-lts": ("6.18.67-1", "6.18.70-1")},
                     ["redis", "valkey"], {"redis": "7.2-1"})
        self.assertEqual(p["download_bytes"], 3000)
        self.assertEqual(p["installed_bytes"], 60)
        self.assertEqual(p["keyrings_first"], ["archlinux-keyring"])
        self.assertTrue(p["restart_needed"])
        self.assertTrue(p["kernel_in_plan"])
        self.assertEqual(p["removals"], ["redis"])       # names in the plan are not removals
        valkey = [e for e in p["packages"] if e["name"] == "valkey"][0]
        self.assertTrue(valkey["new"])
        self.assertIsNone(valkey["old_version"])


if __name__ == "__main__":
    unittest.main()
