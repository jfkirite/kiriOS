"""File-level helpers on a fake root: locks, sync.bak, staged DBs, sparse files,
kernels/DKMS, USB paths and manifest, download progress, state, test pauses
(design §4, §4.4, §4.5, §7)."""

import hashlib
import json
import os
import threading
import time
import unittest

from kutest import RootTest
from kiri_update import (disk, download, finish, install, locks, mirrors, space, state,
                         testpause, usb, util)
from kiri_update.codes import KiriError
from kiri_update.paths import P


class TestLocks(RootTest):
    def test_our_lock_excludes(self):
        with locks.OurLock():
            self.assertTrue(locks.lock_held_by_anyone())
            with self.assertRaises(KiriError) as c:
                with locks.OurLock():
                    pass
            self.assertEqual(c.exception.code, "locked")
        self.assertFalse(locks.lock_held_by_anyone())

    def _proc(self, pid, comm, fds=()):
        d = os.path.join(P.PROC, str(pid))
        os.makedirs(os.path.join(d, "fd"))
        self.write(os.path.join(d, "comm"), comm + "\n")
        for i, target in enumerate(fds):
            os.symlink(target, os.path.join(d, "fd", str(i)))

    def test_stale_rule(self):
        os.makedirs(P.PROC, exist_ok=True)
        self._proc(1, "systemd")
        self.assertEqual(locks.real_lock_state(), "free")
        self.write(P.PACMAN_LOCK, "")
        self.assertEqual(locks.real_lock_state(), "stale")
        self._proc(200, "pacman")                       # any pacman, e.g. the alpm child
        self.assertEqual(locks.real_lock_state(), "busy")

    def test_holder_counts(self):
        os.makedirs(P.PROC, exist_ok=True)
        self.write(P.PACMAN_LOCK, "")
        self._proc(300, "python3", [P.PACMAN_LOCK])     # e.g. kiri-hwdetect's own lock
        self.assertEqual(locks.real_lock_state(), "busy")
        with self.assertRaises(KiriError) as c:
            locks.clear_real_lock_if_stale()
        self.assertEqual(c.exception.code, "busy")

    def test_real_db_lock(self):
        os.makedirs(P.PROC, exist_ok=True)
        with locks.RealDbLock():
            self.assertTrue(os.path.exists(P.PACMAN_LOCK))
        self.assertFalse(os.path.exists(P.PACMAN_LOCK))
        self.write(P.PACMAN_LOCK, "")                    # stale: removed, then taken
        with locks.RealDbLock():
            pass
        self.assertFalse(os.path.exists(P.PACMAN_LOCK))

    def test_boot_cleanup_keeps_part(self):
        self.write(P.PACMAN_LOCK, "")
        self.write(P.S_LOCK, "")
        self.write(os.path.join(P.PKG_CACHE, "download-AbC123", "x.pkg.tar.zst.part"), "x")
        self.write(os.path.join(P.S_SYNC, "download-q", "extra.db.part"), "x")
        self.write(os.path.join(P.PKG_CACHE, "firefox-1-1-x86_64.pkg.tar.zst.part"), "x" * 10)
        locks.boot_cleanup()
        self.assertFalse(os.path.exists(P.PACMAN_LOCK))
        self.assertFalse(os.path.exists(P.S_LOCK))
        self.assertEqual(os.listdir(P.PKG_CACHE), ["firefox-1-1-x86_64.pkg.tar.zst.part"])
        self.assertEqual(os.listdir(P.S_SYNC), [])


