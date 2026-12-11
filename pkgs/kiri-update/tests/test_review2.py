"""Fixes from the second Phase 6 review (2026-12-09): the window's page
decision for unprotected failures and finish-pending, the tray wording, app
names, the polkit routing (start-* admin verbs) and the office cache switch
(only the chosen connection, checked steps, undone on failure)."""

import datetime as _dt
import os
import subprocess
import unittest
from unittest import mock

from kutest import RootTest
from kiri_update import admin, codes, config, uibackend, uimodel, uitext
from kiri_update.paths import P

NOW = _dt.datetime(2026, 12, 9, 20, 0, tzinfo=_dt.timezone.utc)
A = "aaaaaaaa-1111-2222-3333-444444444444"
B = "bbbbbbbb-1111-2222-3333-444444444444"
VPN = "cccccccc-1111-2222-3333-444444444444"


def snap(**kw):
    s = {"live": False, "status": {}, "progress": {}, "boot": {"mode": "normal"},
         "plan": {"count": 3, "created": "2026-12-09T09:00:00+00:00", "download_bytes": 10},
         "plan_stale": False, "state": {"last_check": "2026-12-09T09:00:00+00:00"},
         "journal": {}, "config": config.load(), "boot_id": "b1", "protected": True,
         "units": {}, "running": [], "net": None, "power": (False, None)}
    s.update(kw)
    return s


class TestDecide(RootTest):
    def page(self, **kw):
        return uimodel.decide(snap(**kw), {}, NOW)[0]

    def test_unprotected_failures_offer_finishing(self):
        # restore refuses without a snapshot ("no-snapshot"): finishing is the way out
        for ph in ("failed-checks", "installing", "installed"):
            self.assertEqual(self.page(protected=False, journal={"phase": ph, "unprotected": True,
                                                                 "id": "j"}),
                             "unfinished-unprotected", ph)
        self.assertEqual(self.page(journal={"phase": "failed-checks", "id": "j"}), "failed-checks")

    def test_finish_pending(self):
        j = {"phase": "installed", "pacman_rc": 0, "id": "j", "boot_id": "b1"}
        self.assertEqual(self.page(journal=j), "finish-pending")
        # another boot (power cut): pacman's writes may be lost -> repair
        self.assertEqual(self.page(journal=dict(j, boot_id="b0")), "unfinished")
        self.assertEqual(self.page(journal=dict(j, pacman_rc=1)), "unfinished")
        self.assertIsNotNone(uimodel.attention(snap(journal=j), {}, NOW))


class TestTrayAndNames(RootTest):
    def setUp(self):
        super().setUp()
        uitext.use_translations(None, languages=["en"], localedir="/nonexistent")

    def plan(self):
        return {"count": 2, "created": "x", "download_bytes": 400 * 10 ** 6,
                "flatpak": {"ops": [{"ref": "runtime/org.kde.Platform/x86_64/6.8",
                                     "type": "update", "download_size": 10 ** 6}],
                            "download_bytes": 10 ** 6}}

    def test_tray_wording_follows_the_connection(self):
        msg = lambda cost: uimodel.attention(snap(plan=self.plan(), net={"cost": cost}), {},
                                             NOW)[2]
        self.assertIn("mobile data or a hotspot", msg("metered"))
        self.assertIn("doesn't know yet if this connection costs money", msg("unknown"))
        self.assertNotIn("mobile data", msg("unknown"))
        self.assertNotIn("mobile data", msg("unmetered"))
        self.assertNotIn("mobile data", uimodel.attention(snap(plan=self.plan()), {}, NOW)[2])
        # 2 system + "shared app parts" counted once
        self.assertTrue(msg("unmetered").startswith("3 updates"))

    def test_app_names(self):
        self.assertEqual(uimodel.app_name("app/org.libreoffice.LibreOffice/x86_64/stable",
                                          langs=[]), "LibreOffice")
        d = P.root + "/var/lib/flatpak/exports/share/applications"
        self.write(d + "/org.gimp.GIMP.desktop",
                   "[Desktop Entry]\nName=GNU Image Manipulation Program\nName[mi]=Hōtaka\n"
                   "[Desktop Action new]\nName=New window\n")
        self.assertEqual(uimodel.app_name("app/org.gimp.GIMP/x86_64/stable", langs=[]),
                         "GNU Image Manipulation Program")
        self.assertEqual(uimodel.app_name("app/org.gimp.GIMP/x86_64/stable", langs=["mi"]),
                         "Hōtaka")
        p = {"flatpak": {"ops": [
            {"ref": "app/org.gimp.GIMP/x86_64/stable", "type": "update"},
            {"ref": "runtime/org.gnome.Platform.Locale/x86_64/47", "type": "update"},
            {"ref": "runtime/org.freedesktop.Platform.GL.default/x86_64/24.08",
             "type": "update"}]}}
        self.assertEqual(len(uimodel.real_apps(p)), 1)
        self.assertEqual(len(uimodel.shared_parts(p)), 2)
        self.assertEqual(uimodel.apps_shown_count(p), 1)


