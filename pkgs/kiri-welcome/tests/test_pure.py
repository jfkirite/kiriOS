"""Pure parts (design §15 A1–A8, A12): the metered rule, the share parser, the
country data, apps.json, NTFS helpers, the graphics page logic, the Flathub
filter, the first-run settings file and autostart checks, the Flatpak
worker's error classifier and progress, and root refusal."""

import datetime as _dt
import itertools
import json
import os
import re
import unittest

from kwtest import PKG, RootTest
from kiri_welcome import (appsui, cost, country, firstrun, flathubfilter, flatpakworker,
                          graphics, launch, live, ntfs, paths, shares, uimain)

NET = {"connectivity": 4, "cost": "unmetered", "uuid": "0a1b2c3d-1111-2222-3333-444455556666",
       "name": "Office", "nm_metered": 2, "saved": None}


class TestCost(unittest.TestCase):
    """A1: connectivity x NetworkManager metered 0-4 x saved answer."""

    def test_matrix(self):
        from kiri_update.net import effective_cost
        for conn, nm, saved in itertools.product((None, 1, 2, 3, 4), (None, 0, 1, 2, 3, 4),
                                                  (None, "unlimited", "metered")):
            c = effective_cost(nm, saved)
            net = {"connectivity": conn, "cost": c, "uuid": NET["uuid"], "saved": saved,
                   "nm_metered": nm}
            d = cost.decide(net)
            if conn != 4:
                self.assertEqual(d, "offline")
            elif c == "unmetered":
                self.assertEqual(d, "ok")
            elif c == "metered":
                self.assertEqual(d, "metered")
            else:
                self.assertEqual(d, "ask")
            # Step 3 is asked only online, with an unknown cost and no saved answer.
            self.assertEqual(cost.needs_question(net),
                             conn == 4 and c == "unknown" and saved is None)
        self.assertEqual(cost.decide(None), "offline")
        self.assertEqual(cost.decide({"connectivity": 4}), "ask")

    def test_became_paid(self):
        self.assertTrue(cost.became_paid("ok", dict(NET, cost="metered")))
        self.assertTrue(cost.became_paid("ok", dict(NET, cost="unknown")))
        # A connectivity blip (LIMITED, PORTAL) on an unlimited connection is not a
        # cost change; a failed snapshot is ignored (kiri-update's rule).
        self.assertFalse(cost.became_paid("ok", dict(NET, connectivity=1)))
        self.assertFalse(cost.became_paid("ok", dict(NET, connectivity=3)))
        self.assertFalse(cost.became_paid("ok", None))
        self.assertTrue(cost.became_paid("ok", dict(NET, connectivity=1, cost="unknown")))
        self.assertFalse(cost.became_paid("ok", NET))
        self.assertFalse(cost.became_paid("metered", dict(NET, cost="metered")))

    def test_became_paid_is_kiri_updates_rule(self):
        """Contract: the same answer as kiri_update.download.connection_stop('plain')."""
        from kiri_update.download import connection_stop
        for c in ("unmetered", "metered", "unknown", None):
            for conn in (1, 2, 3, 4):
                snap = dict(NET, cost=c, connectivity=conn)
                self.assertEqual(cost.became_paid("ok", snap),
                                 connection_stop("plain", NET["uuid"], snap), snap)


class TestShares(unittest.TestCase):
    """A2: about 100 inputs; the URL never becomes an option for Dolphin."""

    GOOD = {
        "\\\\office-pc\\documents": "smb://office-pc/documents",
        "\\\\OFFICE-PC\\Documents\\2026\\Reports": "smb://office-pc/Documents/2026/Reports",
        "//server/pub": "smb://server/pub",
        "//server/pub/": "smb://server/pub",
        "\\\\server\\pub\\": "smb://server/pub",
        "smb://server/pub": "smb://server/pub",
        "SMB://server/pub": "smb://server/pub",
        "smb://mere@server/pub": "smb://mere@server/pub",
        "smb://server:445/pub": "smb://server:445/pub",
        "smb://192.168.1.10/scans": "smb://192.168.1.10/scans",
        "smb://[fe80::1]/scans": "smb://[fe80::1]/scans",
        "smb://[2001:db8::5]:139/x": "smb://[2001:db8::5]:139/x",
        "server/pub": "smb://server/pub",
        "server": "smb://server",
        "office.local": "smb://office.local",
        "  \\\\pc\\docs  ": "smb://pc/docs",
        "\\\\pc\\Pūtea": "smb://pc/P%C5%ABtea",
        "\\\\pc\\My Documents": "smb://pc/My%20Documents",
        "\\\\pc\\docs\\Mā#ori?x": "smb://pc/docs/M%C4%81%23ori%3Fx",
        "\\\\pc\\a%20b": "smb://pc/a%2520b",
        "\\\\10.0.0.1\\share$": "smb://10.0.0.1/share%24",
        "smb://server": "smb://server",
        "smb://server/": "smb://server",
        "//NAS_01/backup": "smb://nas_01/backup",
    }
    BAD = [
        "", "   ", "-oProxyCommand=evil", "\\\\-oProxy\\x", "\\\\pc\\-rf", "//pc/--help",
        "smb://evil@", "smb://", "smb:///share", "smb://@server/x", "smb://us er@server/x",
        "smb://server:0/x", "smb://server:65536/x", "smb://server:abc/x", "smb://server:/x",
        "\\\\pc\\..\\etc", "\\\\pc\\docs\\..", "//pc/../x", "//pc/a..b", "\\\\pc\\.",
        "\\\\pc\\docs\x00", "\\\\pc\\do\ncs", "\\\\pc\\do\tcs", "\\\\pc\\\x7f",
        "\\\\pc\\\u0085", "http://server/x", "file:///etc/passwd", "/etc/passwd",
        "ftp://server", "server:445", "C:\\Users", "\\\\", "\\\\\\share", "//",
        "///share", "\\\\pc\\\\docs", "//pc//docs", "smb://[fe80::1/x", "smb://[zz::1]/x",
        "smb://[fe80::1]x/y", "smb://999.1.1.1/x", "smb://1.2.3/x", "pc name/x",
        "smb://server name/x", "smb://-server/x", "-server/x", "\\\\pc$\\x",
        "smb://a" + "b" * 300 + "/x", "\\\\pc\\" + "x" * 1100, "smb://ser;ver/x",
        "smb://server\\x", "\\\\pc/x\\y", "smb://user:pass@server/x", "smb://u@v@server/x",
        "javascript:alert(1)", "\\\\pc\\docs\\-x", "smb://server/-x", "//pc/x/../../y",
        "\\\\pc\\..", "smb://server/./x", "\u202e\\\\pc\\x", "\\\\pc\\x\u2028y",
        "\\\\pc\\\ufeffx", "smb://server/\u200fx", "--", "-", "\\\\pc\\x\r\ny",
    ]

    def test_good(self):
        for text, url in self.GOOD.items():
            self.assertEqual(shares.parse(text), url, repr(text))
            argv = launch.dolphin(url)
            self.assertEqual(argv[1:3], ["--new-window", "--"])
            self.assertEqual(argv[3], url)

    def test_bad(self):
        for text in self.BAD:
            self.assertIsNone(shares.parse(text), repr(text))
        self.assertIsNone(shares.parse(None))

    def test_count(self):
        self.assertGreaterEqual(len(self.GOOD) + len(self.BAD), 90)

    def test_generated_inputs_never_give_an_option(self):
        alphabet = ["\\\\", "//", "smb://", "-", "..", "@", ":", "[", "]", "/", "\\", "pc",
                    "x", " ", "\x00", "ā", "%", "#", "?", "1"]
        n = 0
        for combo in itertools.product(alphabet, repeat=3):
            t = "".join(combo)
            url = shares.parse(t)
            n += 1
            if url is not None:
                self.assertTrue(url.startswith("smb://"), t)
                self.assertNotIn(" ", url)
                self.assertNotIn("/..", url)
                self.assertTrue(launch.allowed(["/usr/bin/dolphin", "--new-window", "--", url]))
        self.assertGreater(n, 5000)

    def test_recent(self):
        r = []
        for i in range(8):
            r = shares.remember(r, "smb://pc/%d" % i)
        self.assertEqual(len(r), shares.MAX_RECENT)
        self.assertEqual(r[0], "smb://pc/7")
        self.assertEqual(shares.remember(r, "smb://pc/5")[0], "smb://pc/5")
        self.assertEqual(shares.display("smb://mere@pc/P%C5%ABtea/a%20b"), "\\\\pc\\Pūtea\\a b")


