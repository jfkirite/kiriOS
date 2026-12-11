"""Regression tests for bugs found by the QEMU power-cut K-tests
(scripts/test-update-k.sh, docs/test-results/phase6/k-tests.md)."""

import ast
import inspect
import os
import re
import subprocess
import unittest

from kutest import HERE, RootTest
from kiri_update import finish, util
from kiri_update.paths import P

PKG = os.path.dirname(HERE)
# pacman operations that do not take the transaction option --noprogressbar.
QUERY_OPS = re.compile(r"^-(Q|D|T|F)")


def _pacman_calls(src):
    """(base name, first literal operation) for every `PACMAN(_Q) + [...]`."""
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and \
                isinstance(node.left, ast.Name) and node.left.id in ("PACMAN", "PACMAN_Q"):
            right = node.right
            # PACMAN + [...] + more: the first list holds the options.
            while isinstance(right, ast.BinOp):
                right = right.left
            ops = []
            if isinstance(right, ast.List):
                ops = [e.value for e in right.elts if isinstance(e, ast.Constant)
                       and isinstance(e.value, str) and re.match(r"^-[A-Z]", e.value)]
            out.append((node.left.id, ops[0] if ops else None, node.lineno))
    return out


class TestQueryOpsWithoutProgressbar(unittest.TestCase):
    """K0 (2026-12-09): finish ran `pacman --noprogressbar -Dk`; pacman 7.1
    rejects it ("invalid option"), so every update ended in failed-checks, and
    `pacman --noprogressbar -Qu` printed nothing, so "no upgrades left" was
    never really checked."""

    def test_bases(self):
        self.assertIn("--noprogressbar", util.PACMAN)
        self.assertNotIn("--noprogressbar", util.PACMAN_Q)

    def test_every_query_call_uses_pacman_q(self):
        seen = 0
        for name in sorted(os.listdir(PKG)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(PKG, name), encoding="utf-8") as f:
                src = f.read()
            for base, op, line in _pacman_calls(src):
                if op and QUERY_OPS.match(op):
                    seen += 1
                    self.assertEqual(base, "PACMAN_Q", "%s:%d uses %s with %s" % (name, line, base, op))
        self.assertGreaterEqual(seen, 4)      # finish -Qu/-Dk, check -Qi/-Qu

    def test_qu_failed(self):
        self.assertFalse(finish.qu_failed(1, ""))          # nothing out of date
        self.assertFalse(finish.qu_failed(0, ""))
        self.assertTrue(finish.qu_failed(1, "error: invalid option '--noprogressbar'\n"))
        self.assertTrue(finish.qu_failed(2, ""))


class TestSnapshotBootTimers(unittest.TestCase):
    """K0/K3 (2026-12-09): `systemctl mask --runtime --now` on the running
    timers left them "failed (resources)", so the safety copy was degraded."""

    def test_stop_then_mask_then_reset_failed(self):
        from kiri_update import boot
        argvs = boot.mask_timers_argvs()
        self.assertEqual([a[1] for a in argvs], ["stop", "mask", "reset-failed"])
        for a in argvs:
            self.assertNotIn("--now", a)
            self.assertIn("snapper-cleanup.timer", a)
            self.assertIn("kiri-update-autocheck.timer", a)
        self.assertIn("--runtime", argvs[1])


class TestDurableAfterPacman(RootTest):
    """K1 (2026-12-09): a power cut 9 s after check+download lost the staged
    DBs and all 2.15 GB of packages on @cache (not yet committed by btrfs),
    while plan.json (fsynced) still described them."""

    def test_sync_dbs_syncs_staging_before_fingerprint(self):
        from unittest import mock
        from kiri_update import check
        calls = []

        def fake_run(argv, **kw):
            calls.append(list(argv))
            return subprocess.CompletedProcess(argv, 0, "", "")
        with mock.patch.object(util, "run", fake_run):
            check.sync_dbs("/run/kiri-update/pacman.conf")
        self.assertIn(["sync", "-f", P.S_SYNC], calls)
        self.assertLess(next(i for i, c in enumerate(calls) if "-Sy" in c),
                        calls.index(["sync", "-f", P.S_SYNC]))

    def test_download_syncs_cache_in_finally(self):
        from kiri_update import download
        src = inspect.getsource(download.system_download)
        fin = src[src.index("    finally:"):]
        self.assertIn("util.sync_fs(P.PKG_CACHE)", fin)
        self.assertLess(fin.index("util.sync_fs(P.PKG_CACHE)"), fin.index("state.add_data_use"))

    def test_sync_fs_argv(self):
        from unittest import mock
        seen = []
        with mock.patch.object(util, "run", lambda a, **k: seen.append(a) or
                               subprocess.CompletedProcess(a, 0, "", "")):
            self.assertTrue(util.sync_fs("/var/cache/pacman/pkg"))
        self.assertEqual(seen, [["sync", "-f", "/var/cache/pacman/pkg"]])


