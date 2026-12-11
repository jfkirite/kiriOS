"""Validators: hosts, avahi results, the G writer, update.conf keys, helper and
kiri-update-admin arguments (design §5, §6, §9)."""

import os
import unittest

from kutest import RootTest
from kiri_update import admin, config, helper, lan
from kiri_update.codes import KiriError
from kiri_update.paths import P

U = "0f1e2d3c-4b5a-4968-8776-a5b4c3d2e1f0"

PACMAN_CONF = """\
[options]
HoldPkg     = pacman glibc
Architecture = auto
#ParallelDownloads = 5
SigLevel    = Required DatabaseOptional
DownloadUser = alpm

[core]
Include = /etc/pacman.d/mirrorlist

[extra]
Include = /etc/pacman.d/mirrorlist

[multilib]
Include = /etc/pacman.d/mirrorlist
"""


class TestHosts(unittest.TestCase):
    def test_bad(self):
        for bad in ("host\n", "h:0", "1.2.3.4:99999", "", "a b", "host:", "-x", ".x", "a..b",
                    "h:123456", "XferCommand=/bin/sh", "x" * 254, "h:\n1", "ho st:80", "h\t"):
            with self.assertRaises(KiriError, msg=repr(bad)):
                lan.validate_address(bad)

    def test_good(self):
        for good in ("cache.office.local", "192.168.1.5", "10.0.0.2:9130", "h:65535", "h:1"):
            self.assertEqual(lan.validate_address(good), good)
        self.assertEqual(lan.split_address("10.0.0.2"), ("10.0.0.2", 9129))


class TestAvahi(unittest.TestCase):
    OUT = ("+;eth0;IPv4;office\\032cache;_kiri-cache._tcp;local\n"
           "=;eth0;IPv4;office\\032cache;_kiri-cache._tcp;local;srv.local;192.168.1.5;9129;"
           "\"uplink=unlimited\"\n"
           "=;eth0;IPv6;office\\032cache;_kiri-cache._tcp;local;srv.local;fe80::1;9129;\n"
           "=;eth0;IPv4;evil;_kiri-cache._tcp;local;e.local;192.168.1.999;9129;\n"
           "=;eth0;IPv4;evil2;_kiri-cache._tcp;local;e.local;192.168.1.6;0;\n"
           "=;eth0;IPv4;evil3;_kiri-cache._tcp;local;e.local;192.168.1.7;99999;\n"
           "=;eth0;IPv4;evil4;_kiri-cache._tcp;local;e.local;host\n;9129;\n"
           "=;eth0;IPv4;plain;_kiri-cache._tcp;local;p.local;192.168.1.8;9129;\n")

    def test_parse(self):
        e = lan.parse_avahi(self.OUT)
        self.assertEqual([x["address"] for x in e], ["192.168.1.5", "192.168.1.8"])
        self.assertEqual(e[0]["name"], "office cache")
        self.assertTrue(e[0]["uplink_unlimited"])
        self.assertFalse(e[1]["uplink_unlimited"])

    def test_pinning(self):
        e = lan.parse_avahi(self.OUT)
        first, pin, other = lan.choose(e, "")
        self.assertEqual(first["address"], "192.168.1.5")
        self.assertEqual(pin, "office cache@192.168.1.5:9129")
        self.assertEqual(lan.choose(e, pin)[0]["address"], "192.168.1.5")
        self.assertEqual(lan.choose(e[1:], pin), (None, None, True))     # a different server
        self.assertEqual(lan.choose([], pin), (None, None, False))
        self.assertEqual(config.validate("lan.pinned", pin), pin)


