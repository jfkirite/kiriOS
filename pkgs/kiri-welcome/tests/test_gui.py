"""Offscreen tests of the window (design §15 C): every page renders in English
and in a fake locale (every string marked, longer, with macrons) at 1024x600,
1366x768 and 200 % scaling without sideways scrolling, and the flows (apps,
graphics driver, Windows drives, country, shared folders, first run, live
session) call exactly the expected programs through the allow-list.

KIRI_WELCOME_SHOTS=<dir> saves a PNG of every page; KIRI_REQUIRE_GUI_TESTS=1
makes a missing PyQt6 a failure instead of a skip (the PKGBUILD's check())."""

import json
import os
import re
import subprocess
import sys
import unittest

import kwtest
from kwtest import MARK_L, RootTest

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QFont
    from PyQt6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QScrollArea
    HAVE_QT = True
except ImportError:                                    # pragma: no cover
    HAVE_QT = False

if not HAVE_QT and os.environ.get("KIRI_REQUIRE_GUI_TESTS") == "1":
    raise ImportError("python-pyqt6 is needed for the GUI tests (KIRI_REQUIRE_GUI_TESTS=1)")

from test_pure import HW, MOUNTINFO, OBJECTS                      # noqa: E402

OO = "org.onlyoffice.desktopeditors"
ZOOM = "us.zoom.Zoom"
UUID = "0a1b2c3d-1111-2222-3333-444455556666"
SIZES = ("187000000 nvidia-utils-580.1-1-x86_64.pkg.tar.zst\n"
         "93000000 nvidia-open-lts-580.1-1-x86_64.pkg.tar.zst\n")
LOCALES = "C\nC.utf8\nPOSIX\nen_AU.utf8\nen_NZ.utf8\nen_US.utf8\nfr_FR.utf8\nsm_WS\nto_TO\n"
SHOTS = os.environ.get("KIRI_WELCOME_SHOTS")


@unittest.skipUnless(HAVE_QT, "python-pyqt6 is not installed")
class GuiTest(RootTest):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication(["kiri-welcome-test"])
        cls.app.setFont(QFont("DejaVu Sans", 10))

    def setUp(self):
        super().setUp()
        from kiri_welcome import backend, firstrun, uitext, uiwindow
        self.uiwindow, self.uitext, self.firstrun = uiwindow, uitext, firstrun
        uitext.use_translations(kwtest.null_translations())
        self._fr = (firstrun.protected, firstrun.updates_state)
        firstrun.protected = lambda: True
        firstrun.updates_state = lambda: ("plan", 312000000)
        self.be = backend.FakeBackend()
        self.be.answers.update({
            ("flatpak", "remotes"): (0, "flathub\tverified\n", ""),
            ("kiri-hwdetect", "--json"): (0, json.dumps(HW["turing"]), ""),
            ("kiri-hwdetect", "--check"): (0, "", ""),
            ("pacman", "-Sp"): (0, SIZES, ""),
            ("locale", "-a"): (0, LOCALES, ""),
            ("busctl", "GetManagedObjects"): (0, json.dumps(OBJECTS), ""),
            ("systemctl", "is-enabled"): (0, "enabled\n", ""),
            ("kiri-update-busy", ""): (0, "", ""),
        })
        self.be.streams.update({
            ("worker", "status"): ([{"event": "status", "apps": {
                OO: {"installed": False, "available": True},
                "com.rtosta.zapzap": {"installed": True, "available": True}}}], 0),
            ("worker", "plan"): ([{"event": "plan", "download": 939000000,
                                   "installed": 2380000000}], 0),
            ("worker", "install"): ([{"event": "ready", "total": 939000000},
                                     {"event": "progress", "done": 400000000,
                                      "total": 939000000}, {"event": "done"}], 0),
        })
        from kiri_welcome.paths import P
        self.P = P
        self.be.files[P.MOUNTINFO] = MOUNTINFO
        self.wins = []

    def tearDown(self):
        for w in self.wins:
            w.page_id = "home"          # let it close
            w.close()
            w.deleteLater()
        self.app.processEvents()
        self.firstrun.protected, self.firstrun.updates_state = self._fr
        self.uitext.use_translations(kwtest.null_translations())
        super().tearDown()

    def make(self, live=False, wheel=True, autostarted=False, size=(1024, 600)):
        import datetime as dt
        clock = lambda: dt.datetime(2026, 12, 9, 1, 45, tzinfo=dt.timezone.utc)  # noqa: E731
        w = self.uiwindow.Window(self.be, {"live": live, "wheel": wheel,
                                           "version": "2026.12"}, autostarted=autostarted,
                                 rc_path=self.rc, clock=clock, poll=False)
        w.net = self.be.net()
        w.resize(*size)
        w.show()
        self.wins.append(w)
        return w

    # ---- helpers ---------------------------------------------------------------------------
    def buttons(self, w):
        return [b for b in w.findChildren(QAbstractButton) if b.isVisibleTo(w)]

    def click(self, w, text):
        for b in self.buttons(w):
            if b.text() == text or b.accessibleName() == text:
                self.assertTrue(b.isEnabled(), "button %r is disabled" % text)
                b.click()
                self.app.processEvents()
                return b
        self.fail("no button %r on page %s: %r" % (text, w.page_id,
                                                   [b.text() for b in self.buttons(w)]))

    def button(self, w, text):
        return next((b for b in self.buttons(w) if b.text() == text), None)

    def texts(self, w):
        out = []
        for lab in w.findChildren(QLabel):
            if lab.isVisibleTo(w) and lab.text():
                out.append(lab.text())
        return out

    def has_text(self, w, part):
        return any(part in t for t in self.texts(w))

    def calls_of(self, key):
        path = self.P and __import__("kiri_welcome.launch", fromlist=["x"]).PROGRAMS[key][0]
        return [c for c in self.be.calls if c[0] == path]

    def started(self, key):
        from kiri_welcome import launch
        return [c for c in self.be.started if c[0] == launch.PROGRAMS[key][0]]

    def app_by_id(self, w, i):
        return next(a for a in w.apps if a["id"] == i)

    def no_sideways_scroll(self, w):
        self.app.processEvents()
        sa = w.findChild(QScrollArea)
        need = w.page.minimumSizeHint().width()
        have = sa.viewport().width()
        self.assertLessEqual(need, have, "page %s needs %d px, has %d" % (w.page_id, need,
                                                                           have))


