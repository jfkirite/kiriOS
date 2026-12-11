"""Parsers for pacman output and sync databases (design §4.2, §12)."""

import io
import os
import tarfile
import tempfile
import unittest

from kiri_update import pacmanparse as pp

SUP = """\
:: Starting full system upgrade...
core|archlinux-keyring|20261205-1|1258291|https://mirror.fsmg.org.nz/archlinux/core/os/x86_64/archlinux-keyring-20261205-1-any.pkg.tar.zst
extra|firefox|161.0.1-1|69206016|https://mirror.fsmg.org.nz/archlinux/extra/os/x86_64/firefox-161.0.1-1-x86_64.pkg.tar.zst
core|linux-lts|6.18.70-1|142606336|file:///var/cache/pacman/pkg/linux-lts-6.18.70-1-x86_64.pkg.tar.zst
kiri|kiri-update|2026.12.10-1|0|file:///var/cache/pacman/pkg/kiri-update-2026.12.10-1-any.pkg.tar.zst
extra|bad name|1-1|5|https://x/y
extra|evil|1-1|12a|https://x/y
warning: something odd
"""

DEBUG = """\
debug: checking for package replacements
debug: searching for replacements for redis
debug: checking replacement 'valkey' for package 'redis'
debug: adding 'redis' to remove list
debug: adding 'redis' to remove list
debug: adding 'bad name' to remove list
extra|valkey|8.1.0-1|2097152|https://m/extra/os/x86_64/valkey-8.1.0-1-x86_64.pkg.tar.zst
"""

SI = """\
Repository      : extra
Name            : firefox
Version         : 161.0.1-1
Description     : Fast, Private & Safe Web Browser
Depends On      : dbus  ffmpeg  gtk3  libpulse  libxt  mime-types  nss  ttf-font
                  libvpx  pipewire
Provides        : None
Download Size   : 66.00 MiB
Installed Size  : 251.38 MiB
Build Date      : Tue Dec  8 10:00:00 2026

Repository      : core
Name            : linux-lts
Version         : 6.18.70-1
Provides        : KSMBD-MODULE  NTSYNC-MODULE  VIRTUALBOX-GUEST-MODULES  WIREGUARD-MODULE
Installed Size  : 136.20 MiB
"""


class TestPrint(unittest.TestCase):
    def test_print_lines(self):
        pkgs = pp.parse_print(SUP)
        self.assertEqual([p["name"] for p in pkgs],
                         ["archlinux-keyring", "firefox", "linux-lts", "kiri-update"])
        self.assertTrue(pkgs[2]["cached"])
        self.assertEqual(pkgs[2]["size"], 142606336)
        self.assertFalse(pkgs[1]["cached"])

    def test_file_url_counts_zero(self):
        pkgs = pp.parse_print(SUP)
        # file:// with size 0 means "already in the cache": nothing left to download.
        self.assertEqual(pkgs[3]["size"], 0)
        self.assertEqual(sum(p["size"] for p in pkgs), 1258291 + 69206016 + 142606336)

    def test_rejects_malformed(self):
        self.assertEqual(pp.parse_print("a|b|c\nextra|x|1-1|1|u|extra"), [])


class TestQuRemovals(unittest.TestCase):
    def test_qu(self):
        q = pp.parse_qu("firefox 160.0-1 -> 161.0.1-1\nlinux-lts 6.18.67-1 -> 6.18.70-1 [ignored]\n"
                        "garbage line\n")
        self.assertEqual(q["firefox"], ("160.0-1", "161.0.1-1"))
        self.assertEqual(q["linux-lts"], ("6.18.67-1", "6.18.70-1"))
        self.assertEqual(len(q), 2)

    def test_removals_from_replaces_fixture(self):
        self.assertEqual(pp.parse_removals(DEBUG), ["redis"])
        self.assertEqual(pp.parse_replacements(DEBUG), ["redis"])


class TestInfo(unittest.TestCase):
    def test_blocks_and_continuation(self):
        b = pp.parse_info(SI)
        self.assertEqual(len(b), 2)
        self.assertIn("pipewire", b[0]["Depends On"])
        self.assertEqual(pp.parse_size(b[0]["Installed Size"]), int(round(251.38 * 1024 ** 2)))
        self.assertEqual(pp.info_list(b[0]["Provides"]), [])
        self.assertEqual(len(pp.info_list(b[1]["Provides"])), 4)

    def test_sizes(self):
        self.assertEqual(pp.parse_size("1.00 KiB"), 1024)
        self.assertEqual(pp.parse_size("512 B"), 512)
        self.assertEqual(pp.parse_size("2.00 GiB"), 2 * 1024 ** 3)
        for bad in ("", "12 MB", "x MiB"):
            with self.assertRaises(ValueError):
                pp.parse_size(bad)

    def test_sl(self):
        sl = pp.parse_sl("core pacman 7.1.0-1 [installed]\nextra kiri-update-policy 1-1\nbad\n")
        self.assertEqual(sl[1], ("extra", "kiri-update-policy", "1-1"))


class TestDatabases(unittest.TestCase):
    def _db(self, path, entries):
        with tarfile.open(path, "w:gz") as tf:
            for name, ver, bd in entries:
                data = ("%%NAME%%\n%s\n\n%%VERSION%%\n%s\n\n%%BUILDDATE%%\n%d\n\n" %
                        (name, ver, bd)).encode()
                ti = tarfile.TarInfo("%s-%s/desc" % (name, ver))
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))

    def test_newest_builddate(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "core.db")
            self._db(p, [("a", "1-1", 100), ("b", "2-1", 300), ("c", "1-1", 200)])
            self.assertEqual(pp.db_newest_builddate(p), 300)
            self.assertEqual(sorted(n for n, _v, _b in pp.db_entries(p)), ["a", "b", "c"])

    def test_local(self):
        with tempfile.TemporaryDirectory() as d:
            for n, v, bd in (("glibc", "2.42-1", 500), ("linux-lts", "6.18.67-1", 900)):
                os.makedirs(os.path.join(d, "%s-%s" % (n, v)))
                with open(os.path.join(d, "%s-%s" % (n, v), "desc"), "w") as f:
                    f.write("%%BUILDDATE%%\n%d\n" % bd)
            self.assertEqual(pp.local_newest_builddate(d), 900)
            self.assertEqual(pp.local_packages(d), {"glibc": "2.42-1", "linux-lts": "6.18.67-1"})


class TestLogAndProgress(unittest.TestCase):
    def test_transaction_started(self):
        self.assertTrue(pp.transaction_started("[2026-12-09T10:00:00+1000] [ALPM] transaction started\n"))
        self.assertFalse(pp.transaction_started("[PACMAN] Running 'pacman -Su'\n"))

    def test_progress(self):
        self.assertEqual(pp.progress_line("(12/37) upgrading firefox  [###]"),
                         (12, 37, "upgrading", "firefox"))
        self.assertIsNone(pp.progress_line(":: Running post-transaction hooks..."))


if __name__ == "__main__":
    unittest.main()
