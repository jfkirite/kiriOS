"""-Su stops on a file conflict after the keyring step (VM test remedy 2026-12-09, -12).

The keyrings_first `pacman -S` is its own transaction. A later `-Su` that stops
at "checking for file conflicts" changes nothing, but the whole-install check
saw the keyring transaction in pacman.log and the new keyring in the local DB,
so the PC went to failed-checks ("did not finish properly") instead of the
"needs a fix, nothing changed" screen.
"""

import os
import shutil
from unittest import mock

from kiri_update.codes import KiriError
from kiri_update.paths import P
from kiri_update import install, journal

from kutest import RootTest

PLAN = {"keyrings_first": ["archlinux-keyring"], "count": 3, "hold": {"remedies": []}}
CONFLICT = ("checking for file conflicts...\nerror: failed to commit transaction (conflicting files)\n"
            "kiri-test-b: /usr/share/kiri-test/conflict.txt exists in filesystem\n")


class TestPure(RootTest):
    def test_only_keyrings_before(self):
        self.assertTrue(install.only_keyrings_before(["-S"]))
        self.assertTrue(install.only_keyrings_before([]))
        self.assertFalse(install.only_keyrings_before(["-S", "-Rdd"]))

    def test_failed_step_decision(self):
        a = {"glibc": "2.44-1"}
        self.assertTrue(install.failed_step_nothing_changed("[PACMAN] Running 'pacman -Su'\n", a, dict(a)))
        self.assertFalse(install.failed_step_nothing_changed("[ALPM] transaction started\n", a, a))
        self.assertFalse(install.failed_step_nothing_changed("", {"glibc": "2.45-1"}, a))


class TestKeyringThenConflict(RootTest):
    def setUp(self):
        super().setUp()
        self.add_local("archlinux-keyring", "20260909-1")
        self.add_local("kiri-test-a", "1-1")
        self.write(P.PACMAN_LOG, "[old] [ALPM] transaction started\n")

    def fake_run(self, remove_kinds=()):
        test = self

        def run(plan, real_lock=None, on_step=None):
            for i, args in enumerate(install.pacman_steps(plan)):
                on_step(i, args)
                if args[0] == "-S":           # the keyring transaction: a real change
                    shutil.rmtree(os.path.join(P.PACMAN_LOCAL, "archlinux-keyring-20260909-1"))
                    test.add_local("archlinux-keyring", "20261204-1")
                    with open(P.PACMAN_LOG, "a") as f:
                        f.write("[ALPM] transaction started\n[ALPM] upgraded archlinux-keyring\n"
                                "[ALPM] transaction completed\n")
                elif args[0] == "-Rdd":
                    shutil.rmtree(os.path.join(P.PACMAN_LOCAL, "kiri-test-a-1-1"))
                    with open(P.PACMAN_LOG, "a") as f:
                        f.write("[ALPM] transaction started\n[ALPM] removed kiri-test-a\n")
                else:                         # -Su: stops before the transaction starts
                    with open(P.PACMAN_LOG, "a") as f:
                        f.write("[PACMAN] Running 'pacman -Su --noconfirm'\n[PACMAN] starting full system upgrade\n")
                    return 1, CONFLICT
            return 0, ""
        return run

    def go(self, plan):
        j = {"id": "t1", "phase": "installing", "pre": None,
             "pacman_log_offset": os.path.getsize(P.PACMAN_LOG)}
        seen = {}

        def transition(jj, phase, **kw):
            seen.setdefault("phases", []).append(phase)
            seen.setdefault("kw", []).append(kw)
            return dict(jj, phase=phase, **kw)
        with mock.patch.object(install, "run_pacman", side_effect=self.fake_run()), \
                mock.patch.object(journal, "transition", side_effect=transition), \
                mock.patch.object(install, "abort_cleanup",
                                  side_effect=lambda jj, reason: seen.setdefault("abort", reason)):
            with self.assertRaises(KiriError) as cm:
                install._pacman_and_finish(j, plan)
        return cm.exception, seen

    def test_conflict_after_keyring_is_nothing_changed(self):
        e, seen = self.go(PLAN)
        self.assertEqual(e.code, "needs-maintainer")
        self.assertFalse(e.detail["changed"])
        self.assertTrue(e.detail["keyrings_updated"])
        self.assertEqual(seen.get("abort"), "needs-maintainer")
        self.assertNotIn("failed-checks", seen["phases"])

    def test_after_a_remove_remedy_it_is_changed(self):
        plan = dict(PLAN, hold={"remedies": [{"news": "a", "status": "cleared-with-remedy", "ops": [
            {"op": "remove-then-install", "remove": "kiri-test-a", "install": "kiri-test-b"}]}]})
        e, seen = self.go(plan)
        self.assertEqual(e.code, "pacman-failed")
        self.assertTrue(e.detail["changed"])
        self.assertNotIn("abort", seen)
        self.assertIn("failed-checks", seen["phases"])