# ---- every page, English and the fake locale ----------------------------------------------

def page_data(w):
    app = next(a for a in w.apps if a["id"] == OO)
    plan = {"download": 939000000, "installed": 2380000000}
    vol = {"path": "/org/freedesktop/UDisks2/block_devices/sdb1", "device": "/dev/sdb1",
           "label": "DATA", "size": 500107862016, "drive": "WDC WD5000", "mounts": []}
    return {
        "connection": {"step": True},
        "drive-locked": {"vol": vol, "error": "wrong fs type, bad option"},
        "graphics-paid": {"size": 280000000, "cost": "unknown"},
        "graphics-confirm": {"size": 280000000},
        "app-checking": {"app": app},
        "app-confirm": {"app": app, "plan": plan, "dec": "ok"},
        "app-paid": {"app": app, "plan": plan, "cost": "metered", "changed": True},
        "app-space": {"app": app, "plan": plan, "free": 1200000000},
        "app-installing": {"app": app, "done": 400000000, "total": 939000000},
        "app-done": {"app": app},
        "app-result": {"app": app, "code": "network", "message": "Could not resolve host"},
        "offline": {"kind": "app"},
        "country": {"code": "NC"},
        "country-confirm": {"code": "NC", "option": "default"},
        "country-done": {"own": True},
        "admin": {"msg": None},
        "result": {"title": "x", "text": "y", "details": "z", "updates": True},
    }


class TestPages(GuiTest):
    def render_all(self, tag, size, check):
        w = self.make(size=size)
        extras = page_data(w)
        for page in self.uiwindow.PAGES:
            if page == "result":
                d = {"title": self.uitext._("Something went wrong"),
                     "text": self.uitext._("Something went wrong in this window. Nothing was "
                                           "changed. Please tell your IT person."),
                     "details": "z", "updates": True}
            else:
                d = extras.get(page, {})
            w.go(page, dict(d))
            self.app.processEvents()
            self.assertEqual(w.page_id, page)
            check(w, page)
            if SHOTS:
                os.makedirs(SHOTS, exist_ok=True)
                w.grab().save(os.path.join(SHOTS, "%s-%dx%d-%s.png" % (tag, size[0], size[1],
                                                                       page)))
        return w

    def test_english(self):
        def check(w, page):
            self.no_sideways_scroll(w)
            self.assertTrue(w.page.title.text())
            for t in self.texts(w):
                self.assertNotIn(MARK_L, t)
            # Qt hides a single '&' in button labels (a mnemonic): every label
            # goes through uitext.mn(), so no rendered button text loses an '&'.
            for b in self.buttons(w):
                self.assertNotIn("&", b.text().replace("&&", ""),
                                 "single '&' in a button on %s: %r" % (page, b.text()))
            amp.extend(b.text() for b in self.buttons(w) if "&&" in b.text())
        amp = []
        for size in ((1024, 600), (1366, 768)):
            self.render_all("en", size, check)
        self.assertIn("Open Region && Language settings", amp)

    def test_fake_locale(self):
        self.uitext.use_translations(kwtest.pseudo_translations())
        seen = []

        def check(w, page):
            self.no_sideways_scroll(w)
            for lab in w.findChildren(QLabel):
                if not lab.isVisibleTo(w) or not lab.text() or lab.property("kiri_data"):
                    continue
                if lab.parent() is not None and lab.parent().property("kiri_data"):
                    continue
                self.assertIn(MARK_L, lab.text(), "untranslated on %s: %r" % (page, lab.text()))
                seen.append(lab.text())
            for b in self.buttons(w):
                if b.text() and not b.property("kiri_data"):
                    self.assertIn(MARK_L, b.text(), "untranslated on %s: %r" % (page, b.text()))
            self.assertIn(MARK_L, w.windowTitle())
        self.render_all("rar-test", (1024, 600), check)
        self.assertTrue(any("ā" in s or "ū" in s for s in seen))

    def test_scaled_200(self):
        """1366x768 at 200 % is 683x384 logical pixels: one column, no sideways scroll;
        and a real QT_SCALE_FACTOR=2 render of the main page in a fresh process."""
        w = self.make(size=(683, 384))
        for page in ("home", "apps", "graphics", "country", "windows-drive", "shares",
                     "first-ready"):
            w.go(page)
            self.no_sideways_scroll(w)
        w.go("home")
        self.app.processEvents()
        grid = w.page.findChild(self.uiwindow.Grid)
        self.assertEqual(grid.cols, 1)
        w.resize(1366, 768)
        self.app.processEvents()
        self.assertEqual(grid.cols, 2)
        env = dict(os.environ, QT_SCALE_FACTOR="2", QT_QPA_PLATFORM="offscreen")
        code = ("import sys,os;sys.path[:0]=%r\n"
                "from PyQt6.QtWidgets import QApplication\n"
                "app=QApplication([])\n"
                "from kiri_welcome import backend,uiwindow\n"
                "w=uiwindow.Window(backend.FakeBackend(),{'live':False,'wheel':True},"
                "rc_path=%r,poll=False)\n"
                "w.resize(683,384);w.show();w.go('home');app.processEvents()\n"
                "pm=w.grab();print(pm.width(),pm.height(),pm.devicePixelRatio())\n"
                "d=os.environ.get('KIRI_WELCOME_SHOTS')\n"
                "d and pm.save(os.path.join(d,'en-1366x768-200pct-home.png'))\n"
                % (sys.path[:], self.rc))
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                           text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        wpx, hpx, dpr = r.stdout.split()
        self.assertEqual(float(dpr), 2.0)
        self.assertEqual(int(wpx), 1366)