class TestRuntimeConf(unittest.TestCase):
    def test_with_cache(self):
        g = lan.render_conf(PACMAN_CONF, "192.168.1.5", 9129, 2)
        self.assertIn("[core]\nCacheServer = http://192.168.1.5:9129/repo/archlinux/$repo/os/$arch",
                      g)
        self.assertIn("[multilib]\nCacheServer = http://192.168.1.5:9129/repo/archlinux/$repo/os/$arch",
                      g)
        self.assertNotIn("repo/kiri", g)
        self.assertEqual(g.count("CacheServer"), 3)
        self.assertEqual(g.count("ParallelDownloads = 2"), 1)
        self.assertNotIn("#ParallelDownloads", g)
        self.assertIn("SigLevel    = Required DatabaseOptional\n", g)

    def test_without_cache(self):
        g = lan.render_conf(PACMAN_CONF, None, 9129, 3)
        self.assertNotIn("CacheServer", g)
        self.assertIn("ParallelDownloads = 3", g)

    def test_refuses_injection(self):
        for host in ("h\nXferCommand = /bin/sh", "h x", "h\t", "h\x00", "a;b"):
            with self.assertRaises(KiriError, msg=repr(host)):
                lan.render_conf(PACMAN_CONF, host, 9129, 3)
        for port in (0, 70000):
            with self.assertRaises(KiriError):
                lan.render_conf(PACMAN_CONF, "h", port, 3)
        with self.assertRaises(KiriError):
            lan.render_conf(PACMAN_CONF, None, 9129, 0)


class TestConfig(RootTest):
    def test_defaults_and_bad_values(self):
        self.write(P.CONF, "[install]\nbattery_min_percent = 20\n[check]\nschedule = hourly\n"
                           "[download]\nparallel = 3\n")
        c = config.load()
        self.assertEqual(c.battery_min, 50)          # bad value -> default, floor 50
        self.assertEqual(c.get("check.schedule"), "weekly")
        self.assertEqual(c.getint("download.parallel"), 3)

    def test_validate(self):
        ok = {("check.schedule", "daily"): "daily", ("install.battery_min_percent", "80"): "80",
              ("flatpak.include_in_updates", "No"): "false", ("download.parallel", "1"): "1",
              ("news.feed", "https://archlinux.org/feeds/news/"): "https://archlinux.org/feeds/news/",
              ("lan.mode", "off"): "off"}
        for (k, v), want in ok.items():
            self.assertEqual(config.validate(k, v), want)
        bad = [("install.battery_min_percent", "49"), ("install.battery_min_percent", "101"),
               ("download.parallel", "0"), ("check.schedule", "hourly"),
               ("news.feed", "http://archlinux.org/feeds/news/"),
               ("news.feed", "https://x/\nXferCommand"), ("lan.mode", "on"),
               ("check.remind_after_days", "-1"), ("nope.key", "1"), ("check.schedule", "weekly\n")]
        for k, v in bad:
            with self.assertRaises(KiriError, msg=(k, v)):
                config.validate(k, v)

    def test_set_value_keeps_comments(self):
        self.write(P.CONF, "# top comment\n[check]\n# how often\nschedule = weekly\n\n[lan]\nmode = auto\n")
        config.set_value("check.schedule", "daily")
        config.set_value("download.parallel", "1")
        with open(P.CONF) as f:
            text = f.read()
        self.assertIn("# top comment", text)
        self.assertIn("# how often\nschedule = daily", text)
        self.assertIn("[download]\nparallel = 1", text)
        self.assertEqual(config.load().get("check.schedule"), "daily")
        with self.assertRaises(KiriError):
            config.set_value("check.not_a_key", "1")