class TestCountryData(RootTest):
    """A3: zones exist, locales are in glibc's SUPPORTED, previews, normalisation."""

    def setUp(self):
        super().setUp()
        self.data = country.load()

    def test_zones_exist(self):
        zi = "/usr/share/zoneinfo"
        if not os.path.isdir(zi):
            self.skipTest("no tzdata")
        for c in self.data["countries"]:
            self.assertTrue(c["zones"], c["code"])
            for z in c["zones"]:
                self.assertTrue(os.path.isfile(os.path.join(zi, z)), z)
                self.assertTrue(launch.ZONE_RE.fullmatch(z), z)
                self.assertIn(z, self.data["zone_names"], z)

    def test_locales_supported(self):
        sup = "/usr/share/i18n/SUPPORTED"
        if not os.path.isfile(sup):
            if os.environ.get("KIRI_WELCOME_REQUIRE_SYSTEM") == "1":
                self.fail("no %s" % sup)
            self.skipTest("no glibc SUPPORTED")
        with open(sup, encoding="utf-8") as f:
            names = {line.split()[0] for line in f if line.strip()}
        for c in self.data["countries"]:
            for key in ("default", "second"):
                if c.get(key):
                    self.assertIn(c[key], names, (c["code"], c[key]))
                    self.assertIn(c[key], self.data["locale_names"])
                    self.assertTrue(launch.LOCALE_ITEM_RE.fullmatch("LANG=" + c[key]))

    def test_table_matches_design(self):
        by = country.by_code(self.data)
        self.assertEqual(len(by), 22)
        self.assertEqual(by["CK"]["zones"], ["Pacific/Rarotonga"])
        self.assertEqual(by["CK"]["default"], "en_NZ.UTF-8")
        self.assertEqual(by["FJ"]["default"], "en_AU.UTF-8")
        self.assertEqual(by["NC"]["kind"], "fr")
        self.assertEqual(by["WS"]["second"], "sm_WS")
        self.assertEqual(len(by["KI"]["zones"]), 3)
        self.assertEqual(by["GU"]["default"], "en_US.UTF-8")
        order = [c["code"] for c in country.sorted_countries(self.data)]
        self.assertEqual(order[-2:], ["NZ", "AU"])
        self.assertEqual(order[0], "AS")          # American Samoa, alphabetical

    def test_guess_and_current(self):
        self.assertEqual(country.current_zone(), "Pacific/Rarotonga")
        self.assertEqual(country.guess(self.data, "Pacific/Rarotonga")["code"], "CK")
        self.assertEqual(country.guess(self.data, "Pacific/Kanton")["code"], "KI")
        self.assertIsNone(country.guess(self.data, "Europe/London"))

    def test_locale_items(self):
        by = country.by_code(self.data)
        conf = {"LANG": "en_NZ.UTF-8", "LC_TIME": "en_NZ.UTF-8", "LC_COLLATE": "C"}
        items = country.locale_items(by["FJ"], "default", conf)
        # LANG is never changed (localed drops LC_* equal to LANG, and Plasma pins
        # each user's LANG): every format variable carries the country instead.
        self.assertEqual(items[0], "LANG=en_NZ.UTF-8")
        for k in country.FORMAT_KEYS:
            self.assertIn("%s=en_AU.UTF-8" % k, items)
        self.assertIn("LC_COLLATE=C", items)
        self.assertEqual(len(items), 11)
        self.assertFalse(any(i.startswith("LC_MESSAGES") for i in items))
        # French territories: formats only, English desktop kept.
        nc = country.locale_items(by["NC"], "default", conf)
        self.assertIn("LANG=en_NZ.UTF-8", nc)
        for k in country.FORMATS_ONLY:
            self.assertIn("%s=fr_FR.UTF-8" % k, nc)
        self.assertNotIn("LC_ADDRESS=fr_FR.UTF-8", nc)
        allfr = country.locale_items(by["NC"], "french", conf)
        self.assertEqual(allfr[0], "LANG=en_NZ.UTF-8")
        self.assertIn("LC_MESSAGES=fr_FR.UTF-8", allfr)       # the desktop and apps
        for k in country.FORMAT_KEYS:
            self.assertIn("%s=fr_FR.UTF-8" % k, allfr)
        # Back to English formats and desktop from "French for everything".
        back = country.locale_items(by["CK"], "default",
                                    dict(i.split("=", 1) for i in allfr))
        self.assertFalse(any(i.startswith("LC_MESSAGES") for i in back), back)
        self.assertEqual(back, ["LANG=en_NZ.UTF-8", "LC_COLLATE=C"])
        # An administrator's own non-French LC_MESSAGES is left alone.
        own = country.locale_items(by["FJ"], "default", dict(conf, LC_MESSAGES="en_GB.UTF-8"))
        self.assertIn("LC_MESSAGES=en_GB.UTF-8", own)
        # Second choice (Samoan): formats only.
        ws = country.locale_items(by["WS"], "second", conf)
        self.assertIn("LANG=en_NZ.UTF-8", ws)
        self.assertIn("LC_MONETARY=sm_WS", ws)
        for it in (items, nc, allfr, ws):
            self.assertTrue(launch.allowed(launch.set_locale(it)))
        # A value SetLocale's allow-list would refuse is dropped, never passed on.
        odd = country.locale_items(by["CK"], "default", {"LANG": "en_NZ.UTF-8",
                                                         "LC_CTYPE": "x;rm -rf"})
        self.assertFalse(any(i.startswith("LC_CTYPE") for i in odd))
        self.assertFalse(country.changes(country.locale_items(by["CK"], "default", {}),
                                         dict((i.split("=") for i in country.locale_items(
                                             by["CK"], "default", {})))))
        self.assertTrue(country.changes(items, conf))
        # What Calamares writes (LANG and every LC_* the same) is no change for the
        # Cook Islands default, so no password is asked for nothing.
        calamares = {k: "en_NZ.UTF-8" for k in ("LANG",) + country.FORMAT_KEYS}
        ck = country.locale_items(by["CK"], "default", calamares)
        self.assertEqual(ck, ["LANG=en_NZ.UTF-8"])
        self.assertFalse(country.changes(ck, calamares))
        # The values equal to LANG are left out, as localed writes them.
        en = country.locale_items(by["CK"], "default", {"LANG": "en_AU.UTF-8"})
        self.assertIn("LC_TIME=en_NZ.UTF-8", en)
        self.assertFalse(country.changes(en, dict(i.split("=", 1) for i in en)))

    def test_locale_a(self):
        inst = country.installed("C\nC.utf8\nPOSIX\nen_NZ.utf8\nen_US.utf8\nsm_WS\n")
        self.assertTrue(country.is_installed("en_NZ.UTF-8", inst))
        self.assertTrue(country.is_installed("sm_WS", inst))
        self.assertFalse(country.is_installed("en_AU.UTF-8", inst))

    def test_offsets(self):
        now = _dt.datetime(2026, 12, 9, 1, 45, tzinfo=_dt.timezone.utc)
        self.assertEqual(country.offset_text("Pacific/Rarotonga", now), "UTC\u221210")
        self.assertEqual(country.offset_text("Pacific/Kiritimati", now), "UTC+14")
        self.assertEqual(country.offset_text("Pacific/Marquesas", now), "UTC\u22129:30")
        self.assertEqual(country.local_time("Pacific/Rarotonga", now).hour, 15)

    def test_own_formats(self):
        self.assertFalse(country.own_formats("[Formats]\nLANG=en_NZ.UTF-8\n"))
        self.assertTrue(country.own_formats("[Formats]\nLANG=en_NZ.UTF-8\nLC_TIME=de_DE\n"))
        self.assertFalse(country.own_formats(""))
        self.assertFalse(country.own_formats("[Translations]\nLANGUAGE=rar:en_NZ\n"))
        self.assertFalse(country.own_formats("not an ini file ["))