# ---- flows ---------------------------------------------------------------------------------

class TestApps(GuiTest):
    def test_list(self):
        w = self.make()
        w.go("apps")
        self.assertTrue(self.has_text(w, "OnlyOffice"))
        self.assertFalse(self.has_text(w, "Zoom"))             # filter on: Zoom hidden
        self.assertTrue(self.has_text(w, "✓ Installed"))   # ZapZap
        w.filter_state = "off"
        w.go("apps")
        self.assertTrue(self.has_text(w, "Zoom"))

    def test_unlimited_install(self):
        w = self.make()
        w.go("apps")
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "app-confirm")
        self.assertTrue(self.has_text(w, "939 MB"))
        self.assertTrue(self.has_text(w, "2.4 GB"))
        self.click(w, "Install")
        self.assertEqual(w.page_id, "app-done")
        from kiri_welcome import launch
        worker = launch.PROGRAMS["worker"][0]
        self.assertIn((worker, "plan", OO), self.be.calls)
        self.assertIn((worker, "install", OO), self.be.calls)
        self.assertFalse(self.calls_of("pkexec"))
        self.click(w, "Open")
        self.assertIn(("/usr/bin/flatpak", "run", OO), self.be.started)

    def test_metered_asks(self):
        self.be.netval["cost"] = "metered"
        w = self.make()
        w.go("apps")
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "app-paid")
        self.assertTrue(self.has_text(w, "mobile data"))
        self.click(w, "Wait for a free connection")
        self.assertEqual(w.page_id, "apps")
        self.assertFalse([c for c in self.be.calls if "install" in c])
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "Download anyway")
        self.assertEqual(w.page_id, "app-done")

    def test_unknown_cost_asks_once(self):
        self.be.netval.update(cost="unknown", nm_metered=0)
        w = self.make()
        w.go("apps")
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "connection")
        self.click(w, "Prepaid / pay per MB")
        self.assertIn(("/usr/bin/pkexec", "/usr/lib/kiri-update/kiri-update-admin",
                       "set-connection-cost", UUID, "metered"), self.be.calls)
        self.assertEqual(w.page_id, "app-paid")

    def test_not_sure_is_paid(self):
        self.be.netval.update(cost="unknown", nm_metered=0)
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "I'm not sure")
        self.assertEqual(self.be.calls[-2][-1] if False else
                         [c for c in self.calls_of("pkexec")][-1][-1], "metered")
        self.assertEqual(w.page_id, "app-paid")

    def test_offline(self):
        self.be.netval["connectivity"] = 1
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "offline")
        self.assertFalse(self.calls_of("worker"))

    def test_update_running(self):
        self.be.answers[("kiri-update-busy", "")] = (1, "locked\n", "")
        w = self.make()
        w.go("apps")
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "result")
        self.assertTrue(self.has_text(w, "An update is running"))
        self.assertFalse([c for c in self.calls_of("worker") if c[1] == "plan"])

    def test_no_space(self):
        self.be.free = 2 * 1000 ** 3
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "app-space")
        self.click(w, "Free up space")
        self.assertIn(("/usr/bin/kiri-update", "--page=free-space"), self.be.started)

    def test_connection_becomes_paid_stops(self):
        self.be.streams[("worker", "install")] = ([{"event": "ready", "total": 939000000}],
                                                  None)
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "Install")
        self.assertEqual(w.page_id, "app-installing")
        self.assertIsNotNone(w.watch)
        w.close()                                   # refused while installing
        self.assertEqual(w.page_id, "app-installing")
        self.be.netval["cost"] = "metered"
        w._watch_fn()
        self.assertIn(("stop", ("/usr/lib/kiri-welcome/kiri-welcome-flatpak", "install", OO)),
                      self.be.calls)
        s = self.be.last_stream
        s.on_line({"event": "error", "code": "cancelled", "message": "cancelled"})
        s.on_exit(1)
        self.assertEqual(w.page_id, "app-paid")
        self.assertTrue(self.has_text(w, "connection changed"))
        self.assertIsNone(w.watch)

    def test_standard_user_waits_for_the_password(self):
        """Plasma walkthrough: behind the student's password dialog the page
        said "Downloading… less than 1 MB of up to 1.1 GB" (the Flathub index
        comes before the password). It now waits until 1 MB has arrived; a
        wheel user sees the download text."""
        self.be.streams[("worker", "install")] = ([{"event": "ready", "total": 939000000},
                                                   {"event": "progress", "done": 0,
                                                    "total": 939000000},
                                                   {"event": "progress", "done": 400000,
                                                    "total": 939000000}], None)
        w = self.make(wheel=False)
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "Install")
        self.assertEqual(w.page_id, "app-installing")
        self.assertTrue(self.has_text(w, "Waiting for the administrator password"))
        self.assertFalse(self.has_text(w, "Downloading"))
        self.be.last_stream.on_line({"event": "progress", "done": 5000000,
                                     "total": 939000000})
        self.assertFalse(self.has_text(w, "Waiting for the administrator password"))
        self.assertTrue(self.has_text(w, "Downloading"))
        w2 = self.make(wheel=True)
        w2.app_install_clicked(self.app_by_id(w2, OO))
        self.click(w2, "Install")
        self.assertFalse(self.has_text(w2, "Waiting for the administrator password"))

    def test_error_and_stop(self):
        self.be.streams[("worker", "install")] = ([{"event": "error", "code": "not-authorised",
                                                    "message": "denied"}], 1)
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "Install")
        self.assertEqual(w.page_id, "app-result")

    def test_live_disabled(self):
        w = self.make(live=True)
        w.go("apps")
        b = self.button(w, "Install…")
        self.assertFalse(b.isEnabled())
        self.assertTrue(w.banner_live.isVisible())