class TestDownloadBatches(unittest.TestCase):
    """K1 (2026-12-09): one -Suw for the whole plan keeps every finished file
    in pacman's download-XXXXXX dir until the run ends; a power cut at 30 %
    kept 1.3 MB of 662 MB. The plan is now fetched in synced batches."""

    def test_batches(self):
        from kiri_update import download
        M = 1024 * 1024
        pkgs = [{"repo": "core", "name": "a", "size": 40 * M},
                {"repo": "extra", "name": "cached", "size": 0},
                {"repo": "extra", "name": "b", "size": 30 * M},
                {"repo": "extra", "name": "huge", "size": 500 * M},
                {"repo": "kiri", "name": "c", "size": 1}]
        self.assertEqual(download.batches(pkgs, 64 * M),
                         [["core/a"], ["extra/b"], ["extra/huge"], ["kiri/c"]])
        self.assertEqual(download.batches(pkgs, 1000 * M),
                         [["core/a", "extra/b", "extra/huge", "kiri/c"]])
        self.assertEqual(download.batches([{"repo": "core", "name": "x", "size": 0}]), [])

    def test_each_batch_synced_and_failure_stops(self):
        from unittest import mock
        from kiri_update import download
        calls = []

        class Stop:
            def check(self):
                pass
        pkgs = [{"repo": "core", "name": n, "size": 40 * 1024 * 1024} for n in "abc"]

        def fake_sw(G, args, stop, watch):
            self.assertEqual(args[:3], ["-Sw", "--nodeps", "--nodeps"])
            calls.append(("sw", args[3:]))
            return (1 if args[3] == "core/b" else 0), ""
        with mock.patch.object(download, "_sw", fake_sw), \
                mock.patch.object(util, "sync_fs", lambda p: calls.append(("sync", p)) or True):
            rc, _ = download._sw_batches("G", pkgs, Stop(), None)
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [("sw", ["core/a"]), ("sync", P.PKG_CACHE),
                                 ("sw", ["core/b"]), ("sync", P.PKG_CACHE)])


class TestRestoreSwapDurable(unittest.TestCase):
    """K10 (2026-12-09): a cut right after `exch @ @kiri-new` booted the old @
    (the swap was not committed yet). The swap must be synced before anything
    else happens (the restore-after-exch pause point included)."""

    def test_sync_follows_exch(self):
        from kiri_update import restore
        src = inspect.getsource(restore.restore)
        i_exch = src.index('util.run(["exch"')
        i_sync = src.index('_btrfs("filesystem", "sync", T)', i_exch)
        i_pause = src.index('testpause.point("restore-after-exch")')
        self.assertLess(i_sync, i_pause)
        between = src[i_exch:i_sync]
        self.assertNotIn("testpause", between)
        self.assertNotIn("os.rename", between)


class TestInstallProgress(unittest.TestCase):
    """K4 (2026-12-09): under the unit (no TTY, --noprogressbar) pacman 7.1
    prints "upgrading x..." without "(n/m)", so install progress never moved
    and the hook phase ("running '…'" is only in pacman.log) was never shown."""

    def test_plain_lines_are_counted(self):
        from kiri_update import pacmanparse as pp
        c = pp.ProgressCounter(3)
        self.assertIsNone(c.feed(":: Processing package changes..."))
        self.assertEqual(c.feed("upgrading glibc...\n"), (1, 3, "upgrading", "glibc"))
        self.assertEqual(c.feed("installing linux-lts..."), (2, 3, "installing", "linux-lts"))
        self.assertEqual(c.feed("reinstalling which..."), (3, 3, "reinstalling", "which"))
        self.assertEqual(c.feed("upgrading extra..."), (4, 4, "upgrading", "extra"))

    def test_progress_bar_form_still_parsed(self):
        from kiri_update import pacmanparse as pp
        c = pp.ProgressCounter(0)
        self.assertEqual(c.feed("( 5/37) upgrading mesa  [####]"), (5, 37, "upgrading", "mesa"))

    def test_hook_lines(self):
        from kiri_update import pacmanparse as pp
        self.assertTrue(pp.hooks_line(":: Running post-transaction hooks...\n"))
        self.assertTrue(pp.hooks_line(":: Running pre-transaction hooks..."))
        self.assertFalse(pp.hooks_line("(1/3) Arming ConditionNeedsUpdate..."))
        self.assertIsNone(pp.progress_line("(2/3) Noting the change for the kiriOS updater..."))

    def test_pacman_output_line_buffered(self):
        # K11 (2026-12-09): progress said "hooks" 31 s into the transaction:
        # pacman's stdout into a pipe is block-buffered.
        from kiri_update import install
        argv = install.pacman_argv(["-Su", "--noconfirm"])
        self.assertEqual(argv[:2], ["stdbuf", "-oL"])
        self.assertEqual(argv[-2:], ["-Su", "--noconfirm"])
        self.assertIn("Popen(pacman_argv(args)", inspect.getsource(install._pacman))

    def test_step_total(self):
        from kiri_update import install
        plan = {"count": 385, "keyrings_first": ["archlinux-keyring"]}
        steps = install.pacman_steps(plan)
        self.assertEqual([install.step_total(plan, s) for s in steps], [1, 384])


class TestUnitSections(unittest.TestCase):
    """K4 (2026-12-09): RefuseManualStop= sat in [Service]; systemd ignored it
    ("Unknown key"), so the install and restore units could be stopped."""
    UNIT_ONLY = ("RefuseManualStop", "RefuseManualStart", "ConditionPathExists",
                 "After", "Before", "Wants", "Requires", "Description")

    def test_unit_only_keys_in_unit_section(self):
        for name in sorted(os.listdir(PKG)):
            if not name.endswith((".service", ".timer", ".path")):
                continue
            section = None
            with open(os.path.join(PKG, name), encoding="utf-8") as f:
                for ln in f:
                    ln = ln.strip()
                    if ln.startswith("["):
                        section = ln
                    elif "=" in ln and not ln.startswith("#"):
                        key = ln.split("=", 1)[0]
                        if key in self.UNIT_ONLY:
                            self.assertEqual(section, "[Unit]", "%s: %s in %s" % (name, key, section))

    def test_install_and_restore_refuse_manual_stop(self):
        for name in ("kiri-update-install.service", "kiri-update-install@.service",
                     "kiri-update-restore.service"):
            with open(os.path.join(PKG, name), encoding="utf-8") as f:
                text = f.read()
            unit = text.split("[Service]")[0]
            self.assertIn("RefuseManualStop=yes", unit, name)


if __name__ == "__main__":
    unittest.main()
