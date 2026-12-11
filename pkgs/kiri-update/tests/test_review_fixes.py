"""Regression tests for the 2026-12-09 review of the root helper: DKMS status,
the checks-passed window, sync.bak, unprotected retries, orphan tidy, download
stops, the pacman lock, restore-then-reboot, boot step failures, the lock across
the exec into finish, restored-journal reconciliation, package scripts, signed
remedies, USB DB mtimes, the metered watchdog, rank-mirrors, SIGINT in check
and apps, the non-admin rules switch and the kiri-hwdetect gate."""

import io
import json
import os
import signal
import subprocess
import sys
import tarfile
import threading
import unittest
from unittest import mock

from kutest import HERE, RootTest
from kiri_update import (admin, boot, check, download, finish, gate, grubrecovery, helper,
                         install, journal, locks, preflight, restore, snapper, usb, util)
from kiri_update.codes import KiriError
from kiri_update.paths import P

PKG = os.path.dirname(HERE)
TAIL = ["tidy-orphans", "rename-kiri-new", "restored-json"]


def read(name):
    with open(os.path.join(PKG, name), encoding="utf-8") as f:
        return f.read()


def set_boot_id(value):
    os.makedirs(os.path.dirname(P.BOOT_ID), exist_ok=True)
    with open(P.BOOT_ID, "w") as f:
        f.write(value + "\n")


# ---- 1. DKMS --------------------------------------------------------------------

class TestDkms(unittest.TestCase):
    KV = "6.18.70-1-lts"

    def test_added_and_broken_have_no_kernel_field(self):
        # dkms 3.4.5 do_status(): "added) echo "$m/$v: $status"" -- no kernel, no arch.
        self.assertFalse(finish.dkms_status_ok("nvidia-580xx/580.196.11: added\n", self.KV))
        self.assertFalse(finish.dkms_status_ok("nvidia-580xx/580.196.11: broken\n", self.KV))

    def test_installed_for_this_kernel(self):
        ok = "nvidia-580xx/580.196.11, %s, x86_64: installed\n" % self.KV
        self.assertTrue(finish.dkms_status_ok(ok, self.KV))
        warn = ("nvidia-580xx/580.196.11, %s, x86_64: installed (original_module exists)\n"
                % self.KV)
        self.assertTrue(finish.dkms_status_ok(warn, self.KV))

    def test_built_is_not_installed(self):
        self.assertFalse(finish.dkms_status_ok(
            "nvidia-580xx/580.196.11, %s, x86_64: built\n" % self.KV, self.KV))

    def test_other_kernel_lines_are_skipped(self):
        text = ("nvidia-580xx/580.196.11, 6.18.67-1-lts, x86_64: built\n"
                "nvidia-580xx/580.196.11, %s, x86_64: installed\n" % self.KV)
        self.assertTrue(finish.dkms_status_ok(text, self.KV))

    def test_mixed_two_modules(self):
        text = ("nvidia-580xx/580.196.11, %s, x86_64: installed\n"
                "v4l2loopback/0.15.0: added\n" % self.KV)
        self.assertFalse(finish.dkms_status_ok(text, self.KV))

    def test_noise_is_ignored(self):
        self.assertTrue(finish.dkms_status_ok("\nWarning: something\n", self.KV))


# ---- 2. checks-passed window --------------------------------------------------------