class TestAdminArgs(unittest.TestCase):
    def bad(self, *argv):
        with self.assertRaises(KiriError, msg=argv):
            admin.validate(list(argv))

    def test_undo(self):
        self.assertEqual(admin.validate(["undo", "12"]), ("undo", [12]))
        for n in ("x", "-1", "0", "1234567", "1 2", "12\n", ""):
            self.bad("undo", n)
        self.bad("undo")
        self.bad("undo", "1", "2")

    def test_set(self):
        self.assertEqual(admin.validate(["set", "check.schedule", "daily"]),
                         ("set", ["check.schedule", "daily"]))
        self.bad("set", "news.feed", "https://evil.example/")           # protected key
        self.bad("set", "install.nonadmin_can_install", "true")         # protected key
        self.bad("set", "lan.pinned", "x@1.2.3.4:1")                    # internal key
        self.bad("set", "install.battery_min_percent", "10")
        self.assertEqual(admin.validate(["set-protected", "install.nonadmin_can_install", "yes"]),
                         ("set-protected", ["install.nonadmin_can_install", "true"]))
        self.bad("set-protected", "check.schedule", "daily")
        self.bad("set-protected", "news.feed", "ftp://x/")

    def test_lan_and_cache_server(self):
        self.assertEqual(admin.validate(["lan-cache", "address", "10.0.0.2:9130"])[1],
                         ["address", "10.0.0.2:9130"])
        self.bad("lan-cache", "address", "h:0")
        self.bad("lan-cache", "address")
        self.bad("lan-cache", "sometimes")
        self.assertEqual(admin.validate(["cache-server", "on", U.upper()])[1], ["on", U, "limited"])
        self.assertEqual(admin.validate(["cache-server", "on", U, "unlimited"])[1][2], "unlimited")
        self.bad("cache-server", "on", "not-a-uuid")
        self.bad("cache-server", "maybe", U)
        self.bad("cache-server", "on", U, "free")

    def test_others(self):
        self.assertEqual(admin.validate(["rank-mirrors"]), ("rank-mirrors", []))
        self.bad("rank-mirrors", "--sort", "rate")
        self.assertEqual(admin.validate(["free-space", "backups"])[1], ["backups"])
        self.bad("free-space", "everything")
        self.bad("usb-import")
        self.bad("usb-import", "/a", "/b")
        self.assertEqual(admin.validate(["set-connection-cost", U, "metered"])[1], [U, "metered"])
        self.bad("set-connection-cost", U, "free")
        self.bad("set-connection-cost", "x", "metered")
        self.bad("shell")
        self.bad()

    def test_caller_needs_pkexec(self):
        old = os.environ.pop("PKEXEC_UID", None)
        try:
            with self.assertRaises(KiriError):
                admin.caller_name()
            os.environ["PKEXEC_UID"] = "abc"
            with self.assertRaises(KiriError):
                admin.caller_name()
        finally:
            os.environ.pop("PKEXEC_UID", None)
            if old is not None:
                os.environ["PKEXEC_UID"] = old


class TestHelperArgs(RootTest):
    def test_good(self):
        self.assertEqual(helper.parse_args(["check"])[1]["instance"], None)
        self.assertEqual(helper.parse_args(["check", "--instance=metered"])[1]["instance"], "metered")
        self.assertTrue(helper.parse_args(["check", "--auto"])[1]["auto"])
        self.assertEqual(helper.parse_args(["install", "--instance=unprotected"])[1]["instance"],
                         "unprotected")
        self.assertFalse(helper.parse_args(["download", "--apps-only"])[1]["system"])
        # download@system / @metered-system: the window's "App updates" box unticked.
        o = helper.parse_args(["download", "--instance=system"])[1]
        self.assertEqual((o["instance"], o["system"], o["apps"]), (None, True, False))
        o = helper.parse_args(["download", "--instance=metered-system"])[1]
        self.assertEqual((o["instance"], o["system"], o["apps"]), ("metered", True, False))
        o = helper.parse_args(["download", "--instance=metered"])[1]
        self.assertEqual((o["instance"], o["apps"]), ("metered", True))
        self.assertEqual(helper.parse_args(["apps", "--instance=metered"])[1]["instance"], "metered")
        self.assertEqual(helper.parse_args(["finish", "20261209T101400Z-ab12cd"])[1]["id"],
                         "20261209T101400Z-ab12cd")

    def test_bad(self):
        for argv in ([], ["rm"], ["check", "--instance=unprotected"], ["install", "--instance=metered"],
                     ["download", "--instance=foo"], ["restore", "5"], ["boot", "--auto"],
                     ["finish"], ["finish", "a/b"], ["finish", "x", "y"], ["install", "--auto"],
                     ["apps", "--instance=system"], ["download", "--instance=unprotected"],
                     ["apps", "--instance=metered-system"], ["check", "--instance="]):
            with self.assertRaises(KiriError, msg=argv):
                helper.parse_args(argv)

    @unittest.skipIf(os.geteuid() == 0, "running as root")
    def test_main_refuses_non_root(self):
        self.assertEqual(helper.main(["check"]), 4)
        self.assertEqual(admin.main(["rank-mirrors"]), 4)


if __name__ == "__main__":
    unittest.main()