class TestAppsJson(RootTest):
    """A4: schema, reverse-DNS IDs, no duplicates, needs_unverified for Zoom only."""

    def test_schema(self):
        apps = appsui.load()
        ids = [a["id"] for a in apps]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, ["org.onlyoffice.desktopeditors",
                               "com.github.IsmaelMartinez.teams_for_linux",
                               "com.rtosta.zapzap", "us.zoom.Zoom"])
        for a in apps:
            self.assertEqual(set(a), {"id", "name", "note", "category", "unofficial",
                                      "needs_unverified"}, a["id"])
            self.assertTrue(launch.APP_ID_RE.fullmatch(a["id"]), a["id"])
            self.assertIsInstance(a["unofficial"], bool)
        self.assertEqual([a["id"] for a in apps if a["needs_unverified"]], ["us.zoom.Zoom"])
        for dropped in ("com.skype.Client", "com.microsoft.Teams"):
            self.assertNotIn(dropped, ids)
        self.assertEqual(launch.app_ids(), ids)

    def test_visible_and_states(self):
        apps = appsui.load()
        self.assertEqual(len(appsui.visible(apps, "on")), 3)
        self.assertEqual(len(appsui.visible(apps, None)), 3)
        self.assertEqual(len(appsui.visible(apps, "off")), 4)
        oo = apps[0]
        self.assertEqual(appsui.card_state(oo, {oo["id"]: {"installed": True}}), "installed")
        self.assertEqual(appsui.card_state(oo, {oo["id"]: {"available": False}}), "unavailable")
        self.assertEqual(appsui.card_state(oo, {oo["id"]: {"available": True,
                                                           "eol": "old"}}), "unavailable")
        self.assertEqual(appsui.card_state(oo, {}), "available")
        self.assertEqual(appsui.card_state(oo, {oo["id"]: {"available": None}}), "available")

    def test_space_and_lines(self):
        self.assertTrue(appsui.space_ok(2 * 10 ** 9, 3 * 10 ** 9 + 1))
        self.assertFalse(appsui.space_ok(2 * 10 ** 9, 3 * 10 ** 9 - 1))
        self.assertTrue(appsui.space_ok(10 ** 9, None))
        self.assertEqual(appsui.parse_line('{"event": "done"}'), {"event": "done"})
        self.assertIsNone(appsui.parse_line("garbage"))
        self.assertIsNone(appsui.parse_line('{"x": 1}'))
        self.assertEqual(appsui.percent(50, 200), 25)
        self.assertEqual(appsui.percent(5, 0), 0)