class TestPolkitRouting(unittest.TestCase):
    def test_route(self):
        r = uibackend.start_route
        self.assertEqual(r("kiri-update-install@unprotected.service", True, True),
                         ["start-unprotected"])
        self.assertIsNone(r("kiri-update-install.service", True, False))
        self.assertIsNone(r("kiri-update-install.service", False, True))
        self.assertEqual(r("kiri-update-install.service", False, False),
                         ["start-install", "system"])
        self.assertEqual(r("kiri-update-apps.service", False, False), ["start-install", "apps"])
        self.assertEqual(r("kiri-update-download@metered.service", False, True),
                         ["start-paid", "download"])
        self.assertIsNone(r("kiri-update-download@metered.service", True, False))
        for u in ("kiri-update-download.service", "kiri-update-check.service",
                  "kiri-update-restore.service"):
            self.assertIsNone(r(u, False, False), u)

    def test_every_routed_unit_is_an_admin_unit(self):
        units = {u for m in admin.START_UNITS.values() for u in m.values()}
        for u in list(uibackend.PAID) + list(uibackend.INSTALLS) + [uibackend.UNPROTECTED]:
            route = uibackend.start_route(u, False, False)
            verb, args = admin.validate(route)
            self.assertEqual(args, [u])
            self.assertIn(u, units)
            self.assertIn(u, uimodel.UNIT_KIND)

    def test_admin_validate(self):
        self.assertEqual(admin.validate(["start-paid", "download-system"])[1],
                         ["kiri-update-download@metered-system.service"])
        for bad in (["start-paid"], ["start-paid", "install"], ["start-install", "x"],
                    ["start-unprotected", "now"], ["start-install", "system", "x"]):
            with self.assertRaises(codes.KiriError, msg=bad):
                admin.validate(bad)

    def test_start_runs_systemctl_no_block(self):
        cp = subprocess.CompletedProcess([], 0, "", "")
        with mock.patch.object(admin.util, "run", return_value=cp) as run:
            self.assertEqual(admin.run("start-install", ["kiri-update-install.service"]),
                             {"started": "kiri-update-install.service"})
        self.assertEqual(run.call_args[0][0],
                         ["systemctl", "start", "--no-block", "kiri-update-install.service"])


class FakeSystem:
    """nmcli, systemctl, firewall-cmd and kiri-cache-server, as admin.py calls them."""

    def __init__(self):
        self.zones = {A: "", B: "", VPN: ""}
        self.active = {A: ("802-3-ethernet", "activated"), B: ("802-11-wireless", "activated"),
                       VPN: ("vpn", "activated")}
        self.enabled = False
        self.running = False
        self.firewall = "running"
        self.should_run = True
        self.fail = set()             # argv prefixes (joined) that fail
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append(list(argv))
        j = " ".join(argv)
        for f in self.fail:
            if j.startswith(f):
                return subprocess.CompletedProcess(argv, 1, "", "failed: " + f)
        out = ""
        if argv[:2] == ["firewall-cmd", "--state"]:
            out = self.firewall
        elif argv[:1] == ["nmcli"]:
            if argv[1:] == ["-t", "-f", "UUID,TYPE,STATE", "connection", "show", "--active"]:
                out = "\n".join("%s:%s:%s" % (u, t, s) for u, (t, s) in self.active.items())
            elif argv[1:] == ["-t", "-f", "UUID", "connection", "show"]:
                out = "\n".join(self.zones)
            elif argv[1:4] == ["-g", "connection.zone", "connection"]:
                out = self.zones[argv[5]]
            elif argv[1:3] == ["connection", "modify"]:
                self.zones[argv[3]] = argv[5]
        elif argv[:1] == ["systemctl"]:
            if argv[1] == "is-enabled":
                out = "enabled" if self.enabled else "disabled"
            elif argv[1] == "is-active":
                out = "active" if self.running else "inactive"
            elif argv[1] == "enable":
                self.enabled = True
            elif argv[1] == "disable":
                self.enabled = self.running = False
            elif argv[1] == "start":
                self.running = True
            elif argv[1] == "stop":
                self.running = False
        elif argv[0] == admin.CACHE_TOOL and argv[1:] == ["should-run"]:
            out = '{"run": %s}' % ("true" if self.should_run else "false")
        return subprocess.CompletedProcess(argv, 0, out + "\n", "")


