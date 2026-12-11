"""Consistency of the shipped static files (units, polkit, grub.d, hook,
tmpfiles) with the code, plus small pure helpers (conflicts, i18n)."""

import os
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET

from kutest import HERE, RootTest
from kiri_update import admin, conflicts, i18n
from kiri_update.paths import P

PKG = os.path.dirname(HERE)


def read(name):
    with open(os.path.join(PKG, name), encoding="utf-8") as f:
        return f.read()


UNITS = ["kiri-update-check.service", "kiri-update-check@.service",
         "kiri-update-autocheck.service", "kiri-update-autocheck.timer",
         "kiri-update-download.service", "kiri-update-download@.service",
         "kiri-update-install.service", "kiri-update-install@.service",
         "kiri-update-apps.service", "kiri-update-apps@.service",
         "kiri-update-restore.service", "kiri-update-boot.service"]


class TestUnits(unittest.TestCase):
    def test_all_units_skip_live_session(self):
        for u in UNITS + ["kiri-update-notify.path", "kiri-update-notify.service",
                          "kiri-update-usb.service"]:
            self.assertIn("ConditionPathExists=!/run/archiso", read(u), u)

    def test_download_stops_with_sigint_to_cgroup(self):
        for u in ("kiri-update-download.service", "kiri-update-download@.service",
                  "kiri-update-apps.service", "kiri-update-apps@.service",
                  "kiri-update-check.service"):
            t = read(u)
            self.assertIn("KillSignal=SIGINT", t, u)
            self.assertIn("KillMode=control-group", t, u)

    def test_install_cannot_be_stopped(self):
        for u in ("kiri-update-install.service", "kiri-update-install@.service"):
            t = read(u)
            self.assertIn("RefuseManualStop=yes", t)
            self.assertIn("KillMode=mixed", t)
            self.assertIn("TimeoutStopSec=infinity", t)

    def test_exec_lines_use_known_verbs(self):
        from kiri_update import helper
        for u in UNITS + ["50-kiri-metered.conf"]:
            for m in re.finditer(r"^Exec(?:Start|Condition)=/usr/lib/kiri-update/kiri-update-helper"
                                 r" (.*)$", read(u), re.M):
                argv = m.group(1).replace("%i", "unprotected" if "install" in u
                                          else "metered").split()
                helper.parse_args(argv)

    def test_timer(self):
        t = read("kiri-update-autocheck.timer")
        for s in ("OnBootSec=20min", "OnUnitActiveSec=6h", "RandomizedDelaySec=1h"):
            self.assertIn(s, t)
        self.assertIn("ExecCondition=", read("kiri-update-autocheck.service"))

    def test_boot_before_display_manager(self):
        t = read("kiri-update-boot.service")
        self.assertIn("Before=display-manager.service", t)
        self.assertIn("After=local-fs.target", t)

    def test_preset_and_tmpfiles(self):
        p = read("50-kiri-update.preset")
        self.assertIn("enable kiri-update-autocheck.timer", p)
        self.assertIn("enable kiri-update-boot.service", p)
        t = read("kiri-update-tmpfiles.conf")
        for d in ("/var/cache/kiri-update ", "/var/cache/kiri-update/db ",
                  "/var/cache/kiri-update/db/sync "):
            self.assertRegex(t, r"(?m)^d %s\s*0755 root root" % re.escape(d.strip()))


class TestPolkit(unittest.TestCase):
    def test_policy_actions_match_admin_verbs(self):
        root = ET.fromstring(read("org.kirios.update.policy"))
        self.assertEqual(root.get("gettext-domain"), "kiri-update")
        verbs = {}
        for a in root.findall("action"):
            ann = {x.get("key"): x.text for x in a.findall("annotate")}
            self.assertEqual(ann["org.freedesktop.policykit.exec.path"],
                             "/usr/lib/kiri-update/kiri-update-admin")
            d = a.find("defaults")
            self.assertEqual(d.findtext("allow_any"), "no")
            self.assertEqual(d.findtext("allow_inactive"), "no")
            verbs[ann["org.freedesktop.policykit.exec.argv1"]] = d.findtext("allow_active")
            self.assertEqual(a.get("id"), "org.kirios.update." +
                             ann["org.freedesktop.policykit.exec.argv1"])
        self.assertEqual(set(verbs), set(admin.VERBS))
        self.assertEqual(verbs["set-protected"], "auth_admin")
        for v, d in verbs.items():
            if v != "set-protected":
                self.assertEqual(d, "auth_admin_keep", v)

    def test_rules(self):
        r = read("50-kiri-update.rules")
        self.assertIn("subject.local", r)
        self.assertIn('subject.isInGroup("wheel") ? polkit.Result.YES : polkit.Result.AUTH_ADMIN_KEEP',
                      r)
        for unit in re.findall(r'"(kiri-update-[a-z@-]+\.service)"', r):
            base = re.sub(r"@[a-z-]+\.service$", "@.service", unit)
            self.assertIn(base, UNITS, unit)
        self.assertIn('unit == "kiri-update-install@unprotected.service")\n'
                      '            return polkit.Result.AUTH_ADMIN_KEEP', r)
        n = read("49-kiri-update-nonadmin.rules")
        self.assertIn("kiri-update-install.service", n)
        self.assertNotIn("unprotected", n)