class TestChecksPassedWindow(RootTest):
    def setUp(self):
        super().setUp()
        self.p_sync = mock.patch.object(finish.disk, "btrfs_sync")
        self.p_sync.start()

    def tearDown(self):
        self.p_sync.stop()
        super().tearDown()

    def _installed(self):
        j = journal.start(["linux-lts"], unprotected=False)
        j = journal.transition(j, "armed", pre=7)
        j = journal.transition(j, "installing", pacman_log_offset=0)
        return journal.transition(j, "installed", pacman_rc=0)

    def test_recovery_file_gone_before_checks_passed(self):
        self.write(P.RECOVERY_CFG, "menuentry x { }\n")
        j = finish.mark_checks_ok(self._installed())
        self.assertFalse(os.path.exists(P.RECOVERY_CFG))
        on_disk = journal.load()
        self.assertEqual(on_disk["phase"], "installed")
        self.assertTrue(on_disk["checks_ok"])
        self.assertEqual(j["checks_ok"], on_disk["checks_ok"])

    def test_boot_completes_pass_from_installed_with_checks_ok(self):
        self.assertEqual(boot.actions_for("installed", "normal", checks_ok=True),
                         ["complete-pass"] + TAIL)
        # Without checks_ok it stays unfinished (a power cut during pacman).
        self.assertEqual(boot.actions_for("installed", "normal"),
                         ["restore-sync-bak", "unfinished-normal"] + TAIL)
        # A safety boot still only masks timers.
        self.assertEqual(boot.actions_for("installed", "safe", checks_ok=True), ["mask-timers"])

    def test_complete_pass_from_installed(self):
        j = finish.mark_checks_ok(self._installed())
        with mock.patch.object(finish.snapper, "list_snapshots", return_value=[]), \
                mock.patch.object(finish.snapper, "create_post", return_value=8) as post, \
                mock.patch.object(finish.util, "run"):
            j = finish.complete_pass(journal.load())
        post.assert_called_once_with(7, j["id"])
        self.assertEqual(journal.load()["phase"], "done")

    def test_complete_pass_refuses_installed_without_checks_ok(self):
        with self.assertRaises(KiriError):
            finish.complete_pass(self._installed())


# ---- 3. sync.bak ------------------------------------------------------------------

class TestSyncBakAtomic(RootTest):
    def test_partial_backup_never_deletes_live_dbs(self):
        for n in ("core.db", "extra.db", "kiri.db", "extra.files"):
            self.write(os.path.join(P.PACMAN_SYNC, n), "live-" + n)
        # Power cut while sync.bak.tmp was being written: only core.db in it.
        self.write(os.path.join(P.SYNC_BAK + ".tmp", "core.db"), "old-core")
        self.assertFalse(install.restore_sync_bak())
        self.assertEqual(sorted(os.listdir(P.PACMAN_SYNC)),
                         ["core.db", "extra.db", "extra.files", "kiri.db"])
        self.assertFalse(os.path.exists(P.SYNC_BAK + ".tmp"))

    def test_backup_is_complete_and_files_dbs_untouched(self):
        for n in ("core.db", "core.db.sig", "extra.db", "extra.files"):
            self.write(os.path.join(P.PACMAN_SYNC, n), "old-" + n)
        install.backup_sync()
        self.assertFalse(os.path.exists(P.SYNC_BAK + ".tmp"))
        self.assertEqual(sorted(os.listdir(P.SYNC_BAK)), ["core.db", "core.db.sig", "extra.db"])
        self.write(os.path.join(P.PACMAN_SYNC, "kiri.db"), "new-kiri")
        self.write(os.path.join(P.PACMAN_SYNC, "core.db"), "new-core")
        self.assertTrue(install.restore_sync_bak())
        self.assertEqual(sorted(os.listdir(P.PACMAN_SYNC)),
                         ["core.db", "core.db.sig", "extra.db", "extra.files"])
        with open(os.path.join(P.PACMAN_SYNC, "core.db")) as f:
            self.assertEqual(f.read(), "old-core.db")

    def test_backup_replaces_an_old_backup(self):
        self.write(os.path.join(P.SYNC_BAK, "stale.db"), "x")
        self.write(os.path.join(P.PACMAN_SYNC, "core.db"), "c")
        install.backup_sync()
        self.assertEqual(os.listdir(P.SYNC_BAK), ["core.db"])


# ---- 4 / 16. unprotected installs ------------------------------------------------------