class TestSyncBackup(RootTest):
    def test_backup_restore_and_stage(self):
        self.write(os.path.join(P.PACMAN_SYNC, "core.db"), "old-core")
        self.write(os.path.join(P.PACMAN_SYNC, "extra.db"), "old-extra")
        os.utime(os.path.join(P.PACMAN_SYNC, "core.db"), (1000, 1000))
        install.backup_sync()
        self.write(os.path.join(P.S_SYNC, "core.db"), "new-core")
        self.write(os.path.join(P.S_SYNC, "kiri.db"), "new-kiri")
        self.write(os.path.join(P.S_SYNC, "kiri.db.sig"), "sig")
        os.makedirs(os.path.join(P.S_SYNC, "download-x"))
        install.install_staged_dbs()
        self.assertEqual(sorted(os.listdir(P.PACMAN_SYNC)),
                         ["core.db", "extra.db", "kiri.db", "kiri.db.sig"])
        with open(os.path.join(P.PACMAN_SYNC, "core.db")) as f:
            self.assertEqual(f.read(), "new-core")
        self.assertTrue(install.restore_sync_bak())
        self.assertEqual(sorted(os.listdir(P.PACMAN_SYNC)), ["core.db", "extra.db"])
        with open(os.path.join(P.PACMAN_SYNC, "core.db")) as f:
            self.assertEqual(f.read(), "old-core")
        self.assertEqual(os.path.getmtime(os.path.join(P.PACMAN_SYNC, "core.db")), 1000)
        self.assertFalse(os.path.exists(P.SYNC_BAK))
        self.assertFalse(install.restore_sync_bak())

    def test_nothing_changed_decision(self):
        a = {"glibc": "2.42-1"}
        self.assertTrue(install.nothing_changed_decision("[PACMAN] Running\n", a, dict(a)))
        self.assertFalse(install.nothing_changed_decision("[ALPM] transaction started\n", a, a))
        self.assertFalse(install.nothing_changed_decision("", {"glibc": "2.43-1"}, a))
        self.assertTrue(install.nothing_changed_decision("", a, None))      # unprotected

    def test_remedy_args(self):
        rem = [{"news": "a", "status": "cleared-with-remedy", "ops": [
            {"op": "overwrite", "globs": ["/usr/lib/x/*", "/etc/y"]},
            {"op": "remove-then-install", "remove": "redis", "install": "valkey"},
            {"op": "restart-needed"}]}]
        self.assertEqual(install.remedy_args(rem),
                         (["redis"], ["--overwrite", "/etc/y,/usr/lib/x/*"], True))
        self.assertEqual(install.remedy_args([]), ([], [], False))

    def test_inhibit_argv(self):
        a = install.inhibit_argv(["/usr/lib/kiri-update/kiri-update-helper", "install"], "why")
        self.assertEqual(a[0], "systemd-inhibit")
        self.assertIn("--mode=block", a)
        self.assertIn("handle-lid-switch", a[1])
        self.assertEqual(a[-2:], ["/usr/lib/kiri-update/kiri-update-helper", "install"])


