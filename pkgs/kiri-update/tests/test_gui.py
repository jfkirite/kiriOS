"""The updater window, tray and their texts (design §3, §12 "every GUI page
rendered offscreen to PNG, in English and a fake locale").

* uitext: a message for every result code in codes.py, plural forms.
* uimodel: the page decision and the tray's attention rule (pure).
* uibackend: parsing busctl / pkexec output; units match polkit and the helper.
* Static rules: every translatable string is in po/kiri-update.pot, counts use
  ngettext, the GUI never runs pacman and never imports the root stages.
* Every page rendered with QT_QPA_PLATFORM=offscreen in English and in a fake
  locale ("pseudo": every translated string is wrapped in a marker, vowels get
  macrons, three plural forms), checking that no visible text was missed by
  gettext. PNGs go to $KIRI_GUI_PNG_DIR when set.
* Button flows against a FakeBackend: which unit or admin verb each action
  starts (the window never does root work any other way).

Needs python-pyqt6 (checkdepends). Without it the Qt tests are skipped, unless
KIRI_REQUIRE_GUI_TESTS=1 (check() sets it).
"""

import array
import ast
import datetime as _dt
import gettext
import io
import json
import os
import re
import struct
import time
import unittest
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["TZ"] = "Pacific/Rarotonga"
time.tzset()

from kutest import HERE, RootTest, fake_drive          # noqa: E402
from kiri_update import (codes, config, helper, state, uibackend, uimodel,  # noqa: E402
                         uitext, usb)
from kiri_update.paths import P                        # noqa: E402

PKG = os.path.dirname(HERE)
UI_FILES = ("uitext.py", "uimodel.py", "uitray.py", "uiwindow.py", "uimain.py", "uibackend.py")
POT_FILES = UI_FILES + ("i18n.py",)
MARK_L, MARK_R = "⟦", "⟧"

try:
    from PyQt6.QtCore import QLocale
    from PyQt6.QtWidgets import (QAbstractButton, QApplication, QLabel, QListWidget,
                                 QPushButton)
    HAVE_QT = True
except ImportError:                                   # pragma: no cover
    HAVE_QT = False
REQUIRE_QT = os.environ.get("KIRI_REQUIRE_GUI_TESTS") == "1"
need_qt = unittest.skipUnless(HAVE_QT or REQUIRE_QT, "python-pyqt6 is not installed")

NOW = _dt.datetime(2026, 12, 9, 20, 0, tzinfo=_dt.timezone.utc)


# ---- translatable strings in the sources --------------------------------------------------

