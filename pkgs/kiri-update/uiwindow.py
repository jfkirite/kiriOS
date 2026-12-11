"""The "Updates" window (design §3), PyQt6 Widgets.

Every page of design §3 is a method p_<page id>. Which page shows comes from
uimodel.decide() (files + running units), unless the user is in the middle of
something (a question, a confirmation, settings), which is kept in
``self.override`` until they leave it.

Root work happens only through uibackend: StartUnit/StopUnit of the fixed
units and pkexec kiri-update-admin. Progress comes from progress.json, the
outcome of a unit from status.json (the helper's JSON result).
"""

import datetime as _dt
import json
import os
import shutil
import time

from PyQt6.QtCore import QDateTime, QLocale, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMainWindow, QPlainTextEdit, QProgressBar, QPushButton,
                             QRadioButton, QScrollArea, QVBoxLayout, QWidget)

from . import brand, uibackend, uimodel, uitext
from . import plan as planmod, power as powermod
from .codes import KiriError
from .paths import P
from .uitext import _, mn, ngettext

# Every page the window can show (the offscreen tests render each one).
PAGES = (
    "live", "checking", "downloading", "installing", "apps-running", "restoring",
    "safe-boot", "reboot-needed", "older-snapshot", "failed-checks", "unfinished",
    "finish-pending",
    "unfinished-unprotected", "repaired", "finished", "never-checked", "uptodate",
    "needs-maintainer", "hold", "plan", "ask-connection", "metered-check", "metered-download",
    "confirm-install", "confirm-unprotected", "paused", "downloaded", "done", "apps-done",
    "restarting", "result", "changes", "notice", "details", "settings", "lan", "mirrors",
    "usb-import", "usb-export", "free-space", "undo",
)
# Pages that are only shown while the user is doing something (kept as override).
INPUT_PAGES = ("settings", "lan", "mirrors", "usb-import", "usb-export", "free-space", "undo",
               "changes", "notice", "details")
# Pages "--page=" may open (the Phase 7 welcome app uses lan, usb, mirrors).
OPEN_PAGES = {"lan": "lan", "usb": "usb-import", "usb-export": "usb-export",
              "mirrors": "mirrors", "settings": "settings", "undo": "undo",
              "free-space": "free-space"}

VERBS = {"check": ("check",), "download": ("download",), "install": ("install", "finish"),
         "apps": ("apps",), "restore": ("restore",)}
NEWS_URL = "https://archlinux.org/news/"
# After "Repair and restart", "Put it back" or "Undo": seconds before the computer
# restarts by itself (Plasma run 2026-12-09: a wheel user needs no password, so
# without this the computer restarted right after the click with no notice).
RESTART_SECONDS = 30
CHECK_COST = 10 * 1000 * 1000          # "Checking for updates downloads about 10 MB."


# ---- locale-aware formatting -------------------------------------------------------------

def install_qt_formatting(locale=None):
    """Numbers and dates in the user's locale (QLocale), for uitext."""
    loc = locale or QLocale()

    def num(x, decimals=0):
        return loc.toString(float(x), "f", decimals)

    def date(d, fmt):
        q = QDateTime.fromSecsSinceEpoch(int(d.timestamp()))
        # TRANSLATORS: Qt date formats (dddd = weekday, d = day, MMMM = month,
        # HH:mm = time). Change the order to suit your language.
        pattern = _("dddd d MMMM") if fmt == "day" else _("dddd d MMMM, HH:mm")
        return loc.toString(q, pattern)

    uitext.format_number = num
    uitext.format_date = date


def app_icon() -> QIcon:
    for name in ("org.kirios.Update", "system-software-update"):
        ic = QIcon.fromTheme(name)
        if not ic.isNull():
            return ic
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#1d6fa5"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setPen(QPen(QColor("white"), 6))
    p.drawArc(16, 16, 32, 32, 60 * 16, 280 * 16)
    p.drawLine(46, 14, 46, 26)
    p.drawLine(46, 26, 34, 26)
    p.end()
    return QIcon(pm)


def status_sig(s):
    st = (s or {}).get("status") or {}
    return (st.get("updated"), json.dumps(st.get("result"), sort_keys=True, default=str),
            json.dumps(((s or {}).get("state") or {}).get("last_result"), sort_keys=True,
                       default=str))


def _result_of(s):
    """(verb, code, payload) of the helper's last result, from status.json, or
    from state.json's last_result when status.json was republished without it."""
    st = (s or {}).get("status") or {}
    r = st.get("result")
    if isinstance(r, dict) and r.get("verb"):
        code = r.get("code")
        return r["verb"], code, r.get("result") if code == "ok" else r.get("detail")
    lr = ((s or {}).get("state") or {}).get("last_result") or {}
    if lr.get("verb"):
        return lr["verb"], lr.get("code"), None
    return None, None, None


# USB sticks: in uimodel (no Qt), so the tray check at login and after a stick is
# plugged in can use them without loading Qt.
media_dir = uimodel.media_dir
mounted_sticks = uimodel.mounted_sticks
sticks_with_updates = uimodel.sticks_with_updates


def cache_dir_bytes():
    total = 0
    try:
        with os.scandir(P.PKG_CACHE) as it:
            for e in it:
                if e.is_file(follow_symlinks=False) and ".pkg.tar." in e.name:
                    total += e.stat(follow_symlinks=False).st_size
    except OSError:
        pass
    return total


def free_bytes(path="/"):
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


# ---- small widgets -----------------------------------------------------------------------