class TestUnprotected(RootTest):
    def _stuck(self, phase):
        j = journal.start(["x"], unprotected=True, pacman_log_offset=0)
        if phase in ("installed", "failed-checks"):
            j = journal.transition(j, "installed", pacman_rc=1)
        if phase == "failed-checks":
            j = journal.transition(j, "failed-checks", reasons=["pacman-failed"])
        return j

    def test_retry_from_every_unfinished_phase(self):
        for phase in journal.UNPROTECTED_RETRY:
            old = self._stuck(phase)
            self.assertEqual(journal.load()["phase"], phase)
            j = journal.start(["x"], unprotected=True, pacman_log_offset=0)
            self.assertEqual(j["phase"], "installing")
            self.assertEqual(j["retry_of"], old["id"])
            journal.write({"phase": "done"})

    def test_protected_unfinished_still_refused(self):
        j = journal.start(["x"], unprotected=False)
        journal.transition(j, "armed", pre=3)
        for unprotected in (True, False):
            with self.assertRaises(KiriError) as c:
                journal.start(["x"], unprotected=unprotected)
            self.assertEqual(c.exception.code, "unfinished")

    def test_unprotected_unfinished_refuses_a_protected_start(self):
        self._stuck("failed-checks")
        with self.assertRaises(KiriError):
            journal.start(["x"], unprotected=False)

    def test_abort_before_pacman(self):
        j = journal.start(["x"], unprotected=True, pacman_log_offset=0)
        self.assertEqual(journal.transition(j, "aborted", reasons=["x"])["phase"], "aborted")

    def test_boot_never_puts_old_dbs_back(self):
        for ph in journal.UNPROTECTED_RETRY:
            self.assertEqual(boot.actions_for(ph, "normal", unprotected=True),
                             ["drop-sync-bak", "unfinished-normal"] + TAIL)
        self.write(os.path.join(P.SYNC_BAK, "core.db"), "old")
        self.write(os.path.join(P.PACMAN_SYNC, "core.db"), "new")
        install.drop_sync_bak()
        self.assertFalse(os.path.exists(P.SYNC_BAK))
        with open(os.path.join(P.PACMAN_SYNC, "core.db")) as f:
            self.assertEqual(f.read(), "new")

    def test_restore_still_refuses_without_snapshot(self):
        j = self._stuck("failed-checks")
        normal = {"mode": "normal", "snapshot": None}
        self.assertEqual(restore.decision(j, normal), (False, None, "no-snapshot"))

    def test_staging_failure_aborts(self):
        plan = {"count": 1, "packages": [{"name": "x"}]}
        lock = mock.Mock()
        self.write(os.path.join(P.PACMAN_SYNC, "core.db"), "old")
        with mock.patch.object(install, "install_staged_dbs", side_effect=OSError("EIO")):
            with self.assertRaises(OSError):
                install._run_unprotected(["x"], plan, lock)
        self.assertEqual(journal.load()["phase"], "aborted")
        self.assertFalse(os.path.exists(P.SYNC_BAK))

    def test_verify_plan_allows_empty_retry(self):
        with mock.patch.object(install.download, "verify_plan_dbs"):
            install.verify_plan(None, {"count": 0, "packages": []}, allow_empty=True)
            with self.assertRaises(KiriError) as c:
                install.verify_plan(None, {"count": 0, "packages": []})
        self.assertEqual(c.exception.code, "no-plan")


# ---- 5. orphan tidy ------------------------------------------------------------------

class TestOrphanTidy(unittest.TestCase):
    SNAPS = [{"number": 5, "type": "pre", "pre": None, "userdata": {"kiri": "update"}},
             {"number": 7, "type": "pre", "pre": None, "userdata": {"kiri": "update"}}]

    def test_missing_or_unreadable_journal_tidies_nothing(self):
        self.assertEqual(snapper.orphans(self.SNAPS, {}), [])

    def test_recovery_file_blocks_tidy(self):
        done = {"phase": "done", "pre": 3}
        self.assertEqual(snapper.orphans(self.SNAPS, done), [5, 7])
        self.assertEqual(snapper.orphans(self.SNAPS, done, recovery_n=7), [])
        self.assertEqual(snapper.orphans(self.SNAPS, done, recovery_present=True), [])

    def test_referenced_snapshot(self):
        cfg = ("set default=kiri-recovery\nmenuentry 'x' --id kiri-recovery {\n"
               "  linux /@snapshots/42/snapshot/boot/vmlinuz-linux-lts "
               "rootflags=subvol=@snapshots/42/snapshot kiri.safe=1\n}\n")
        self.assertEqual(grubrecovery.referenced_snapshot(cfg), 42)
        self.assertIsNone(grubrecovery.referenced_snapshot("menuentry x {}"))