class TestGraphics(GuiTest):
    def test_install(self):
        w = self.make()
        w.go("graphics")
        self.assertTrue(self.has_text(w, "NVIDIA GeForce RTX 2060"))
        self.assertTrue(self.has_text(w, "280 MB"))
        self.click(w, "Install the better driver…")
        self.assertEqual(w.page_id, "graphics-confirm")
        self.click(w, "Install")
        self.assertIn(("/usr/bin/pkexec", "/usr/bin/kiri-hwdetect", "--install"), self.be.calls)
        self.assertEqual(w.page_id, "graphics-done")
        self.click(w, "Restart now")
        self.assertIn("logoutAndReboot", self.be.calls[-1])

    def test_metered(self):
        self.be.netval["cost"] = "metered"
        w = self.make()
        w.go("graphics")
        self.click(w, "Install the better driver…")
        self.assertEqual(w.page_id, "graphics-paid")
        self.click(w, "Download anyway")
        self.click(w, "Install")
        self.assertIn(("/usr/bin/pkexec", "/usr/bin/kiri-hwdetect", "--install",
                       "--allow-metered"), self.be.calls)

    def test_refused_metered_and_cancel(self):
        self.be.answers[("pkexec", "kiri-hwdetect")] = (11, "", "metered")
        w = self.make()
        w.go("graphics")
        self.click(w, "Install the better driver…")
        self.click(w, "Install")
        self.assertEqual(w.page_id, "graphics-paid")
        self.be.answers[("pkexec", "kiri-hwdetect")] = (126, "", "")
        w.gfx_install(True)
        self.assertEqual(w.page_id, "result")
        self.assertTrue(self.has_text(w, "Nothing was changed"))

    def test_battery(self):
        self.be.powerval = (True, 30)
        w = self.make()
        w.go("graphics")
        self.click(w, "Install the better driver…")
        self.assertEqual(w.page_id, "result")
        self.assertTrue(self.has_text(w, "30"))
        self.assertFalse(self.calls_of("pkexec"))

    def test_states(self):
        for name, want in (("intel", "right graphics driver"), ("kepler", "right graphics")):
            self.be.answers[("kiri-hwdetect", "--json")] = (0, json.dumps(HW[name]), "")
            w = self.make()
            w.go("graphics")
            self.assertTrue(self.has_text(w, want), name)
        self.be.answers[("kiri-hwdetect", "--json")] = (2, "", "cannot read")
        w = self.make()
        w.go("graphics")
        self.assertTrue(self.has_text(w, "couldn't read"))
        self.be.answers[("kiri-hwdetect", "--json")] = (0, json.dumps(HW["maxwell"]), "")
        self.be.answers[("pacman", "-Sp")] = (1, "", "error: target not found")
        w = self.make()
        w.go("graphics")
        self.assertTrue(self.has_text(w, "Run on discrete GPU"))
        self.assertTrue(self.has_text(w, "Install updates first"))
        self.assertFalse(self.button(w, "Install the better driver…").isEnabled())

    def test_vm_and_other_maker_in_plain_words(self):
        """Phase 7 walkthrough: no PCI ids on the page, only under Details for IT support."""
        from PyQt6.QtWidgets import QPlainTextEdit
        from test_pure import PCI_IDS
        self.be.answers[("kiri-hwdetect", "--json")] = (0, json.dumps(HW["vm"]), "")
        w = self.make()
        w.go("graphics")
        self.assertTrue(self.has_text(w, "• Graphics: virtual machine display"))
        self.assertFalse(any(re.search(r"1af4|1050|vendor|model", t) for t in self.texts(w)))
        box = [b for b in w.page.findChildren(QPlainTextEdit)][0]
        self.assertFalse(box.isVisibleTo(w))
        self.assertIn("1af4:1050", box.toPlainText())
        self.click(w, "Details for IT support")
        self.assertTrue(box.isVisibleTo(w))
        self.write("usr/share/hwdata/pci.ids", PCI_IDS)
        self.be.answers[("kiri-hwdetect", "--json")] = (0, json.dumps(HW["matrox"]), "")
        w = self.make()
        w.go("graphics")
        self.assertTrue(self.has_text(w, "• Graphics card made by Matrox Electronics Systems "
                                         "Ltd. – no extra driver needed"))
        self.assertTrue(self.has_text(w, "right graphics driver"))

    def test_live(self):
        w = self.make(live=True)
        w.go("graphics")
        self.assertFalse(self.button(w, "Install the better driver…").isEnabled())