def _label(text, size_delta=0, bold=False, wrap=True, data=False):
    lab = QLabel(text)
    lab.setTextFormat(Qt.TextFormat.PlainText)
    lab.setWordWrap(wrap)
    if size_delta or bold:
        f = QFont(lab.font())
        if size_delta:
            f.setPointSizeF(max(6.0, f.pointSizeF() + size_delta))
        if bold:
            f.setWeight(QFont.Weight.Bold)
        lab.setFont(f)
    if data:
        lab.setProperty("kiri_data", True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return lab


class Page(QWidget):
    """A page: a title, paragraphs, boxes and a row of buttons."""

    def __init__(self, title, page_id):
        super().__init__()
        self.setObjectName("page-" + page_id)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(28, 22, 28, 22)
        self.v.setSpacing(12)
        self.title = _label(title, 6, True)
        self.title.setObjectName("title")
        self.v.addWidget(self.title)
        self.buttons_row = None

    def para(self, text, kind=None, data=False):
        lab = _label(text, bold=(kind == "strong"), data=data)
        if kind == "small":
            f = QFont(lab.font())
            f.setPointSizeF(max(6.0, f.pointSizeF() - 1))
            f.setItalic(True)
            lab.setFont(f)
        if kind == "warn":
            box = QFrame()
            box.setObjectName("warn")
            box.setStyleSheet("QFrame#warn { background: #fff4ce; border: 1px solid #d9a400;"
                              " border-radius: 6px; } QFrame#warn QLabel { color: #2b2100; }")
            h = QHBoxLayout(box)
            h.setContentsMargins(12, 10, 12, 10)
            h.addWidget(lab)
            self.v.addWidget(box)
        else:
            self.v.addWidget(lab)
        return lab

    def add(self, w):
        self.v.addWidget(w)
        return w

    def buttons(self, items):
        """items: [(text, slot, primary)]; returns the buttons."""
        row = QHBoxLayout()
        row.setSpacing(10)
        out = []
        for text, slot, primary in items:
            b = QPushButton(mn(text))
            b.setMinimumHeight(38)
            if primary:
                b.setDefault(True)
                brand.primary(b)
                f = QFont(b.font())
                f.setWeight(QFont.Weight.Bold)
                b.setFont(f)
            if slot is not None:
                b.clicked.connect(slot)
            row.addWidget(b)
            out.append(b)
        row.addStretch(1)
        self.v.addLayout(row)
        return out

    def links(self, items):
        row = QHBoxLayout()
        row.setSpacing(4)
        for text, slot in items:
            b = QPushButton(mn(text))
            b.setFlat(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("QPushButton { color: palette(link); text-decoration: underline;"
                            " border: none; padding: 4px; }")
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        self.v.addLayout(row)

    def busy(self):
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setMinimumHeight(18)
        self.v.addWidget(bar)
        return bar

    def end(self):
        self.v.addStretch(1)

    def working(self, text):
        """An admin action runs (its password dialog may be open first): the page
        is greyed out, so nothing is clicked twice, and a busy bar shows it."""
        self.setEnabled(False)
        lab = _label(text)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setMinimumHeight(18)
        at = self.v.count()
        last = self.v.itemAt(at - 1) if at else None
        if last is not None and last.spacerItem() is not None:
            at -= 1                           # above the stretch that end() added
        self.v.insertWidget(at, lab)
        self.v.insertWidget(at + 1, bar)
        return lab, bar

    def done_working(self, shown):
        try:
            for w in shown:
                w.hide()
                self.v.removeWidget(w)
                w.deleteLater()
            self.setEnabled(True)
        except RuntimeError:                  # the page was already replaced and deleted
            pass


# ---- the window --------------------------------------------------------------------------

class Window(QMainWindow):
    def __init__(self, backend, reader=None, user_path=None, clock=None, poll=True):
        super().__init__()
        self.backend = backend
        self.reader = reader or uimodel.read_files
        self.user_path = user_path
        self.clock = clock or (lambda: _dt.datetime.now(_dt.timezone.utc))
        self.user = uimodel.load_user(user_path)
        self.s = None
        self.override = None          # (page, data) while the user is doing something
        self.job = None               # the unit this window started and waits for
        self.flow = None              # download / install choices being carried out
        self.sel = {"system": True, "apps": True}
        self.retry = None             # what "Try again" does
        self.page_id = None
        self.page = None
        self._key = None
        self._update = None
        self._gen = 0                 # page generation: callbacks of a page that is gone do nothing
        self._restart_n = 0           # restart countdowns (restart_soon)
        self._restart_deadlines = {}
        self.setWindowTitle(_("Updates"))
        self.setWindowIcon(app_icon())
        brand.apply(self)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = brand.header(_("Updates"))
        outer.addWidget(self.header)
        outer.addWidget(self.scroll, 1)
        self.setCentralWidget(central)
        self.resize(780, 600)
        self.timer = None
        if poll:
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.refresh)
            self.timer.start(700)

    # ---- state ------------------------------------------------------------------------
    def collect(self):
        s = self.reader()
        ex = self.backend.snapshot_extras()
        s["units"] = ex.get("units") or {}
        s["running"] = uibackend.running_units(s["units"])
        s["net"] = ex.get("net")
        s["power"] = ex.get("power") or (None, None)
        return s

    def save_user(self):
        uimodel.save_user(self.user, self.user_path)

    def now(self):
        return self.clock()

    def current(self, s):
        if self.job:
            return {"check": "checking", "download": "downloading", "install": "installing",
                    "apps": "apps-running", "restore": "restoring"}[self.job["kind"]], \
                {"unit": self.job["unit"]}
        kind, unit = uimodel.job_of(s.get("running"))
        if kind in ("install", "restore") and (not self.override or
                                               self.override[0] != "restarting"):
            return uimodel.decide(s, self.user, self.now())
        if kind and self.override and self.override[0] == "result" and \
                (self.override[1] or {}).get("code") in ("no-answer", "start-failed"):
            # The unit did start after all (for example a slow password dialog):
            # show it running instead of the old "did not answer".
            self.override = None
            self.retry = None
        if self.override:
            return self.override
        return uimodel.decide(s, self.user, self.now())

    def fingerprint(self, page, s):
        if page in INPUT_PAGES or page in ("checking", "downloading", "installing",
                                           "apps-running", "restoring"):
            return None
        plan = s.get("plan") or {}
        net = s.get("net") or {}
        cfg = s.get("config")
        return json.dumps({
            "plan": [plan.get(k) for k in ("created", "downloaded", "count", "installed")] +
                    [((plan.get("flatpak") or {}).get("pulled"))],
            "stale": s.get("plan_stale"),
            "net": [net.get(k) for k in ("uuid", "name", "cost", "connectivity")],
            "power": self.power_ok(s),
            "protected": s.get("protected"),
            "j": (s.get("journal") or {}).get("phase"),
            "boot": (s.get("boot") or {}).get("mode"),
            "state": [(s.get("state") or {}).get(k) for k in ("last_check", "lan_bad_date")],
            "cfg": cfg.values if cfg is not None else None,
            "backups": len((s.get("status") or {}).get("backups") or []),
        }, sort_keys=True, default=str)

    def refresh(self, s=None):
        s = s if s is not None else self.collect()
        self.s = s
        self._track_job(s)
        page, data = self.current(s)
        key = (page, json.dumps(data, sort_keys=True, default=str), self.fingerprint(page, s))
        if key != self._key:
            self.build(page, data)
            self._key = key
        elif self._update:
            self._update(s)

    def rerender(self):
        self._key = None
        if self.s is not None:
            self.refresh(self.s)

    def go(self, page, data=None):
        self.override = (page, data or {})
        self.rerender()

    def home(self):
        self.override = None
        self.flow = None
        self.rerender()

    def build(self, page, data):
        self._update = None
        self._gen += 1
        builder = getattr(self, "p_" + page.replace("-", "_"))
        w = builder(data or {})
        w.end()
        self.page_id = page
        self.page = w
        old = self.scroll.takeWidget()
        self.scroll.setWidget(w)
        if old is not None:
            old.deleteLater()
        if self._update and self.s is not None:
            self._update(self.s)

    def guarded(self, fn):
        """For callbacks that arrive later (threads, D-Bus): they touch widgets of
        the page that was showing when they were set up. If the user has left
        that page, its widgets are gone, so the callback does nothing."""
        gen = self._gen

        def call(*a):
            if gen != self._gen:
                return None
            try:
                return fn(*a)
            except RuntimeError as e:             # "wrapped C/C++ object ... deleted"
                if "deleted" in str(e):
                    return None
                raise
        return call

    def open_page(self, name):
        page = OPEN_PAGES.get(name)
        if page:
            self.go(page)

    # ---- jobs (units) -----------------------------------------------------------------
    def start_job(self, unit, kind, then=None):
        # "t" (the 90 s "did not answer" clock) starts only when systemd has
        # accepted the job: a password dialog may take as long as it takes.
        j = {"unit": unit, "kind": kind, "then": then, "before": status_sig(self.s),
             "t": None, "seen": False, "gone": None}
        self.job = j
        self.override = None

        def cb(code, payload):
            if self.job is not j:
                return
            if code != "ok":
                self.job = None
                self.show_result(code, payload, retry=self.retry_flow
                                 if self.flow is not None else None)
            else:
                j["t"] = time.monotonic()
        self.backend.start_unit(unit, cb)
        self.rerender()

    def stop_job(self, unit):
        def cb(code, payload):
            if code != "ok":
                self.show_result(code, payload)
        self.backend.stop_unit(unit, cb)

    def _track_job(self, s):
        j = self.job
        if not j:
            return
        if j["unit"] in (s.get("running") or ()):
            j["seen"], j["gone"] = True, None
            return
        changed = status_sig(s) != j["before"]
        verb, code, payload = _result_of(s)
        if changed and verb in VERBS[j["kind"]]:
            self.job = None
            self.job_done(j, code, payload)
            return
        t = time.monotonic()
        if j["t"] is None:
            return                     # StartUnit (or the password dialog) still pending
        if j["seen"]:
            j["gone"] = j["gone"] or t
            if t - j["gone"] > 6:
                self.job = None
                self.job_done(j, "no-answer", None)
        elif t - j["t"] > 90:
            self.job = None
            self.job_done(j, "no-answer", None)

    def job_done(self, j, code, payload):
        kind, then = j["kind"], j["then"]
        if kind == "check":
            if code == "ok":
                self.override = None
            elif code == "metered":
                self.override = ("metered-check", {})
            else:
                self.show_result(code, payload, retry=self.check_now)
        elif kind == "download":
            if code == "ok":
                if self.flow is not None:
                    self.flow["downloaded"] = True     # only a finished download counts
                if then == "install":
                    self.continue_flow()
                    return
                self.override = ("downloaded", {})
            elif code == "metered":
                self.override = ("metered-download", {"bytes": self.flow_bytes()})
            elif code == "paused-connection-changed":
                self.override = ("paused", {})
            elif code == "hold":
                self.override = None
            else:
                self.show_result(code, payload, retry=self.retry_flow)
        elif kind == "install":
            if code == "ok":
                self.override = ("done", payload if isinstance(payload, dict) else {})
            elif code == "checks-failed" or (code == "pacman-failed" and
                                             (payload or {}).get("changed", True)):
                self.override = None          # the journal shows "did not finish properly"
            elif code == "unprotected":
                self.override = ("confirm-unprotected", {})
            else:
                self.show_result(code, payload, retry=self.retry_flow)
        elif kind == "apps":
            if code == "ok":
                self.override = ("apps-done", {})
            elif code == "metered":
                self.override = ("metered-download", {"bytes": self.flow_bytes()})
            else:
                self.show_result(code, payload, retry=self.retry_flow)
        elif kind == "restore":
            if code == "ok":
                self.restart_soon()
            else:
                self.show_result(code, payload)
        self.rerender()

    def show_result(self, code, payload=None, retry=None):
        self.retry = retry
        self.override = ("result", {"code": code, "detail": payload})
        self.rerender()

    def restart(self):
        self.override = ("restarting", {})
        self.rerender()
        self.backend.reboot()

    def restart_soon(self):
        """The computer was put back: say so, then restart after RESTART_SECONDS
        unless the user chooses "Restart now" or "Cancel" (then the window and the
        tray say "Restart the computer" until they do)."""
        self._restart_n += 1
        self.override = ("restarting", {"countdown": True, "seconds": RESTART_SECONDS,
                                        "id": self._restart_n})
        self.rerender()

    def cancel_restart(self):
        self.home()

    # ---- what the buttons do ------------------------------------------------------------
    def net(self):
        return (self.s or {}).get("net") or {}

    def cost(self):
        return self.net().get("cost")

    def check_now(self):
        n = self.net()
        if not n.get("uuid") or n.get("connectivity") == 1:
            self.show_result("offline", None, retry=self.check_now)
            return
        if uimodel.needs_connection_answer(n, self.user):
            self.go("ask-connection", {"then": "check"})
            return
        if n.get("cost") == "unmetered":
            self.start_job("kiri-update-check.service", "check")
        else:
            self.go("metered-check")

    def check_metered(self):
        self.start_job("kiri-update-check@metered.service", "check")

    def answer_connection(self, value, then=None):
        n = self.net()
        uuid = n.get("uuid")
        if not uuid:
            self.show_result("offline")
            return

        def cb(code, payload):
            if code != "ok":
                self.show_result(code, payload)
                return
            asked = set(self.user.get("asked", []))
            asked.add(uuid)
            self.user["asked"] = sorted(asked)
            self.save_user()
            self.net()["cost"] = "unmetered" if value == "unlimited" else "metered"
            if then == "check":
                self.override = None
                self.check_now()
            elif callable(then):
                then(payload)
            elif then == "flow" and self.flow is not None:
                self.override = None
                self.continue_flow()
            else:
                self.home()
        self.backend.admin(["set-connection-cost", uuid, value], cb)

    def power_ok(self, s=None, require_ac=None):
        s = s or self.s or {}
        ob, pct = s.get("power") or (None, None)
        cfg = s.get("config")
        lim = cfg.battery_min if cfg is not None else 50
        if require_ac is None:
            require_ac = not s.get("protected", True)
        return powermod.decision(ob, pct, lim, require_ac)

    def selection(self):
        plan = (self.s or {}).get("plan") or {}
        sys_ok = uimodel.system_count(plan) > 0 and not (plan.get("hold") or {}).get("held") \
            and not plan.get("blocked")
        return (self.sel["system"] and sys_ok,
                bool(self.sel["apps"] and uimodel.app_updates(plan)))

    def begin(self, install):
        system, apps = self.selection()
        if not system and not apps:
            return
        # "downloaded": a download started by this flow finished with "ok" (so a
        # download that left something behind is not started again in a loop).
        self.flow = {"system": system, "apps": apps, "install": install, "confirmed": False,
                     "metered_ok": False, "downloaded": False}
        if install and system:
            self.go("confirm-install" if (self.s or {}).get("protected") else
                    "confirm-unprotected")
            return
        self.continue_flow()

    def confirm_install(self):
        if self.flow is None:
            self.flow = {"system": True, "apps": self.selection()[1], "install": True,
                         "metered_ok": False, "downloaded": False}
        self.flow["confirmed"] = True
        self.continue_flow()

    def retry_flow(self):
        if self.flow is not None:
            self.flow["downloaded"] = False
            self.continue_flow()
        else:
            self.home()

    def metered_anyway(self):
        if self.flow is None:
            self.home()
            return
        self.flow["metered_ok"] = True
        self.continue_flow()

    def flow_bytes(self):
        """What the current choices still need to download, from the plan as it is
        now (plan.json is read again every refresh)."""
        f = self.flow or {}
        plan = (self.s or {}).get("plan") or {}
        if not f:
            return uimodel.remaining_bytes(plan)
        return (uimodel.system_bytes(plan) if f.get("system") else 0) + \
            (uimodel.apps_bytes(plan) if f.get("apps") else 0)

    def continue_flow(self):
        f = self.flow
        if f is None:
            self.home()
            return
        left = self.flow_bytes()
        need_net = left > 0 and not f["downloaded"]
        n = self.net()
        if need_net and (not n.get("uuid") or n.get("connectivity") == 1):
            self.show_result("offline", None, retry=self.retry_flow)
            return
        if need_net and not f["metered_ok"] and uimodel.needs_connection_answer(n, self.user):
            self.go("ask-connection", {"then": "flow"})
            return
        metered = self.cost() != "unmetered"
        if need_net and metered and not f["metered_ok"]:
            self.go("metered-download", {"bytes": left})
            return
        # The user said "Download anyway": use the paid-data units even if the
        # window's last reading of the connection said unlimited (the helper saw
        # otherwise when it refused).
        m = need_net and (metered or f["metered_ok"])
        if f["system"] and need_net:
            if f["apps"]:
                unit = "kiri-update-download@metered.service" if m else \
                    "kiri-update-download.service"
            else:
                unit = "kiri-update-download@metered-system.service" if m else \
                    "kiri-update-download@system.service"
            self.start_job(unit, "download", then="install" if f["install"] else None)
            return
        if f["system"] and f["install"]:
            unit = "kiri-update-install.service" if (self.s or {}).get("protected") else \
                "kiri-update-install@unprotected.service"
            self.start_job(unit, "install")
            return
        if f["apps"]:
            self.start_job("kiri-update-apps@metered.service" if m else
                           "kiri-update-apps.service", "apps")
            return
        self.override = ("downloaded", {})
        self.rerender()

    def apps_only(self):
        self.sel = {"system": False, "apps": True}
        self.begin(install=True)

    def finish_update(self):
        """After a repair: the normal flow on the plan page, which shows what is
        left to download (normally nothing). App updates are only ticked when
        they are already downloaded."""
        self.ack_restored()
        self.show_plan_for_install()

    def show_plan_for_install(self):
        plan = (self.s or {}).get("plan") or {}
        self.sel = {"system": True,
                    "apps": bool(uimodel.app_updates(plan)) and uimodel.apps_bytes(plan) == 0}
        self.home()

    def finish_pending_install(self):
        self.start_job("kiri-update-install.service", "install")

    def ack_restored(self):
        self.user["ack_restored"] = (self.s or {}).get("boot_id")
        self.save_user()

    def put_back(self):
        self.start_job("kiri-update-restore.service", "restore")

    def not_now(self):
        self.home()
        self.hide()

    def admin(self, args, on_ok=None, busy_text=None):
        page = self.page
        shown = page.working(busy_text or _("Please wait…")) if isinstance(page, Page) else None

        def cb(code, payload):
            if shown is not None:
                page.done_working(shown)
            if code == "ok":
                if on_ok:
                    on_ok(payload)
                else:
                    self.home()
            else:
                self.show_result(code, payload)
        self.backend.admin(args, cb)

    # ---- pages: jobs ---------------------------------------------------------------------
    def p_live(self, d):
        t, m = uitext.result_text("live-session")
        p = Page(t, "live")
        p.para(m)
        return p

    def _stop_button(self, p, unit):
        if unit in uimodel.STOPPABLE:
            p.buttons([(_("Stop"), lambda: self.stop_job(unit), False)])

    def p_checking(self, d):
        p = Page(_("Checking for updates…"), "checking")
        p.para(_("This uses about 10 MB when there is something new, and much less when "
                 "there isn't."))
        p.busy()
        self._stop_button(p, d.get("unit"))
        p.para(_("You can close this window. The check carries on."), "small")
        return p

    def p_downloading(self, d):
        p = Page(_("Downloading updates"), "downloading")
        lab = p.para(_("Getting ready to download…"))
        bar = QProgressBar()
        bar.setMinimumHeight(22)
        bar.setTextVisible(False)
        p.add(bar)
        self._stop_button(p, d.get("unit"))
        p.para(_("You can close this window. The download carries on, and Stop keeps what was "
                 "already downloaded."), "small")

        def update(s):
            pr = s.get("progress") or {}
            if pr.get("stage") == "download" and pr.get("total"):
                total, done = int(pr["total"]), min(int(pr.get("done") or 0), int(pr["total"]))
                lab.setText(uitext.download_progress(done, total))
                bar.setRange(0, 1000)
                bar.setValue(int(1000 * done / max(total, 1)))
            else:
                plan = s.get("plan") or {}
                if plan.get("downloaded") and uimodel.apps_bytes(plan):
                    lab.setText(_("Downloading app updates…"))
                bar.setRange(0, 0)
        self._update = update
        return p

    def waiting_for_permission(self):
        """True while this window's StartUnit is not answered yet: the password
        dialog is still open (nothing has started, so no "do not switch off").
        A unit that is already running is never waiting, even when systemd's
        answer to StartUnit comes late (seen in Plasma: the reply can arrive
        only after the install, so the answer alone is not enough)."""
        j = self.job
        if j is None or j.get("t") is not None or j.get("seen"):
            return False
        return j["unit"] not in ((self.s or {}).get("running") or ())

    def p_installing(self, d):
        p = Page(_("Installing updates"), "installing")
        lab = p.para(_("Making a safety copy…"))
        bar = QProgressBar()
        bar.setMinimumHeight(22)
        bar.setTextVisible(False)
        p.add(bar)
        warn = p.para(uitext.dont_switch_off(), "warn").parentWidget()
        small = p.para(_("Keep the charger plugged in and don't close the lid. You can close "
                         "this window; the update carries on."), "small")

        def update(s):
            waiting = self.waiting_for_permission()
            warn.setVisible(not waiting)
            small.setVisible(not waiting)
            if waiting:
                lab.setText(_("Waiting for permission to install…"))
                bar.setRange(0, 0)
                return
            pr = s.get("progress") or {}
            st = pr.get("stage")
            if st == "install" and pr.get("of"):
                lab.setText(uitext.install_progress(pr.get("n") or 0, pr["of"]))
                bar.setRange(0, int(pr["of"]))
                bar.setValue(int(pr.get("n") or 0))
                return
            if st == "prepare":
                lab.setText(uitext.prepare_progress(pr.get("step")))
            elif st == "hooks":
                lab.setText(_("Preparing the system core…"))
            elif st == "checking":
                lab.setText(_("Checking that everything works…"))
            elif (s.get("journal") or {}).get("phase") in ("snapshotting", "armed", None,
                                                           "done", "aborted", "restored"):
                lab.setText(_("Making a safety copy…"))
            else:
                lab.setText(_("Finishing…"))
            bar.setRange(0, 0)
        self._update = update
        return p

    def p_apps_running(self, d):
        p = Page(_("Updating apps…"), "apps-running")
        p.para(_("Your apps are being updated. Apps that are open keep running; they use the "
                 "new version the next time you start them."))
        p.busy()
        self._stop_button(p, d.get("unit"))
        return p

    def p_restoring(self, d):
        p = Page(_("Putting the computer back…"), "restoring")
        lab = p.para(_("kiriOS is putting the computer back to how it was before the update. "
                       "It restarts by itself when this is done."))
        p.busy()
        warn = p.para(_("Do not switch off the computer."), "warn").parentWidget()

        def update(_s):
            waiting = self.waiting_for_permission()
            warn.setVisible(not waiting)
            lab.setText(_("Waiting for permission…") if waiting else
                        _("kiriOS is putting the computer back to how it was before the "
                          "update. It restarts by itself when this is done."))
        self._update = update
        return p

    def p_restarting(self, d):
        if not d.get("countdown"):
            p = Page(_("Restarting…"), "restarting")
            p.para(_("Save your work if you are asked to. The computer restarts in a moment."))
            p.buttons([(_("Restart now"), self.backend.reboot, True)])
            return p
        p = Page(_("The computer needs to restart"), "restarting")
        p.para(_("Your computer was put back to how it was before the update. It needs to "
                 "restart to finish. Save your work now."))
        lab = p.para("", "strong")
        p.buttons([(_("Restart now"), self.restart, True),
                   (_("Cancel"), self.cancel_restart, False)])
        # The clock starts when the page is first shown (one deadline per countdown).
        deadlines = self._restart_deadlines
        key = str(d.get("id"))
        if key not in deadlines:
            deadlines.clear()
            deadlines[key] = time.monotonic() + float(d.get("seconds") or RESTART_SECONDS)
        deadline = deadlines[key]

        def update(_s):
            left = int(max(0, deadline - time.monotonic()) + 0.999)
            if left <= 0:
                self.restart()
                return
            lab.setText(uitext.restart_in(left))
        update(None)
        self._update = update
        return p

    # ---- pages: after a power cut, repair, undo --------------------------------------------
    def p_safe_boot(self, d):
        p = Page(_("Your computer started from the safety copy"), "safe-boot")
        if d.get("started"):
            p.para(_("The last update did not finish, probably because the power went off. "
                     "Your computer is running as it was before the update ({when}). Your "
                     "documents are fine.").format(when=uitext.day_time(d["started"])))
        else:
            p.para(_("The last update did not finish, probably because the power went off. "
                     "Your computer is running as it was before the update. Your documents "
                     "are fine."))
        p.buttons([(_("Repair and restart (recommended)"), self.put_back, True),
                   (_("Not now"), self.not_now, False)])
        p.para(_("Until you repair, changes to programs and settings (for example new Wi-Fi "
                 "passwords) are not kept. Documents are kept."), "small")
        return p

    def p_failed_checks(self, d):
        t, m = uitext.result_text("checks-failed")
        p = Page(t, "failed-checks")
        p.para(m)
        p.buttons([(_("Put it back (recommended)"), self.put_back, True),
                   (_("Details for IT support"), lambda: self.go("details"), False)])
        p.para(_("If the computer restarts before you choose, it starts the safety copy by "
                 "itself."), "small")
        return p

    def p_unfinished(self, d):
        p = Page(_("The last update did not finish"), "unfinished")
        p.para(_("kiriOS can put the computer back to how it was before the update. Your "
                 "documents are kept."))
        p.buttons([(_("Put it back (recommended)"), self.put_back, True),
                   (_("Details for IT support"), lambda: self.go("details"), False)])
        return p

    def p_finish_pending(self, d):
        p = Page(_("The update is almost finished"), "finish-pending")
        p.para(_("All updates were installed, but kiriOS still has to do the last steps. Your "
                 "computer and your documents are fine. Plug in the charger, then press Finish "
                 "the update."))
        p.buttons([(_("Finish the update"), self.finish_pending_install, True),
                   (_("Details for IT support"), lambda: self.go("details"), False)])
        return p

    def p_unfinished_unprotected(self, d):
        p = Page(_("The last update did not finish"), "unfinished-unprotected")
        p.para(_("This computer has no safety copies, so the update has to be finished. "
                 "Plug in the charger, then press Finish the update."))
        p.buttons([(_("Finish the update"), lambda: self.start_job(
            "kiri-update-install@unprotected.service", "install"), True),
            (_("Details for IT support"), lambda: self.go("details"), False)])
        return p

    def p_repaired(self, d):
        rec = d.get("restored") or {}
        plan = (self.s or {}).get("plan") or {}
        if rec.get("mode") == "undo":
            p = Page(_("kiriOS was put back"), "repaired")
            p.para(_("Your computer is now as it was before the update of {day}. Your documents "
                     "were kept.").format(day=uitext.day(rec.get("snapshot_date"))))
            p.buttons([(_("OK"), lambda: (self.ack_restored(), self.home()), True)])
            return p
        p = Page(_("Your computer is repaired"), "repaired")
        if uimodel.system_count(plan):
            p.para(_("The update can be finished now with no download."))
            p.buttons([(_("Finish the update"), self.finish_update, True),
                       (_("Later"), lambda: (self.ack_restored(), self.not_now()), False)])
        else:
            p.para(_("It is running as it was before the last update."))
            p.buttons([(_("OK"), lambda: (self.ack_restored(), self.home()), True)])
        return p

    def p_reboot_needed(self, d):
        t, m = uitext.result_text("reboot-needed")
        p = Page(t, "reboot-needed")
        p.para(m)
        p.buttons([(_("Restart now"), self.restart, True)])
        return p

    def p_older_snapshot(self, d):
        n = d.get("snapshot")
        when = None
        for b in ((self.s or {}).get("status") or {}).get("backups") or []:
            if n in (b.get("pre"), b.get("post")):
                when = b.get("date")
        p = Page(_("You started an older version of kiriOS"), "older-snapshot")
        if when:
            p.para(_("This is kiriOS as it was on {day}. Changes you make now are not kept.")
                   .format(day=uitext.day(when)))
        else:
            p.para(_("Changes you make now are not kept."))
        p.para(_("To keep using that version, restart normally, open Updates and choose Undo "
                 "an update."))
        p.buttons([(_("Restart normally"), self.restart, True),
                   (_("Not now"), self.not_now, False)])
        return p

    # ---- pages: status and the plan -----------------------------------------------------------
    def _footer(self, p):
        p.links([(_("Undo an update"), lambda: self.go("undo")),
                 (_("Update from a USB stick"), lambda: self.go("usb-import")),
                 (_("Make an update USB stick"), lambda: self.go("usb-export")),
                 (_("Free up space"), lambda: self.go("free-space")),
                 (_("Settings"), lambda: self.go("settings"))])

    def _reminder(self, p):
        s = self.s or {}
        days = uimodel.days_since_check(s.get("state"), self.now())
        cfg = s.get("config")
        if days is not None and cfg is not None and days >= cfg.getint("check.remind_after_days"):
            p.para(uitext.not_checked_for(days), "warn")
        if (s.get("state") or {}).get("lan_bad_date") == _dt.date.today().isoformat():
            p.para(_("The office update cache gave damaged files today. kiriOS downloaded them "
                     "from the internet instead and will not use the cache until tomorrow."),
                   "small")

    def p_never_checked(self, d):
        p = Page(_("Updates have not been checked yet"), "never-checked")
        p.para(_("Checking for updates downloads about 10 MB."))
        p.para(uitext.connection_line(self.net()), data=False)
        p.buttons([(_("Check now"), self.check_now, True)])
        self._footer(p)
        return p

    def p_uptodate(self, d):
        s = self.s or {}
        p = Page(_("Your computer is up to date"), "uptodate")
        p.para(_("Last checked: {day}.").format(day=uitext.day((s.get("state") or {})
                                                                .get("last_check"))))
        used = uimodel.data_used_this_month(s.get("state"), self.now())
        if used:
            p.para(_("Updates used {size} this month.").format(size=uitext.size(used)))
        self._reminder(p)
        p.buttons([(_("Check now"), self.check_now, True)])
        self._footer(p)
        return p

    def p_needs_maintainer(self, d):
        t, m = uitext.result_text("needs-maintainer")
        p = Page(t, "needs-maintainer")
        p.para(m)
        items = []
        if d.get("apps"):
            items.append((_("Update apps only"), self.apps_only, True))
        items += [(_("OK"), self.not_now, not d.get("apps")),
                  (_("Details for IT support"), lambda: self.go("details"), False)]
        p.buttons(items)
        self._footer(p)
        return p

    def p_hold(self, d):
        t, m = uitext.result_text("hold")
        p = Page(t, "hold")
        p.para(m)
        items = []
        if d.get("apps"):
            items.append((_("Update apps only"), self.apps_only, True))
        items += [(_("OK"), self.not_now, not d.get("apps")),
                  (_("Read the notice"), lambda: self.go("notice", {"reasons": d.get("reasons")}),
                   False)]
        p.buttons(items)
        self._footer(p)
        return p

    def p_plan(self, d):
        s = self.s or {}
        plan = s.get("plan") or {}
        system0, apps0 = self.selection()
        downloaded = ((uimodel.system_bytes(plan) if system0 else 0) +
                      (uimodel.apps_bytes(plan) if apps0 else 0)) == 0
        p = Page(_("Updates are ready to install") if downloaded else _("Updates are ready"),
                 "plan")
        row = QHBoxLayout()
        row.addWidget(_label(uitext.connection_line(self.net())), 1)
        ch = QPushButton(mn(_("Change")))
        ch.clicked.connect(lambda: self.go("ask-connection", {"then": None}))
        ch.setEnabled(bool(self.net().get("uuid")))
        row.addWidget(ch)
        p.v.addLayout(row)

        n_sys = uimodel.system_count(plan)
        apps = uimodel.app_updates(plan)
        n_apps = len(uimodel.real_apps(plan))
        sys_box = QCheckBox(mn(ngettext("System update ({n})", "System updates ({n})", n_sys)
                            .format(n=uitext.format_number(n_sys))))
        sys_box.setChecked(self.sel["system"] and n_sys > 0)
        sys_box.setEnabled(n_sys > 0)
        if n_apps or not apps:
            apps_text = ngettext("App update ({n})", "App updates ({n})", n_apps).format(
                n=uitext.format_number(n_apps))
        else:
            # TRANSLATORS: only parts that apps share (runtimes, language packs) change.
            apps_text = _("Shared app parts")
        apps_box = QCheckBox(mn(apps_text))
        apps_box.setChecked(self.sel["apps"] and bool(apps))
        apps_box.setEnabled(bool(apps))
        grid = QVBoxLayout()
        for box, info in ((sys_box, self._sys_info(plan)), (apps_box, self._apps_info(plan))):
            line = QHBoxLayout()
            line.addWidget(box, 2)
            line.addWidget(_label(info), 3)
            grid.addLayout(line)
        p.v.addLayout(grid)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        p.add(line)
        total = p.para("")
        warn_box = QVBoxLayout()
        p.v.addLayout(warn_box)
        if d.get("stale"):
            p.para(_("This list is from {day}. Check again (about 10 MB)?").format(
                day=uitext.day(plan.get("created"))), "warn")
            p.buttons([(_("Check again"), self.check_now, False)])
        if not s.get("protected"):
            p.para(_("This computer has no safety copies. If the power goes off during the "
                     "update, it may not start again."), "warn")
        ok, why = self.power_ok(s)
        if not ok:
            p.para(self._battery_text(s, why), "warn")
        news_line = uitext.news_line((plan.get("hold") or {}).get("latest"))
        if news_line:
            lab = _label(news_line)
            lab.setTextFormat(Qt.TextFormat.RichText)
            lab.setOpenExternalLinks(True)
            p.add(lab)
        need = planmod.disk_required(uimodel.remaining_bytes(plan),
                                     int(plan.get("installed_bytes") or 0),
                                     bool(plan.get("kernel_in_plan")))
        free = free_bytes("/")
        if n_sys and free is not None and free < need:
            p.para(uitext.result_text("disk", {"required": need, "free": free})[1], "warn")
            p.buttons([(_("Free up space"), lambda: self.go("free-space"), False)])
        # The buttons follow the tick boxes: "Install now" when nothing chosen needs
        # downloading, else "Download and install" / "Download only".
        btns = p.buttons([(_("Download and install"), lambda: self.begin(True), True),
                          (_("Download only"), lambda: self.begin(False), False),
                          (_("Not now"), self.not_now, False)])
        install_btns, only_btn = btns[:1], btns[1]
        p.links([(_("What will change?"), lambda: self.go("changes"))])
        self._footer(p)

        def sync():
            self.sel = {"system": sys_box.isChecked() or not sys_box.isEnabled() and
                        self.sel["system"], "apps": apps_box.isChecked() or
                        not apps_box.isEnabled() and self.sel["apps"]}
            system, apps_on = self.selection()
            nbytes = (uimodel.system_bytes(plan) if system else 0) + \
                (uimodel.apps_bytes(plan) if apps_on else 0)
            used = uimodel.data_used_this_month(s.get("state"), self.now())
            if nbytes and used:
                txt = _("Total download: {size}. Updates used {used} this month.").format(
                    size=uitext.about_size(nbytes), used=uitext.size(used))
            elif nbytes:
                txt = _("Total download: {size}.").format(size=uitext.about_size(nbytes))
            elif used:
                txt = _("Nothing left to download. Updates used {used} this month.").format(
                    used=uitext.size(used))
            else:
                txt = _("Nothing left to download.")
            total.setText(txt)
            for b in install_btns:
                b.setEnabled((system or apps_on) and ok)
                b.setText(mn(_("Download and install") if nbytes else _("Install now")))
            only_btn.setVisible(nbytes > 0)
            only_btn.setEnabled(system)
        sys_box.toggled.connect(lambda _c: sync())
        apps_box.toggled.connect(lambda _c: sync())
        sync()
        return p

    def _sys_info(self, plan):
        """One whole sentence per case (no translated pieces glued together)."""
        if not uimodel.system_count(plan):
            return _("Nothing to update")
        b = uimodel.system_bytes(plan)
        kernel, restart = bool(plan.get("kernel_in_plan")), bool(plan.get("restart_needed"))
        if not b:
            # TRANSLATORS: next to "System updates": the files are already on this computer.
            if kernel:
                return _("Already downloaded. Needs a restart (new Linux kernel).")
            if restart:
                return _("Already downloaded. Needs a restart afterwards.")
            return _("Already downloaded")
        if kernel:
            return _("{size}. Needs a restart (new Linux kernel).").format(
                size=uitext.about_size(b))
        if restart:
            return _("{size}. Needs a restart afterwards.").format(size=uitext.about_size(b))
        return uitext.about_size(b)

    def _apps_info(self, plan):
        if not uimodel.app_updates(plan):
            return _("Nothing to update")
        b = uimodel.apps_bytes(plan)
        # TRANSLATORS: next to "App updates": the files are already on this computer.
        return _("Already downloaded") if not b else _("up to {size}").format(
            size=uitext.size(b))

    def _battery_text(self, s, why):
        ob, pct = s.get("power") or (None, None)
        cfg = s.get("config")
        lim = cfg.battery_min if cfg is not None else 50
        return uitext.result_text("battery", {"reason": why if why in ("needs-ac", "unknown")
                                              else None, "percent": pct, "min": lim})[1]

    def p_changes(self, d):
        plan = (self.s or {}).get("plan") or {}
        p = Page(_("What will change?"), "changes")
        lst = QListWidget()
        lst.setProperty("kiri_data", True)
        for e in sorted(plan.get("packages") or [], key=lambda x: x.get("name", "")):
            if e.get("new") and e.get("size"):
                t = _("{name} {version} (new, {size})")
            elif e.get("new"):
                # TRANSLATORS: a new program in the update list; its file is already on
                # this computer.
                t = _("{name} {version} (new, already downloaded)")
            elif e.get("size"):
                t = _("{name} {old} → {version} ({size})")
            else:
                # TRANSLATORS: a program in the update list; the new version is already on
                # this computer.
                t = _("{name} {old} → {version} (already downloaded)")
            lst.addItem(t.format(name=e.get("name"), old=e.get("old_version") or "",
                                 version=e.get("version"),
                                 size=uitext.size(e.get("size") or 0)))
        for r in plan.get("removals") or []:
            lst.addItem(_("{name} will be removed or replaced").format(name=r))
        for o in sorted(uimodel.real_apps(plan), key=lambda o: uimodel.app_name(o.get("ref"))):
            lst.addItem(_("App {name}: up to {size}").format(
                name=uimodel.app_name(o.get("ref")),
                size=uitext.size(o.get("download_size") or 0)))
        parts = uimodel.shared_parts(plan)
        if parts:
            # TRANSLATORS: runtimes, language packs and graphics drivers that apps share.
            lst.addItem(_("Shared app parts: up to {size}").format(
                size=uitext.size(sum(int(o.get("download_size") or 0) for o in parts))))
        if not lst.count():
            lst.addItem(_("Nothing will change."))
        lst.setMinimumHeight(300)
        p.add(lst)
        p.buttons([(_("Back"), self.home, True)])
        return p

    def p_notice(self, d):
        p = Page(_("Why the system update has to wait"), "notice")
        for line in uitext.hold_reasons(d.get("reasons") or []):
            p.para("• " + line)
        p.para(_("The kiriOS team checks every Arch Linux announcement before updates go out. "
                 "Nothing on your computer was changed."))
        p.buttons([(_("Back"), lambda: self.go("hold", self._hold_data()), True),
                   (_("Open the Arch Linux news (uses the internet)"),
                    lambda: self.backend.open_url(NEWS_URL), False)])
        return p

    def _hold_data(self):
        plan = (self.s or {}).get("plan") or {}
        return {"apps": len(uimodel.app_updates(plan)),
                "reasons": (plan.get("hold") or {}).get("reasons") or []}

    # ---- pages: questions and confirmations --------------------------------------------------
    def p_ask_connection(self, d):
        n = self.net()
        p = Page(_("Is this internet connection unlimited?"), "ask-connection")
        p.para(_("Connection: {name}").format(name=n.get("name") or _("this connection")))
        p.para(_("Choose “Prepaid / pay per MB” for mobile data, a phone hotspot, a "
                 "pocket Wi-Fi or a prepaid 4G router. kiriOS then never downloads updates on "
                 "this connection without asking."))
        p.buttons([(_("Unlimited data"), lambda: self.answer_connection("unlimited",
                                                                         d.get("then")), False),
                   (_("Prepaid / pay per MB"), lambda: self.answer_connection(
                       "metered", d.get("then")), False),
                   (_("Back"), self.home, False)])
        return p

    def p_metered_check(self, d):
        p = Page(_("This connection may cost money"), "metered-check")
        p.para(_("Checking for updates downloads about 10 MB."))
        p.para(uitext.paid_check_warning(self.cost()), "warn")
        p.buttons([(_("Check now"), self.check_metered, False),
                   (_("Not now"), self.home, True)])
        return p

    def p_metered_download(self, d):
        plan = (self.s or {}).get("plan") or {}
        nbytes = d.get("bytes") or (self.flow_bytes() if self.flow is not None
                                    else uimodel.remaining_bytes(plan))
        p = Page(_("This connection may cost money"), "metered-download")
        p.para(uitext.paid_download_warning(self.cost(), nbytes), "warn")
        p.buttons([(_("Download anyway"), self.metered_anyway, False),
                   (_("Wait for a free connection"), self.home, True)])
        return p

    def p_paused(self, d):
        t, m = uitext.result_text("paused-connection-changed", net=self.net())
        p = Page(t, "paused")
        p.para(m)
        p.para(_("What was downloaded is kept."), "small")
        p.buttons([(_("Continue on this connection"), self.metered_anyway, False),
                   (_("Wait"), self.home, True)])
        return p

    def p_confirm_install(self, d):
        p = Page(_("Ready to install"), "confirm-install")
        p.para(_("Installing takes about 10–30 minutes. Keep the computer switched on and "
                 "don't close the lid."), "strong")
        p.para(_("If the power goes off, the computer starts from the safety copy made just "
                 "before the update. If it shows an error after a power cut, press any key: the "
                 "safety copy is already chosen in the menu."))
        ok, why = self.power_ok()
        if not ok:
            p.para(self._battery_text(self.s or {}, why), "warn")
        b = p.buttons([(_("Install now"), self.confirm_install, True),
                       (_("Later"), self.home, False)])
        b[0].setEnabled(ok)
        return p

    def p_confirm_unprotected(self, d):
        t, m = uitext.result_text("unprotected")
        p = Page(t, "confirm-unprotected")
        p.para(m, "warn")
        p.para(_("Installing takes about 10–30 minutes. Keep the computer switched on and "
                 "don't close the lid."))
        ok, why = self.power_ok(require_ac=True)
        if not ok:
            p.para(self._battery_text(self.s or {}, "needs-ac"), "warn")
        b = p.buttons([(_("Install anyway"), self.confirm_install, False),
                       (_("Later"), self.home, True)])
        b[0].setEnabled(ok)
        return p

    # ---- pages: outcomes ----------------------------------------------------------------------
    def p_downloaded(self, d):
        p = Page(_("The updates are downloaded"), "downloaded")
        p.para(_("Install them when it suits you. Nothing on your computer was changed yet, "
                 "and installing needs no internet."))
        p.buttons([(_("Install now"), lambda: self.begin(True), True),
                   (_("Later"), self.not_now, False)])
        return p

    def p_done(self, d):
        p = Page(_("All updates are installed"), "done")
        if d.get("restart_needed", True):
            p.para(_("Restart the computer to finish. Save your work first."))
            p.buttons([(_("Restart now"), self.restart, True),
                       (_("Later"), self._ack_finished, False)])
        else:
            p.para(_("You can keep working."))
            p.buttons([(_("OK"), self._ack_finished, True)])
        apps = d.get("apps")
        # "not-downloaded": the app updates were not part of this update (left
        # unticked), so that is not a failure; anything else is.
        if apps not in (None, "deployed", "not-downloaded") or \
                (apps == "not-downloaded" and (self.flow or {}).get("apps")):
            p.para(_("App updates could not be installed. Your system is up to date."), "warn")
        return p

    def p_finished(self, d):
        return self.p_done({"restart_needed": True})

    def _ack_finished(self):
        j = (self.s or {}).get("journal") or {}
        self.user["ack_finished"] = j.get("id")
        self.save_user()
        self.not_now()

    def p_apps_done(self, d):
        p = Page(_("App updates are installed"), "apps-done")
        p.para(_("Apps that are open use the new version the next time you start them."))
        p.buttons([(_("OK"), self.home, True)])
        return p

    def p_result(self, d):
        code = d.get("code") or "internal"
        t, m = uitext.result_text(code, d.get("detail"), self.net())
        p = Page(t, "result")
        p.para(m)
        items = []
        if code in ("stale", "plan-changed", "no-plan"):
            items.append((_("Check again"), lambda: (self.home(), self.check_now()), True))
        elif code == "disk":
            items.append((_("Free up space"), lambda: self.go("free-space"), True))
        elif code == "clock":
            items.append((_("Open Date & Time settings"), self.backend.open_date_time_settings,
                          True))
        elif code == "reboot-needed":
            items.append((_("Restart now"), self.restart, True))
        elif code == "hold":
            items.append((_("Read the notice"), lambda: self.go("notice", self._hold_data()),
                          True))
        elif code in ("download-failed", "repo-error", "offline", "busy", "locked",
                      "keyring-too-old", "no-answer", "start-failed", "internal",
                      "flatpak-failed") and self.retry is not None:
            retry = self.retry
            items.append((_("Try again"), lambda: self._try_again(retry), True))
        items.append((_("Close"), self.home, not items))
        if code not in ("ok", "stopped", "auth-cancelled", "auth-failed", "metered"):
            items.append((_("Details for IT support"), lambda: self.go("details", d), False))
        p.buttons(items)
        return p

    def _try_again(self, retry):
        self.override = None          # keep self.flow: the same choices again
        retry()

    def p_details(self, d):
        s = self.s or {}
        p = Page(_("Details for IT support"), "details")
        p.para(_("Show this to the person who looks after this computer."))
        verb, code, payload = _result_of(s)
        j = s.get("journal") or {}
        info = {"shown": {"code": d.get("code"), "detail": d.get("detail")} if d else None,
                "last_result": {"verb": verb, "code": code, "detail": payload},
                "journal": {k: j.get(k) for k in ("id", "phase", "pre", "started", "reasons",
                                                  "unprotected")},
                "boot": s.get("boot"), "plan_warnings": ((s.get("plan") or {}).get("warnings")),
                "lan": (s.get("plan") or {}).get("lan"),
                "log": P.LOGFILE, "journal_file": P.JOURNAL}
        box = QPlainTextEdit(json.dumps(info, indent=1, sort_keys=True, default=str))
        box.setReadOnly(True)
        box.setProperty("kiri_data", True)
        box.setMinimumHeight(280)
        f = QFont("monospace")
        f.setStyleHint(QFont.StyleHint.Monospace)
        box.setFont(f)
        p.add(box)

        def copy():
            QApplication.clipboard().setText(box.toPlainText())
        p.buttons([(_("Back"), self.home, True), (_("Copy"), copy, False)])
        return p

    # ---- pages: settings, office cache, mirrors ----------------------------------------------
    def p_settings(self, d):
        s = self.s or {}
        cfg = s.get("config")
        p = Page(_("Update settings"), "settings")
        p.para(_("Changing these needs the administrator password."), "small")

        p.para(_("Check for updates:"), "strong")
        sched = QButtonGroup(p)
        current = cfg.get("check.schedule") if cfg else "weekly"
        for value, text in (("weekly", _("Once a week")), ("daily", _("Every day")),
                            ("manual", _("Only when I click “Check now”"))):
            r = QRadioButton(mn(text))
            r.setProperty("value", value)
            r.setChecked(value == current)
            sched.addButton(r)
            p.add(r)
        p.para(_("Never checks by itself on mobile data or hotspots."), "small")

        n = self.net()
        cost = None
        if n.get("uuid"):
            p.para(_("This connection ({name}):").format(name=n.get("name") or
                                                         _("this connection")), "strong")
            cost = QButtonGroup(p)
            for value, text in (("unlimited", _("Unlimited")),
                                ("metered", _("Prepaid / pay per MB"))):
                r = QRadioButton(mn(text))
                r.setProperty("value", value)
                r.setChecked((n.get("cost") == "unmetered") == (value == "unlimited") and
                             n.get("cost") != "unknown")
                cost.addButton(r)
                p.add(r)
            p.para(_("This answer is saved with “Save changes” too, but it needs no password."),
                   "small")

        apps = QCheckBox(mn(_("Include app updates")))
        apps.setChecked(bool(cfg and cfg.getbool("flatpak.include_in_updates")))
        p.add(apps)
        slow = QCheckBox(mn(_("Very slow internet: download one file at a time")))
        slow.setChecked(bool(cfg and cfg.getint("download.parallel") == 1))
        p.add(slow)
        nonadmin = QCheckBox(mn(_("People without the administrator password may install updates")))
        nonadmin.setChecked(bool(cfg and cfg.getbool("install.nonadmin_can_install")))
        p.add(nonadmin)

        def save():
            changes = []
            cost_value = None
            if cost is not None and cost.checkedButton() is not None:
                cv = cost.checkedButton().property("value")
                cur = {"unmetered": "unlimited", "metered": "metered"}.get(n.get("cost"))
                if cv != cur:
                    cost_value = cv
            v = sched.checkedButton().property("value") if sched.checkedButton() else None
            if cfg and v and v != cfg.get("check.schedule"):
                changes.append(["set", "check.schedule", v])
            a = "true" if apps.isChecked() else "false"
            if cfg and a != cfg.get("flatpak.include_in_updates"):
                changes.append(["set", "flatpak.include_in_updates", a])
            par = "1" if slow.isChecked() else "3"
            if cfg and (cfg.getint("download.parallel") == 1) != slow.isChecked():
                changes.append(["set", "download.parallel", par])
            na = "true" if nonadmin.isChecked() else "false"
            if cfg and na != cfg.get("install.nonadmin_can_install"):
                changes.append(["set-protected", "install.nonadmin_can_install", na])
            def saved():
                if changes or cost_value:
                    self.go("result", {"code": "ok-saved"})
                else:
                    self.home()

            def after_cost(_payload=None):
                self._admin_chain(changes, done=saved)
            if cost_value:
                # The connection answer first: it needs no password.
                self.answer_connection(cost_value, after_cost)
            else:
                after_cost()
        p.buttons([(_("Save changes"), save, True), (_("Back"), self.home, False)])
        p.links([(_("Office update cache"), lambda: self.go("lan")),
                 (_("Find a faster download server"), lambda: self.go("mirrors"))])
        return p

    def _admin_chain(self, calls, done):
        calls = list(calls)

        def step(_payload=None):
            if not calls:
                done()
                return
            self.admin(calls.pop(0), on_ok=step)
        step()

    def p_lan(self, d):
        s = self.s or {}
        cfg = s.get("config")
        plan = s.get("plan") or {}
        lan = plan.get("lan") or {}
        p = Page(_("Office update cache"), "lan")
        p.para(_("In an office or school, one computer can keep the updates it downloads, so "
                 "the others get them over the local network instead of the internet."))
        p.para(_("This computer gets updates from:"), "strong")
        mode = cfg.get("lan.mode") if cfg else "auto"
        grp = QButtonGroup(p)
        radios = {}
        for value, text in (("auto", _("An office update cache, found automatically")),
                            ("off", _("The internet only")),
                            ("address", _("The office update cache at this address:"))):
            r = QRadioButton(mn(text))
            r.setChecked(value == mode)
            grp.addButton(r)
            radios[value] = r
            p.add(r)
        row = QHBoxLayout()
        addr = QLineEdit(cfg.get("lan.address") if cfg else "")
        addr.setPlaceholderText("192.168.1.10")
        addr.setProperty("kiri_data", True)
        row.addWidget(addr, 1)
        test = QPushButton(mn(_("Test")))
        row.addWidget(test)
        p.v.addLayout(row)
        answer = p.para("")

        def do_test():
            from . import lan as lanmod
            try:
                host, port = lanmod.split_address(lanmod.validate_address(addr.text().strip()))
            except KiriError:
                answer.setText(_("This is not a valid address."))
                return
            answer.setText(_("Testing…"))
            self.backend.in_thread(lambda: uibackend.cache_answers(host, port),
                                   self.guarded(lambda r, e: answer.setText(
                                       _("The office update cache answered.") if r else
                                       _("Nothing answered at this address."))))
        test.clicked.connect(do_test)
        if (s.get("state") or {}).get("lan_bad_date") == _dt.date.today().isoformat():
            p.para(_("The office update cache gave damaged files today. kiriOS downloaded them "
                     "from the internet instead and will not use the cache until tomorrow."),
                   "warn")
        if lan.get("other_server"):
            p.para(_("A different office update cache was found. Use it?"), "warn")
            p.buttons([(_("Use the new one"), lambda: self.admin(
                ["lan-cache", "forget-pinned"], on_ok=lambda _r: self.go("lan")), False)])

        def save_client():
            if radios["address"].isChecked():
                args = ["lan-cache", "address", addr.text().strip()]
            elif radios["off"].isChecked():
                args = ["lan-cache", "off"]
            else:
                args = ["lan-cache", "auto"]
            self.admin(args, on_ok=lambda _r: self.go("result", {"code": "ok-saved"}))
        p.buttons([(_("Save"), save_client, True)])

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        p.add(line)
        installed = os.path.exists("/usr/share/kiri-cache-server/kiri-cache.service")
        running = (s.get("units") or {}).get("pacoloco.service") in ("active", "activating")
        p.para(_("Share updates with other computers"), "strong")
        serve = QCheckBox(mn(_("This computer is the office update cache, on this connection:")))
        serve.setChecked(running)
        p.add(serve)
        combo = QComboBox()
        combo.setProperty("kiri_data", True)
        combo.setEnabled(False)
        p.add(combo)
        unlimited = QCheckBox(mn(_("This office's internet is unlimited")))
        unlimited.setChecked(bool(self.user.get("cache_server_unlimited")))
        p.add(unlimited)
        status = p.para(_("Looking for this computer's connections…"), "small")
        p.para(_("Other computers find it by themselves. Only computers on this network can use "
                 "it, and it stops while this computer is on mobile data."), "small")
        if not installed:
            for w in (serve, unlimited):
                w.setEnabled(False)
            p.para(uitext.result_text("not-installed")[1], "small")

        def got(r, e):
            # Read in a thread: NetworkManager and systemd may be slow to answer.
            conns, enabled = r if (e is None and r) else ([], None)
            for c in conns:
                combo.addItem(c.get("name") or c.get("uuid"), c.get("uuid"))
            saved = self.user.get("cache_server_uuid")
            if saved:
                i = combo.findData(saved)
                if i >= 0:
                    combo.setCurrentIndex(i)
            combo.setEnabled(installed and combo.count() > 0)
            # The tick box shows the admin's choice (pacoloco enabled), not
            # whether it runs right now: it pauses itself on mobile data.
            if enabled is not None:
                serve.setChecked(enabled)
            if enabled and not running:
                status.setText(_("The office update cache is switched on, but paused while "
                                 "this computer is on mobile data or a hotspot."))
            elif not conns:
                status.setText(_("This computer is not connected to a network."))
            else:
                status.setText("")
            save_btn.setEnabled(installed)

        def save_server():
            onoff = "on" if serve.isChecked() else "off"
            uuid = combo.currentData()
            if not uuid and onoff == "off":
                # Switching off clears every office connection; the UUID is not used.
                uuid = self.user.get("cache_server_uuid") or "00000000-0000-0000-0000-000000000000"
            if not uuid:
                self.show_result("offline")
                return
            args = ["cache-server", onoff, uuid] + (
                ["unlimited"] if onoff == "on" and unlimited.isChecked() else [])
            self.user["cache_server_uuid"] = uuid
            self.user["cache_server_unlimited"] = unlimited.isChecked()
            self.save_user()
            self.admin(args, on_ok=lambda r: self.go(
                "result", {"code": "ok-saved"} if not (r or {}).get("paused") else
                {"code": "ok-saved", "detail": {"reason": "cache-paused"}}))
        b = p.buttons([(_("Save"), save_server, False),
                       (_("Back"), lambda: self.go("settings"), False)])
        save_btn = b[0]
        save_btn.setEnabled(False)
        self.backend.in_thread(self.backend.cache_server_info, self.guarded(got))
        return p

    def p_mirrors(self, d):
        p = Page(_("Find a faster download server"), "mirrors")
        p.para(_("kiriOS tries a few download servers near the Pacific (New Zealand, Australia, "
                 "Singapore and the US west coast) and uses the fastest. This uses about 1 MB."))
        if d.get("ordered"):
            p.para(_("kiriOS now downloads from: {server}").format(
                server=d["ordered"][0].split("/")[2] if "//" in d["ordered"][0]
                else d["ordered"][0]), "strong")
        if self.cost() == "metered":
            p.para(_("You are on mobile data or a hotspot. This only works on an unlimited "
                     "connection."), "warn")
        elif self.cost() != "unmetered":
            p.para(_("kiriOS doesn't know if this connection costs money. This only works on a "
                     "connection you have marked as unlimited (Settings)."), "warn")
        b = p.buttons([(_("Find a faster download server"), lambda: self.admin(
            ["rank-mirrors"], on_ok=lambda r: self.go("mirrors", r or {})), True),
            (_("Back"), lambda: self.go("settings"), False)])
        b[0].setEnabled(self.cost() == "unmetered")
        return p

    # ---- pages: USB, space, undo ----------------------------------------------------------------
    def p_usb_import(self, d):
        p = Page(_("Update from a USB stick"), "usb-import")
        if d.get("done"):
            r = d["done"]
            p.para(_("The updates were copied from the stick. You can remove the stick now."),
                   "strong")
            if r.get("held"):
                p.para(uitext.result_text("hold")[1])
                p.buttons([(_("OK"), self.home, True)])
            else:
                p.para(uitext.updates_count(r.get("count") or 0))
                p.buttons([(_("See the updates"), self.show_plan_for_install, True),
                           (_("Later"), self.home, False)])
            return p
        sticks = sticks_with_updates()
        # The user has seen these sticks now: the tray stops offering them.
        if uimodel.mark_sticks_seen(self.user, sticks):
            self.save_user()
        if not sticks:
            p.para(_("Plug in a USB stick that has kiriOS updates on it. It is made on another "
                     "kiriOS computer with “Make an update USB stick”."))
            others = [label for label, _path in mounted_sticks()]
            if others:
                p.para(_("There are no kiriOS updates on: {sticks}.").format(
                    sticks=", ".join(others)), "warn", data=True)
            p.buttons([(_("Look again"), lambda: self.go("usb-import"), True),
                       (_("Back"), self.home, False)])
            return p
        p.para(_("Choose the stick:"))
        lst = QListWidget()
        for label, path, created in sticks:
            it = QListWidgetItem(_("{name} (made on {day})").format(name=label,
                                                                    day=uitext.day(created)))
            it.setData(Qt.ItemDataRole.UserRole, path)
            lst.addItem(it)
        lst.setCurrentRow(0)
        lst.setMaximumHeight(140)
        p.add(lst)
        p.para(_("Nothing is installed yet: the updates are checked and copied to this "
                 "computer first. This needs the administrator password."), "small")

        def go():
            it = lst.currentItem()
            if it is None:
                return
            self.admin(["usb-import", it.data(Qt.ItemDataRole.UserRole)],
                       on_ok=lambda r: self.go("usb-import", {"done": r or {}}))
        p.buttons([(_("Update from this stick"), go, True), (_("Back"), self.home, False)])
        return p

    def p_usb_export(self, d):
        p = Page(_("Make an update USB stick"), "usb-export")
        if d.get("done"):
            p.para(_("The USB stick is ready. You can remove it now."), "strong")
            p.para(_("On another kiriOS computer, open Updates and choose “Update from a USB "
                     "stick”."))
            p.buttons([(_("OK"), self.home, True)])
            return p
        if d.get("copying"):
            p.para(_("Copying updates to the stick… Don't remove the stick."))
            p.busy()
            return p
        plan = (self.s or {}).get("plan") or {}
        if uimodel.system_count(plan):
            p.para(uitext.result_text("unfinished", {"reason": "update-this-computer-first"})[1],
                   "warn")
            p.buttons([(_("Back"), self.home, True)])
            return p
        sticks = mounted_sticks()
        if not sticks:
            p.para(_("Plug in a USB stick with enough free space. The updates are added to it; "
                     "nothing on it is deleted."))
            p.buttons([(_("Look again"), lambda: self.go("usb-export"), True),
                       (_("Back"), self.home, False)])
            return p
        p.para(_("Choose the stick:"))
        combo = QComboBox()
        combo.setProperty("kiri_data", True)
        for label, path in sticks:
            combo.addItem(label, path)
        p.add(combo)
        need = p.para(_("Working out how much space is needed…"))
        make = p.buttons([(_("Make the stick"), None, True), (_("Back"), self.home, False)])[0]
        make.setEnabled(False)

        def measure():
            from . import usb
            path = combo.currentData()

            def got(r, e):
                if e is not None:
                    code = e.code if isinstance(e, KiriError) else "internal"
                    need.setText(uitext.result_text(code, getattr(e, "detail", None))[1])
                    make.setEnabled(False)
                    return
                need.setText(_("This needs {need}. The stick has {free} free.").format(
                    need=uitext.size(r["bytes"]), free=uitext.size(r["free"])))
                make.setEnabled(r["bytes"] <= r["free"])
            self.backend.in_thread(lambda: usb.export_size(path), self.guarded(got))

        def run():
            from . import usb
            path = combo.currentData()
            self.go("usb-export", {"copying": True})

            def got(r, e):
                if e is not None:
                    self.show_result(e.code if isinstance(e, KiriError) else "internal",
                                     getattr(e, "detail", None))
                else:
                    # A stick made on this PC is not offered back to it by the tray.
                    made = os.path.join(path, "kiriOS-updates")
                    if uimodel.mark_sticks_seen(self.user, [st for st in sticks_with_updates()
                                                            if st[1] == made]):
                        self.save_user()
                    self.go("usb-export", {"done": True})
            self.backend.in_thread(lambda: usb.export(path, P.NEWS_FEED), got)
        combo.currentIndexChanged.connect(lambda _i: measure())
        make.clicked.connect(run)
        measure()
        return p

    def p_free_space(self, d):
        s = self.s or {}
        p = Page(_("Free up space"), "free-space")
        free = free_bytes("/")
        if free is not None:
            p.para(_("Free space now: {size}.").format(size=uitext.size(free)))
        if d.get("freed"):
            p.para(_("Done. Space was freed."), "strong")
        p.para(_("Older downloaded files"), "strong")
        p.para(_("Downloaded update files take {size}. The two newest versions of each program "
                 "and anything not installed yet are kept.").format(
                     size=uitext.size(cache_dir_bytes())))
        p.buttons([(_("Remove older downloaded files"), lambda: self.admin(
            ["free-space", "downloads"], on_ok=lambda _r: self.go("free-space", {"freed": 1})),
            False)])
        backups = (s.get("status") or {}).get("backups") or []
        extra = max(0, len(backups) - 2)
        p.para(_("Older safety copies (these can't be brought back)"), "strong")
        if extra:
            p.para(ngettext("{n} older safety copy can be removed. The two newest are kept.",
                            "{n} older safety copies can be removed. The two newest are kept.",
                            extra).format(n=uitext.format_number(extra)))
        else:
            p.para(_("Only the two newest safety copies are left; they are kept."))
        b = p.buttons([(_("Remove older safety copies"), lambda: self.admin(
            ["free-space", "backups"], on_ok=lambda _r: self.go("free-space", {"freed": 1})),
            False), (_("Back"), self.home, True)])
        b[0].setEnabled(extra > 0)
        p.para(_("Removing files needs the administrator password."), "small")
        return p

    def p_undo(self, d):
        s = self.s or {}
        backups = (s.get("status") or {}).get("backups") or []
        p = Page(_("Undo an update"), "undo")
        if not backups:
            p.para(_("There are no safety copies yet. A safety copy is made before every "
                     "update."))
            p.buttons([(_("Back"), self.home, True)])
            return p
        p.para(_("Choose the update to undo. Your computer goes back to its safety copy from "
                 "before that update. Your documents are kept."))
        lst = QListWidget()
        for b in backups:
            it = QListWidgetItem(_("Update of {when}").format(when=uitext.day_time(b.get("date"))))
            it.setData(Qt.ItemDataRole.UserRole, b.get("pre"))
            lst.addItem(it)
        lst.setCurrentRow(0)
        lst.setMaximumHeight(180)
        p.add(lst)
        p.para(_("Going back can bring back old security problems, so it needs the "
                 "administrator password. Afterwards the computer restarts (you can save "
                 "your work first)."), "warn")

        def undo():
            it = lst.currentItem()
            if it is None:
                return
            self.admin(["undo", str(it.data(Qt.ItemDataRole.UserRole))],
                       on_ok=lambda _r: self.restart_soon())
        p.buttons([(_("Undo this update"), undo, False), (_("Back"), self.home, True)])
        return p