# ---- 6. download stops ------------------------------------------------------------------

class TestDownloadStop(RootTest):
    def test_wait_ends_on_stop(self):
        stop = download._Stop()
        threading.Timer(0.05, stop.request, args=("stopped",)).start()
        with self.assertRaises(KiriError) as c:
            stop.wait(30)
        self.assertEqual(c.exception.code, "stopped")

    def test_no_new_pacman_after_stop(self):
        stop = download._Stop()
        stop.request("paused-connection-changed")
        with mock.patch.object(download.subprocess, "Popen") as popen:
            with self.assertRaises(KiriError) as c:
                download._run_pacman(["pacman", "-Suw"], stop, (None, None, [], 0, 0))
        popen.assert_not_called()
        self.assertEqual(c.exception.code, "paused-connection-changed")

    def test_stop_cancels_a_flatpak_pull(self):
        stop = download._Stop()
        c = mock.Mock()
        stop.cancellables.append(c)
        stop.request("stopped")
        c.cancel.assert_called_once()

    def test_key_refresh_once(self):
        stop = download._Stop()
        with mock.patch.object(download.keyring, "wkd_refresh", return_value=True) as w:
            download._refresh_keys(stop)
        w.assert_called_once()
        with mock.patch.object(download.keyring, "wkd_refresh", return_value=False):
            with self.assertRaises(KiriError) as c:
                download._refresh_keys(stop)
        self.assertEqual(c.exception.code, "keyring-too-old")


# ---- 18. metered watchdog ---------------------------------------------------------------

class TestConnectionStop(unittest.TestCase):
    U1 = "11111111-1111-1111-1111-111111111111"
    U2 = "22222222-2222-2222-2222-222222222222"

    def snap(self, uuid, cost):
        return {"uuid": uuid, "cost": cost, "name": "x"}

    def test_plain_unit(self):
        self.assertFalse(download.connection_stop(None, self.U1, self.snap(self.U1, "unmetered")))
        # Same connection turned metered (NM flag or saved answer): stop.
        self.assertTrue(download.connection_stop(None, self.U1, self.snap(self.U1, "metered")))
        self.assertTrue(download.connection_stop(None, self.U1, self.snap(self.U1, "unknown")))
        # Primary connection gone.
        self.assertTrue(download.connection_stop(None, self.U1, self.snap(None, "unknown")))
        self.assertFalse(download.connection_stop(None, self.U1, self.snap(self.U2, "unmetered")))

    def test_metered_instance(self):
        m = "metered"
        self.assertFalse(download.connection_stop(m, self.U1, self.snap(self.U1, "metered")))
        self.assertTrue(download.connection_stop(m, self.U1, self.snap(self.U2, "metered")))
        self.assertFalse(download.connection_stop(m, self.U1, self.snap(self.U2, "unmetered")))
        self.assertFalse(download.connection_stop(m, self.U1, self.snap(None, "unknown")))


# ---- 7. pacman lock during install ---------------------------------------------------------

class TestInstallLock(unittest.TestCase):
    def test_steps(self):
        plan = {"keyrings_first": ["archlinux-keyring"], "hold": {"remedies": [
            {"news": "a", "status": "cleared-with-remedy",
             "ops": [{"op": "remove-then-install", "remove": "redis", "install": "valkey"}]}]}}
        self.assertEqual([s[0] for s in install.pacman_steps(plan)], ["-S", "-Rdd", "-Su"])
        self.assertEqual(install.pacman_steps({}), [["-Su", "--noconfirm"]])

    def test_lock_released_only_while_pacman_runs(self):
        events = []
        lock = mock.Mock()
        lock.release.side_effect = lambda: events.append("release")
        lock.acquire.side_effect = lambda: events.append("acquire")

        def fake_pacman(args, total_hint=0):
            events.append("pacman " + args[0])
            return 0, ""
        with mock.patch.object(install, "_pacman", side_effect=fake_pacman):
            rc, _ = install.run_pacman({"keyrings_first": ["archlinux-keyring"]}, lock)
        self.assertEqual(rc, 0)
        self.assertEqual(events, ["release", "pacman -S", "acquire", "release", "pacman -Su"])