class TestWindowsDrive(GuiTest):
    def test_locked_then_read_only(self):
        self.be.answers[("busctl", "Mount")] = (1, "", "wrong fs type, bad option, bad "
                                                       "superblock on /dev/sdb1")
        w = self.make()
        w.go("windows-drive")
        self.assertTrue(self.has_text(w, "DATA"))
        self.assertTrue(self.has_text(w, "Open, read-only"))     # sda3 in MOUNTINFO
        self.click(w, "Open")
        self.assertEqual(w.page_id, "drive-locked")
        self.be.answers[("busctl", "Mount")] = (0, '{"type":"s","data":["/run/media/t/DATA"]}',
                                                "")
        self.click(w, "Open it to read and copy files")
        mounts = [c for c in self.calls_of("busctl") if "Mount" in c]
        self.assertEqual(mounts[0][-1], "0")
        self.assertEqual(mounts[1][-4:], ("1", "options", "s", "ro"))
        for c in mounts:
            self.assertNotIn("force", " ".join(c))
        self.assertIn(("/usr/bin/dolphin", "--new-window", "--", "/run/media/t/DATA"),
                      self.be.started)

    def test_mounted_read_only_by_driver(self):
        self.be.answers[("busctl", "Mount")] = (0, '{"type":"s","data":["/run/media/t/DATA"]}',
                                                "")
        self.be.files[self.P.MOUNTINFO] = MOUNTINFO + (
            "99 22 8:17 / /run/media/t/DATA ro,nosuid - fuseblk /dev/sdb1 ro\n")
        w = self.make()
        w.go("windows-drive")
        self.click(w, "Open")
        self.assertEqual(w.page_id, "drive-locked")
        self.assertTrue(self.has_text(w, "read-only"))
        self.click(w, "Show me step by step")
        self.assertIn(("/usr/bin/xdg-open",
                       "file:///usr/share/doc/kirios/user-guide.html#windows-drives"),
                      self.be.started)

    def test_none(self):
        self.be.answers[("busctl", "GetManagedObjects")] = (0, '{"data":[{}]}', "")
        w = self.make()
        w.go("windows-drive")
        self.assertTrue(self.has_text(w, "No Windows drive was found"))


class TestCountry(GuiTest):
    def test_fiji(self):
        w = self.make()
        w.go("country", {"code": "FJ"})
        self.assertTrue(self.has_text(w, "UTC+12"))
        self.click(w, "Use these settings")
        self.assertEqual(w.page_id, "country-confirm")
        self.click(w, "Change it")
        tz = [c for c in self.calls_of("busctl") if "SetTimezone" in c]
        self.assertEqual(tz[0][-2:], ("Pacific/Fiji", "true"))
        loc = [c for c in self.calls_of("busctl") if "SetLocale" in c][0]
        self.assertIn("LANG=en_NZ.UTF-8", loc)
        self.assertIn("LC_TIME=en_AU.UTF-8", loc)
        self.assertEqual(w.page_id, "country-done")
        self.click(w, "Sign out now")
        self.assertEqual(self.be.calls[-1][-1], "logout")

    def test_same_zone_only_locale(self):
        w = self.make()
        w.go("country", {"code": "CK"})
        self.click(w, "Use these settings")
        self.click(w, "Change it")
        self.assertFalse([c for c in self.calls_of("busctl") if "SetTimezone" in c])

    def test_refused(self):
        self.be.answers[("busctl", "SetTimezone")] = (1, "", "Access denied")
        w = self.make()
        w.go("country-confirm", {"code": "TO"})
        self.click(w, "Change it")
        self.assertEqual(w.page_id, "result")
        self.assertFalse([c for c in self.calls_of("busctl") if "SetLocale" in c])
        # Plasma walkthrough: Back keeps the user's choice (it used to go back
        # to the country the computer is set to, so the choice was lost).
        self.click(w, "Back")
        self.assertEqual(w.page_id, "country")
        self.assertEqual(w.findChild(QComboBox, "country").currentData(), "TO")

    def test_missing_locale_disabled(self):
        self.be.answers[("locale", "-a")] = (0, "C\nen_NZ.utf8\n", "")
        w = self.make()
        w.go("country", {"code": "FJ"})
        self.assertFalse(self.button(w, "Use these settings").isEnabled())

    def test_french_and_second(self):
        w = self.make()
        w.go("country", {"code": "NC"})
        self.assertTrue(self.has_text(w, "desktop stays in English") or
                        self.button(w, "Use French for everything") is not None)
        w.go("country-confirm", {"code": "WS", "option": "second"})
        self.click(w, "Change it")
        loc = [c for c in self.calls_of("busctl") if "SetLocale" in c][-1]
        self.assertIn("LC_MONETARY=sm_WS", loc)
        self.assertIn("LANG=en_NZ.UTF-8", loc)

    def test_live(self):
        w = self.make(live=True)
        w.go("country")
        self.assertTrue(self.has_text(w, "Install kiriOS first"))


class TestShares(GuiTest):
    def test_open_and_recent(self):
        w = self.make()
        w.go("shares")
        w._share_edit.setText("\\\\office-pc\\documents")
        self.click(w, "Open")
        self.assertIn(("/usr/bin/dolphin", "--new-window", "--", "smb://office-pc/documents"),
                      self.be.started)
        self.assertTrue(self.has_text(w, "Add to Places"))
        self.assertEqual(self.firstrun.recent_shares(self.rc), ["smb://office-pc/documents"])
        self.assertIsNotNone(self.button(w, "\\\\office-pc\\documents"))

    def test_bad(self):
        w = self.make()
        w.go("shares")
        w._share_edit.setText("-oProxyCommand=x")
        self.click(w, "Open")
        self.assertTrue(self.has_text(w, "doesn't look like"))
        self.assertFalse(self.started("dolphin"))
        self.click(w, "Look for shared folders on this network")
        self.assertIn(("/usr/bin/dolphin", "--new-window", "--", "smb://"), self.be.started)