class TestSparseAndKernels(RootTest):
    def test_sparse_rewrite(self):
        p = os.path.join(P.BOOT, "vmlinuz-linux-lts")
        os.makedirs(P.BOOT, exist_ok=True)
        with open(p, "wb") as f:
            f.write(b"x" * 4096)
            f.truncate(4 * 1024 * 1024)           # ends in a hole
        if not disk.is_sparse(p):
            self.skipTest("file system does not keep holes")
        disk.rewrite_nonsparse(p)
        self.assertFalse(disk.is_sparse(p))
        self.assertEqual(os.path.getsize(p), 4 * 1024 * 1024)

    def _bzimage(self, path, version):
        data = bytearray(0x1000)
        data[0x202:0x206] = b"HdrS"
        data[0x20E:0x210] = (0x400).to_bytes(2, "little")
        s = (version + " (linux-lts@archlinux) #1 SMP PREEMPT_DYNAMIC").encode()
        data[0x600:0x600 + len(s)] = s
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(bytes(data))

    def test_kernel_checks(self):
        kv = "6.18.70-1-lts"
        self.write(os.path.join(P.MODULES, kv, "pkgbase"), "linux-lts\n")
        self._bzimage(os.path.join(P.BOOT, "vmlinuz-linux-lts"), kv)
        self.assertEqual(disk.kernel_version(os.path.join(P.BOOT, "vmlinuz-linux-lts")), kv)
        img = self.write(os.path.join(P.BOOT, "initramfs-linux-lts.img"), "img")
        self.assertEqual(finish.kernels(), [(kv, "linux-lts")])
        self.assertEqual(finish.check_kernels(0, True), [])
        os.utime(img, (100, 100))
        self.assertEqual([r["code"] for r in finish.check_kernels(200, True)], ["initramfs-old"])
        self.assertEqual(finish.check_kernels(200, False), [])
        self._bzimage(os.path.join(P.BOOT, "vmlinuz-linux-lts"), "6.18.67-1-lts")
        self.assertEqual([r["code"] for r in finish.check_kernels(0, False)],
                         ["kernel-version-mismatch"])
        os.unlink(os.path.join(P.BOOT, "vmlinuz-linux-lts"))
        self.assertEqual([r["code"] for r in finish.check_kernels(0, False)], ["kernel-missing"])

    def test_dkms_status(self):
        kv = "6.18.70-1-lts"
        self.assertTrue(finish.dkms_status_ok("", kv))
        self.assertTrue(finish.dkms_status_ok("nvidia/580.196.11, %s, x86_64: installed\n" % kv, kv))
        self.assertFalse(finish.dkms_status_ok("nvidia/580.196.11: added\n"
                                               "nvidia/580.196.11, %s, x86_64: built\n" % kv, kv))
        self.assertTrue(finish.dkms_status_ok("nvidia/580.196.11, 6.18.67-1-lts, x86_64: built\n",
                                              kv))

    def test_btrfs_free(self):
        out = ("Overall:\n    Device size:\t\t  42949672960\n"
               "    Free (estimated):\t\t  21474836480\t(min: 10737418240)\n")
        self.assertEqual(disk.parse_btrfs_free(out), 21474836480)
        self.assertIsNone(disk.parse_btrfs_free("nothing"))


class TestUsb(RootTest):
    def stick(self, user="kim"):
        d = os.path.join(P.MEDIA, user, "STICK", usb.DIRNAME)
        os.makedirs(os.path.join(d, "sync"))
        os.makedirs(os.path.join(d, "pkg"))
        files = {}
        for n in usb.DB_NAMES:
            files["sync/" + n] = self._put(d, "sync/" + n, n)
        files["pkg/firefox-161.0.1-1-x86_64.pkg.tar.zst"] = self._put(
            d, "pkg/firefox-161.0.1-1-x86_64.pkg.tar.zst", "pkgdata")
        with open(os.path.join(d, "manifest.json"), "w") as f:
            json.dump({"format": 1, "arch": "x86_64", "created": "2026-12-09T00:00:00+00:00",
                       "files": files}, f)
        return d

    def _put(self, d, rel, text):
        with open(os.path.join(d, rel), "w") as f:
            f.write(text)
        return hashlib.sha256(text.encode()).hexdigest()

    def test_paths(self):
        d = self.stick()
        self.assertEqual(usb.validate_dir(d, "kim"), d)
        self.assertEqual(usb.validate_dir(os.path.dirname(d), "kim"), d)     # stick root
        for path, who in ((d, "eve"),                                   # someone else's stick
                          ("/etc", "kim"), (os.path.join(P.MEDIA, "kim"), "kim"),
                          (d + "/../../../../etc", "kim"), ("relative", "kim"),
                          (os.path.join(P.MEDIA, "kim", "NOPE"), "kim")):
            with self.assertRaises(KiriError, msg=path):
                usb.validate_dir(path, who)
        with self.assertRaises(KiriError):
            usb.validate_dir(d, "../root")
        link = os.path.join(P.MEDIA, "kim", "LINK")
        os.symlink(os.path.dirname(d), link)
        with self.assertRaises(KiriError) as c:
            usb.validate_dir(link, "kim")
        self.assertEqual(c.exception.detail["reason"], "symlink")

    def test_manifest(self):
        d = self.stick()
        self.assertEqual(usb.check_manifest(d)["format"], 1)
        with open(os.path.join(d, "pkg", "firefox-161.0.1-1-x86_64.pkg.tar.zst"), "w") as f:
            f.write("truncated")
        with self.assertRaises(KiriError) as c:
            usb.check_manifest(d)
        self.assertEqual(c.exception.detail["reason"], "checksum")

    def test_manifest_bad_names_and_missing_db(self):
        d = self.stick()
        with open(os.path.join(d, "manifest.json")) as f:
            m = json.load(f)
        m["files"]["pkg/../../etc/shadow"] = "0" * 64
        with open(os.path.join(d, "manifest.json"), "w") as f:
            json.dump(m, f)
        with self.assertRaises(KiriError) as c:
            usb.check_manifest(d)
        self.assertEqual(c.exception.detail["reason"], "manifest-entry")
        del m["files"]["pkg/../../etc/shadow"]
        del m["files"]["sync/kiri.db.sig"]
        with open(os.path.join(d, "manifest.json"), "w") as f:
            json.dump(m, f)
        with self.assertRaises(KiriError) as c:
            usb.check_manifest(d)
        self.assertEqual(c.exception.detail["reason"], "missing-db")

    def test_names_and_age(self):
        self.assertTrue(usb.valid_file_name("firefox-161.0.1-1-x86_64.pkg.tar.zst.sig"))
        self.assertTrue(usb.valid_file_name("kiri.db.sig"))
        for bad in ("../x.pkg.tar.zst", "x.sh", "firefox.pkg.tar.zst", "a/b-1-1-any.pkg.tar.zst"):
            self.assertFalse(usb.valid_file_name(bad), bad)
        self.assertTrue(usb.stick_not_older(200, 100))
        self.assertFalse(usb.stick_not_older(100, 200))