# ---- 8 / 15. restore, reboot and the finish window ---------------------------------------------

class TestRestoreReboot(RootTest):
    def test_restored_this_boot_blocks_stages(self):
        set_boot_id("aaaa")
        journal.write({"phase": "restored", "restored_boot_id": "aaaa"})
        with self.assertRaises(KiriError) as c:
            preflight.not_pending_reboot("install")
        self.assertEqual(c.exception.code, "reboot-needed")
        self.assertEqual(gate.install_gate(), "reboot-needed")
        set_boot_id("bbbb")                           # after the reboot
        preflight.not_pending_reboot("install")
        self.assertIsNone(gate.install_gate())

    def test_admin_verbs_refuse_before_reboot(self):
        set_boot_id("aaaa")
        journal.write({"phase": "restored", "restored_boot_id": "aaaa"})
        for verb, args in (("undo", [3]), ("free-space", ["downloads"]), ("rank-mirrors", [])):
            with self.assertRaises(KiriError) as c:
                admin.run(verb, args)
            self.assertEqual(c.exception.code, "reboot-needed", verb)

    def test_start_records_boot_id(self):
        set_boot_id("cafe")
        self.assertEqual(journal.start(["x"], unprotected=False)["boot_id"], "cafe")

    def test_finish_pending_refuses_restore(self):
        j = {"phase": "installed", "pacman_rc": 0, "pre": 7, "boot_id": "aaaa", "id": "j1"}
        normal = {"mode": "normal", "snapshot": None}
        self.assertEqual(restore.decision(j, normal, "aaaa"), (False, None, "finish-pending"))
        # After a reboot (power cut) "Put it back" is offered as before.
        self.assertEqual(restore.decision(j, normal, "bbbb"), (True, 7, "journal"))
        self.assertTrue(install.finish_pending(j, "aaaa"))
        self.assertFalse(install.finish_pending(j, "bbbb"))
        self.assertFalse(install.finish_pending(dict(j, pacman_rc=1), "aaaa"))


# ---- 10 / 15. lock across exec ------------------------------------------------------------

class TestLockAcrossExec(RootTest):
    CHILD = ("import sys\nfrom kiri_update.paths import P\nP.rebase(sys.argv[1])\n"
             "from kiri_update import locks\nfrom kiri_update.codes import KiriError\n"
             "out = []\n"
             "try:\n    locks.OurLock().__enter__()\n    out.append('fresh-got-it')\n"
             "except KiriError as e:\n    out.append('fresh-' + e.code)\n"
             "l = locks.OurLock(adopt=True)\nl.__enter__()\nout.append('adopted')\n"
             "print(' '.join(out))\n")

    def test_fd_survives_exec_and_is_adopted(self):
        lib = os.path.dirname(os.path.dirname(os.path.abspath(locks.__file__)))
        with locks.OurLock() as lk:
            lk.keep_across_exec()
            self.assertTrue(os.get_inheritable(lk.fd))
            env = dict(os.environ, PYTHONPATH=lib)
            r = subprocess.run([sys.executable, "-c", self.CHILD, self.tmp], env=env,
                               pass_fds=(lk.fd,), capture_output=True, text=True, timeout=60)
            os.environ.pop(locks.LOCK_FD_ENV, None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["fresh-locked", "adopted"])

    def test_bogus_fd_is_not_adopted(self):
        with open(os.path.join(self.tmp, "other"), "w") as f:
            os.environ[locks.LOCK_FD_ENV] = str(f.fileno())
            with locks.OurLock(adopt=True) as lk:
                self.assertNotEqual(lk.fd, f.fileno())
        self.assertNotIn(locks.LOCK_FD_ENV, os.environ)

    def test_waits_for_the_lock(self):
        held = locks.OurLock().__enter__()
        threading.Timer(0.3, held.__exit__).start()
        with locks.OurLock(wait=10) as lk:
            self.assertIsNotNone(lk.fd)

    def test_install_hands_the_lock_over(self):
        with locks.OurLock() as lk:
            with mock.patch.object(install.os, "execv") as ex:
                install.exec_finish({"id": "j1"})
            ex.assert_called_once_with(P.HELPER, [P.HELPER, "finish", "j1"])
            self.assertEqual(os.environ.get(locks.LOCK_FD_ENV), str(lk.fd))
            os.environ.pop(locks.LOCK_FD_ENV, None)