class TestFirstRun(GuiTest):
    def test_steps_and_close(self):
        w = self.make(autostarted=True)
        w.start_firstrun()
        self.assertEqual(w.page_id, "first-hello")
        self.assertFalse(w.box.isChecked())
        self.click(w, "Start")
        self.assertEqual(w.page_id, "first-country")
        self.assertTrue(self.has_text(w, "Cook Islands"))
        self.click(w, "Yes, this is right")
        self.assertEqual(w.page_id, "first-ready")          # unlimited: no question
        self.assertTrue(self.has_text(w, "a better graphics driver") or
                        self.has_text(w, "right graphics driver"))
        self.assertTrue(self.has_text(w, "Printing"))
        self.assertTrue(self.has_text(w, "312 MB"))
        self.click(w, "Finish")
        self.assertEqual(w.page_id, "home")
        self.assertIs(self.firstrun.show_on_startup(self.rc), False)

    def test_question_when_unknown(self):
        self.be.netval.update(cost="unknown", nm_metered=0)
        w = self.make(autostarted=True)
        w.start_firstrun()
        self.click(w, "Start")
        self.click(w, "Yes, this is right")
        self.assertEqual(w.page_id, "connection")
        self.click(w, "Unlimited data")
        self.assertEqual([c for c in self.calls_of("pkexec")][-1][-1], "unlimited")
        self.assertEqual(w.page_id, "first-ready")

    def test_box_ticked_keeps_autostart(self):
        w = self.make(autostarted=True)
        w.box.setChecked(True)
        w.close()
        self.assertIs(self.firstrun.show_on_startup(self.rc), True)

    def test_menu_start_leaves_setting(self):
        w = self.make(autostarted=False)
        w.go("home")
        w.close()
        self.assertIsNone(self.firstrun.show_on_startup(self.rc))


class TestHome(GuiTest):
    def test_buttons_and_keys(self):
        w = self.make()
        w.go("home")
        self.click(w, "Printer or scanner")
        self.assertEqual(w.page_id, "printers")
        self.click(w, "Open printer settings")
        self.assertIn(("/usr/bin/kcmshell6", "kcm_printer_manager"), self.be.started)
        self.click(w, "My printer isn't found")
        self.assertEqual(w.page_id, "printer-help")
        w.escape()
        self.assertEqual(w.page_id, "printers")
        w.escape()
        self.assertEqual(w.page_id, "home")
        for page in ("calls", "updates", "help", "admin"):
            w.go(page)
        w.go("updates")
        self.click(w, "Connect to the office update cache")
        self.assertIn(("/usr/bin/kiri-update", "--page=lan"), self.be.started)

    def test_live_admin(self):
        w = self.make(live=True)
        w.go("home")
        self.assertFalse(self.button(w, "Users").isEnabled())
        self.assertFalse(w.box.isVisible())
        self.click(w, "Install kiriOS")
        self.assertIn(("/usr/bin/gtk-launch", "kiri-install"), self.be.started)

    def test_admin_filter(self):
        w = self.make()
        w.go("admin")
        self.click(w, "Show all apps")
        self.assertIn(("/usr/bin/flatpak", "remote-modify", "--system", "--subset=", "flathub"),
                      self.be.calls)
        self.assertIn(("/usr/bin/flatpak", "update", "--appstream", "--system",
                       "--noninteractive", "flathub"), self.be.calls)
        self.assertEqual(w.filter_state, "off")
        self.assertTrue(self.has_text(w, "Close Discover"))

    def test_printer_brand_links(self):
        w = self.make()
        w.go("printer-help", {"brand": "brother"})
        b = [x for x in self.buttons(w) if x.text().startswith("Open ")][0]
        b.click()
        self.assertTrue(self.started("firefox")[-1][2].startswith("https://"))


# ---- review of 2026-12-09 ------------------------------------------------------------------