class TestDownloadHelpers(RootTest):
    def test_classify(self):
        self.assertEqual(download.classify_output(
            "error: kiri-x: signature from \"A\" is unknown trust\n"
            "error: required key missing from keyring"), "keyring-too-old")
        self.assertEqual(download.classify_output(
            "error: failed retrieving file 'x.pkg.tar.zst' from m : The requested URL returned "
            "error: 404"), "stale")
        self.assertEqual(download.classify_output(
            "error: firefox: signature from \"X\" is invalid\nFile x is corrupted"), "corrupt")
        self.assertEqual(download.classify_output("error: Could not resolve host"), "network")

    def test_progress_counts_part_and_current_run(self):
        pkgs = [{"name": "a", "version": "1", "size": 10, "url": "https://m/a-1-1-any.pkg.tar.zst"},
                {"name": "b", "version": "1", "size": 10, "url": "https://m/b-1-1-any.pkg.tar.zst"},
                {"name": "c", "version": "1", "size": 10, "url": "https://m/c-1-1-any.pkg.tar.zst"}]
        self.write(os.path.join(P.PKG_CACHE, "a-1-1-any.pkg.tar.zst"), "x" * 100)
        self.write(os.path.join(P.PKG_CACHE, "b-1-1-any.pkg.tar.zst.part"), "x" * 30)
        old = os.path.join(P.PKG_CACHE, "download-old")
        self.write(os.path.join(old, "zzz.part"), "x" * 1000)
        self.write(os.path.join(P.PKG_CACHE, "download-new", "c.part"), "x" * 7)
        self.assertEqual(download.progress_bytes(pkgs, {old}), 137)

    def test_same_packages(self):
        a = [{"name": "x", "version": "1"}, {"name": "y", "version": "2"}]
        self.assertTrue(download.same_packages(a, list(reversed(a))))
        self.assertFalse(download.same_packages(a, [{"name": "x", "version": "1"}]))