OBJECTS = {"type": "a{oa{sa{sv}}}", "data": [{
    "/org/freedesktop/UDisks2/block_devices/sdb1": {
        "org.freedesktop.UDisks2.Block": {
            "Device": {"type": "ay", "data": list(b"/dev/sdb1\0")},
            "IdType": {"type": "s", "data": "ntfs"}, "IdLabel": {"type": "s", "data": "DATA"},
            "Size": {"type": "t", "data": 500107862016}, "HintIgnore": {"type": "b", "data": False},
            "Drive": {"type": "o", "data": "/org/freedesktop/UDisks2/drives/WDC"}},
        "org.freedesktop.UDisks2.Filesystem": {"MountPoints": {"type": "aay", "data": []}}},
    "/org/freedesktop/UDisks2/block_devices/sda3": {
        "org.freedesktop.UDisks2.Block": {
            "Device": {"type": "ay", "data": list(b"/dev/sda3\0")},
            "IdType": {"type": "s", "data": "ntfs"}, "IdLabel": {"type": "s", "data": ""},
            "Size": {"type": "t", "data": 120000000000}, "HintIgnore": {"type": "b", "data": False},
            "Drive": {"type": "o", "data": "/"}},
        "org.freedesktop.UDisks2.Filesystem": {"MountPoints": {"type": "aay", "data": [
            list(b"/run/media/testu/Windows\0")]}}},
    "/org/freedesktop/UDisks2/block_devices/sda1": {
        "org.freedesktop.UDisks2.Block": {
            "IdType": {"type": "s", "data": "ntfs"}, "HintIgnore": {"type": "b", "data": True}},
        "org.freedesktop.UDisks2.Filesystem": {}},
    "/org/freedesktop/UDisks2/block_devices/sda2": {
        "org.freedesktop.UDisks2.Block": {"IdType": {"type": "s", "data": "btrfs"}},
        "org.freedesktop.UDisks2.Filesystem": {"MountPoints": {"type": "aay", "data": [
            list(b"/\0")]}}},
    "/org/freedesktop/UDisks2/block_devices/sdc": {
        "org.freedesktop.UDisks2.Block": {"IdType": {"type": "s", "data": "ntfs"}}},
    "/org/freedesktop/UDisks2/drives/WDC": {
        "org.freedesktop.UDisks2.Drive": {"Vendor": {"type": "s", "data": "WDC"},
                                          "Model": {"type": "s", "data": "WD5000"},
                                          "Removable": {"type": "b", "data": True}}}}]}
MOUNTINFO = ("22 1 0:21 / / rw,relatime shared:1 - btrfs /dev/sda2 rw\n"
             "90 22 8:3 / /run/media/testu/Windows ro,nosuid,nodev,relatime shared:50 - "
             "fuseblk /dev/sda3 ro,user_id=0\n"
             "91 22 8:17 / /run/media/testu/My\\040Drive rw,nosuid - ntfs3 /dev/sdb1 rw\n")


class TestNtfs(unittest.TestCase):
    """A5 and the UDisks2 parsing."""

    def test_volumes(self):
        vols = ntfs.volumes(ntfs.parse_objects(json.dumps(OBJECTS)))
        self.assertEqual([v["device"] for v in vols], ["/dev/sda3", "/dev/sdb1"])
        sdb = vols[1]
        self.assertEqual((sdb["label"], sdb["drive"], sdb["mounts"]), ("DATA", "WDC WD5000", []))
        self.assertEqual(ntfs.state(sdb, MOUNTINFO), "closed")
        self.assertEqual(ntfs.state(vols[0], MOUNTINFO), "read-only")
        self.assertEqual(ntfs.volumes(ntfs.parse_objects("not json")), [])
        self.assertEqual(ntfs.volumes(ntfs.parse_objects('{"data": [5]}')), [])

    def test_mountinfo(self):
        self.assertTrue(ntfs.read_only(MOUNTINFO, "/run/media/testu/Windows"))
        self.assertFalse(ntfs.read_only(MOUNTINFO, "/run/media/testu/My Drive"))
        self.assertIsNone(ntfs.read_only(MOUNTINFO, "/nowhere"))

    def test_mount_reply(self):
        self.assertEqual(ntfs.parse_mount_reply('{"type":"s","data":["/run/media/u/D"]}'),
                         "/run/media/u/D")
        self.assertIsNone(ntfs.parse_mount_reply(""))
        self.assertIsNone(ntfs.parse_mount_reply('{"data":[]}'))

    def test_classifier(self):
        self.assertEqual(ntfs.classify("Windows is hibernated, refused to mount."), "hibernated")
        self.assertEqual(ntfs.classify("volume is dirty and \"force\" flag is not set!"),
                         "unclean")
        self.assertEqual(ntfs.classify("The disk contains an unclean file system (0, 0)."),
                         "unclean")
        # What UDisks2 really says (verified 2026-12-09): no reason at all.
        generic = ("Error mounting /dev/vdb1 at /run/media/testu/X: wrong fs type, bad option, "
                   "bad superblock on /dev/vdb1, missing codepage or helper program, or other "
                   "error")
        self.assertEqual(ntfs.classify(generic), "other")
        self.assertEqual(ntfs.classify(None), "other")

    def test_mount_commands_never_force(self):
        for ro in (False, True):
            argv = launch.udisks_mount("/org/freedesktop/UDisks2/block_devices/sdb1", ro)
            self.assertNotIn("force", " ".join(argv))
            self.assertNotIn("remove_hiberfile", " ".join(argv))
        self.assertIn("ro", launch.udisks_mount("/org/freedesktop/UDisks2/block_devices/x", True))
        for bad in ("/org/freedesktop/UDisks2/block_devices/../x", "/etc/passwd",
                    "/org/freedesktop/UDisks2/drives/x"):
            with self.assertRaises(launch.NotAllowed):
                launch.udisks_mount(bad)
        self.assertFalse(launch.allowed(
            ["/usr/bin/busctl", "--system", "--json=short", "--timeout=120", "call",
             "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2/block_devices/sdb1",
             "org.freedesktop.UDisks2.Filesystem", "Mount", "a{sv}", "1", "options", "s",
             "ro,force"]))


