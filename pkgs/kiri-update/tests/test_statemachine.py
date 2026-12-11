"""Journal state machine x boot mode, including restore refusals
(design §4.4, §4.7, §8.3, §10)."""

import json
import os
import unittest

from kutest import RootTest
from kiri_update import boot, bootmode, journal, restore, snapper
from kiri_update.codes import KiriError
from kiri_update.paths import P

NORMAL = bootmode.parse("BOOT_IMAGE=/@/boot/vmlinuz-linux-lts root=UUID=x rw rootflags=subvol=@")
SAFE7 = bootmode.parse("BOOT_IMAGE=/@snapshots/7/snapshot/boot/vmlinuz-linux-lts root=UUID=x "
                       "rw rootflags=subvol=@snapshots/7/snapshot kiri.safe=1")
OLDER7 = bootmode.parse("root=UUID=x rw rootflags=subvol=/@snapshots/7/snapshot")
SAFE8 = bootmode.parse("rootflags=subvol=@snapshots/8/snapshot,compress=zstd:1 kiri.safe=1")


class TestBootMode(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(NORMAL["mode"], "normal")
        self.assertEqual((SAFE7["mode"], SAFE7["snapshot"]), ("safe", 7))
        self.assertEqual((OLDER7["mode"], OLDER7["snapshot"]), ("older-snapshot", 7))
        self.assertEqual((SAFE8["mode"], SAFE8["snapshot"]), ("safe", 8))
        self.assertEqual(bootmode.parse("")["mode"], "normal")
        self.assertEqual(bootmode.parse("rootflags=subvol=@snapshots/x/snapshot")["mode"], "normal")
        # kiri.safe=1 without a snapshot subvolume is just a normal boot.
        self.assertEqual(bootmode.parse("rootflags=subvol=@ kiri.safe=1")["mode"], "normal")


class TestTransitions(RootTest):
    def test_happy_path(self):
        j = journal.start(["firefox"], unprotected=False)
        self.assertEqual(j["phase"], "snapshotting")
        for ph, kw in (("armed", {"pre": 7}), ("installing", {"pacman_log_offset": 0}),
                       ("installed", {"pacman_rc": 0}), ("checks-passed", {}), ("done", {})):
            j = journal.transition(j, ph, **kw)
        self.assertEqual(journal.load()["phase"], "done")
        self.assertEqual(journal.load()["pre"], 7)

    def test_unprotected_starts_installing(self):
        j = journal.start(["firefox"], unprotected=True, pacman_log_offset=12)
        self.assertEqual((j["phase"], j["pacman_log_offset"], j["pre"]), ("installing", 12, None))

    def test_refuses_new_install_while_unfinished(self):
        j = journal.start(["x"], unprotected=False)
        journal.transition(j, "armed", pre=3)
        with self.assertRaises(KiriError) as c:
            journal.start(["x"], unprotected=False)
        self.assertEqual(c.exception.code, "unfinished")

    def test_forbidden(self):
        forbidden = [(None, "armed"), (None, "done"), ("snapshotting", "installing"),
                     ("armed", "installed"), ("installing", "done"), ("installed", "done"),
                     ("checks-passed", "restored"), ("failed-checks", "done"),
                     ("done", "armed"), ("aborted", "installed")]
        for old, new in forbidden:
            self.assertFalse(journal.allowed(old, new), (old, new))
            with self.assertRaises(KiriError):
                journal.transition({"phase": old}, new)

    def test_every_phase_has_rules(self):
        for ph in journal.PHASES:
            self.assertIn(ph, journal.TRANSITIONS, ph)

    def test_atomic_and_fsynced_file(self):
        journal.start(["x"], unprotected=False)
        with open(P.JOURNAL) as f:
            self.assertEqual(json.load(f)["phase"], "snapshotting")
        self.assertEqual([n for n in os.listdir(P.LOG_DIR) if n.startswith(".")], [])

    def test_garbage_journal_is_empty(self):
        self.write(P.JOURNAL, "{not json")
        self.assertEqual(journal.load(), {})
        self.write(P.JOURNAL, json.dumps({"phase": "bogus"}))
        self.assertEqual(journal.load(), {})


class TestBootTable(unittest.TestCase):
    def test_snapshot_boots_only_mask(self):
        for ph in (None,) + journal.PHASES:
            for mode in ("safe", "older-snapshot"):
                self.assertEqual(boot.actions_for(ph, mode), ["mask-timers"], (ph, mode))

    def test_normal(self):
        tail = ["tidy-orphans", "rename-kiri-new", "restored-json"]
        want = {
            None: tail, "done": tail, "aborted": tail, "restored": tail,
            "snapshotting": ["delete-journal-pre", "journal-aborted"] + tail,
            "armed": ["restore-sync-bak", "delete-recovery", "delete-pre", "journal-aborted"] + tail,
            "installing": ["restore-sync-bak", "unfinished-normal"] + tail,
            "installed": ["restore-sync-bak", "unfinished-normal"] + tail,
            "failed-checks": ["restore-sync-bak", "unfinished-normal"] + tail,
            "checks-passed": ["complete-pass"] + tail,
        }
        for ph, acts in want.items():
            self.assertEqual(boot.actions_for(ph, "normal"), acts, ph)

    def test_recovery_file_deleted_only_in_armed(self):
        for ph in (None,) + journal.PHASES:
            for mode in ("normal", "safe", "older-snapshot"):
                acts = boot.actions_for(ph, mode)
                self.assertEqual("delete-recovery" in acts, ph == "armed" and mode == "normal")
                if ph in ("installing", "installed", "failed-checks"):
                    self.assertNotIn("delete-pre", acts)


class TestRestoreDecision(unittest.TestCase):
    def j(self, phase, pre=7, **kw):
        d = {"phase": phase, "pre": pre}
        d.update(kw)
        return d

    def test_table(self):
        cases = [
            # (journal, boot) -> (ok, N, reason)
            ((self.j("installing"), SAFE7), (True, 7, "journal")),
            ((self.j("installed"), SAFE7), (True, 7, "journal")),
            ((self.j("failed-checks"), SAFE7), (True, 7, "journal")),
            ((self.j("armed"), SAFE7), (True, 7, "journal")),
            ((self.j("installing"), NORMAL), (True, 7, "journal")),         # unfinished-normal
            ((self.j("failed-checks"), NORMAL), (True, 7, "journal")),      # checks just failed
            ((self.j("installing"), SAFE8), (False, None, "snapshot-mismatch")),
            ((self.j("installing"), OLDER7), (False, None, "older-snapshot-boot")),
            ((self.j("done"), SAFE7), (False, None, "update-finished")),
            ((self.j("done"), NORMAL), (False, None, "update-finished")),
            ((self.j("aborted"), NORMAL), (False, None, "nothing-to-restore")),
            ((self.j("restored"), NORMAL), (False, None, "nothing-to-restore")),
            ((self.j("checks-passed"), NORMAL), (False, None, "nothing-to-restore")),
            ((self.j("snapshotting", pre=None), NORMAL), (False, None, "nothing-to-restore")),
            (({}, NORMAL), (False, None, "nothing-to-restore")),
            # Journal lost on @log: N from /proc/cmdline, verified by the caller.
            (({}, SAFE7), (True, 7, "fallback")),
            ((self.j("installing", pre=None), SAFE7), (True, 7, "fallback")),
            ((self.j("installing", pre=None, unprotected=True), NORMAL),
             (False, None, "no-snapshot")),
            (({}, OLDER7), (False, None, "nothing-to-restore")),
        ]
        for (j, b), want in cases:
            self.assertEqual(restore.decision(j, b), want, (j, b["mode"]))

    def test_fallback_needs_newest_kiri_pre_without_post(self):
        infos = [
            {"number": 5, "type": "pre", "pre": None, "userdata": {"kiri": "update"}},
            {"number": 6, "type": "post", "pre": 5, "userdata": {"kiri": "update"}},
            {"number": 7, "type": "pre", "pre": None, "userdata": {"kiri": "update"}},
            {"number": 8, "type": "pre", "pre": None, "userdata": {}},              # snap-pac
            {"number": 9, "type": "single", "pre": None, "userdata": {"kiri": "update"}},
        ]
        self.assertTrue(restore.fallback_ok(infos, 7))
        self.assertFalse(restore.fallback_ok(infos, 5))      # has a post
        self.assertFalse(restore.fallback_ok(infos, 8))      # not ours
        infos.append({"number": 10, "type": "pre", "pre": None, "userdata": {"kiri": "update"}})
        self.assertFalse(restore.fallback_ok(infos, 7))      # not the newest

    def test_parsers(self):
        self.assertEqual(restore.parse_get_default("ID 5 (FS_TREE)\n"), 5)
        self.assertEqual(restore.parse_get_default("ID 256 gen 1234 top level 5 path @\n"), 256)
        self.assertEqual(restore.parse_subvol_id("@\n\tName: \t\t\t@\n\tSubvolume ID: \t\t265\n"),
                         265)
        import datetime as dt
        now = dt.datetime(2026, 12, 20, 12, 0, 0)
        self.assertTrue(restore.old_root_expired("@kiri-old-20261212-100000", now))
        self.assertFalse(restore.old_root_expired("@kiri-old-20261215-100000", now))
        self.assertFalse(restore.old_root_expired("@home", now))
        self.assertFalse(restore.old_root_expired("@kiri-old-garbage", now))


class TestSnapper(unittest.TestCase):
    LIST = json.dumps({"root": [
        {"number": 0, "type": "single", "pre-number": None, "userdata": None, "date": ""},
        {"number": 3, "type": "pre", "pre-number": None, "date": "2026-12-01 10:00:00",
         "userdata": {"important": "yes", "kiri": "update", "kiri-id": "old"}},
        {"number": 4, "type": "post", "pre-number": 3, "date": "2026-12-01 10:30:00",
         "userdata": {"important": "yes", "kiri": "update", "kiri-id": "old"}},
        {"number": 5, "type": "pre", "pre-number": None, "userdata": {"kiri": "update",
                                                                      "kiri-id": "orphan"}},
        {"number": 7, "type": "pre", "pre-number": None, "userdata": {"kiri": "update",
                                                                      "kiri-id": "cur"}},
        {"number": 8, "type": "pre", "pre-number": None, "userdata": {"description": "pacman"}},
    ]})

    def test_list_and_orphans(self):
        s = snapper.parse_list_json(self.LIST)
        self.assertEqual(len(s), 6)
        active = {"phase": "installing", "pre": 7, "id": "cur"}
        self.assertEqual(snapper.orphans(s, active), [5])
        self.assertEqual(snapper.orphans(s, {"phase": "done", "pre": 7}), [5, 7])
        self.assertEqual(snapper.snapshots_of_journal_id(s, "cur"), [7])
        self.assertEqual(snapper.kiri_pairs(s), [(3, 4)])
        self.assertEqual(snapper.parse_list_json("garbage"), [])

    def test_info_xml(self):
        x = ("<?xml version=\"1.0\"?>\n<snapshot>\n  <type>pre</type>\n  <num>7</num>\n"
             "  <date>2026-12-09 10:14:00</date>\n  <description>Before update</description>\n"
             "  <cleanup>number</cleanup>\n  <userdata>\n    <key>important</key>\n"
             "    <value>yes</value>\n  </userdata>\n  <userdata>\n    <key>kiri</key>\n"
             "    <value>update</value>\n  </userdata>\n</snapshot>\n")
        i = snapper.parse_info_xml(x)
        self.assertEqual((i["number"], i["type"], i["userdata"]["kiri"]), (7, "pre", "update"))
        post = snapper.parse_info_xml("<snapshot><type>post</type><num>8</num>"
                                      "<pre_num>7</pre_num></snapshot>")
        self.assertEqual(post["pre"], 7)
        self.assertIsNone(snapper.parse_info_xml("<snapshot><num>x</num></snapshot>"))
        self.assertIsNone(snapper.parse_info_xml("not xml"))

    def test_userdata_validates_id(self):
        with self.assertRaises(KiriError):
            snapper._userdata("bad,id=1")


if __name__ == "__main__":
    unittest.main()