# ---- 9 / 11. boot ------------------------------------------------------------------------

class TestBootFailures(RootTest):
    def test_failed_step_stops_aborted(self):
        done = []

        def do(act):
            if act == "delete-recovery":
                raise OSError("EROFS")
            done.append(act)
        res = boot.run_actions(boot.actions_for("armed", "normal"), do)
        self.assertEqual(done, ["restore-sync-bak", "rename-kiri-new", "restored-json"])
        self.assertIn(("journal-aborted", "skipped"), res)
        self.assertIn(("tidy-orphans", "skipped"), res)

    def _boot(self):
        with mock.patch.object(boot.locks, "boot_cleanup"), \
                mock.patch.object(boot.bootmode, "current",
                                  return_value={"mode": "normal", "snapshot": None}), \
                mock.patch.object(boot.disk, "protected", return_value=False), \
                mock.patch.object(boot.disk, "btrfs_sync"), \
                mock.patch.object(boot.snapper, "delete") as sdel, \
                mock.patch.object(boot.state, "publish"):
            return boot.run(), sdel

    def test_armed_journal_kept_when_cleanup_fails(self):
        j = journal.start(["x"], unprotected=False)
        journal.transition(j, "armed", pre=7)
        self.write(P.RECOVERY_CFG, "x")
        with mock.patch.object(boot.install, "restore_sync_bak", side_effect=OSError("EIO")):
            out, sdel = self._boot()
        self.assertEqual(journal.load()["phase"], "armed")
        self.assertTrue(os.path.exists(P.RECOVERY_CFG))
        sdel.assert_not_called()
        self.assertEqual(out["failed_steps"], ["restore-sync-bak"])

    def test_armed_cleanup_succeeds(self):
        j = journal.start(["x"], unprotected=False)
        journal.transition(j, "armed", pre=7)
        self.write(P.RECOVERY_CFG, "x")
        out, sdel = self._boot()
        self.assertEqual(journal.load()["phase"], "aborted")
        self.assertFalse(os.path.exists(P.RECOVERY_CFG))
        sdel.assert_called_once_with(7)

    def test_restore_cut_after_exch_is_reconciled(self):
        j = journal.start(["x"], unprotected=False)
        j = journal.transition(j, "armed", pre=7)
        j = journal.transition(j, "installing", pacman_log_offset=0)
        util.atomic_write_json(P.RESTORED, {"snapshot": 7, "journal_id": j["id"]})
        out, _ = self._boot()
        jj = journal.load()
        self.assertEqual((jj["phase"], jj["restored_snapshot"]), ("restored", 7))
        self.assertEqual(out["mode"], "restored")

    def test_unrelated_restored_json_leaves_journal(self):
        j = journal.start(["x"], unprotected=False)
        j = journal.transition(j, "armed", pre=7)
        j = journal.transition(j, "installing", pacman_log_offset=0)
        self.assertEqual(boot.reconcile_restored(j, {"journal_id": "other"})["phase"],
                         "installing")


# ---- 12 / 21. package scripts --------------------------------------------------------------

class TestInstallScript(unittest.TestCase):
    def test_upgrade_from_placeholder_presets_units(self):
        s = read("kiri-update.install")
        up = s[s.index("post_upgrade()"):s.index("pre_remove()")]
        self.assertIn("_kiri_enable", up)
        self.assertIn("vercmp", up)

    def test_remove_drops_nonadmin_rule(self):
        s = read("kiri-update.install")
        rm = s[s.index("post_remove()"):]
        self.assertIn("/etc/polkit-1/rules.d/49-kiri-update-nonadmin.rules", rm)
        self.assertIn("/etc/kiri/update-nonadmin-install", rm)

    def test_busy_script_and_gate_shipped(self):
        pk = read("PKGBUILD")
        self.assertIn("'gate.py'", pk)
        self.assertIn("'kiri-update-busy'", pk)
        self.assertIn("kiri_update.gate import main", read("kiri-update-busy"))