HW = {
    "intel": {"gpus": [{"description": "Intel graphics (built-in driver)", "kind": "intel"}],
              "driver": "none", "hybrid": False, "missing": [], "missing_optional": [],
              "remove": [], "change_needed": False},
    "amd": {"gpus": [{"description": "AMD graphics (built-in driver)"}], "driver": "none",
            "missing": [], "missing_optional": [], "remove": [], "change_needed": False},
    "turing": {"gpus": [{"description": "NVIDIA GeForce RTX 2060 (RTX / GTX 16 series or "
                                        "newer)"}], "driver": "nvidia-open", "hybrid": False,
               "missing": ["nvidia-open-lts", "nvidia-utils"], "missing_optional": [],
               "remove": [], "change_needed": True},
    "maxwell": {"gpus": [{"description": "NVIDIA GeForce GTX 970"}, {"description": "Intel"}],
                "driver": "nvidia-580xx", "hybrid": True,
                "missing": ["nvidia-580xx-dkms", "nvidia-580xx-utils", "linux-lts-headers",
                            "nvidia-prime", "switcheroo-control"], "missing_optional": [],
                "remove": ["nvidia-open-lts"], "change_needed": True},
    "kepler": {"gpus": [{"description": "NVIDIA GeForce GTX 780 (older card)"}],
               "driver": "nouveau", "missing": [], "missing_optional": ["vulkan-nouveau"],
               "remove": [], "change_needed": False},
    "hybrid-done": {"gpus": [{"description": "x"}, {"description": "y"}],
                    "driver": "nvidia-open", "hybrid": True, "missing": [],
                    "missing_optional": [], "remove": [], "change_needed": False},
    # kiri-hwdetect -4 in a QEMU VM (Phase 7 walkthrough) and a server's Matrox chip.
    "vm": {"version": "2026.12.08", "gpus": [{
        "slot": "0000:00:01.0", "vendor": "1af4", "device": "1050", "kind": "other",
        "description": "Other graphics device (vendor 1af4, model 1050)"}],
        "driver": "none", "hybrid": False, "missing": [], "missing_optional": [],
        "remove": [], "change_needed": False},
    "matrox": {"gpus": [{
        "slot": "0000:03:00.0", "vendor": "102b", "device": "0522", "kind": "other",
        "description": "Other graphics device (vendor 102b, model 0522)"}],
        "driver": "none", "missing": [], "missing_optional": [], "remove": [],
        "change_needed": False},
}

# A few lines in the format of hwdata's /usr/share/hwdata/pci.ids.
PCI_IDS = """#
#\tList of PCI ID's
#
# Vendors, devices and subsystems. Please keep sorted.
0001  SafeNet (wrong ID)
1022  Advanced Micro Devices, Inc. [AMD]
\t1450  Family 17h (Models 00h-0fh) Root Complex
102b  Matrox Electronics Systems Ltd.
\t0522  MGA G200e [Pilot] ServerEngines (SEP1)
\t\t103c 31fa  ProLiant DL360p Gen8
1af4  Red Hat, Inc.
\t1050  Virtio 1.0 GPU
# List of known device classes, subclasses and programming interfaces
C 00  Unclassified device
\t00  Non-VGA unclassified device
"""