class TestReviewFixes(GuiTest):
    def key(self, widget, k):
        from PyQt6.QtTest import QTest
        QTest.keyClick(widget, k)
        self.app.processEvents()

    def focus(self, w):
        f = w.focusWidget()
        self.assertIsNotNone(f, "no focus on %s" % w.page_id)
        return f

    # 1. the connection watch: kiri-update's rule
    def test_watch_ignores_failed_snapshot_and_connectivity(self):
        self.be.streams[("worker", "install")] = ([{"event": "ready", "total": 939000000}],
                                                  None)
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "Install")
        self.assertEqual(w.page_id, "app-installing")
        stops = lambda: [c for c in self.be.calls if c[0] == "stop"]   # noqa: E731
        self.be.netval = None                       # busctl timed out
        w._watch_fn()
        self.be.netval = {"connectivity": 1, "cost": "unmetered", "uuid": UUID,
                          "name": "Office Wi-Fi", "nm_metered": 2, "saved": None}
        w._watch_fn()                               # NM's LIMITED recheck
        self.be.netval["connectivity"] = 3          # PORTAL
        w._watch_fn()
        self.assertEqual(stops(), [])
        self.assertEqual(w.page_id, "app-installing")
        self.be.netval.update(connectivity=4, cost="unknown")
        w._watch_fn()
        self.assertEqual(len(stops()), 1)

    # 5. the size check: 60 s limit, English messages
    def test_plan_has_a_time_limit_install_has_none(self):
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.click(w, "Install")
        self.assertEqual(self.be.timeouts[("worker", "plan")], 60000)
        self.assertEqual(self.be.timeouts[("worker", "install")], 0)

    def test_plan_timeout_gives_try_again(self):
        self.be.streams[("worker", "plan")] = ([], None)
        w = self.make()
        w.app_install_clicked(self.app_by_id(w, OO))
        self.assertEqual(w.page_id, "app-checking")
        s = self.be.last_stream
        s.on_line({"event": "error", "code": "network", "message": "no answer"})
        s.on_exit(-1)
        self.assertEqual(w.page_id, "app-result")
        self.assertIsNotNone(self.button(w, "Try again"))

    def test_real_stream_timeout_and_c_locale(self):
        import time
        from kiri_welcome import backend, launch
        fake = os.path.join(self.tmp, "fake-worker")
        with open(fake, "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/python3\nimport json, os, sys, time\n"
                    "print(json.dumps({'event': 'env', 'lc_all': os.environ.get('LC_ALL'),"
                    " 'language': os.environ.get('LANGUAGE')}), flush=True)\n"
                    "time.sleep(30)\n")
        os.chmod(fake, 0o755)
        old = dict(launch.PROGRAMS), dict(launch.PATHS)
        launch.PROGRAMS["worker"] = (fake, "kiri-welcome")
        launch.PATHS[fake] = "worker"
        old_lang = os.environ.get("LANGUAGE")
        os.environ["LANGUAGE"] = "fr"
        try:
            be = backend.Backend()
            events, done = [], {}
            t0 = time.monotonic()
            be.stream([fake, "plan", OO], events.append, lambda rc: done.setdefault("rc", rc),
                      1500)
            while "rc" not in done and time.monotonic() - t0 < 20:
                self.app.processEvents()
                time.sleep(0.02)
        finally:
            launch.PROGRAMS.clear()
            launch.PROGRAMS.update(old[0])
            launch.PATHS.clear()
            launch.PATHS.update(old[1])
            if old_lang is None:
                os.environ.pop("LANGUAGE", None)
            else:
                os.environ["LANGUAGE"] = old_lang
        self.assertIn("rc", done, "the worker was not stopped")
        self.assertLess(time.monotonic() - t0, 15)
        env = [e for e in events if e.get("event") == "env"]
        self.assertEqual(env[0]["lc_all"], "C.UTF-8")
        self.assertIsNone(env[0]["language"])
        self.assertIn("network", [e.get("code") for e in events if e.get("event") == "error"])

    # 6. battery: unknown power is refused, as kiri-update does
    def test_unknown_power_refused(self):
        self.be.powerval = (None, None)
        w = self.make()
        w.go("graphics")
        self.click(w, "Install the better driver…")
        self.assertEqual(w.page_id, "result")
        self.assertTrue(self.has_text(w, "can't tell whether the charger"))
        self.assertFalse(self.calls_of("pkexec"))
        self.be.powerval = (False, None)            # a desktop PC: on mains power
        w.go("graphics")
        self.click(w, "Install the better driver…")
        self.assertEqual(w.page_id, "graphics-confirm")

    # 3/14. the first-run steps and Esc
    def test_esc_ends_firstrun(self):
        w = self.make(autostarted=True)
        w.start_firstrun()
        self.click(w, "Start")
        self.assertEqual(w.page_id, "first-country")
        w.escape()
        self.assertEqual(w.page_id, "home")
        self.assertIsNone(w.flow)
        self.assertIs(self.firstrun.show_on_startup(self.rc), False)
        w.go("country")
        w.country_cancel()
        self.assertEqual(w.page_id, "home")
        w.go("country-done", {})
        self.click(w, "Later")
        self.assertEqual(w.page_id, "home")

    def test_esc_inside_firstrun_steps(self):
        self.be.netval.update(cost="unknown", nm_metered=0)
        w = self.make(autostarted=True)
        w.start_firstrun()
        self.click(w, "Start")
        self.click(w, "Change")
        self.assertEqual(w.page_id, "country")
        w.escape()                                  # = Cancel: on to the next step
        self.assertEqual(w.page_id, "connection")
        self.assertEqual(w.flow, "firstrun")
        w.escape()                                  # = Skip
        self.assertEqual(w.page_id, "first-ready")
        self.assertFalse(self.calls_of("pkexec"))
        w.escape()                                  # = Finish
        self.assertEqual(w.page_id, "home")
        self.assertIsNone(w.flow)

    def test_home_ends_flow(self):
        w = self.make()
        w.start_firstrun()
        w.go("help")
        self.click(w, "Back")
        self.assertIsNone(w.flow)

    # 9. the admin page and a custom Flathub filter
    def test_admin_other_filter(self):
        self.be.answers[("flatpak", "remotes")] = (0, "flathub\tmy-own-subset\n", "")
        w = self.make()
        w.go("admin")
        self.assertEqual(w.filter_state, "other")
        self.assertTrue(self.has_text(w, "different Flathub filter"))
        self.assertFalse(self.has_text(w, "all Flathub apps are shown"))
        self.assertIsNone(self.button(w, "Show all apps"))
        self.click(w, "Show only verified apps")
        self.assertIn(("/usr/bin/flatpak", "remote-modify", "--system", "--subset=verified",
                       "flathub"), self.be.calls)

    def test_admin_texts(self):
        w = self.make()
        w.filter_state = "off"
        w.go("admin")
        self.assertTrue(self.has_text(w, "including unverified ones"))
        self.assertFalse(self.has_text(w, "Turning this off"))
        self.assertIsNotNone(self.button(w, "Make this computer the office update cache…"))

    # 11–13, 21. keyboard
    def test_enter_presses_every_button(self):
        from PyQt6.QtWidgets import QPushButton
        w = self.make()
        extras = page_data(w)
        for page in self.uiwindow.PAGES:
            w.go(page, dict(extras.get(page, {"title": "t", "text": "x"})))
            self.app.processEvents()
            for b in w.findChildren(QPushButton):
                if b.isVisibleTo(w):
                    self.assertTrue(b.autoDefault() or b.isDefault(),
                                    "Enter does nothing on %r (%s)" % (b.text(), page))
        w.go("home")
        f = self.focus(w)
        self.assertEqual(f.accessibleName(), "Printer or scanner")
        self.key(f, Qt.Key.Key_Return)
        self.assertEqual(w.page_id, "printers")
        self.key(self.focus(w), Qt.Key.Key_Enter)
        self.assertIn(("/usr/bin/kcmshell6", "kcm_printer_manager"), self.be.started)

    def test_selectors_keep_the_focus(self):
        from PyQt6.QtWidgets import QComboBox, QRadioButton
        w = self.make()
        w.go("country", {"code": "CK"})
        combo = self.focus(w)
        self.assertIsInstance(combo, QComboBox)
        self.assertEqual(combo.objectName(), "country")
        before = combo.currentData()
        self.key(combo, Qt.Key.Key_Down)
        f = self.focus(w)
        self.assertEqual(f.objectName(), "country")
        self.assertNotEqual(f.currentData(), before)
        self.assertEqual(w.data["code"], f.currentData())
        # radio buttons (French territory)
        w.go("country", {"code": "NC"})
        w.findChild(QRadioButton, "option-french").click()
        self.app.processEvents()
        self.assertEqual(self.focus(w).objectName(), "option-french")
        self.assertEqual(w.data["option"], "french")
        # time zones (Kiribati has three)
        w.go("country", {"code": "KI"})
        zc = w.findChild(QComboBox, "zone")
        self.assertIsNotNone(zc)
        zc.setFocus()
        self.key(zc, Qt.Key.Key_Down)
        self.assertEqual(self.focus(w).objectName(), "zone")
        # printer brands
        w.go("printer-help")
        bc = w.findChild(QComboBox, "brand")
        bc.setFocus()
        self.key(bc, Qt.Key.Key_Down)
        self.assertEqual(self.focus(w).objectName(), "brand")
        self.assertEqual(w.data["brand"], self.focus(w).currentData())

    def test_first_focus(self):
        from PyQt6.QtWidgets import QLineEdit
        w = self.make()
        w.go("shares")
        self.assertIsInstance(self.focus(w), QLineEdit)
        w.go("first-ready")
        self.assertEqual(self.focus(w).text(), "Finish")
        w.go("connection", {"step": True})
        self.assertEqual(self.focus(w).text(), "I'm not sure")
        w.go("country-done", {})
        self.assertEqual(self.focus(w).text(), "Later")
        w.go("graphics-done")
        self.assertEqual(self.focus(w).text(), "Later")
        w.go("app-paid", page_data(w)["app-paid"])
        self.assertEqual(self.focus(w).text(), "Wait for a free connection")

    def test_shortcuts_shown(self):
        w = self.make()
        w.go("home")
        grid = w.page.findChild(self.uiwindow.Grid)
        first = grid.buttons[0]
        from PyQt6.QtGui import QKeySequence
        self.assertEqual(first.shortcut(), QKeySequence("Alt+1"))
        self.assertTrue(first.key.text())
        self.assertTrue(first.key.isVisibleTo(w))

    # 2. French for everything
    def test_french_for_everything(self):
        w = self.make()
        w.go("country", {"code": "NC", "option": "french"})
        self.assertTrue(self.has_text(w, "in French after you sign out"))
        self.click(w, "Use these settings")
        self.click(w, "Change it")
        loc = [c for c in self.calls_of("busctl") if "SetLocale" in c][-1]
        self.assertIn("LC_MESSAGES=fr_FR.UTF-8", loc)
        self.assertIn("LANG=en_NZ.UTF-8", loc)

    # 22. the language line
    def test_language_line(self):
        w = self.make()
        w.go("country", {"code": "NC"})
        self.assertFalse(self.has_text(w, "stays as it is"))
        self.assertFalse(self.has_text(w, "Keyboard: US"))
        w.go("country", {"code": "CK"})
        self.assertTrue(self.has_text(w, "The language of the desktop stays as it is."))

    # 17, 19, 20. words
    def test_words(self):
        w = self.make()
        w.go("calls")
        self.assertIsNotNone(self.button(w, "Test my microphone and speakers"))
        self.assertTrue(self.has_text(w, "Unofficial apps for Teams"))
        w.go("home")
        self.assertTrue(self.has_text(w, "apps for Teams and WhatsApp"))
        w.filter_state = "off"
        w.go("apps")
        self.assertEqual(len([t for t in self.texts(w) if t.startswith("! Unofficial app")]),
                         2)                          # Portal for Teams, ZapZap
        self.assertTrue(self.has_text(w, "! Not checked by Flathub."))      # Zoom
        w.go("app-space", page_data(w)["app-space"])
        self.assertTrue(self.has_text(w, "up to 2.4 GB"))                   # as app-confirm
        self.assertTrue(self.has_text(w, "keeps 1 GB free"))
        self.assertFalse(self.has_text(w, "3.4 GB"))


if __name__ == "__main__":
    unittest.main()
