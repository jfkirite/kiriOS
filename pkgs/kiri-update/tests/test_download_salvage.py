"""Stop keeps what was downloaded (VM test download-stop 2026-12-09, kiri-update -12).

pacman 7.1 exits at once on SIGINT and leaves its download-XXXXXX dir with the
run's finished files and the .part of the file it was on. The helper removed
that dir after a Stop, so the next run fetched those files again from the start.
salvage_download_dirs moves this plan's files to the cachedir root first.
"""

import os

from kiri_update.paths import P
from kiri_update import download, locks

from kutest import RootTest

A = "glibc-2.44+r78-1-x86_64.pkg.tar.zst"
B = "mesa-1:26.3.1-3-x86_64.pkg.tar.zst"
C = "linux-firmware-20261201-1-any.pkg.tar.zst"
PKGS = [{"repo": "core", "name": n.split("-")[0], "size": 10,
         "url": "http://m/core/os/x86_64/" + n} for n in (A, B, C)]


class TestSalvage(RootTest):
    def dl(self, *names, content="x" * 10):
        d = os.path.join(P.PKG_CACHE, "download-AbC123")
        for n in names:
            self.write(os.path.join(d, n), content)
        return d

    def root(self, n):
        return os.path.join(P.PKG_CACHE, n)

    def test_finished_sig_and_part_moved_then_dir_removed(self):
        self.dl(A, A + ".sig", B + ".part")
        self.assertEqual(download.salvage_download_dirs(PKGS), 3)
        locks.remove_download_dirs(P.PKG_CACHE)
        for n in (A, A + ".sig", B + ".part"):
            self.assertTrue(os.path.isfile(self.root(n)), n)
        self.assertEqual([x for x in os.listdir(P.PKG_CACHE) if x.startswith("download-")], [])

    def test_names_not_in_plan_are_left_to_be_removed(self):
        self.dl("evil-1-1-any.pkg.tar.zst", "../x", "notes.txt")
        self.assertEqual(download.salvage_download_dirs(PKGS), 0)
        self.assertFalse(os.path.exists(self.root("evil-1-1-any.pkg.tar.zst")))

    def test_never_overwrites_and_no_part_next_to_finished_file(self):
        self.write(self.root(A), "old-complete")
        self.write(self.root(C), "done")
        self.dl(A, C + ".part")
        self.assertEqual(download.salvage_download_dirs(PKGS), 0)
        with open(self.root(A)) as f:
            self.assertEqual(f.read(), "old-complete")
        self.assertFalse(os.path.exists(self.root(C + ".part")))

    def test_longer_part_replaces_shorter_part_only(self):
        self.write(self.root(B + ".part"), "x" * 5)
        self.dl(B + ".part", content="y" * 8)
        self.assertEqual(download.salvage_download_dirs(PKGS), 1)
        self.assertEqual(os.path.getsize(self.root(B + ".part")), 8)
        self.write(self.root(C + ".part"), "x" * 9)
        self.dl(C + ".part", content="y" * 3)
        self.assertEqual(download.salvage_download_dirs(PKGS), 0)
        self.assertEqual(os.path.getsize(self.root(C + ".part")), 9)

    def test_symlinks_are_not_moved(self):
        d = self.dl()
        os.makedirs(d, exist_ok=True)
        target = self.write(os.path.join(self.tmp, "secret"), "s")
        os.symlink(target, os.path.join(d, A))
        self.assertEqual(download.salvage_download_dirs(PKGS), 0)
        self.assertFalse(os.path.lexists(self.root(A)))

    def test_symlinked_download_dir_is_ignored(self):
        other = os.path.join(self.tmp, "elsewhere")
        self.write(os.path.join(other, A), "z")
        os.symlink(other, os.path.join(P.PKG_CACHE, "download-link"))
        self.assertEqual(download.salvage_download_dirs(PKGS), 0)