# ---- 14. signed remedies ------------------------------------------------------------------

def _kiri_db(path, filename, sha):
    desc = ("%%NAME%%\nkiri-update-policy\n\n%%VERSION%%\n2026.12.09-1\n\n"
            "%%FILENAME%%\n%s\n\n%%SHA256SUM%%\n%s\n\n" % (filename, sha)).encode()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with tarfile.open(path, "w:gz") as tf:
        ti = tarfile.TarInfo("kiri-update-policy-2026.12.09-1/desc")
        ti.size = len(desc)
        tf.addfile(ti, io.BytesIO(desc))


class TestSignedRemedies(RootTest):
    NAME = "kiri-update-policy-2026.12.09-1-any.pkg.tar.zst"
    REMEDY = json.dumps([{"news": "a", "status": "cleared-with-remedy",
                          "ops": [{"op": "restart-needed"}]}])

    def _setup(self, signed_content, stick_content):
        good = self.write(os.path.join(self.tmp, "good", self.NAME), signed_content)
        _kiri_db(os.path.join(P.S_SYNC, "kiri.db"), self.NAME, util.sha256_file(good))
        stick = os.path.join(P.MEDIA, "kim", "STICK", "kiriOS-updates", "pkg")
        self.write(os.path.join(stick, self.NAME), stick_content)
        return stick

    def _run(self, stick):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            if "-Sp" in cmd:
                out = "1234|file://%s/%s\n" % (stick, self.NAME)
                return subprocess.CompletedProcess(cmd, 0, out, "")
            if cmd[0] == "bsdtar":
                return subprocess.CompletedProcess(cmd, 0, self.REMEDY, "")
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")
        with mock.patch.object(check.util, "run", side_effect=fake_run):
            rem, errors, used = check.read_remedies("G", [P.PKG_CACHE, stick], online=False)
        return rem, errors, calls

    def test_forged_policy_on_stick_is_ignored(self):
        stick = self._setup("signed", "forged")
        rem, errors, calls = self._run(stick)
        self.assertEqual((rem, errors), ([], ["policy-checksum"]))
        self.assertFalse(any(c[0] == "bsdtar" for c in calls))

    def test_matching_policy_is_read_from_a_copy(self):
        stick = self._setup("signed", "signed")
        rem, errors, calls = self._run(stick)
        self.assertEqual(errors, [])
        self.assertEqual(len(rem), 1)
        tar = [c for c in calls if c[0] == "bsdtar"][0]
        self.assertFalse(tar[2].startswith(stick))           # never the stick's own file
        self.assertFalse(os.path.exists(os.path.join(P.RUN_DIR, "policy-check")))

    def test_policy_missing_from_kiri_db(self):
        rem, errors, _ = check.read_remedies("G", [], online=False)
        self.assertEqual((rem, errors), ([], ["policy-not-in-kiri-db"]))

    def test_symlinked_policy_is_refused(self):
        stick = self._setup("signed", "signed")
        target = os.path.join(stick, self.NAME)
        os.replace(target, target + ".real")
        os.symlink(target + ".real", target)
        rem, errors, _ = self._run(stick)
        self.assertEqual(rem, [])
        self.assertEqual(errors, ["policy-not-cached"])


# ---- 17. USB DB mtimes ------------------------------------------------------------------

class TestUsbMtime(RootTest):
    def test_mtime_kept_and_clamped(self):
        src = self.write(os.path.join(self.tmp, "stick", "core.db"), "db")
        os.utime(src, (1700000000, 1700000000))
        dst = os.path.join(self.tmp, "core.db")
        usb.copy_db_keep_mtime(src, dst)
        self.assertEqual(int(os.path.getmtime(dst)), 1700000000)
        with open(dst) as f:
            self.assertEqual(f.read(), "db")
        future = 4102444800                      # 2100-01-01
        os.utime(src, (future, future))
        usb.copy_db_keep_mtime(src, dst, now_ns=1800000000 * 10 ** 9)
        self.assertEqual(int(os.path.getmtime(dst)), 1800000000)

    def test_symlink_refused(self):
        real = self.write(os.path.join(self.tmp, "real.db"), "x")
        link = os.path.join(self.tmp, "link.db")
        os.symlink(real, link)
        with self.assertRaises(OSError):
            usb.copy_db_keep_mtime(link, os.path.join(self.tmp, "out.db"))