class TestGraphics(RootTest):
    """A6: --json fixtures -> page state; exit codes -> outcomes (incl. 11)."""

    def test_installed_tools(self):
        from kiri_welcome import launch
        self.assertEqual(graphics.installed_tools(), [])
        self.write("usr/share/applications/io.github.ilya_zlobintsev.LACT.desktop", "[Desktop Entry]\n")
        self.assertEqual(graphics.installed_tools(), [("io.github.ilya_zlobintsev.LACT", "LACT")])
        self.write("usr/share/applications/nvidia-settings.desktop", "[Desktop Entry]\n")
        self.assertEqual([n for _i, n in graphics.installed_tools()], ["NVIDIA Settings", "LACT"])
        self.assertEqual(launch.gpu_tool("nvidia-settings"),
                         ["/usr/bin/gtk-launch", "nvidia-settings"])
        with self.assertRaises(launch.NotAllowed):
            launch.gpu_tool("org.kde.konsole")

    def test_states(self):
        want = {"intel": "ok", "amd": "ok", "turing": "change", "maxwell": "change",
                "kepler": "ok", "hybrid-done": "ok", "vm": "ok", "matrox": "ok"}
        for name, d in HW.items():
            state, info = graphics.parse_json(0, json.dumps(d))
            self.assertEqual(state, want[name], name)
        st, info = graphics.parse_json(0, json.dumps(HW["maxwell"]))
        self.assertTrue(info["hybrid"])
        self.assertEqual(graphics.to_download(info)[:2],
                         ["nvidia-580xx-dkms", "nvidia-580xx-utils"])
        self.assertEqual(graphics.to_download(graphics.parse_json(0, json.dumps(
            HW["kepler"]))[1]), ["vulkan-nouveau"])
        self.assertEqual(graphics.parse_json(2, "kiri-hwdetect: cannot read")[0], "error")
        self.assertEqual(graphics.parse_json(0, "{not json")[0], "error")
        self.assertEqual(graphics.parse_json(0, "[]")[0], "error")

    def test_states_vm_and_other_maker(self):
        for name in ("vm", "matrox"):
            self.assertEqual(graphics.parse_json(0, json.dumps(HW[name]))[0], "ok", name)

    def test_gpu_fields_cleaned(self):
        _st, info = graphics.parse_json(0, json.dumps({"gpus": [
            {"slot": "0000:00:02.0", "vendor": "0x8086", "device": "3E92", "kind": "intel",
             "description": "Intel graphics (built-in driver)"},
            {"vendor": "../etc", "device": 12, "kind": None}, "not a dict"], "driver": "none"}))
        self.assertEqual(info["gpus"][0]["vendor"], "8086")
        self.assertEqual(info["gpus"][0]["device"], "3e92")
        self.assertEqual(info["gpus"][1], {"slot": "", "vendor": "", "device": "", "kind": "",
                                           "description": ""})
        self.assertEqual(len(info["gpus"]), 2)

    def test_plain_kind(self):
        _st, vm = graphics.parse_json(0, json.dumps(HW["vm"]))
        _st, mx = graphics.parse_json(0, json.dumps(HW["matrox"]))
        self.assertEqual(graphics.plain_kind(vm["gpus"][0]), "vm")
        self.assertEqual(graphics.plain_kind(mx["gpus"][0]), "other")
        for vendor in ("1af4", "1234", "15ad", "80ee"):
            self.assertEqual(graphics.plain_kind({"vendor": vendor, "kind": "other"}), "vm")
        for kind in ("intel", "amd", "nvidia-current", "nvidia-580", "nvidia-old",
                     "nvidia-newer", "nvidia-unknown", "", "something-new"):
            self.assertEqual(graphics.plain_kind({"vendor": "1af4", "kind": kind}), "known")

    def test_vendor_name_from_pci_ids(self):
        self.assertIsNone(graphics.vendor_name("102b"))           # no hwdata: no name
        self.write("usr/share/hwdata/pci.ids", PCI_IDS)
        self.assertEqual(graphics.vendor_name("102b"), "Matrox Electronics Systems Ltd.")
        self.assertEqual(graphics.vendor_name("1AF4"), "Red Hat, Inc.")
        self.assertEqual(graphics.vendor_name("1022"), "Advanced Micro Devices, Inc. [AMD]")
        self.assertIsNone(graphics.vendor_name("1050"))           # a device id, not a vendor
        self.assertIsNone(graphics.vendor_name("0522"))
        self.assertIsNone(graphics.vendor_name("c 00"))
        self.assertIsNone(graphics.vendor_name("ffff"))
        self.assertIsNone(graphics.vendor_name(""))
        self.assertIsNone(graphics.vendor_name(None))

    def test_plain_lines_and_details(self):
        from kiri_welcome import uitext
        uitext.use_translations(__import__("kwtest").null_translations())
        self.assertEqual(uitext.gpu_line("vm"), ("Graphics: virtual machine display", False))
        self.assertEqual(uitext.gpu_line("other", "Matrox Electronics Systems Ltd."),
                         ("Graphics card made by Matrox Electronics Systems Ltd. – no extra "
                          "driver needed", False))
        self.assertEqual(uitext.gpu_line("other", None),
                         ("Graphics card – no extra driver needed", False))
        self.assertEqual(uitext.gpu_line("known", None, "Intel graphics (built-in driver)"),
                         ("Intel graphics (built-in driver)", True))
        for kind in ("vm", "other"):
            text = uitext.gpu_line(kind, "Red Hat, Inc.")[0]
            self.assertNotRegex(text, r"1af4|1050|vendor|model")
        _st, info = graphics.parse_json(0, json.dumps(HW["vm"]))
        self.assertEqual(graphics.it_details(info),
                         "0000:00:01.0  1af4:1050  other  Other graphics device (vendor 1af4, "
                         "model 1050)\ndriver: none")

    def test_sizes(self):
        out = ("187000000 nvidia-utils-580.1-1-x86_64.pkg.tar.zst\n"
               "93000000 nvidia-open-lts-580.1-1-x86_64.pkg.tar.zst\n"
               "0 egl-wayland-1.1-1-x86_64.pkg.tar.zst\n")
        self.assertEqual(graphics.parse_sizes(0, out), 280000000)
        self.assertEqual(graphics.parse_sizes(0, "0 a.pkg.tar.zst\n"), 0)
        self.assertIsNone(graphics.parse_sizes(1, "error: target not found: nvidia-open-lts"))
        self.assertIsNone(graphics.parse_sizes(0, ""))
        argv = launch.pacman_sizes(["nvidia-open-lts", "nvidia-utils"])
        self.assertEqual(argv[:5], ["/usr/bin/pacman", "-Sp", "--print-format", "%s %f", "--"])
        with self.assertRaises(launch.NotAllowed):
            launch.pacman_sizes(["--config=/tmp/x"])
        with self.assertRaises(launch.NotAllowed):
            launch.pacman_sizes(["-Syu"])

    def test_outcomes(self):
        self.assertEqual(graphics.install_outcome(0), "done")
        self.assertEqual(graphics.install_outcome(126), "cancelled")
        self.assertEqual(graphics.install_outcome(127), "cancelled")
        self.assertEqual(graphics.install_outcome(3), "internal")
        self.assertEqual(graphics.install_outcome(1), "internal")
        self.assertEqual(graphics.install_outcome(4), "failed")
        self.assertEqual(graphics.install_outcome(11), "metered")
        self.assertEqual(graphics.install_outcome(-1), "failed")
        self.assertEqual(graphics.check_outcome(0), "ok")
        self.assertEqual(graphics.check_outcome(10), "change")
        self.assertEqual(graphics.check_outcome(2), "error")
        self.assertEqual(graphics.disk_needed(10 ** 9), 3 * 10 ** 9)