class TestCacheServer(RootTest):
    def setUp(self):
        super().setUp()
        self.sys = FakeSystem()
        d = self.tmp
        self.paths = {"AVAHI_SRC": d + "/src.service", "AVAHI_DST": d + "/avahi/kiri.service",
                      "PACOLOCO_CONF": d + "/pacoloco.yaml", "OFFICE_CONN": d + "/lib/connection"}
        self.write(self.paths["AVAHI_SRC"], "<service-group>\n  <txt-record>uplink=unlimited"
                                            "</txt-record>\n</service-group>\n")
        self.write(self.paths["PACOLOCO_CONF"], "port: 9129\n")
        os.makedirs(d + "/avahi")
        self.patches = [mock.patch.object(admin, k, v) for k, v in self.paths.items()] + \
            [mock.patch.object(admin.util, "run", self.sys)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        super().tearDown()

    def test_on_a_then_on_b_moves_the_zone(self):
        self.assertEqual(admin.cache_server("on", A, "limited"),
                         {"cache_server": "on", "paused": False})
        self.assertEqual(self.sys.zones[A], "kiri-office")
        self.assertTrue(self.sys.running and self.sys.enabled)
        with open(self.paths["OFFICE_CONN"]) as f:
            self.assertEqual(f.read().strip(), A)
        with open(self.paths["AVAHI_DST"]) as f:
            self.assertNotIn("uplink", f.read())
        self.sys.calls.clear()
        admin.cache_server("on", B, "unlimited")
        # A (still active) left the office zone: the port is only for B's network
        self.assertEqual(self.sys.zones, {A: "", B: "kiri-office", VPN: ""})
        with open(self.paths["OFFICE_CONN"]) as f:
            self.assertEqual(f.read().strip(), B)
        self.assertIn([admin.CACHE_TOOL, "firewall"], self.sys.calls)   # re-synced, not restarted

    def test_off_clears_every_office_profile(self):
        self.sys.zones.update({A: "kiri-office", B: "kiri-office"})
        self.sys.enabled = self.sys.running = True
        self.write(self.paths["OFFICE_CONN"], A + "\n")
        self.write(self.paths["AVAHI_DST"], "x")
        admin.cache_server("off", B, "limited")
        self.assertEqual(set(self.sys.zones.values()), {""})
        self.assertFalse(self.sys.enabled or self.sys.running)
        self.assertFalse(os.path.exists(self.paths["OFFICE_CONN"]))
        self.assertFalse(os.path.exists(self.paths["AVAHI_DST"]))

    def test_refuses_vpn_inactive_and_no_firewall(self):
        for u in (VPN, "dddddddd-1111-2222-3333-444444444444"):
            with self.assertRaises(codes.KiriError) as c:
                admin.cache_server("on", u, "limited")
            self.assertEqual(c.exception.detail, {"reason": "not-an-office-connection"})
        self.sys.firewall = "not running"
        with self.assertRaises(codes.KiriError) as c:
            admin.cache_server("on", A, "limited")
        self.assertEqual(c.exception.code, "firewall-off")
        self.assertFalse(self.sys.enabled)
        self.assertEqual(self.sys.zones[A], "")

    def test_failure_puts_everything_back(self):
        for step in ("nmcli connection up", "systemctl start", "systemctl enable"):
            self.sys.__init__()
            self.sys.fail = {step}
            with self.assertRaises(codes.KiriError) as c:
                admin.cache_server("on", A, "limited")
            self.assertEqual(c.exception.code, "cache-server-failed", step)
            self.assertFalse(self.sys.enabled, step)
            self.assertFalse(self.sys.running, step)
            self.assertEqual(self.sys.zones[A], "", step)
            self.assertFalse(os.path.exists(self.paths["AVAHI_DST"]), step)
            self.assertFalse(os.path.exists(self.paths["OFFICE_CONN"]), step)

    def test_failure_keeps_the_old_connection(self):
        self.sys.zones[A] = "kiri-office"
        self.sys.enabled = self.sys.running = True
        self.write(self.paths["OFFICE_CONN"], A + "\n")
        self.sys.fail = {"nmcli connection up " + B}
        with self.assertRaises(codes.KiriError):
            admin.cache_server("on", B, "limited")
        self.assertEqual(self.sys.zones, {A: "kiri-office", B: "", VPN: ""})
        self.assertTrue(self.sys.enabled and self.sys.running)
        with open(self.paths["OFFICE_CONN"]) as f:
            self.assertEqual(f.read().strip(), A)

    def test_paused_on_mobile_data(self):
        self.sys.should_run = False
        self.assertEqual(admin.cache_server("on", A, "limited")["paused"], True)
        self.assertTrue(self.sys.enabled)
        self.assertFalse(self.sys.running)

    def test_new_codes_have_messages(self):
        for c in ("cache-server-failed", "firewall-off"):
            self.assertIn(c, codes.EXIT)
            t, m = uitext.result_text(c)
            self.assertNotEqual(t, uitext.result_text("internal")[0])


if __name__ == "__main__":
    unittest.main()