# ---- 19. rank-mirrors ----------------------------------------------------------------------

class TestRankMirrorsMetered(RootTest):
    def test_refused_on_metered(self):
        with mock.patch.object(preflight.net, "snapshot",
                               return_value={"cost": "metered", "connectivity": 4,
                                             "uuid": None, "name": None}), \
                mock.patch("kiri_update.mirrors.rank") as rank:
            with self.assertRaises(KiriError) as c:
                admin.run("rank-mirrors", [])
        self.assertEqual(c.exception.code, "metered")
        rank.assert_not_called()


# ---- 20. SIGINT in check and apps --------------------------------------------------------------

class TestStopHandler(unittest.TestCase):
    def test_check_and_apps_turn_sigint_into_stopped(self):
        old_int = signal.getsignal(signal.SIGINT)
        old_term = signal.getsignal(signal.SIGTERM)
        try:
            self.assertFalse(helper.install_stop_handler("install"))
            self.assertFalse(helper.install_stop_handler("restore"))
            for verb in ("check", "apps"):
                self.assertTrue(helper.install_stop_handler(verb))
                with self.assertRaises(KiriError) as c:
                    os.kill(os.getpid(), signal.SIGINT)
                    for _ in range(1000):              # the handler runs between bytecodes
                        pass
                self.assertEqual(c.exception.code, "stopped")
        finally:
            signal.signal(signal.SIGINT, old_int)
            signal.signal(signal.SIGTERM, old_term)


# ---- 21. non-admin install switch ----------------------------------------------------------------

class TestNonadminSwitch(RootTest):
    def conf(self):
        from kiri_update import config
        return config.load().get("install.nonadmin_can_install")

    def test_missing_rules_source_changes_nothing(self):
        before = self.conf()
        with self.assertRaises(KiriError):
            admin.set_nonadmin_setting("true")
        self.assertEqual(self.conf(), before)
        self.assertFalse(os.path.exists(P.NONADMIN_RULES_DST))
        self.assertFalse(os.path.exists(P.NONADMIN_MARKER))

    def test_on_and_off(self):
        self.write(P.NONADMIN_RULES_SRC, "polkit.addRule(function(){});\n")
        self.assertEqual(admin.set_nonadmin_setting("true"), "true")
        self.assertEqual(self.conf(), "true")
        self.assertTrue(os.path.exists(P.NONADMIN_RULES_DST))
        self.assertTrue(os.path.exists(P.NONADMIN_MARKER))
        self.assertEqual(admin.set_nonadmin_setting("false"), "false")
        self.assertEqual(self.conf(), "false")
        self.assertFalse(os.path.exists(P.NONADMIN_RULES_DST))

    def test_conf_failure_rolls_rules_back(self):
        self.write(P.NONADMIN_RULES_SRC, "rules\n")
        with mock.patch.object(admin.configmod, "set_value", side_effect=OSError("EROFS")):
            with self.assertRaises(OSError):
                admin.set_nonadmin_setting("true")
        self.assertFalse(os.path.exists(P.NONADMIN_RULES_DST))
        self.assertFalse(os.path.exists(P.NONADMIN_MARKER))


# ---- 7b. the gate kiri-hwdetect will call ------------------------------------------------------

class TestGate(RootTest):
    def test_states(self):
        self.assertIsNone(gate.install_gate())                    # no journal yet
        j = journal.start(["x"], unprotected=False)
        self.assertEqual(gate.install_gate(), "unfinished")
        journal.transition(j, "aborted", reasons=["x"])
        self.assertIsNone(gate.install_gate())
        with locks.OurLock():
            self.assertEqual(gate.install_gate(), "locked")
        self.write(P.JOURNAL, "{garbage")
        self.assertEqual(gate.install_gate(), "unfinished")


if __name__ == "__main__":
    unittest.main()