class TestFlathubFilter(unittest.TestCase):
    """A7."""

    def test_parse(self):
        self.assertEqual(flathubfilter.parse("flathub\tverified\n"), "on")
        self.assertEqual(flathubfilter.parse("flathub\t-\n"), "off")
        self.assertEqual(flathubfilter.parse("flathub\t\n"), "off")
        self.assertEqual(flathubfilter.parse("flathub\n"), "off")
        self.assertEqual(flathubfilter.parse("fedora\t-\nflathub\tverified_floss\n"), "other")
        self.assertEqual(flathubfilter.parse("fedora\t-\n"), "missing")
        self.assertEqual(flathubfilter.parse(""), "missing")
        for on in (True, False):
            self.assertTrue(launch.allowed(["/usr/bin/flatpak"] + flathubfilter.args_for(on)))
        self.assertTrue(launch.allowed(["/usr/bin/flatpak"] + flathubfilter.APPSTREAM_ARGS))
        self.assertFalse(launch.allowed(["/usr/bin/flatpak", "remote-modify", "--system",
                                         "--subset=", "fedora"]))
        self.assertFalse(launch.allowed(["/usr/bin/flatpak", "remote-add", "--system", "x",
                                         "https://evil/x.flatpakrepo"]))


class TestFirstRun(RootTest):
    """A8: the autostart file, ShowOnStartup on finish/close, --autostart skip checks."""

    def test_autostart_file(self):
        with open(os.path.join(PKG, "org.kirios.Welcome.autostart.desktop"),
                  encoding="utf-8") as f:
            t = f.read()
        self.assertIn("X-KDE-autostart-condition=kiri-welcomerc:General:ShowOnStartup:true", t)
        self.assertIn("OnlyShowIn=KDE;", t)
        self.assertIn("Exec=/usr/bin/kiri-welcome --autostart", t)
        self.assertIn("NoDisplay=true", t)
        self.assertNotIn("Terminal=true", t)
        with open(os.path.join(PKG, "org.kirios.Welcome.desktop"), encoding="utf-8") as f:
            m = f.read()
        self.assertIn("Exec=/usr/bin/kiri-welcome\n", m)
        self.assertIn("Categories=System;", m)
        self.assertIn("Terminal=false", m)

    def test_show_on_startup(self):
        self.assertIsNone(firstrun.show_on_startup())
        # Closing the autostarted window with the box unticked switches it off.
        firstrun.on_close(True, False)
        self.assertIs(firstrun.show_on_startup(), False)
        with open(self.rc, encoding="utf-8") as f:
            self.assertIn("ShowOnStartup=false", f.read())   # KConfig style, no spaces
        # Ticked: stays on.
        firstrun.set_show_on_startup(True)
        firstrun.on_close(True, True)
        self.assertIs(firstrun.show_on_startup(), True)
        # Opened from the menu: closing changes nothing.
        os.remove(self.rc)
        self.assertIsNone(firstrun.on_close(False, False))
        self.assertIsNone(firstrun.show_on_startup())

    def test_recent_shares_kept_with_setting(self):
        firstrun.set_show_on_startup(False)
        firstrun.set_recent_shares(["smb://pc/a", "smb://pc/b"])
        self.assertEqual(firstrun.recent_shares(), ["smb://pc/a", "smb://pc/b"])
        self.assertIs(firstrun.show_on_startup(), False)
        with open(self.rc, encoding="utf-8") as f:
            self.assertNotIn("password", f.read().lower())

    def test_skip_checks(self):
        self.assertEqual(live.autostart_skip(True, "user", False, 0, ""), "live")
        self.assertEqual(live.autostart_skip(False, "greeter", False, 0, ""), "session-class")
        self.assertIsNone(live.autostart_skip(False, None, False, 0, ""))
        self.assertEqual(live.autostart_skip(False, "user", True, 0, ""), "calamares")
        self.assertEqual(live.autostart_skip(False, "user", False, 1, "unfinished\n"),
                         "update-unfinished")
        self.assertIsNone(live.autostart_skip(False, "user", False, 1, "locked\n"))
        self.assertIsNone(live.autostart_skip(False, "user", False, None, ""))

    def test_live_detection(self):
        self.assertFalse(live.is_live())
        os.makedirs(os.path.join(self.tmp, "run", "archiso"))
        self.assertTrue(live.is_live())
        os.rmdir(os.path.join(self.tmp, "run", "archiso"))
        self.write("usr/bin/kiri-install-launcher", "#!/bin/sh\n")
        self.assertTrue(live.is_live())

    def test_calamares_running(self):
        proc = os.path.join(self.tmp, "proc")
        self.write("proc/1/comm", "systemd\n")
        self.write("proc/42/comm", "plasmashell\n")
        self.write("proc/self/comm", "x\n")
        self.assertFalse(live.calamares_running(proc))
        self.write("proc/77/comm", "calamares\n")
        self.assertTrue(live.calamares_running(proc))

    def test_updates_kind(self):
        self.assertEqual(firstrun.updates_kind("uptodate"), "uptodate")
        self.assertEqual(firstrun.updates_kind("plan"), "ready")
        self.assertEqual(firstrun.updates_kind("never-checked"), "never")
        self.assertEqual(firstrun.updates_kind("safe-boot"), "attention")
        self.assertEqual(firstrun.updates_kind("unknown"), "unknown")


