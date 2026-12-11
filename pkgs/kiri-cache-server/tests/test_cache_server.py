"""Unit tests for kiri-cache-server (docs/PHASE6-DESIGN.md §2.3, §6)."""

import importlib.machinery
import importlib.util
import json
import os
import re
import stat
import tempfile
import textwrap
import time
import unittest
import xml.etree.ElementTree as ET

SRC = os.environ.get("KIRI_CACHE_SERVER_SRC") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    loader = importlib.machinery.SourceFileLoader("kcs", os.path.join(SRC, "kiri-cache-server"))
    spec = importlib.util.spec_from_loader("kcs", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


K = load()


def read(name):
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return f.read()


class Mirrors(unittest.TestCase):
    ARCH = textwrap.dedent("""\
        ## New Zealand
        Server = https://mirror.fsmg.org.nz/archlinux/$repo/os/$arch
        #Server = https://commented.example/$repo/os/$arch
        Server = https://nz.arch.niranjan.co/$repo/os/$arch   # trailing comment
        Server=https://mirror.aarnet.edu.au/pub/archlinux/$repo/os/$arch
        Server = https://mirror.fsmg.org.nz/archlinux/$repo/os/$arch
        Server = file:///srv/repo/$repo/os/$arch
        Server = http://127.0.0.1:9129/repo/archlinux/$repo/os/$arch
        Server = http://localhost:9129/repo/archlinux/$repo/os/$arch
        Server = http://10.0.2.2:9129/repo/d1/$repo/os/$arch
        Server = https://no-suffix.example/archlinux
        Server = https://x.example/$arch/$repo/os/$arch
        """)

    def test_arch_bases(self):
        self.assertEqual(K.arch_bases(self.ARCH), [
            "https://mirror.fsmg.org.nz/archlinux",
            "https://nz.arch.niranjan.co",
            "https://mirror.aarnet.edu.au/pub/archlinux",
            "http://10.0.2.2:9129/repo/d1",     # another PC's cache: no loop, kept
        ])

    def test_kiri_bases(self):
        text = textwrap.dedent("""\
            # kiriOS [kiri] repository mirrorlist
            Server = http://127.0.0.1:8080
            Server = https://example.org/releases/download/kiri/
            Server = http://127.0.0.1:9129/repo/kiri
            Server = file:///srv/kiri
            Server = https://example.org/$repo/os/$arch
            Server = https://example.org/kiri?x=1
            """)
        self.assertEqual(K.kiri_bases(text), [
            "http://127.0.0.1:8080", "https://example.org/releases/download/kiri"])

    def test_no_injection(self):
        # A line with spaces after the URL is not a Server line at all, and a
        # control character never reaches the generated file.
        self.assertEqual(K.kiri_bases("Server = http://a.example/x XferCommand=/bin/sh\n"), [])
        self.assertIsNone(K._clean_base("http://a.example/\x1bx"))

    def test_pacoloco_format(self):
        out = K.pacoloco_mirrorlist(["http://10.0.2.2:8090/kiri"], "kiri")
        servers = [l for l in out.splitlines() if not l.startswith("#")]
        # pacoloco strips "$repo/os/$arch" and appends "/<path>" itself.
        self.assertEqual(servers, ["Server = http://10.0.2.2:8090/kiri$repo/os/$arch"])
        self.assertTrue(out.endswith("\n"))

    def test_shipped_pacific_list_if_present(self):
        p = os.path.join(SRC, "..", "kiri-pacific-defaults", "arch-mirrorlist-pacific")
        if not os.path.exists(p):
            self.skipTest("kiri-pacific-defaults not next to this package")
        with open(p) as f:
            bases = K.arch_bases(f.read())
        self.assertGreaterEqual(len(bases), 10)
        self.assertTrue(all(b.startswith("https://") for b in bases))


class Firewall(unittest.TestCase):
    def test_subnets(self):
        got = K.subnets_from_addresses([
            "192.168.1.5/24", "192.168.1.9/24", "10.0.0.7/8", "100.64.1.2/32",
            "169.254.3.3/16", "127.0.0.1/8", "1.2.3.4/4", "bad", "", "fe80::1/64"])
        self.assertEqual(got, ["10.0.0.0/8", "192.168.1.0/24"])

    def test_rule_text(self):
        self.assertEqual(K.rich_rule("192.168.1.0/24"),
                         'rule family="ipv4" source address="192.168.1.0/24" service name="kiri-cache" accept')

    def test_diff(self):
        cur = [K.rich_rule("10.1.0.0/16"), K.rich_rule("192.168.1.0/24"),
               'rule family="ipv4" source address="10.9.9.0/24" service name="ssh" accept']
        add, rm = K.rule_diff(["192.168.1.0/24", "172.16.4.0/22"], cur)
        self.assertEqual(add, [K.rich_rule("172.16.4.0/22")])
        self.assertEqual(rm, [K.rich_rule("10.1.0.0/16")])     # someone else's ssh rule stays
        add, rm = K.rule_diff([], cur)
        self.assertEqual(add, [])
        self.assertEqual(sorted(rm), sorted([K.rich_rule("10.1.0.0/16"), K.rich_rule("192.168.1.0/24")]))

    def test_nmcli_split(self):
        self.assertEqual(K._nmcli_split(r"a\:b:c"), ["a:b", "c"])


class Metered(unittest.TestCase):
    def test_table(self):
        cases = [
            (1, None, False), (1, "unlimited", False),
            (2, None, True), (2, "metered", True),          # explicit NM wins
            (3, None, False), (3, "unlimited", True),
            (4, None, True), (4, "metered", False), (0, None, True), (None, None, True),
        ]
        for nm, saved, want in cases:
            self.assertEqual(K.server_should_run(nm, saved), want, (nm, saved))

    def test_saved_answer(self):
        u = "0f3c1b2a-1111-2222-3333-444455556666"
        text = json.dumps({u: {"cost": "metered", "name": "x"}, "bad": {"cost": "free"}})
        self.assertEqual(K.saved_answer(u, text), "metered")
        self.assertIsNone(K.saved_answer("bad", text))
        self.assertIsNone(K.saved_answer(u, "{broken"))
        self.assertIsNone(K.saved_answer(None, text))


class Usage(unittest.TestCase):
    LINES = [
        "downloader.go:151: downloading https://mirror.fsmg.org.nz/archlinux//core/os/x86_64/core.db",
        "pacoloco.go:241: serving cached file for archlinux/core/os/x86_64/core.db->/var/cache/pacoloco/pkgs/archlinux/core.db",
        "downloader.go:151: downloading https://m.example/extra/os/x86_64/alsa-card-profiles-1:1.6.12-1-x86_64.pkg.tar.zst",
        "downloader.go:151: downloading https://m.example/extra/os/x86_64/gtk%2B3-1-1-x86_64.pkg.tar.zst",
        "2026/12/09 01:38:56 downloading http://k.example/kiri/kiri-meta-1-1-any.pkg.tar.zst",
        "error getting urls from mirrorlist: x",
    ]

    def test_names(self):
        self.assertEqual(K.downloaded_names(self.LINES), [
            "core.db", "alsa-card-profiles-1:1.6.12-1-x86_64.pkg.tar.zst",
            "gtk+3-1-1-x86_64.pkg.tar.zst", "kiri-meta-1-1-any.pkg.tar.zst"])

    def test_estimate(self):
        with tempfile.TemporaryDirectory() as d:
            for repo, name, size in (("archlinux", "core.db", 1000),
                                     ("archlinux", "alsa-card-profiles-1:1.6.12-1-x86_64.pkg.tar.zst", 5000),
                                     ("kiri", "kiri-meta-1-1-any.pkg.tar.zst", 300)):
                os.makedirs(os.path.join(d, "pkgs", repo), exist_ok=True)
                with open(os.path.join(d, "pkgs", repo, name), "wb") as f:
                    f.write(b"x" * size)
                # pacoloco sets the upstream Last-Modified as mtime: must not matter
                os.utime(os.path.join(d, "pkgs", repo, name), (0, 0))
            idx = K.cache_index(d)
            names = K.downloaded_names(self.LINES)
            self.assertEqual(K.estimate(names, idx, time.time() - 3600), (4, 6300))
            # Revalidations of core.db (one per client check) count once; a package
            # downloaded twice (purged, fetched again) counts twice.
            many = ["core.db"] * 50 + ["kiri-meta-1-1-any.pkg.tar.zst"] * 2
            self.assertEqual(K.estimate(many, idx, time.time() - 3600), (3, 1600))
            # Files written before this month (ctime) don't count; the lines still do.
            self.assertEqual(K.estimate(names, idx, time.time() + 3600), (4, 0))
            self.assertEqual(sum(v[0] for v in idx.values()), 6300)
        self.assertEqual(K.cache_index("/nonexistent/x"), {})

    def test_month_start(self):
        import datetime as dt
        now = dt.datetime(2026, 12, 9, 15, 30, tzinfo=dt.timezone(dt.timedelta(hours=-10)))
        self.assertEqual(K.month_start(now).isoformat(), "2026-12-01T00:00:00-10:00")


class StubbedCommands(unittest.TestCase):
    """cmd_firewall / cmd_dispatch with fake nmcli, firewall-cmd, systemctl, busctl."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        self.log = os.path.join(self.tmp.name, "calls.log")
        os.makedirs(self.bin)
        self.old_path = os.environ["PATH"]
        os.environ["PATH"] = self.bin + ":" + self.old_path
        self.stub("nmcli", r'''
case "$*" in
  "-t -f UUID,DEVICE connection show --active") printf '%s\n' "aaaaaaaa-1111-2222-3333-444444444444:enp1s0" "bbbbbbbb-1111-2222-3333-444444444444:wlan0" ;;
  "-g connection.zone connection show aaaaaaaa-1111-2222-3333-444444444444") echo kiri-office ;;
  "-g connection.zone connection show bbbbbbbb-1111-2222-3333-444444444444") echo "" ;;
  "-g IP4.ADDRESS device show enp1s0") echo "192.168.5.20/24 | 192.168.5.21/24" ;;
  *) echo "unexpected nmcli $*" >&2; exit 9 ;;
esac''')
        self.stub("firewall-cmd", r'''
case "$1" in
  --state) echo "${STUB_FW:-running}" ;;
  --get-zones) echo "block dmz kiri kiri-office public" ;;
  --zone=kiri-office)
    case "$2" in
      --list-rich-rules) echo 'rule family="ipv4" source address="10.1.0.0/16" service name="kiri-cache" accept' ;;
      *) ;;
    esac ;;
esac''')
        self.stub("systemctl", r'''
case "$1" in
  is-enabled) echo "${STUB_ENABLED:-enabled}" ;;
  is-active) echo "${STUB_ACTIVE:-inactive}" ;;
esac''')
        self.stub("busctl", r'''
case "$*" in
  *" Metered") echo "{\"type\":\"u\",\"data\":${STUB_METERED:-4}}" ;;
  *" PrimaryConnection") echo '{"type":"o","data":"/org/freedesktop/NetworkManager/ActiveConnection/1"}' ;;
  *" Uuid") echo '{"type":"s","data":"aaaaaaaa-1111-2222-3333-444444444444"}' ;;
esac''')
        self.old_conn = K.CONNECTIONS
        K.CONNECTIONS = os.path.join(self.tmp.name, "connections.json")
        self.old_office, self.old_run = K.OFFICE_CONN, K.RUN_DIR
        K.OFFICE_CONN = os.path.join(self.tmp.name, "connection")
        K.RUN_DIR = os.path.join(self.tmp.name, "run")
        with open(K.OFFICE_CONN, "w") as f:
            f.write("aaaaaaaa-1111-2222-3333-444444444444\n")

    def tearDown(self):
        os.environ["PATH"] = self.old_path
        for k in ("STUB_ENABLED", "STUB_ACTIVE", "STUB_METERED", "STUB_FW"):
            os.environ.pop(k, None)
        K.CONNECTIONS = self.old_conn
        K.OFFICE_CONN, K.RUN_DIR = self.old_office, self.old_run
        self.tmp.cleanup()

    def stub(self, name, body):
        p = os.path.join(self.bin, name)
        with open(p, "w") as f:
            f.write('#!/bin/sh\necho "%s $*" >> "%s"\n%s\n' % (name, self.log, body))
        os.chmod(p, 0o755)

    def calls(self, prefix):
        try:
            with open(self.log) as f:
                return [l.rstrip("\n") for l in f if l.startswith(prefix)]
        except OSError:
            return []

    def test_firewall_sync(self):
        K.cmd_firewall()
        changes = [c for c in self.calls("firewall-cmd --zone=kiri-office --")
                   if "list-rich-rules" not in c]
        self.assertEqual(changes, [
            'firewall-cmd --zone=kiri-office --remove-rich-rule=' + K.rich_rule("10.1.0.0/16"),
            'firewall-cmd --zone=kiri-office --add-rich-rule=' + K.rich_rule("192.168.5.0/24"),
        ])
        self.assertEqual(self.calls("firewall-cmd --reload"), [])
        self.assertEqual(self.calls("firewall-cmd --permanent"), [])

    def test_firewall_only_for_the_chosen_connection(self):
        # A is still in the kiri-office zone and active, but the admin chose B
        # (on A, then on B): A's subnet must not get the port.
        with open(K.OFFICE_CONN, "w") as f:
            f.write("bbbbbbbb-1111-2222-3333-444444444444\n")
        K.cmd_firewall()
        self.assertEqual(self.calls("firewall-cmd --zone=kiri-office --add-rich-rule"), [])
        os.unlink(K.OFFICE_CONN)
        self.assertEqual(K.office_addresses(), [])
        self.assertIsNone(K.chosen_connection("nonsense"))

    def test_no_firewall_no_cache(self):
        os.environ.update(STUB_FW="not running")
        self.assertEqual(K.cmd_check_firewall(), 3)
        self.assertEqual(K.cmd_firewall(), 3)
        self.assertEqual(K.cmd_firewall(close=True), 0)
        os.environ.update(STUB_FW="running")
        self.assertEqual(K.cmd_check_firewall(), 0)
        # running while firewalld stops (hourly / dispatcher): pacoloco is stopped
        os.environ.update(STUB_FW="not running", STUB_ACTIVE="active", STUB_METERED="2")
        K.cmd_dispatch("-", "hourly")
        self.assertEqual(self.calls("systemctl stop"), ["systemctl stop --no-block pacoloco.service"])

    def test_hourly_rechecks_metered(self):
        os.environ.update(STUB_ACTIVE="active", STUB_METERED="1")
        old = K.USAGE, K.STATE_DIR
        K.STATE_DIR = os.path.join(self.tmp.name, "lib")
        K.USAGE = os.path.join(K.STATE_DIR, "usage.json")
        self.stub("journalctl", "true")
        try:
            K.main(["hourly"]) if os.geteuid() == 0 else (K.cmd_dispatch("-", "hourly"),
                                                         K.cmd_usage(write=True))
        finally:
            K.USAGE, K.STATE_DIR = old
        self.assertEqual(self.calls("systemctl stop"), ["systemctl stop --no-block pacoloco.service"])

    def test_mirrors_changed(self):
        os.environ.update(STUB_ACTIVE="active")
        K.cmd_mirrors()
        K.cmd_mirrors_changed()
        self.assertEqual(self.calls("systemctl try-restart"), [])
        with open(os.path.join(K.RUN_DIR, "arch-mirrorlist"), "w") as f:
            f.write("# old\n")
        K.cmd_mirrors_changed()
        self.assertEqual(self.calls("systemctl try-restart"),
                         ["systemctl try-restart --no-block pacoloco.service"])
        os.environ.update(STUB_ACTIVE="inactive")
        K.cmd_mirrors_changed()
        self.assertEqual(len(self.calls("systemctl try-restart")), 1)

    def test_atomic_write_does_not_follow_links(self):
        d = os.path.join(self.tmp.name, "w")
        os.makedirs(d)
        victim = os.path.join(self.tmp.name, "victim")
        with open(victim, "w") as f:
            f.write("secret")
        os.chmod(victim, 0o600)
        os.symlink(victim, os.path.join(d, ".list.tmp"))      # planted by another user
        K.atomic_write(os.path.join(d, "list"), "data\n")
        with open(victim) as f:
            self.assertEqual(f.read(), "secret")
        self.assertEqual(stat.S_IMODE(os.stat(victim).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(d, "list")).st_mode), 0o644)
        os.symlink(victim, os.path.join(self.tmp.name, "dirlink"))
        with self.assertRaises(OSError):
            K.atomic_write(os.path.join(self.tmp.name, "dirlink", "x"), "y")

    def test_firewall_close(self):
        K.cmd_firewall(close=True)
        changes = [c for c in self.calls("firewall-cmd --zone=kiri-office --")
                   if "list-rich-rules" not in c]
        self.assertEqual(changes, ['firewall-cmd --zone=kiri-office --remove-rich-rule=' + K.rich_rule("10.1.0.0/16")])
        self.assertEqual(self.calls("nmcli"), [])

    def test_dispatch_metered_stops(self):
        os.environ.update(STUB_ACTIVE="active", STUB_METERED="1")
        K.cmd_dispatch("wlan0", "up")
        self.assertEqual(self.calls("systemctl stop"), ["systemctl stop --no-block pacoloco.service"])
        self.assertEqual(self.calls("systemctl start"), [])

    def test_dispatch_saved_metered_stops(self):
        with open(K.CONNECTIONS, "w") as f:
            json.dump({"aaaaaaaa-1111-2222-3333-444444444444": {"cost": "metered"}}, f)
        os.environ.update(STUB_ACTIVE="active", STUB_METERED="4")
        K.cmd_dispatch("enp1s0", "up")
        self.assertEqual(self.calls("systemctl stop"), ["systemctl stop --no-block pacoloco.service"])

    def test_dispatch_unmetered_starts(self):
        os.environ.update(STUB_ACTIVE="inactive", STUB_METERED="2")
        K.cmd_dispatch("enp1s0", "up")
        self.assertEqual(self.calls("systemctl start"), ["systemctl start --no-block pacoloco.service"])

    def test_dispatch_off_does_nothing(self):
        os.environ.update(STUB_ENABLED="disabled", STUB_ACTIVE="inactive", STUB_METERED="2")
        K.cmd_dispatch("enp1s0", "up")
        self.assertEqual(self.calls("systemctl start"), [])
        self.assertEqual(self.calls("systemctl stop"), [])
        self.assertEqual(self.calls("busctl"), [])
        self.assertNotIn("--add-rich-rule", " ".join(self.calls("firewall-cmd")))


class ShippedFiles(unittest.TestCase):
    def test_pacoloco_yaml(self):
        y = read("pacoloco.yaml")
        keys = [l.split(":", 1)[0] for l in y.splitlines() if re.match(r"[a-z_]+:", l)]
        self.assertIn("cache_dir", keys)
        self.assertNotIn("cache_prefix", keys)          # silently ignored by pacoloco 1.9
        self.assertNotIn("prefetch", keys)              # prefetch stays off (§14 Q4)
        self.assertNotRegex(y, r"(?m)^\s*prefetch\s*:")
        self.assertRegex(y, r"(?m)^port: 9129$")
        self.assertRegex(y, r"(?m)^purge_files_after: 5184000$")
        self.assertEqual(5184000, 60 * 24 * 3600)
        self.assertEqual(K.cache_dir_from_conf(y), "/var/cache/pacoloco")
        self.assertRegex(y, r"(?m)^  archlinux:\n(?:\s*#.*\n)*    mirrorlist: /run/kiri-cache-server/arch-mirrorlist$")
        self.assertNotRegex(y, r"(?m)^  kiri:")      # no [kiri] on installed systems
        self.assertNotIn("\t", y)

    def test_dropin(self):
        lines = [l.strip() for l in read("50-kiri.conf").splitlines()]
        # root writes the lists into a root-owned dir (tmpfiles), never pacoloco's
        self.assertFalse([l for l in lines if l.startswith("RuntimeDirectory")])
        self.assertIn("d /run/kiri-cache-server 0755 root root -",
                      read("kiri-cache-server-tmpfiles.conf").splitlines())
        pre = [l for l in lines if l.startswith("ExecStartPre=")]
        self.assertEqual(pre[0], "ExecStartPre=+/usr/lib/kiri-cache-server/kiri-cache-server "
                                 "check-firewall")
        self.assertIn("kiri-cache-server-mirrors.path", " ".join(lines))
        p = read("kiri-cache-server-mirrors.path")
        self.assertIn("PathChanged=/etc/pacman.d/mirrorlist", p)
        self.assertNotIn("kiri-mirrorlist", p)
        self.assertIn("mirrors-changed", read("kiri-cache-server-mirrors.service"))
        i = lines.index("ExecStart=")
        self.assertEqual(lines[i + 1], "ExecStart=/usr/bin/pacoloco -config /etc/kiri/pacoloco.yaml")
        self.assertIn("ConditionPathExists=!/run/archiso", lines)
        self.assertLess(lines.index("[Unit]"), lines.index("ConditionPathExists=!/run/archiso"))
        self.assertLess(lines.index("[Service]"), i)
        # root helpers must use '+' (pacoloco itself runs as User=pacoloco)
        for l in lines:
            if l.startswith(("ExecStartPre=", "ExecStartPost=", "ExecStopPost=")):
                self.assertTrue(l.split("=", 1)[1].startswith("+/usr/lib/kiri-cache-server/"), l)

    def test_preset_off(self):
        self.assertIn("disable pacoloco.service",
                      [l.strip() for l in read("50-kiri-cache-server.preset").splitlines()])

    def test_avahi_and_admin_regex(self):
        text = read("kiri-cache.service")
        root = ET.fromstring(text.split("?>", 1)[1].split(">", 1)[1])   # skip decl + DOCTYPE
        svc = root.find("service")
        self.assertEqual(svc.get("protocol"), "ipv4")      # clients read IPv4 results only
        self.assertEqual(svc.findtext("type"), "_kiri-cache._tcp")
        self.assertEqual(int(svc.findtext("port")), K.PORT)
        # kiri-update admin.py removes the uplink TXT record with exactly this regex
        stripped, n = re.subn(r"\s*<txt-record>uplink=unlimited</txt-record>", "", text)
        self.assertEqual(n, 1)
        r2 = ET.fromstring(stripped.split("?>", 1)[1].split(">", 1)[1])
        self.assertIsNone(r2.find("service").find("txt-record"))

    def test_firewalld_files(self):
        s = ET.fromstring(read("kiri-cache.xml"))
        self.assertEqual([(p.get("protocol"), p.get("port")) for p in s.findall("port")], [("tcp", "9129")])
        z = ET.fromstring(read("kiri-office.xml"))
        names = [e.get("name") for e in z.findall("service")]
        self.assertNotIn("kiri-cache", names)              # only via the subnet rich rule
        self.assertNotIn("ssh", names)
        self.assertIsNone(z.find("source"))
        p = os.path.join(SRC, "..", "kiri-desktop-defaults", "kiri.xml")
        if os.path.exists(p):
            k = ET.parse(p).getroot()
            self.assertEqual(sorted(names), sorted(e.get("name") for e in k.findall("service")))

    def test_dispatcher_script(self):
        t = read("50-kiri-cache-server")
        self.assertTrue(t.startswith("#!/bin/sh\n"))
        self.assertIn("/run/archiso", t)
        self.assertNotIn("\r", t)
        self.assertNotIn("pre-down|", t)      # only sent to dispatcher.d/pre-down.d/


if __name__ == "__main__":
    unittest.main()