class TestGrubAndHooks(unittest.TestCase):
    def test_grub_d_snippet(self):
        out = subprocess.run(["sh", os.path.join(PKG, "09_kiri_recovery")], capture_output=True,
                             text=True, check=True).stdout
        self.assertIn('if [ -f "${prefix}/kiri-recovery.cfg" ]; then', out)
        self.assertIn('source "${prefix}/kiri-recovery.cfg"', out)

    def test_generator(self):
        g = read("kiri-update-safe-generator")
        self.assertIn('"$w" = "kiri.safe=1"', g)
        self.assertIn('ln -sf /dev/null "$early/systemd-remount-fs.service"', g)

    def test_hook(self):
        h = read("zz-kiri-update-record.hook")
        self.assertIn("When = PostTransaction", h)
        self.assertIn("Exec = /usr/lib/kiri-update/kiri-update-mark-stale", h)


class TestPkgbuild(unittest.TestCase):
    def test_check_requires_gui_tests(self):
        # HANDOFF 3d: without this the Qt tests would be skipped silently.
        body = read("PKGBUILD").split("check() {", 1)[1].split("\n}", 1)[0]
        self.assertIn("KIRI_REQUIRE_GUI_TESTS=1", body)
        self.assertIn("KIRI_REQUIRE_GRUB_SCRIPT_CHECK=1", body)


class TestMarkStale(RootTest):
    def test_creates_marker_without_lock(self):
        d = os.path.join(self.tmp, "fake-state")
        os.makedirs(d)
        script = read("kiri-update-mark-stale").replace("d=/var/lib/kiri-update", "d=" + d)
        r = subprocess.run(["sh", "-c", script], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(d, "plan.stale")))
        self.assertEqual([x for x in os.listdir(d) if x.startswith(".")], [])
        r = subprocess.run(["sh", "-c", script.replace("d=" + d, "d=" + d + "/missing")])
        self.assertEqual(r.returncode, 0)


class TestImports(unittest.TestCase):
    def test_every_module_imports(self):
        import importlib
        names = sorted(f[:-3] for f in os.listdir(PKG) if f.endswith(".py") and f != "__init__.py")
        self.assertGreaterEqual(len(names), 30)
        for n in names:
            importlib.import_module("kiri_update." + n)


class TestSmallHelpers(RootTest):
    def test_conflicts_conf(self):
        repos, ip, ig = conflicts.repos_and_ignores(
            "[options]\nIgnorePkg = a b # c\nIgnoreGroup=g\n#IgnorePkg = z\n"
            "[core]\nInclude = x\n[extra]\n[kiri]\n")
        self.assertEqual((repos, ip, ig), (["core", "extra", "kiri"], ["a", "b"], ["g"]))
        self.assertEqual(conflicts.classify("could not satisfy dependencies"), "blocking")
        self.assertEqual(conflicts.classify("conflicting dependencies"), "blocking")
        self.assertEqual(conflicts.classify("unable to lock database"), "unknown")

    def test_i18n(self):
        self.write(P.LOCALE_CONF, 'LANG="en_NZ.UTF-8"\nLC_TIME=en_GB.UTF-8\n')
        self.assertEqual(i18n.system_language(), "en_NZ.UTF-8")
        self.assertEqual(i18n.inhibit_why(), "Installing updates. Do not switch off the computer.")


if __name__ == "__main__":
    unittest.main()