class TestWorker(unittest.TestCase):
    def test_classify(self):
        c = flatpakworker.classify
        self.assertEqual(c("aborted", ""), "cancelled")
        self.assertEqual(c("cancelled", "Operation was cancelled"), "cancelled")
        self.assertEqual(c("", "Error: No space left on device"), "no-space")
        self.assertEqual(c("out-of-space", "x"), "no-space")
        self.assertEqual(c("", "Flatpak system operation Deploy not allowed for user"),
                         "not-authorised")
        self.assertEqual(c("permission-denied", "x"), "not-authorised")
        self.assertEqual(c("ref-not-found", "x"), "not-available")
        self.assertEqual(c("", "Nothing matches us.zoom.Zoom in remote flathub"),
                         "not-available")
        self.assertEqual(c("", "While pulling: Could not resolve hostname"), "network")
        self.assertEqual(c("timed-out", "x"), "network")
        self.assertEqual(c("already-installed", "x"), "installed")
        self.assertEqual(c("", "something odd"), "failed")
        for code in set(appsui.ERROR_CODES) - {"failed"}:
            self.assertTrue(code)

    def test_progress(self):
        p = flatpakworker.Progress({"runtime/a": 600, "app/b": 400})
        self.assertEqual(p.total, 1000)
        p.start("runtime/a")
        self.assertEqual(p.update(300), 300)
        self.assertEqual(p.update(900), 600)           # never more than this operation
        self.assertEqual(p.finish("runtime/a"), 600)
        p.start("app/b")
        self.assertEqual(p.update(100), 700)
        self.assertEqual(p.finish("app/b"), 1000)

    def test_ids_checked(self):
        allowed = ["org.onlyoffice.desktopeditors"]
        self.assertTrue(flatpakworker.check_ids(allowed, allowed))
        self.assertFalse(flatpakworker.check_ids(["org.evil.App"], allowed))
        self.assertFalse(flatpakworker.check_ids([], allowed))
        import io
        import sys
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            rc = flatpakworker.main(["install", "org.evil.App"], allowed)
            rc2 = flatpakworker.main(["plan", allowed[0], allowed[0]], allowed)
            rc3 = flatpakworker.main(["rm"], allowed)
        finally:
            sys.stdout = old
        self.assertEqual((rc, rc2, rc3), (2, 2, 2))
        for line in buf.getvalue().splitlines():
            self.assertEqual(json.loads(line)["event"], "error")


class TestRootAndOverride(unittest.TestCase):
    """A12 and E2: root is refused; the test override never works for root."""

    def test_root_refused(self):
        self.assertTrue(uimain.refuse_root(0))
        self.assertFalse(uimain.refuse_root(1000))
        old = uimain.refuse_root
        uimain.refuse_root = lambda euid=None: True
        try:
            self.assertEqual(uimain.main([]), 1)
        finally:
            uimain.refuse_root = old

    def test_override_ignored_for_root(self):
        env = {"KIRI_WELCOME_TEST": "1", "KIRI_WELCOME_ROOT": "/tmp/fake"}
        self.assertFalse(paths.test_override_allowed(0, env))
        self.assertTrue(paths.test_override_allowed(1000, env))
        self.assertFalse(paths.apply_test_override(0, env))
        self.assertEqual(paths.P.DATA, "/usr/share/kiri-welcome")
        self.assertFalse(paths.test_override_allowed(1000, {"KIRI_WELCOME_ROOT": "/x"}))
        try:
            self.assertTrue(paths.apply_test_override(1000, env))
            self.assertEqual(paths.P.ARCHISO, "/tmp/fake/run/archiso")
        finally:
            paths.P.rebase("")

    def test_bring_forward_remaps_a_window_left_behind(self):
        """Plasma walkthrough: a page handed over by a second start must bring a
        window that is open behind others forward (hide + show), not only
        flash its taskbar entry."""
        class W:
            def __init__(self, visible, active):
                self.visible, self.active, self.calls = visible, active, []

            def isVisible(self):
                return self.visible

            def isActiveWindow(self):
                return self.active

            def hide(self):
                self.calls.append("hide")

            def show(self):
                self.calls.append("show")

            def raise_(self):
                self.calls.append("raise")

            def activateWindow(self):
                self.calls.append("activate")

        behind = W(True, False)
        uimain.bring_forward(behind)
        self.assertEqual(behind.calls, ["hide", "show", "raise", "activate"])
        for vis, act in ((True, True), (False, False)):
            w = W(vis, act)
            uimain.bring_forward(w)
            self.assertEqual(w.calls, ["show", "raise", "activate"])
        with open(uimain.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("bring_forward(win)", src)

    def test_args(self):
        self.assertEqual(uimain.parse_args(["--autostart"])["autostart"], True)
        self.assertEqual(uimain.parse_args(["--page=apps"])["page"], "apps")
        with self.assertRaises(SystemExit):
            uimain.parse_args(["--evil"])


class TestSingleInstance(RootTest):
    def test_lock(self):
        path = os.path.join(self.tmp, "kiri-welcome-test.lock")
        self.assertTrue(uimain.take_instance_lock(path))
        try:
            self.assertFalse(uimain.take_instance_lock(path))
        finally:
            os.close(uimain._LOCK.pop())
        self.assertTrue(uimain.take_instance_lock(path))
        os.close(uimain._LOCK.pop())

    def test_socket_in_private_runtime_dir(self):
        """A full path in XDG_RUNTIME_DIR, never a bare name (Qt would make
        /tmp/kiri-welcome-UID, which another account could create first)."""
        from unittest import mock
        run = os.path.join(self.tmp, "run-user")
        os.makedirs(run, mode=0o700)
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": run}):
            self.assertEqual(uimain.socket_name(), os.path.join(run, "kiri-welcome.sock"))
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.assertEqual(uimain.socket_name(), "kiri-welcome-%d" % os.getuid())
        with open(uimain.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("SOCKET", src)
        self.assertIn("if not server.listen(sock_name):", src)


if __name__ == "__main__":
    unittest.main()