def source_msgids(files=POT_FILES):
    """{msgid or (singular, plural)} found by the same keywords as xgettext."""
    out = set()
    for name in files:
        with open(os.path.join(PKG, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            args = node.args
            if node.func.id in ("_", "N_") and args and isinstance(args[0], ast.Constant) \
                    and isinstance(args[0].value, str):
                out.add(args[0].value)
            if node.func.id == "ngettext" and len(args) >= 2 and \
                    all(isinstance(a, ast.Constant) and isinstance(a.value, str)
                        for a in args[:2]):
                out.add((args[0].value, args[1].value))
    return out


def policy_msgids():
    root = ET.parse(os.path.join(PKG, "org.kirios.update.policy")).getroot()
    return {a.findtext(t) for a in root.findall("action") for t in ("description", "message")
            if a.findtext(t)}


def _unquote(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def pot_msgids(path):
    """Parse a .pot: {msgid or (msgid, msgid_plural)} (the header excluded)."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    entries, cur, key = [], {}, None
    for line in lines + [""]:
        if not line.strip():
            if cur:
                entries.append(cur)
            cur, key = {}, None
            continue
        if line.startswith("#"):
            continue
        m = re.match(r'(msgid_plural|msgid|msgstr(?:\[\d+\])?) "(.*)"$', line)
        if m:
            key = m.group(1)
            cur[key] = _unquote(m.group(2))
        elif line.startswith('"') and key:
            cur[key] += _unquote(line[1:-1])
    out = set()
    for e in entries:
        if not e.get("msgid"):
            continue
        out.add((e["msgid"], e["msgid_plural"]) if "msgid_plural" in e else e["msgid"])
    return out


# ---- a fake locale --------------------------------------------------------------------------

_MACRON = str.maketrans("aeiouAEIOU", "āēīōūĀĒĪŌŪ")


def pseudo(s, form=None):
    """Macrons on vowels outside {placeholders}, wrapped in a marker."""
    parts = re.split(r"(\{[a-z_]+\})", s)
    body = "".join(p if p.startswith("{") else p.translate(_MACRON) for p in parts)
    return MARK_L + (form + ":" if form else "") + body + MARK_R


def make_mo(catalog):
    """A GNU .mo file in memory (the format msgfmt writes)."""
    keys = sorted(catalog)
    ids = strs = b""
    offsets = []
    for k in keys:
        kb, vb = k.encode("utf-8"), catalog[k].encode("utf-8")
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b"\0"
        strs += vb + b"\0"
    n = len(keys)
    keystart = 7 * 4 + 16 * n
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    head = struct.pack("Iiiiiii", 0x950412de, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    return head + array.array("i", koffsets).tobytes() + \
        array.array("i", voffsets).tobytes() + ids + strs


def pseudo_translations():
    cat = {"": "Content-Type: text/plain; charset=UTF-8\n"
               "Plural-Forms: nplurals=3; plural=(n==1 ? 0 : n==2 ? 1 : 2);\n"}
    for m in source_msgids():
        if isinstance(m, tuple):
            cat[m[0] + "\0" + m[1]] = "\0".join(
                (pseudo(m[0], "1"), pseudo(m[1], "2"), pseudo(m[1], "n")))
        else:
            cat[m] = pseudo(m)
    return gettext.GNUTranslations(io.BytesIO(make_mo(cat)))


# ---- fixtures -----------------------------------------------------------------------------------

NET_OK = {"uuid": "0a1b2c3d-1111-2222-3333-444455556666", "name": "Office Wi-Fi",
          "cost": "unmetered", "nm_metered": 2, "connectivity": 4, "saved": None}
NET_METERED = {"uuid": "9f8e7d6c-1111-2222-3333-444455556666", "name": "Digicel 4G",
               "cost": "metered", "nm_metered": 1, "connectivity": 4, "saved": None}
NET_UNKNOWN = dict(NET_OK, uuid="5a5a5a5a-1111-2222-3333-444455556666", name="Wired connection 1",
                   cost="unknown", nm_metered=4)


def make_plan(count=37, downloaded=False, apps=True, held=False, blocked=False):
    pkgs = []
    for i in range(count):
        name = ("linux-lts" if i == 0 else "firefox" if i == 1 else "newlib" if i == 2
                else "pkg%02d" % i)
        pkgs.append({"name": name, "version": "2.0-1", "old_version": None if i == 2 else "1.0-1",
                     "new": i == 2, "size": 0 if downloaded else (63 * 10 ** 6 if i == 1
                                                                 else 10 ** 7),
                     "installed_size": 2 * 10 ** 7, "repo": "extra"})
    total = sum(p["size"] for p in pkgs)
    plan = {"created": "2026-12-09T09:00:00+00:00", "packages": pkgs, "count": count,
            "download_bytes": 0 if downloaded else total, "installed_bytes": 20 ** 7,
            "restart_needed": True, "kernel_in_plan": True, "removals": ["oldname"],
            "downloaded": downloaded,
            "hold": {"held": held, "reasons": [
                {"code": "news-unreviewed", "date": "2026-12-08", "title": "Plasma 6.9 needs "
                 "a manual step", "guid": "https://archlinux.org/news/x/"},
                {"code": "hold-system"}] if held else [], "remedies": []},
            "blocked": {"code": "needs-maintainer"} if blocked else None,
            "flatpak": None, "lan": {"mode": "auto", "cache": None}}
    if apps:
        plan["flatpak"] = {"ops": [
            {"ref": "app/org.libreoffice.LibreOffice/x86_64/stable", "type": "update",
             "download_size": 30 * 10 ** 6, "installed_size": 10 ** 8},
            {"ref": "runtime/org.kde.Platform/x86_64/6.8", "type": "update",
             "download_size": 8 * 10 ** 6, "installed_size": 10 ** 8}],
            "download_bytes": 38 * 10 ** 6, "installed_bytes": 2 * 10 ** 8, "upper_bound": True}
        if downloaded:
            plan["flatpak"]["pulled"] = "2026-12-09T09:30:00+00:00"
    return plan


BACKUPS = [{"pre": 41, "post": 42, "date": "2026-12-02 21:14:00"},
           {"pre": 38, "post": 39, "date": "2026-11-25 20:02:00"},
           {"pre": 35, "post": 36, "date": "2026-11-18 19:40:00"}]


def snapshot(**kw):
    s = {"live": False, "status": {"backups": BACKUPS}, "progress": {},
         "boot": {"mode": "normal"}, "plan": make_plan(), "plan_stale": False,
         "state": {"last_check": "2026-12-09T09:00:00+00:00",
                   "data_use": {"2026-12": {"system": 1100 * 10 ** 6}}},
         "journal": {"id": "j0", "phase": "done", "boot_id": "old-boot"},
         "config": config.load(), "boot_id": "b1", "protected": True, "units": {},
         "running": [], "net": dict(NET_OK), "power": (False, None)}
    s.update(kw)
    return s


def plain_formatting():
    uitext.use_translations(gettext.NullTranslations())
    uitext.format_number = uitext._plain_number
    uitext.format_date = uitext._plain_date


# ---- pure parts ------------------------------------------------------------------------------

class TestTexts(RootTest):
    def setUp(self):
        super().setUp()
        plain_formatting()

    def test_every_code_has_a_message(self):
        self.assertEqual(uitext.check_codes_covered(), [])
        for code in list(codes.EXIT) + list(uitext.GUI_CODES):
            title, msg = uitext.result_text(code, None)
            self.assertTrue(title and msg, code)
            self.assertNotIn("{", title + msg, code)

    def test_details_fill_placeholders(self):
        t, m = uitext.result_text("battery", {"reason": "battery-low", "percent": 34, "min": 50})
        self.assertEqual(t, "Please plug in the charger")
        self.assertEqual(m, "The battery is at 34 %. Installing needs the charger or more than "
                            "50 % battery.")
        m = uitext.result_text("disk", {"required": 4.1e9, "free": 2.0e9})[1]
        self.assertEqual(m, "The update needs 4.1 GB and only 2.0 GB is free.")
        m = uitext.result_text("usb-missing-files", {"count": 4, "missing": ["a"]})[1]
        self.assertIn("(4 programs missing)", m)
        m = uitext.result_text("usb-missing-files", {"count": 1})[1]
        self.assertIn("(1 program missing)", m)
        m = uitext.result_text("paused-connection-changed", None, NET_METERED)[1]
        self.assertIn("Digicel 4G, mobile data or pay per MB", m)
        self.assertIn("Update this computer first",
                      uitext.result_text("unfinished", {"reason": "update-this-computer-first"})[1])
        self.assertEqual(uitext.result_text("pacman-failed", {"changed": False})[0],
                         "The update could not be installed")
        self.assertEqual(uitext.result_text("no-such-code")[0], "Something went wrong")

    def test_sizes_and_counts(self):
        self.assertEqual(uitext.size(450 * 10 ** 6), "450 MB")
        self.assertEqual(uitext.size(1.1e9), "1.1 GB")
        self.assertEqual(uitext.size(10), "less than 1 MB")
        self.assertEqual(uitext.size(0), "0 MB")
        self.assertEqual(uitext.about_size(9.3e6), "about 9 MB")
        self.assertEqual(uitext.updates_count(1), "1 update")
        self.assertEqual(uitext.updates_count(37), "37 updates")
        self.assertEqual(uitext.download_progress(212e6, 450e6), "Downloading – 212 MB of 450 MB")
        self.assertEqual(uitext.install_progress(12, 37), "Installing 12 of 37 updates")
        self.assertEqual(uitext.install_progress(1, 1), "Installing 1 of 1 update")
        self.assertEqual(uitext.prepare_progress("keyrings"),
                         "Getting ready: updating the security keys…")
        self.assertEqual(uitext.tray_ready(37, 450e6),
                         "37 updates, about 450 MB to download. Click to see them.")
        self.assertEqual(uitext.not_checked_for(14),
                         "Updates have not been checked for 2 weeks. Checking uses about 10 MB.")
        self.assertEqual(uitext.day("2026-12-09T09:00:00+00:00"), "Tuesday 8 December")
        self.assertEqual(uitext.connection_line(NET_OK), "Connected to: Office Wi-Fi (unlimited)")

    def test_hold_reasons(self):
        lines = uitext.hold_reasons(make_plan(held=True)["hold"]["reasons"] +
                                    [{"code": "news-gap"}, {"code": "dbs-newer-than-review",
                                                            "reviewed": "2026-12-01"},
                                     {"code": "news-hold"}, {"code": "policy-missing"},
                                     {"code": "other"}])
        self.assertEqual(len(lines), 7)
        self.assertIn("Plasma 6.9 needs a manual step", lines[0])


class TestDecide(RootTest):
    def d(self, **kw):
        user = kw.pop("user", {})
        return uimodel.decide(snapshot(**kw), user, NOW)[0]

    def test_pages(self):
        self.assertEqual(self.d(), "plan")
        self.assertEqual(self.d(live=True), "live")
        self.assertEqual(self.d(plan=make_plan(count=0, apps=False)), "uptodate")
        self.assertEqual(self.d(plan=None), "never-checked")
        self.assertEqual(self.d(state={}), "never-checked")
        self.assertEqual(self.d(plan=make_plan(held=True)), "hold")
        self.assertEqual(self.d(plan=make_plan(blocked=True)), "needs-maintainer")
        # apps only: a hold on the system part does not hide the app updates
        self.assertEqual(self.d(plan=make_plan(count=0)), "plan")
        self.assertEqual(self.d(running=["kiri-update-download@metered.service"]), "downloading")
        self.assertEqual(self.d(running=["kiri-update-autocheck.service"]), "checking")
        self.assertEqual(self.d(running=["kiri-update-check.service",
                                         "kiri-update-install.service"]), "installing")
        self.assertEqual(self.d(running=["kiri-update-restore.service"]), "restoring")
        self.assertEqual(self.d(boot={"mode": "safe", "snapshot": 41}), "safe-boot")
        self.assertEqual(self.d(boot={"mode": "older-snapshot", "snapshot": 38}),
                         "older-snapshot")
        self.assertEqual(self.d(journal={"phase": "failed-checks"}), "failed-checks")
        self.assertEqual(self.d(journal={"phase": "installing"}), "unfinished")
        self.assertEqual(self.d(journal={"phase": "installed", "unprotected": True}),
                         "unfinished-unprotected")
        self.assertEqual(self.d(journal={"phase": "restored", "restored_boot_id": "b1"}),
                         "reboot-needed")
        self.assertEqual(self.d(journal={"phase": "restored", "restored_boot_id": "b0"},
                                boot={"mode": "restored", "restored": {"mode": "repair"}}),
                         "repaired")
        self.assertEqual(self.d(journal={"phase": "restored", "restored_boot_id": "b0"},
                                boot={"mode": "restored"}, user={"ack_restored": "b1"}), "plan")
        done = dict(make_plan(), installed="2026-12-09T10:00:00+00:00", count=0)
        self.assertEqual(self.d(plan=done, journal={"id": "j1", "phase": "done",
                                                    "boot_id": "b1"}), "finished")
        self.assertEqual(self.d(plan=done, journal={"id": "j1", "phase": "done", "boot_id": "b1"},
                                user={"ack_finished": "j1"}), "plan")

    def test_stale(self):
        s = snapshot(plan=dict(make_plan(), created="2026-12-01T09:00:00+00:00"))
        self.assertTrue(uimodel.decide(s, {}, NOW)[1]["stale"])
        self.assertTrue(uimodel.decide(snapshot(plan_stale=True), {}, NOW)[1]["stale"])
        self.assertFalse(uimodel.decide(snapshot(), {}, NOW)[1]["stale"])

    def test_sizes(self):
        p = make_plan()
        self.assertEqual(uimodel.system_bytes(p), p["download_bytes"])
        self.assertEqual(uimodel.apps_bytes(p), 38 * 10 ** 6)
        p2 = make_plan(downloaded=True)
        self.assertEqual(uimodel.remaining_bytes(p2), 0)
        self.assertEqual(uimodel.data_used_this_month(snapshot()["state"], NOW), 1100 * 10 ** 6)

    def test_attention(self):
        plain_formatting()
        a = uimodel.attention(snapshot(), {}, NOW)
        self.assertEqual(a[1], "Updates are ready")
        # 37 system updates + 1 app (the runtime is a shared part, not an app)
        self.assertIn("38 updates, about 461 MB to download", a[2])
        a = uimodel.attention(snapshot(net=dict(NET_METERED)), {}, NOW)
        self.assertIn("nothing downloads until you say so", a[2])
        self.assertIsNone(uimodel.attention(snapshot(plan=make_plan(count=0, apps=False)), {},
                                            NOW))
        self.assertIsNone(uimodel.attention(snapshot(plan=make_plan(held=True, apps=False)), {},
                                            NOW))
        a = uimodel.attention(snapshot(net=dict(NET_UNKNOWN)), {}, NOW)
        self.assertTrue(a[0].startswith("ask-"))
        a = uimodel.attention(snapshot(net=dict(NET_UNKNOWN)), {"asked": [NET_UNKNOWN["uuid"]]},
                              NOW)
        self.assertTrue(a[0].startswith("plan-"))
        old = snapshot(plan=make_plan(count=0, apps=False),
                       state={"last_check": "2026-11-20T09:00:00+00:00"})
        a = uimodel.attention(old, {}, NOW)
        self.assertIn("2 weeks", a[2])
        self.assertEqual(uimodel.attention(snapshot(boot={"mode": "safe", "snapshot": 4}), {},
                                           NOW)[0], "safe-4")
        self.assertEqual(uimodel.attention(snapshot(running=["kiri-update-download.service"]),
                                           {}, NOW)[0], "job-downloading")


class TestBackendParsing(unittest.TestCase):
    def test_list_units(self):
        obj = {"type": "a(ssssssouso)", "data": [[
            ["kiri-update-download.service", "d", "loaded", "activating", "start", "", "/x", 0,
             "", "/"],
            ["kiri-update-boot.service", "d", "loaded", "active", "exited", "", "/y", 0, "", "/"],
            ["kiri-update-check.service", "d", "loaded", "inactive", "dead", "", "/z", 0, "",
             "/"],
            ["pacoloco.service", "d", "loaded", "active", "running", "", "/p", 0, "", "/"]]]}
        st = uibackend.parse_list_units(obj)
        self.assertEqual(st["pacoloco.service"], "active")
        self.assertEqual(uibackend.running_units(st), ["kiri-update-download.service"])
        self.assertEqual(uibackend.parse_list_units({"data": []}), {})

    def test_admin_output(self):
        self.assertEqual(uibackend.parse_admin_output(126, ""), ("auth-cancelled", None))
        self.assertEqual(uibackend.parse_admin_output(127, ""), ("not-allowed", None))
        self.assertEqual(uibackend.parse_admin_output(
            0, '{"verb": "set", "code": "ok", "result": {"a": 1}}\n'), ("ok", {"a": 1}))
        self.assertEqual(uibackend.parse_admin_output(
            34, 'x\n{"verb": "set", "code": "invalid", "detail": {"key": "k"}}'),
            ("invalid", {"key": "k"}))
        self.assertEqual(uibackend.parse_admin_output(3, "garbage")[0], "internal")

    def test_dbus_errors(self):
        self.assertEqual(uibackend.dbus_error_code("org.freedesktop.DBus.Error.AccessDenied"),
                         "auth-failed")
        self.assertEqual(uibackend.dbus_error_code("org.freedesktop.DBus.Error.NoReply"),
                         "no-answer")
        self.assertEqual(uibackend.dbus_error_code("org.freedesktop.systemd1.NoSuchUnit"),
                         "start-failed")
        for c in ("auth-failed", "no-answer", "start-failed", "auth-cancelled", "not-allowed"):
            self.assertIn(c, uitext.GUI_CODES)


@need_qt
class TestDbusReplies(unittest.TestCase):
    """Found in a real Plasma session (2026-12-09): PyQt6's QDBusPendingCallWatcher
    has no isError(), so StartUnit/StopUnit answers (and errors) never reached the
    window and the install page said "Waiting for permission" all through it."""

    def watcher(self, msg):
        from PyQt6.QtDBus import QDBusPendingCall, QDBusPendingCallWatcher
        return QDBusPendingCallWatcher(QDBusPendingCall.fromCompletedCall(msg))

    def test_reply_error_reads_real_watchers(self):
        from PyQt6.QtCore import QCoreApplication
        from PyQt6.QtDBus import QDBusMessage
        _app = QCoreApplication.instance() or QCoreApplication(["kiri-update-test"])  # noqa: F841
        err = QDBusMessage.createError("org.freedesktop.DBus.Error.AccessDenied", "no")
        self.assertEqual(uibackend.reply_error(self.watcher(err)),
                         ("org.freedesktop.DBus.Error.AccessDenied", "no"))
        call = QDBusMessage.createMethodCall("org.freedesktop.systemd1", "/x",
                                             "org.freedesktop.systemd1.Manager", "StartUnit")
        self.assertIsNone(uibackend.reply_error(self.watcher(call.createReply([]))))

    def test_no_watcher_iserror_calls(self):
        with open(os.path.join(PKG, "uibackend.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotRegex(src, r"watcher\.(isError|error)\(")


class TestStatic(unittest.TestCase):
    def test_units_are_allowed_and_parse(self):
        with open(os.path.join(PKG, "50-kiri-update.rules"), encoding="utf-8") as f:
            rules = f.read()
        for unit, kind in uimodel.UNIT_KIND.items():
            base = re.sub(r"@[a-z-]+\.service$", "@.service", unit)
            self.assertTrue(os.path.exists(os.path.join(PKG, base)), unit)
            if kind != "autocheck":
                self.assertIn('"%s"' % unit, rules, unit)
            m = re.search(r"@([a-z-]+)\.service$", unit)
            verb = {"autocheck": "check"}.get(kind, kind)
            if m:
                helper.parse_args([verb, "--instance=" + m.group(1)])
        for unit in uimodel.STOPPABLE:
            self.assertIn('"%s"' % unit, rules)
            self.assertNotIn("install", unit)
            self.assertNotIn("restore", unit)

    def test_button_labels_go_through_mn(self):
        """Every QPushButton/QCheckBox/QRadioButton/QAction label is passed through
        uitext.mn(), so Qt does not hide a '&' (mnemonic)."""
        for name in UI_FILES:
            with open(os.path.join(PKG, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in ("QPushButton", "QCheckBox", "QRadioButton",
                                             "QAction") and node.args):
                    a = node.args[0]
                    ok = (isinstance(a, ast.Call) and isinstance(a.func, ast.Name)
                          and a.func.id == "mn")
                    self.assertTrue(ok, "%s:%d label not wrapped in mn()" % (name, node.lineno))

    def test_no_pacman_and_no_root_stages(self):
        root_stages = {"check", "download", "install", "finish", "restore", "boot", "admin",
                       "helper", "space", "mirrors", "keyring", "snapper", "grubrecovery"}
        for name in UI_FILES:
            with open(os.path.join(PKG, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    v = node.value.strip()
                    self.assertFalse(v == "pacman" or v.startswith("pacman ") or v == "sudo",
                                     "%s runs %r" % (name, v))
                if isinstance(node, ast.ImportFrom) and node.module in (None, "") and \
                        node.level == 1:
                    for a in node.names:
                        self.assertNotIn(a.name, root_stages, "%s imports %s" % (name, a.name))
                if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module:
                    self.assertNotIn(node.module, root_stages, name)

    def test_counts_use_ngettext(self):
        for m in source_msgids():
            if isinstance(m, str):
                self.assertNotRegex(m, r"\{(n|count|number|apps|updates)\}",
                                    "count without ngettext: %r" % m)

    def test_pot_is_current(self):
        pot = os.path.join(PKG, "po", "kiri-update.pot")
        have = pot_msgids(pot)
        want = source_msgids() | policy_msgids()
        self.assertEqual(sorted(map(str, want - have)), [],
                         "run po/update-pot.sh: strings missing from the .pot")
        self.assertEqual(sorted(map(str, have - want)), [],
                         "run po/update-pot.sh: the .pot has strings that are gone")
        with open(pot, encoding="utf-8") as f:
            self.assertIn('"Project-Id-Version: kiri-update', f.read())


# ---- USB export and the backups list (backend helpers the window uses) -----------------------

def _write_sync_db(path, entries):
    import tarfile
    with tarfile.open(path, "w:gz") as tf:
        for name, ver in entries:
            data = ("%%NAME%%\n%s\n\n%%VERSION%%\n%s\n\n%%BUILDDATE%%\n1700000000\n\n"
                    % (name, ver)).encode()
            ti = tarfile.TarInfo("%s-%s/desc" % (name, ver))
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))


class TestUsbExportCheck(RootTest):
    def test_outdated_packages_without_pacman(self):
        self.add_local("bash", "5.2-1")
        self.add_local("foo", "1.0-1")
        self.add_local("mine", "1-1")                  # foreign: in no repo
        _write_sync_db(os.path.join(P.PACMAN_SYNC, "core.db"), [("bash", "5.2-1")])
        _write_sync_db(os.path.join(P.PACMAN_SYNC, "extra.db"), [("foo", "1.1-1"),
                                                                ("bash", "9-1")])
        self.assertEqual(usb.outdated_packages(), ["foo"])     # core wins for bash
        with self.assertRaises(codes.KiriError) as c:
            usb.export_files()
        self.assertEqual(c.exception.detail, {"reason": "update-this-computer-first"})
        _write_sync_db(os.path.join(P.PACMAN_SYNC, "extra.db"), [("foo", "1.0-1")])
        self.assertEqual(usb.outdated_packages(), [])
        self.write(os.path.join(P.PKG_CACHE, "foo-1.0-1-x86_64.pkg.tar.zst"), "x" * 10)
        self.write(os.path.join(P.PKG_CACHE, "foo-0.9-1-x86_64.pkg.tar.zst"), "x" * 10)
        want, _dbs, need = usb.export_files()
        self.assertEqual([os.path.basename(w) for w in want], ["foo-1.0-1-x86_64.pkg.tar.zst"])
        self.assertGreater(need, 10)
        r = usb.export_size(self.tmp)
        self.assertEqual(r["packages"], 1)


class TestBackupsList(RootTest):
    def info(self, n, typ, pre=None, kiri=True, date="2026-12-02 21:14:00"):
        ud = "<userdata><key>kiri</key><value>update</value></userdata>" if kiri else ""
        self.write(os.path.join(P.SNAPSHOTS, str(n), "info.xml"),
                   "<?xml version=\"1.0\"?><snapshot><type>%s</type><num>%d</num><date>%s</date>"
                   "%s%s</snapshot>" % (typ, n, date, "<pre_num>%d</pre_num>" % pre if pre
                                        else "", ud))

    def test_published(self):
        self.info(3, "pre")
        self.info(4, "post", pre=3)
        self.info(7, "pre", date="2026-12-09 08:00:00")
        self.info(8, "post", pre=7)
        self.info(9, "pre")                               # unfinished: no post
        self.info(10, "pre", kiri=False)
        self.info(11, "post", pre=10, kiri=False)
        self.assertEqual(state.backups(), [{"pre": 7, "post": 8, "date": "2026-12-09 08:00:00"},
                                           {"pre": 3, "post": 4, "date": "2026-12-02 21:14:00"}])
        state.publish()
        with open(P.STATUS, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["backups"]), 2)


# ---- Qt: every page, both locales, and the button flows -------------------------------------

_app = None


def qapp():
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication(["kiri-update-test"])
    return _app


def visible_texts(w):
    """(text, widget) of every user-visible text that is not marked as data."""
    out = []
    for lab in w.findChildren(QLabel):
        if not lab.property("kiri_data") and lab.text().strip():
            out.append((lab.text(), lab))
    for b in w.findChildren(QAbstractButton):
        if b.text().strip():
            out.append((b.text(), b))
    for lst in w.findChildren(QListWidget):
        if not lst.property("kiri_data"):
            for i in range(lst.count()):
                out.append((lst.item(i).text(), lst))
    return out


def shown_texts(page):
    """The texts of visible_texts() that are not hidden on the page."""
    return [t for t, w in visible_texts(page) if w.isVisibleTo(page)]


def find_button(w, text):
    for b in w.findChildren(QPushButton):
        if b.text() == text:
            return b
    raise AssertionError("no button %r on page %s: %r" % (
        text, w.objectName(), [b.text() for b in w.findChildren(QPushButton)]))


@need_qt
class GuiTest(RootTest):
    LOCALE = "en"

    def setUp(self):
        super().setUp()
        qapp()
        from kiri_update import uiwindow
        self.uiwindow = uiwindow
        if self.LOCALE == "pseudo":
            uitext.use_translations(pseudo_translations())
            uiwindow.install_qt_formatting(QLocale(QLocale.Language.Maori,
                                                   QLocale.Country.NewZealand))
        else:
            uitext.use_translations(gettext.NullTranslations())
            uiwindow.install_qt_formatting(QLocale(QLocale.Language.English,
                                                   QLocale.Country.NewZealand))
        self.backend = uibackend.FakeBackend()
        self.user_path = os.path.join(self.tmp, "user.json")
        self.win = uiwindow.Window(self.backend, reader=lambda: snapshot(),
                                   user_path=self.user_path, clock=lambda: NOW, poll=False)
        self.win.resize(800, 640)

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        qapp().processEvents()
        plain_formatting()
        super().tearDown()

    def show(self, page, data=None, **snap):
        s = snapshot(**snap)
        self.win.s = s
        self.win.override = None
        self.win.build(page, data or {})
        self.win.show()
        qapp().processEvents()
        return self.win.page


# Every page with the data and state that make it look as it does for users.
def _sticks(t):
    from kiri_update import uiwindow
    fake_drive(os.path.join(uiwindow.media_dir(), "KIRI-USB"))
    d = os.path.join(uiwindow.media_dir(), "KIRI-USB", "kiriOS-updates")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "manifest.json"), "w") as f:
        json.dump({"created": "2026-12-08T22:00:00+00:00", "files": {}}, f)


PAGE_CASES = [
    ("live", {}, {"live": True}),
    ("checking", {"unit": "kiri-update-check.service"}, {}),
    ("downloading", {"unit": "kiri-update-download.service"},
     {"progress": {"stage": "download", "total": 450 * 10 ** 6, "done": 212 * 10 ** 6}}),
    ("installing", {"unit": "kiri-update-install.service"},
     {"progress": {"stage": "install", "n": 12, "of": 37}, "journal": {"phase": "installing"}}),
    ("apps-running", {"unit": "kiri-update-apps.service"}, {}),
    ("restoring", {}, {}),
    ("safe-boot", {"snapshot": 41, "started": "2026-12-09T20:14:00+00:00"},
     {"boot": {"mode": "safe", "snapshot": 41}}),
    ("reboot-needed", {}, {}),
    ("older-snapshot", {"snapshot": 38}, {"boot": {"mode": "older-snapshot", "snapshot": 38}}),
    ("failed-checks", {}, {"journal": {"phase": "failed-checks"}}),
    ("unfinished", {}, {"journal": {"phase": "installing"}}),
    ("finish-pending", {}, {"journal": {"phase": "installed", "pacman_rc": 0, "id": "j",
                                        "boot_id": "b1"}}),
    ("unfinished-unprotected", {}, {"protected": False}),
    ("repaired", {"restored": {"mode": "repair"}}, {"plan": make_plan(downloaded=True)}),
    ("finished", {}, {}),
    ("never-checked", {}, {"plan": None, "state": {}}),
    ("uptodate", {}, {"plan": make_plan(count=0, apps=False)}),
    ("needs-maintainer", {"apps": 2}, {"plan": make_plan(blocked=True)}),
    ("hold", {"apps": 2}, {"plan": make_plan(held=True)}),
    ("plan", {"stale": False}, {}),
    ("ask-connection", {"then": "check"}, {"net": dict(NET_UNKNOWN)}),
    ("metered-check", {}, {"net": dict(NET_METERED)}),
    ("metered-download", {"bytes": 450 * 10 ** 6}, {"net": dict(NET_METERED)}),
    ("confirm-install", {}, {}),
    ("confirm-unprotected", {}, {"protected": False}),
    ("paused", {}, {"net": dict(NET_METERED)}),
    ("downloaded", {}, {"plan": make_plan(downloaded=True)}),
    ("done", {"restart_needed": True, "apps": "flatpak-failed"}, {}),
    ("apps-done", {}, {}),
    ("restarting", {}, {}),
    ("result", {"code": "download-failed"}, {}),
    ("changes", {}, {}),
    ("notice", {"reasons": make_plan(held=True)["hold"]["reasons"]}, {}),
    ("details", {"code": "internal", "detail": {"x": 1}}, {}),
    ("settings", {}, {}),
    ("lan", {}, {}),
    ("mirrors", {}, {}),
    ("usb-import", {}, {"_sticks": True}),
    ("usb-export", {}, {"_sticks": True, "plan": make_plan(count=0, apps=False)}),
    ("free-space", {}, {}),
    ("undo", {}, {}),
]
# Extra looks of some pages (warnings that only show sometimes).
VARIANT_CASES = [
    ("restarting-countdown", "restarting", {"countdown": True, "seconds": 30, "id": "png"}, {}),
    ("plan-metered-battery-stale", "plan", {"stale": True},
     {"net": dict(NET_METERED), "power": (True, 34.0),
      "plan": dict(make_plan(), created="2026-12-04T09:00:00+00:00")}),
    ("plan-downloaded", "plan", {"stale": False}, {"plan": make_plan(downloaded=True)}),
    ("plan-no-backups-ext4", "plan", {"stale": False}, {"protected": False}),
    ("uptodate-reminder", "uptodate", {}, {"plan": make_plan(count=0, apps=False),
                                           "state": {"last_check": "2026-11-20T09:00:00+00:00"}}),
    ("result-battery", "result", {"code": "battery", "detail": {"percent": 34, "min": 50}}, {}),
    ("result-disk", "result", {"code": "disk", "detail": {"required": 4.1e9, "free": 2e9}}, {}),
    ("result-usb-missing", "result", {"code": "usb-missing-files", "detail": {"count": 4}}, {}),
    ("repaired-undo", "repaired", {"restored": {"mode": "undo",
                                                "snapshot_date": "2026-12-02 21:14:00"}}, {}),
    ("usb-import-done", "usb-import", {"done": {"count": 37, "held": False}}, {}),
    ("usb-export-none", "usb-export", {}, {"plan": make_plan(count=0, apps=False)}),
]


class TestPagesEnglish(GuiTest):
    LOCALE = "en"

    def render_all(self):
        out = os.environ.get("KIRI_GUI_PNG_DIR")
        if out:
            os.makedirs(out, exist_ok=True)
        cases = [(p, p, d, s) for p, d, s in PAGE_CASES] + VARIANT_CASES
        self.assertEqual({c[1] for c in cases}, set(self.uiwindow.PAGES))
        rendered = []
        for name, page, data, snap in cases:
            snap = dict(snap)
            if snap.pop("_sticks", False):
                _sticks(self)
            w = self.show(page, data, **snap)
            self.assertEqual(self.win.page_id, page)
            self.assertTrue(w.title.text().strip(), name)
            texts = visible_texts(w)
            self.assertTrue(texts, name)
            self.check_texts(name, texts)
            self.check_ampersands(name)
            if out:
                img = self.win.grab()
                self.assertTrue(img.save(os.path.join(out, "%s-%s.png" % (self.LOCALE, name))),
                                name)
            rendered.append(name)
        return rendered

    def check_ampersands(self, name):
        """Qt hides a single '&' in button labels (a mnemonic): every label must
        come through uitext.mn(), so no rendered button text loses an '&'."""
        from PyQt6.QtWidgets import QAbstractButton
        for b in self.win.findChildren(QAbstractButton):
            self.assertNotIn("&", b.text().replace("&&", ""),
                             "single '&' in a button on %s: %r" % (name, b.text()))

    def check_texts(self, name, texts):
        for t, _w in texts:
            self.assertNotIn(MARK_L, t, name)
            self.assertNotRegex(t, r"\{[a-z_]+\}", "unfilled placeholder on %s: %r" % (name, t))

    def test_every_page(self):
        n = self.render_all()
        self.assertGreaterEqual(len(n), len(self.uiwindow.PAGES))

    def test_every_result_code_page(self):
        for code in list(codes.EXIT) + list(uitext.GUI_CODES):
            w = self.show("result", {"code": code, "detail": None})
            self.check_texts(code, visible_texts(w))
            self.check_ampersands(code)

    def test_date_and_time_button_keeps_its_ampersand(self):
        from PyQt6.QtWidgets import QAbstractButton
        self.show("result", {"code": "clock", "detail": None})
        texts = [b.text() for b in self.win.findChildren(QAbstractButton)]
        if self.LOCALE == "en":
            self.assertIn("Open Date && Time settings", texts)
        self.assertEqual(uitext.mn("A & B"), "A && B")


class TestPagesPseudo(TestPagesEnglish):
    """A fake locale: any visible text without the marker was not translated."""
    LOCALE = "pseudo"

    def check_texts(self, name, texts):
        for t, w in texts:
            self.assertIn(MARK_L, t, "untranslated text on %s (%s): %r" % (
                name, type(w).__name__, t))
            self.assertNotRegex(t, r"\{[a-z_]+\}", "unfilled placeholder on %s: %r" % (name, t))

    def test_plural_forms(self):
        self.assertIn("1:", uitext.updates_count(1))
        self.assertIn("2:", uitext.updates_count(2))
        self.assertIn("n:", uitext.updates_count(37))
        self.assertIn(MARK_L, uiwindow_title(self))

    def test_tray_texts(self):
        for s in (snapshot(), snapshot(net=dict(NET_UNKNOWN)),
                  snapshot(boot={"mode": "safe", "snapshot": 4}),
                  snapshot(journal={"phase": "failed-checks", "id": "x"}),
                  snapshot(plan=make_plan(count=0, apps=False),
                           state={"last_check": "2026-11-01T09:00:00+00:00"})):
            key, title, msg = uimodel.attention(s, {}, NOW)
            self.assertIn(MARK_L, title)
            self.assertIn(MARK_L, msg)


def uiwindow_title(t):
    return t.win.windowTitle()


class TestFlows(GuiTest):
    def state(self, **kw):
        s = snapshot(**kw)
        self.win.refresh(s)
        return self.win.page

    def finish_job(self, verb, code="ok", payload=None, **kw):
        """The unit ran and wrote its result to status.json."""
        st = {"updated": "2026-12-09T20:%02d:00+00:00" % (len(self.backend.calls) % 60),
              "backups": BACKUPS,
              "result": {"verb": verb, "code": code,
                         ("result" if code == "ok" else "detail"): payload}}
        return self.state(status=st, **kw)

    def started(self):
        return [c[1] for c in self.backend.calls if c[0] == "start"]

    def test_download_and_install(self):
        p = self.state()
        self.assertEqual(self.win.page_id, "plan")
        find_button(p, "Download and install").click()
        self.assertEqual(self.win.page_id, "confirm-install")
        find_button(self.win.page, "Install now").click()
        self.assertEqual(self.started(), ["kiri-update-download.service"])
        self.assertEqual(self.win.page_id, "downloading")
        self.state(running=["kiri-update-download.service"],
                   progress={"stage": "download", "total": 400e6, "done": 100e6})
        self.assertEqual(self.win.page_id, "downloading")
        self.finish_job("download", plan=make_plan(downloaded=True))
        self.assertEqual(self.started()[-1], "kiri-update-install.service")
        self.assertEqual(self.win.page_id, "installing")
        self.finish_job("finish", payload={"phase": "done", "restart_needed": True,
                                           "apps": "deployed"},
                        plan=dict(make_plan(), installed="x", count=0))
        self.assertEqual(self.win.page_id, "done")
        find_button(self.win.page, "Restart now").click()
        self.assertIn(("reboot",), self.backend.calls)

    def test_metered_download_only(self):
        p = self.state(net=dict(NET_METERED))
        find_button(p, "Download only").click()
        self.assertEqual(self.win.page_id, "metered-download")
        find_button(self.win.page, "Download anyway").click()
        self.assertEqual(self.started(), ["kiri-update-download@metered.service"])
        self.finish_job("download", plan=make_plan(downloaded=True), net=dict(NET_METERED))
        self.assertEqual(self.win.page_id, "downloaded")

    def test_wait_for_free_connection(self):
        p = self.state(net=dict(NET_METERED))
        find_button(p, "Download only").click()
        find_button(self.win.page, "Wait for a free connection").click()
        self.assertEqual(self.started(), [])
        self.assertEqual(self.win.page_id, "plan")

    def test_apps_unticked_downloads_system_only(self):
        p = self.state()
        from PyQt6.QtWidgets import QCheckBox
        boxes = {b.text(): b for b in p.findChildren(QCheckBox)}
        boxes["App update (1)"].setChecked(False)
        find_button(p, "Download only").click()
        self.assertEqual(self.started(), ["kiri-update-download@system.service"])

    def test_system_unticked_updates_apps_only(self):
        p = self.state()
        from PyQt6.QtWidgets import QCheckBox
        boxes = {b.text(): b for b in p.findChildren(QCheckBox)}
        boxes["System updates (37)"].setChecked(False)
        self.assertFalse(find_button(p, "Download only").isEnabled())
        find_button(p, "Download and install").click()
        self.assertEqual(self.started(), ["kiri-update-apps.service"])
        self.finish_job("apps", payload={"apps": "deployed"})
        self.assertEqual(self.win.page_id, "apps-done")

    def test_hold_update_apps_only_on_metered(self):
        p = self.state(plan=make_plan(held=True), net=dict(NET_METERED))
        self.assertEqual(self.win.page_id, "hold")
        find_button(p, "Update apps only").click()
        self.assertEqual(self.win.page_id, "metered-download")
        find_button(self.win.page, "Download anyway").click()
        self.assertEqual(self.started(), ["kiri-update-apps@metered.service"])

    def test_battery_disables_install(self):
        p = self.state(power=(True, 34.0))
        self.assertFalse(find_button(p, "Download and install").isEnabled())
        self.assertTrue(find_button(p, "Download only").isEnabled())

    def test_unprotected_install(self):
        p = self.state(protected=False, plan=make_plan(downloaded=True))
        find_button(p, "Install now").click()
        self.assertEqual(self.win.page_id, "confirm-unprotected")
        find_button(self.win.page, "Install anyway").click()
        self.assertEqual(self.started(), ["kiri-update-install@unprotected.service"])

    def test_check_asks_about_unknown_connection_once(self):
        p = self.state(plan=make_plan(count=0, apps=False), net=dict(NET_UNKNOWN))
        find_button(p, "Check now").click()
        self.assertEqual(self.win.page_id, "ask-connection")
        find_button(self.win.page, "Unlimited data").click()
        self.assertIn(("admin", "set-connection-cost", NET_UNKNOWN["uuid"], "unlimited"),
                      self.backend.calls)
        self.assertEqual(self.started(), ["kiri-update-check.service"])
        with open(self.user_path) as f:
            self.assertEqual(json.load(f)["asked"], [NET_UNKNOWN["uuid"]])

    def test_check_on_metered(self):
        p = self.state(plan=make_plan(count=0, apps=False), net=dict(NET_METERED))
        find_button(p, "Check now").click()
        self.assertEqual(self.win.page_id, "metered-check")
        find_button(self.win.page, "Check now").click()
        self.assertEqual(self.started(), ["kiri-update-check@metered.service"])
        self.finish_job("check", plan=make_plan(), net=dict(NET_METERED))
        self.assertEqual(self.win.page_id, "plan")

    def test_check_refused_as_metered_goes_to_question(self):
        p = self.state(plan=make_plan(count=0, apps=False))
        find_button(p, "Check now").click()
        self.finish_job("check", "metered", {"cost": "unknown"},
                        plan=make_plan(count=0, apps=False))
        self.assertEqual(self.win.page_id, "metered-check")

    def test_download_error_and_try_again(self):
        p = self.state()
        find_button(p, "Download only").click()
        self.finish_job("download", "download-failed", {"output": "x"})
        self.assertEqual(self.win.page_id, "result")
        find_button(self.win.page, "Try again").click()
        self.assertEqual(self.started(), ["kiri-update-download.service"] * 2)

    def test_stop(self):
        self.state(running=["kiri-update-download.service"])
        find_button(self.win.page, "Stop").click()
        self.assertIn(("stop", "kiri-update-download.service"), self.backend.calls)
        self.state(running=["kiri-update-install.service"])
        names = [b.text() for b in self.win.page.findChildren(QPushButton)]
        self.assertNotIn("Stop", names)

    def test_start_refused_by_polkit(self):
        self.backend.answers[("start", "kiri-update-download.service")] = (
            "auth-failed", {"dbus": "org.freedesktop.DBus.Error.AccessDenied"})
        find_button(self.state(), "Download only").click()
        self.assertEqual(self.win.page_id, "result")
        self.assertIsNone(self.win.job)

    def test_repair_after_power_cut(self):
        p = self.state(boot={"mode": "safe", "snapshot": 41},
                       journal={"phase": "installing", "started": "2026-12-09T20:14:00+00:00"})
        find_button(p, "Repair and restart (recommended)").click()
        self.assertEqual(self.started(), ["kiri-update-restore.service"])
        self.finish_job("restore", payload={"snapshot": 41},
                        boot={"mode": "safe", "snapshot": 41}, journal={"phase": "restored"})
        # A notice with a countdown first, not an immediate restart (Plasma run, -15).
        self.assertEqual(self.win.page_id, "restarting")
        self.assertNotIn(("reboot",), self.backend.calls)
        texts = " ".join(lab.text() for lab in self.win.page.findChildren(QLabel))
        self.assertIn("The computer restarts in 30 seconds.", texts)
        find_button(self.win.page, "Restart now").click()
        self.assertIn(("reboot",), self.backend.calls)
        self.assertEqual(self.win.page_id, "restarting")

    def test_restart_countdown_runs_out_or_is_cancelled(self):
        from kiri_update import uiwindow
        p = self.state(boot={"mode": "safe", "snapshot": 41},
                       journal={"phase": "installing", "started": "2026-12-09T20:14:00+00:00"})
        find_button(p, "Repair and restart (recommended)").click()
        self.finish_job("restore", payload={"snapshot": 41},
                        boot={"mode": "safe", "snapshot": 41}, journal={"phase": "restored"})
        find_button(self.win.page, "Cancel").click()
        self.assertNotIn(("reboot",), self.backend.calls)
        self.assertNotEqual(self.win.page_id, "restarting")
        # Again, and let the time run out.
        self.win.restart_soon()
        real = time.monotonic
        try:
            uiwindow.time.monotonic = lambda: real() + uiwindow.RESTART_SECONDS + 1
            self.win.refresh(self.win.s)
        finally:
            uiwindow.time.monotonic = real
        self.assertIn(("reboot",), self.backend.calls)

    def test_put_back_after_failed_checks(self):
        p = self.state(journal={"phase": "failed-checks"})
        find_button(p, "Put it back (recommended)").click()
        self.assertEqual(self.started(), ["kiri-update-restore.service"])

    def test_finish_after_repair(self):
        p = self.state(boot={"mode": "restored", "restored": {"mode": "repair"}},
                       journal={"phase": "restored", "restored_boot_id": "b0"},
                       plan=make_plan(downloaded=True))
        self.assertEqual(self.win.page_id, "repaired")
        find_button(p, "Finish the update").click()
        # the normal flow: the plan page with what is left to download (nothing)
        self.assertEqual(self.win.page_id, "plan")
        self.assertTrue(any("Nothing left to download" in t for t, _w in
                            visible_texts(self.win.page)))
        find_button(self.win.page, "Install now").click()
        find_button(self.win.page, "Install now").click()
        self.assertEqual(self.started(), ["kiri-update-install.service"])

    def test_finish_after_repair_does_not_download_apps(self):
        plan = make_plan(downloaded=True)
        plan["flatpak"].pop("pulled")             # apps were never downloaded
        p = self.state(boot={"mode": "restored", "restored": {"mode": "repair"}},
                       journal={"phase": "restored", "restored_boot_id": "b0"}, plan=plan)
        find_button(p, "Finish the update").click()
        find_button(self.win.page, "Install now").click()
        find_button(self.win.page, "Install now").click()
        self.assertEqual(self.started(), ["kiri-update-install.service"])

    def test_settings_save(self):
        self.state()
        self.win.go("settings")
        from PyQt6.QtWidgets import QCheckBox, QRadioButton
        p = self.win.page
        {r.text(): r for r in p.findChildren(QRadioButton)}["Every day"].setChecked(True)
        boxes = {b.text(): b for b in p.findChildren(QCheckBox)}
        boxes["Very slow internet: download one file at a time"].setChecked(True)
        boxes["People without the administrator password may install updates"].setChecked(True)
        find_button(p, "Save changes").click()
        admin = [c[1:] for c in self.backend.calls if c[0] == "admin"]
        self.assertEqual(admin, [("set", "check.schedule", "daily"),
                                 ("set", "download.parallel", "1"),
                                 ("set-protected", "install.nonadmin_can_install", "true")])
        self.assertEqual(self.win.page_id, "result")

    def test_admin_password_dismissed(self):
        self.backend.answers[("admin", "undo")] = ("auth-cancelled", None)
        self.state()
        self.win.go("undo")
        find_button(self.win.page, "Undo this update").click()
        self.assertIn(("admin", "undo", "41"), self.backend.calls)
        self.assertEqual(self.win.page_id, "result")
        self.assertNotIn(("reboot",), self.backend.calls)

    def test_undo_restarts(self):
        self.state()
        self.win.go("undo")
        find_button(self.win.page, "Undo this update").click()
        self.assertEqual(self.win.page_id, "restarting")
        self.assertNotIn(("reboot",), self.backend.calls)       # countdown first
        find_button(self.win.page, "Restart now").click()
        self.assertIn(("reboot",), self.backend.calls)

    def test_lan_and_mirrors(self):
        self.state()
        self.win.go("lan")
        from PyQt6.QtWidgets import QLineEdit, QRadioButton
        p = self.win.page
        {r.text(): r for r in p.findChildren(QRadioButton)}[
            "The office update cache at this address:"].setChecked(True)
        p.findChildren(QLineEdit)[0].setText("192.168.1.10")
        find_button(p, "Save").click()
        self.assertIn(("admin", "lan-cache", "address", "192.168.1.10"), self.backend.calls)
        self.win.go("mirrors")
        find_button(self.win.page, "Find a faster download server").click()
        self.assertIn(("admin", "rank-mirrors"), self.backend.calls)
        self.win.s["net"] = dict(NET_METERED)
        self.win.go("mirrors")
        self.assertFalse(find_button(self.win.page, "Find a faster download server").isEnabled())

    def test_usb_import(self):
        _sticks(self)
        self.state()
        self.win.go("usb-import")
        self.backend.answers[("admin", "usb-import")] = ("ok", {"count": 37, "held": False})
        find_button(self.win.page, "Update from this stick").click()
        call = [c for c in self.backend.calls if c[:2] == ("admin", "usb-import")][0]
        self.assertTrue(call[2].endswith("/KIRI-USB/kiriOS-updates"))
        self.assertEqual(self.win.page_id, "usb-import")
        find_button(self.win.page, "See the updates").click()
        self.assertEqual(self.win.page_id, "plan")
        self.assertEqual(self.started(), [])

    def test_free_space(self):
        self.state()
        self.win.go("free-space")
        find_button(self.win.page, "Remove older downloaded files").click()
        self.assertIn(("admin", "free-space", "downloads"), self.backend.calls)
        find_button(self.win.page, "Remove older safety copies").click()
        self.assertIn(("admin", "free-space", "backups"), self.backend.calls)

    # ---- second review (2026-12-09) ----------------------------------------------------
    def test_paused_then_continue_downloads_again(self):
        p = self.state()
        find_button(p, "Download only").click()
        self.finish_job("download", "paused-connection-changed", None, net=dict(NET_METERED))
        self.assertEqual(self.win.page_id, "paused")
        find_button(self.win.page, "Continue on this connection").click()
        self.assertEqual(self.started(), ["kiri-update-download.service",
                                          "kiri-update-download@metered.service"])
        self.assertEqual(self.win.page_id, "downloading")

    def test_metered_refusal_then_download_anyway(self):
        p = self.state()
        find_button(p, "Download and install").click()
        find_button(self.win.page, "Install now").click()
        self.finish_job("download", "metered", {"cost": "metered"})
        self.assertEqual(self.win.page_id, "metered-download")
        find_button(self.win.page, "Download anyway").click()
        self.assertEqual(self.started(), ["kiri-update-download.service",
                                          "kiri-update-download@metered.service"])
        self.assertEqual(self.win.page_id, "downloading")
        self.finish_job("download", plan=make_plan(downloaded=True))
        self.assertEqual(self.started()[-1], "kiri-update-install.service")

    def test_metered_refusal_shows_the_chosen_size(self):
        p = self.state()
        from PyQt6.QtWidgets import QCheckBox
        {b.text(): b for b in p.findChildren(QCheckBox)}["App update (1)"].setChecked(False)
        self.assertTrue(any("Total download: about 423 MB" in t for t, _w in visible_texts(p)))
        find_button(p, "Download only").click()
        self.finish_job("download", "metered", {"cost": "metered"}, net=dict(NET_METERED))
        texts = " ".join(t for t, _w in visible_texts(self.win.page))
        self.assertIn("Downloading 423 MB could cost money", texts)

    def test_unknown_connection_is_asked_before_downloading(self):
        p = self.state(net=dict(NET_UNKNOWN))
        find_button(p, "Download only").click()
        self.assertEqual(self.win.page_id, "ask-connection")
        find_button(self.win.page, "Unlimited data").click()
        self.assertEqual(self.started(), ["kiri-update-download.service"])

    def test_unknown_connection_wording(self):
        p = self.state(net=dict(NET_UNKNOWN))
        self.win.user["asked"] = [NET_UNKNOWN["uuid"]]
        find_button(p, "Download only").click()
        self.assertEqual(self.win.page_id, "metered-download")
        texts = " ".join(t for t, _w in visible_texts(self.win.page))
        self.assertNotIn("mobile data", texts)
        self.assertIn("doesn't know if this connection costs money", texts)

    def test_unprotected_failed_checks_offers_finishing(self):
        p = self.state(protected=False, journal={"phase": "failed-checks", "unprotected": True,
                                                 "id": "j"})
        self.assertEqual(self.win.page_id, "unfinished-unprotected")
        find_button(p, "Finish the update").click()
        self.assertEqual(self.started(), ["kiri-update-install@unprotected.service"])

    def test_finish_pending(self):
        p = self.state(journal={"phase": "installed", "pacman_rc": 0, "id": "j",
                                "boot_id": "b1"})
        self.assertEqual(self.win.page_id, "finish-pending")
        find_button(p, "Finish the update").click()
        self.assertEqual(self.started(), ["kiri-update-install.service"])

    def test_done_without_apps_on_purpose_is_no_failure(self):
        p = self.state()
        from PyQt6.QtWidgets import QCheckBox
        {b.text(): b for b in p.findChildren(QCheckBox)}["App update (1)"].setChecked(False)
        find_button(p, "Download and install").click()
        find_button(self.win.page, "Install now").click()
        self.finish_job("download", plan=make_plan(downloaded=True))
        self.finish_job("finish", payload={"phase": "done", "restart_needed": True,
                                           "apps": "not-downloaded"},
                        plan=dict(make_plan(), installed="x", count=0))
        self.assertEqual(self.win.page_id, "done")
        texts = " ".join(t for t, _w in visible_texts(self.win.page))
        self.assertNotIn("could not be installed", texts)
        w = self.show("done", {"restart_needed": True, "apps": "flatpak-failed"})
        self.assertIn("could not be installed", " ".join(t for t, _w in visible_texts(w)))

    def test_changes_shows_app_names(self):
        self.state()
        self.win.go("changes")
        lst = self.win.page.findChildren(QListWidget)[0]
        items = [lst.item(i).text() for i in range(lst.count())]
        self.assertIn("App LibreOffice: up to 30 MB", items)
        self.assertIn("Shared app parts: up to 8 MB", items)
        self.assertFalse([i for i in items if "org." in i])

    def test_settings_cost_waits_for_save(self):
        self.state()
        self.win.go("settings")
        from PyQt6.QtWidgets import QRadioButton
        p = self.win.page
        {r.text(): r for r in p.findChildren(QRadioButton)}["Prepaid / pay per MB"].setChecked(
            True)
        self.assertEqual(self.backend.calls, [])          # nothing yet, still on Settings
        self.assertEqual(self.win.page_id, "settings")
        {r.text(): r for r in p.findChildren(QRadioButton)}["Every day"].setChecked(True)
        find_button(p, "Save changes").click()
        admin = [c[1:] for c in self.backend.calls if c[0] == "admin"]
        self.assertEqual(admin, [("set-connection-cost", NET_OK["uuid"], "metered"),
                                 ("set", "check.schedule", "daily")])
        self.assertEqual(self.win.page_id, "result")

    def test_late_callback_after_leaving_the_page(self):
        later = []
        self.backend.in_thread = lambda fn, cb: later.append((fn, cb))
        self.state()
        self.win.go("lan")
        from PyQt6.QtWidgets import QLineEdit, QApplication as QA
        from PyQt6.QtCore import QEvent
        self.win.page.findChildren(QLineEdit)[0].setText("192.168.1.10")
        find_button(self.win.page, "Test").click()
        self.win.home()
        QA.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        for _fn, cb in later:
            cb(True, None)                   # must not touch the deleted labels
        self.assertEqual(self.win.page_id, "plan")

    def test_no_answer_clock_starts_after_the_password(self):
        pending = []
        self.backend.start_unit = lambda unit, cb: (self.backend.calls.append(("start", unit)),
                                                    pending.append(cb))
        p = self.state(net=dict(NET_METERED))
        find_button(p, "Download only").click()
        find_button(self.win.page, "Download anyway").click()
        real = time.monotonic
        try:
            time.monotonic = lambda: real() + 1000      # a slow password dialog
            self.state(net=dict(NET_METERED))
            self.assertEqual(self.win.page_id, "downloading")
            pending[0]("ok", None)
            self.state(net=dict(NET_METERED),
                       running=["kiri-update-download@metered.service"])
            self.assertEqual(self.win.page_id, "downloading")
        finally:
            time.monotonic = real
        # an old "did not answer" gives way to the unit that runs after all
        self.win.job = None
        self.state()
        self.win.show_result("no-answer")
        self.assertEqual(self.win.page_id, "result")
        self.state(running=["kiri-update-download@metered.service"])
        self.assertEqual(self.win.page_id, "downloading")

    def test_open_pages(self):
        self.state()
        for name, page in self.uiwindow.OPEN_PAGES.items():
            self.win.open_page(name)
            self.assertEqual(self.win.page_id, page)

    # ---- found in the real Plasma session (docs/test-results/phase6/gui-plasma.md) ----
    def test_install_waits_for_the_password_before_warning(self):
        pending = []
        self.backend.start_unit = lambda unit, cb: (self.backend.calls.append(("start", unit)),
                                                    pending.append(cb))
        self.state(plan=make_plan(downloaded=True))
        self.win.show()
        find_button(self.win.page, "Install now").click()
        find_button(self.win.page, "Install now").click()
        self.assertEqual(self.win.page_id, "installing")
        texts = shown_texts(self.win.page)
        self.assertIn("Waiting for permission to install…", texts)
        self.assertNotIn("Do not switch off the computer.", texts)
        pending[0]("ok", None)
        self.state(plan=make_plan(downloaded=True), running=["kiri-update-install.service"],
                   journal={"phase": "snapshotting", "id": "j1"})
        texts = shown_texts(self.win.page)
        self.assertIn("Making a safety copy…", texts)
        self.assertIn("Do not switch off the computer.", texts)

    def test_running_install_warns_even_if_the_answer_is_late(self):
        # Seen in Plasma (2026-12-09): systemd's answer to StartUnit came only after
        # the install had started, and the page said "Waiting for permission" all
        # through it. A running unit must show the warning whatever the answer.
        pending = []
        self.backend.start_unit = lambda unit, cb: (self.backend.calls.append(("start", unit)),
                                                    pending.append(cb))
        self.state(plan=make_plan(downloaded=True))
        self.win.show()
        find_button(self.win.page, "Install now").click()
        find_button(self.win.page, "Install now").click()
        self.state(plan=make_plan(downloaded=True), running=["kiri-update-install.service"],
                   journal={"phase": "installing", "id": "j1"},
                   progress={"stage": "install", "n": 155, "of": 388, "action": "upgrading",
                             "package": "gst-plugins-ugly"})
        texts = shown_texts(self.win.page)
        self.assertNotIn("Waiting for permission to install…", texts)
        self.assertIn("Do not switch off the computer.", texts)
        self.assertEqual(pending and len(pending), 1)      # still unanswered

    def test_repair_waits_for_the_password_before_warning(self):
        pending = []
        self.backend.start_unit = lambda unit, cb: (self.backend.calls.append(("start", unit)),
                                                    pending.append(cb))
        p = self.state(boot={"mode": "safe", "snapshot": 41},
                       journal={"phase": "installing", "started": "2026-12-09T20:14:00+00:00"})
        find_button(p, "Repair and restart (recommended)").click()
        self.assertEqual(self.win.page_id, "restoring")
        texts = shown_texts(self.win.page)
        self.assertIn("Waiting for permission…", texts)
        self.assertNotIn("Do not switch off the computer.", texts)
        pending[0]("ok", None)
        self.win.refresh(self.win.s)
        texts = shown_texts(self.win.page)
        self.assertIn("Do not switch off the computer.", texts)

    def test_admin_action_shows_that_it_runs(self):
        _sticks(self)
        pending = []
        self.backend.admin = lambda args, cb: (self.backend.calls.append(
            ("admin",) + tuple(str(a) for a in args)), pending.append(cb))
        self.state()
        self.win.go("usb-import")
        page = self.win.page
        find_button(page, "Update from this stick").click()
        self.assertFalse(page.isEnabled())             # nothing can be clicked twice
        self.assertIn("Please wait…", shown_texts(page))
        pending[0]("ok", {"count": 37, "held": False})
        self.assertTrue(self.win.page.isEnabled())
        self.assertTrue(any("copied from the stick" in t for t, _w in
                            visible_texts(self.win.page)))
        # a refused password: the page comes back usable through the result page
        self.win.go("usb-import")
        find_button(self.win.page, "Update from this stick").click()
        pending[1]("auth-cancelled", None)
        self.assertEqual(self.win.page_id, "result")
        self.assertTrue(self.win.page.isEnabled())

    def test_look_again_names_sticks_without_updates(self):
        from kiri_update import uiwindow
        fake_drive(os.path.join(uiwindow.media_dir(), "HOLIDAY"))
        self.state()
        self.win.go("usb-import")
        from PyQt6.QtWidgets import QLabel
        texts = [lab.text() for lab in self.win.page.findChildren(QLabel)]
        self.assertIn("There are no kiriOS updates on: HOLIDAY.", texts)

    def test_lan_and_mirrors_go_back_to_settings(self):
        self.state()
        for page in ("lan", "mirrors"):
            self.win.go("settings")
            self.win.go(page)
            find_button(self.win.page, "Back").click()
            self.assertEqual(self.win.page_id, "settings")

    def tearDown(self):
        # Whatever a flow did, it reached the system only through units and admin.
        for c in self.backend.calls:
            self.assertIn(c[0], ("start", "stop", "admin", "reboot", "url", "date-time"))
        super().tearDown()


@need_qt
class TestTray(GuiTest):
    def test_tray_shows_and_hides(self):
        from kiri_update import uitray
        opened = []
        t = uitray.Tray(self.uiwindow.app_icon(), opened.append, user_path=self.user_path)
        user = {}
        self.assertTrue(t.refresh(snapshot(), user))
        self.assertTrue(user["notified"].startswith("plan-"))
        self.assertFalse(t.refresh(snapshot(plan=make_plan(count=0, apps=False)), user))
        self.assertTrue(t.refresh(snapshot(running=["kiri-update-download.service"],
                                           progress={"stage": "download", "total": 4e8,
                                                     "done": 1e8}), user))
        self.assertEqual(t.icon.toolTip(), "Downloading – 100 MB of 400 MB")
        # the size is in the tooltip too, not only in the notification
        t.refresh(snapshot(), user)
        tip = t.icon.toolTip()
        self.assertTrue(tip.startswith("Updates are ready" + chr(10)), tip)
        self.assertIn("MB", tip)
        t.refresh(snapshot(net=dict(NET_UNKNOWN)), user)
        self.assertEqual(t.page_for_click(), "ask")
        t.icon.hide()


class TestSingleInstance(RootTest):
    def test_only_one_process_takes_the_lock(self):
        from kiri_update import uimain
        path = os.path.join(self.tmp, "kiri-update-test.lock")
        self.assertTrue(uimain.take_instance_lock(path))
        try:
            self.assertFalse(uimain.take_instance_lock(path))   # a second copy hands over
        finally:
            os.close(uimain._LOCK.pop())
        self.assertTrue(uimain.take_instance_lock(path))       # released with the process
        os.close(uimain._LOCK.pop())

    def test_bring_forward_remaps_a_window_left_behind(self):
        """Phase 7 Plasma walkthrough: a page handed over from kiri-welcome
        changed the page of a window that stayed behind (KWin only flashed
        its taskbar entry). A visible window that is not active is shown
        again as a new window; an active or hidden one is just shown."""
        from kiri_update import uimain

        class W:
            def __init__(self, visible, active):
                self.visible, self.active, self.calls = visible, active, []

            def isVisible(self):
                return self.visible

            def isActiveWindow(self):
                return self.active

            def hide(self):
                self.calls.append("hide")
                self.visible = False

            def show(self):
                self.calls.append("show")
                self.visible = True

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

    def test_socket_in_private_runtime_dir(self):
        """Never a bare name (Qt would put it in the shared /tmp, where another
        account could take it first)."""
        from unittest import mock
        from kiri_update import uimain
        run = os.path.join(self.tmp, "run-user")
        os.makedirs(run, mode=0o700)
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": run}):
            self.assertEqual(uimain.socket_name(), os.path.join(run, "kiri-update.sock"))
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            self.assertEqual(uimain.socket_name(), "kiri-update-%d" % os.getuid())
        with open(uimain.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("listen(SOCKET)", src)
        self.assertIn("if not server.listen(sock_name):", src)


if __name__ == "__main__":
    unittest.main()