class TestMirrorsSpace(unittest.TestCase):
    STATUS = {"urls": [
        {"url": "https://nz1.example/archlinux/", "protocol": "https", "active": True,
         "completion_pct": 1.0, "country_code": "NZ", "score": 2.0},
        {"url": "https://au1.example/archlinux/", "protocol": "https", "active": True,
         "completion_pct": 1.0, "country_code": "AU", "score": 1.0},
        {"url": "http://nz2.example/archlinux/", "protocol": "http", "active": True,
         "completion_pct": 1.0, "country_code": "NZ", "score": 0.5},
        {"url": "https://nz3.example/archlinux/", "protocol": "https", "active": True,
         "completion_pct": 0.9, "country_code": "NZ", "score": 0.1},
        {"url": "https://de.example/archlinux/", "protocol": "https", "active": True,
         "completion_pct": 1.0, "country_code": "DE", "score": 0.1},
        {"url": "https://bad.example/a b/", "protocol": "https", "active": True,
         "completion_pct": 1.0, "country_code": "SG", "score": 0.1},
    ]}

    def test_candidates(self):
        self.assertEqual(mirrors.candidates(self.STATUS),
                         ["https://au1.example/archlinux/", "https://nz1.example/archlinux/"])

    def test_render_and_fallbacks(self):
        old = ("Server = https://nz1.example/archlinux/$repo/os/$arch\n"
               "Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch\n")
        fb = mirrors.fallbacks(old, ["https://nz1.example/archlinux/"])
        self.assertEqual(fb, ["https://geo.mirror.pkgbuild.com/$repo/os/$arch"])
        text = mirrors.render(["https://au1.example/archlinux/"], [], fb)
        self.assertIn("Server = https://au1.example/archlinux/$repo/os/$arch", text)
        self.assertTrue(text.index("au1") < text.index("geo.mirror"))

    def test_space(self):
        self.assertEqual(space.pairs_to_delete([(1, 2), (5, 6), (3, 4)]), [(1, 2)])
        self.assertEqual(space.pairs_to_delete([(1, 2)]), [])
        plan = {"downloaded": True, "packages": [{"name": "b"}, {"name": "a"}]}
        self.assertEqual(space.pending_names(plan), ["a", "b"])
        self.assertEqual(space.pending_names(dict(plan, installed="x")), [])
        self.assertEqual(space.pending_names({"downloaded": False}), [])


class TestStateAndPause(RootTest):
    def test_data_use_and_plan(self):
        state.add_data_use(100)
        state.add_data_use(50)
        state.add_data_use(7, "apps")
        m = state.load()["data_use"][util.month_key()]
        self.assertEqual(m, {"system": 150, "apps": 7})
        p = {"packages": [{"name": "a", "version": "1"}], "hold": {"held": False}}
        self.assertTrue(state.save_plan(p))
        self.assertFalse(state.save_plan(dict(p, created="later")))
        self.write(P.PLAN_STALE, "x")
        self.assertTrue(state.plan_is_stale())
        state.save_plan(p)
        self.assertFalse(state.plan_is_stale())
        state.publish({"code": "ok"})
        with open(P.STATUS) as f:
            self.assertEqual(json.load(f)["result"], {"code": "ok"})

    def test_pause_needs_test_mode(self):
        os.environ["KIRI_UPDATE_TEST_PAUSE"] = "armed-dbs"
        try:
            t0 = time.time()
            testpause.point("armed-dbs")             # no test-mode file: returns at once
            self.assertLess(time.time() - t0, 1)
            self.write(P.TEST_MODE, "")
            flag = os.path.join(P.RUN_DIR, "continue-armed-dbs")
            threading.Timer(0.3, lambda: self.write(flag, "")).start()
            t0 = time.time()
            testpause.point("armed-dbs", poll=0.05)
            self.assertGreaterEqual(time.time() - t0, 0.25)
            self.assertFalse(os.path.exists(flag))
            testpause.point("installing")            # not named: no wait
        finally:
            del os.environ["KIRI_UPDATE_TEST_PAUSE"]


if __name__ == "__main__":
    unittest.main()
