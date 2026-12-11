"""The "Welcome to kiriOS" window (docs/PHASE7-DESIGN.md §4–§11), PyQt6 Widgets.

Every page is a method p_<page id>. go(page, data) builds it; slow facts
(hwdetect, the app states, UDisks2, `locale -a`) are loaded after the page is
shown and the page is rebuilt when they arrive. Programs start only through
backend (launch.py allow-list); root work only through polkit-checked paths
(flatpak-system-helper, timedated/localed, UDisks2, `pkexec kiri-hwdetect
--install`, and kiri-update-admin's no-password set-connection-cost).
"""

import datetime as _dt
import grp
import json
import os
import pwd

from PyQt6.QtCore import QDate, QLocale, Qt, QTime, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout,
                             QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit,
                             QProgressBar, QPushButton, QRadioButton, QScrollArea, QSizePolicy,
                             QVBoxLayout, QWidget)

from . import (VERSION, appsui, brand, cost, country as countrymod, firstrun, flathubfilter, graphics,
               launch, live as livemod, ntfs, shares, uitext)
from .paths import P
from .uitext import _, data, mn

# Every page the window can show (the offscreen tests render each one).
PAGES = (
    "home", "first-hello", "first-country", "first-ready", "connection",
    "printers", "printer-help", "calls", "shares", "windows-drive", "drive-locked",
    "graphics", "graphics-paid", "graphics-confirm", "graphics-installing", "graphics-done",
    "apps", "app-checking", "app-confirm", "app-paid", "app-space", "app-installing",
    "app-done", "app-result", "offline", "country", "country-confirm", "country-working",
    "country-done", "updates", "admin", "help", "about", "result",
)
# kiri-welcome --page=NAME
OPEN_PAGES = ("home", "printers", "apps", "calls", "shares", "windows-drive", "graphics",
              "country", "updates", "admin", "help")
# Esc and [Back] go here.
PARENT = {"printer-help": "printers", "drive-locked": "windows-drive",
          "graphics-paid": "graphics", "graphics-confirm": "graphics",
          "graphics-done": "graphics", "app-checking": "apps", "app-confirm": "apps",
          "app-paid": "apps", "app-space": "apps", "app-done": "apps", "app-result": "apps",
          "country-confirm": "country", "country-done": "home", "about": "home"}
# Pages during which the window must stay open (a download or install runs).
BUSY_PAGES = ("app-installing", "graphics-installing", "country-working")
MIN_BATTERY = 50
WATCH_MS = 5000
# A standard user's app install: "Waiting for the administrator password" until
# this much has been downloaded (the Flathub index before the password is smaller).
WAIT_UNTIL_BYTES = 1000 * 1000
PLAN_TIMEOUT_MS = 60000       # the Flathub size check (design §2 principle 6)


# ---- facts about this computer and user ----------------------------------------------------

def in_wheel():
    try:
        pw = pwd.getpwuid(os.getuid())
        return grp.getgrnam("wheel").gr_gid in os.getgrouplist(pw.pw_name, pw.pw_gid)
    except (KeyError, OSError):
        return False


def os_version():
    try:
        with open(P.OS_RELEASE, encoding="utf-8") as f:
            for line in f:
                if line.startswith(("VERSION_ID=", "BUILD_ID=")):
                    return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return VERSION


def power_decision(on_battery, pct):
    """kiri-update's battery rule (power.decision): (ok, reason). Unknown power
    (on_battery None) is refused, as kiri-update does."""
    try:
        from kiri_update.power import decision
    except ImportError:                     # pragma: no cover (kiri-update is a depend)
        if on_battery is False:
            return True, "ac"
        if on_battery is None:
            return False, "unknown"
        if pct is not None and pct > MIN_BATTERY:
            return True, "battery-ok"
        return False, "battery-low"
    return decision(on_battery, pct, MIN_BATTERY)


def default_facts():
    return {"live": livemod.is_live(), "wheel": in_wheel(), "version": os_version()}


def install_qt_formatting(loc=None):
    """Numbers in the user's locale, for kiri-update's size() (one look)."""
    loc = loc or QLocale()
    try:
        from kiri_update import uitext as ku

        def num(x, decimals=0):
            return loc.toString(float(x), "f", decimals)
        ku.format_number = num
    except ImportError:                     # pragma: no cover
        pass


def app_icon():
    for name in ("org.kirios.Welcome", "kirios"):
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
    p.setPen(QPen(QColor("white"), 5))
    p.drawLine(16, 40, 48, 40)
    p.drawLine(32, 14, 32, 40)
    p.end()
    return QIcon(pm)


# ---- small widgets ---------------------------------------------------------------------------

def _label(text, size_delta=0, bold=False, data_=False, wrap=True):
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
    if data_:
        lab.setProperty("kiri_data", True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return lab


def _button(text, slot=None, primary=False, enabled=True):
    b = QPushButton(mn(text))
    b.setMinimumHeight(44)
    b.setAccessibleName(text)
    # Enter and Return press the focused button (design §13). QPushButton only
    # reacts to them when it is a default or autoDefault button, and autoDefault
    # is off outside a QDialog.
    b.setAutoDefault(True)
    if primary:
        b.setDefault(True)
        brand.primary(b)
        f = QFont(b.font())
        f.setWeight(QFont.Weight.Bold)
        b.setFont(f)
    if slot is not None:
        b.clicked.connect(slot)
    b.setEnabled(enabled)
    return b


class BigButton(QPushButton):
    """A home-page button: icon, title and a one-line description."""

    def __init__(self, title, desc, icon_name, slot, shortcut=None):
        super().__init__()
        self.setMinimumHeight(72)
        self.setAutoDefault(True)          # Enter presses it (see _button)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAccessibleName(title)
        self.setAccessibleDescription(desc)
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(12)
        ic = QLabel()
        icon = QIcon.fromTheme(icon_name)
        if not icon.isNull():
            ic.setPixmap(icon.pixmap(32, 32))
        ic.setFixedWidth(36)
        ic.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(ic)
        v = QVBoxLayout()
        v.setSpacing(2)
        self.title = _label(title, 1, True)
        self.desc = _label(desc)
        for lab in (self.title, self.desc):
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            v.addWidget(lab)
        if shortcut:
            # The key is shown on the button (a small third line), so people can
            # find it (design §13).
            seq = QKeySequence(shortcut)
            self.setShortcut(seq)
            self.key = _label(seq.toString(QKeySequence.SequenceFormat.NativeText), -1,
                              wrap=False)
            self.key.setObjectName("shortcut")
            self.key.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            self.key.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.key.setProperty("kiri_data", True)
            v.addWidget(self.key)
        h.addLayout(v, 1)
        self.clicked.connect(slot)

    def sizeHint(self):
        s = super().sizeHint()
        lay = self.layout()
        if lay is not None:
            s = s.expandedTo(lay.sizeHint())
        return s


class Grid(QWidget):
    """Big buttons in two columns, one column on narrow or scaled screens."""

    def __init__(self, buttons, min_two=760):
        super().__init__()
        self.buttons, self.min_two, self.cols = buttons, min_two, 0
        self.g = QGridLayout(self)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setSpacing(10)
        self.relayout(2)

    def relayout(self, cols):
        if cols == self.cols:
            return
        self.cols = cols
        for b in self.buttons:
            self.g.removeWidget(b)
        for i, b in enumerate(self.buttons):
            self.g.addWidget(b, i // cols, i % cols)

    def resizeEvent(self, ev):
        self.relayout(2 if ev.size().width() >= self.min_two else 1)
        super().resizeEvent(ev)


class Page(QWidget):
    def __init__(self, title, page_id):
        super().__init__()
        self.setObjectName("page-" + page_id)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(28, 20, 28, 20)
        self.v.setSpacing(12)
        self.title = _label(title, 6, True)
        self.title.setObjectName("title")
        self.title.setAccessibleName(title)
        self.v.addWidget(self.title)
        self.status = None
        self.first = None          # the widget that gets the keyboard focus first

    def para(self, text, kind=None, data_=False):
        lab = _label(text, bold=(kind == "strong"), data_=data_)
        if kind == "small":
            f = QFont(lab.font())
            f.setPointSizeF(max(6.0, f.pointSizeF() - 1))
            lab.setFont(f)
        if kind == "heading":
            lab = _label(text, 2, True, data_=data_)
        if kind in ("warn", "info"):
            box = QFrame()
            box.setObjectName(kind)
            box.setFrameShape(QFrame.Shape.StyledPanel)
            h = QHBoxLayout(box)
            h.setContentsMargins(12, 10, 12, 10)
            h.addWidget(lab)
            self.v.addWidget(box)
            return lab
        self.v.addWidget(lab)
        return lab

    def add(self, w):
        self.v.addWidget(w)
        return w

    def line(self):
        f = QFrame()
        f.setFrameShape(QFrame.Shape.HLine)
        f.setFrameShadow(QFrame.Shadow.Sunken)
        self.v.addWidget(f)

    def buttons(self, items):
        """items: [(text, slot, primary[, enabled])]."""
        row = QHBoxLayout()
        row.setSpacing(10)
        out = []
        for it in items:
            text, slot, primary = it[:3]
            enabled = it[3] if len(it) > 3 else True
            b = _button(text, slot, primary, enabled)
            row.addWidget(b)
            out.append(b)
        row.addStretch(1)
        self.v.addLayout(row)
        return out

    def action(self, text, desc, slot, enabled=True):
        """A button with a sentence before it (updates and printer lists)."""
        if desc:
            self.para(desc)
        return self.buttons([(text, slot, False, enabled)])[0]

    def busy(self, text=None):
        if text:
            self.status_text(text)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setMinimumHeight(18)
        bar.setAccessibleName(text or "")
        self.v.addWidget(bar)
        return bar

    def status_text(self, text):
        """A live label: screen readers are told when it changes (§13)."""
        if self.status is None:
            self.status = _label(text)
            self.status.setObjectName("status")
            self.v.addWidget(self.status)
        self.announce(text)
        return self.status

    def announce(self, text):
        if self.status is None:
            return
        self.status.setText(text)
        self.status.setAccessibleName(text)
        try:
            from PyQt6.QtGui import QAccessible, QAccessibleEvent
            QAccessible.updateAccessibility(QAccessibleEvent(self.status,
                                                             QAccessible.Event.NameChanged))
        except Exception:
            pass

    def details(self, text, label=None):
        """"Show details" for IT support (hidden until clicked)."""
        box = QPlainTextEdit(text or "")
        box.setReadOnly(True)
        box.setProperty("kiri_data", True)
        box.setMaximumHeight(160)
        box.hide()
        b = _button(label or _("Show details"))
        b.clicked.connect(lambda: (box.setVisible(not box.isVisible())))
        row = QHBoxLayout()
        row.addWidget(b)
        row.addStretch(1)
        self.v.addLayout(row)
        self.v.addWidget(box)
        return box

    def card(self):
        f = QFrame()
        f.setFrameShape(QFrame.Shape.StyledPanel)
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(6)
        self.v.addWidget(f)
        return f, v

    def end(self):
        self.v.addStretch(1)


def _card_buttons(v, items):
    row = QHBoxLayout()
    out = []
    for it in items:
        b = _button(*it)
        row.addWidget(b)
        out.append(b)
    row.addStretch(1)
    v.addLayout(row)
    return out


def _ok(text):
    return "✓ " + text          # ✓, always with words (§2 principle 8)


def _warn(text):
    return "! " + text


def _qlocale(name):
    return QLocale((name or "en_NZ").split(".")[0])


# ---- the window -----------------------------------------------------------------------------

class Window(QMainWindow):
    def __init__(self, backend, facts=None, autostarted=False, rc_path=None, clock=None,
                 poll=True):
        super().__init__()
        self.backend = backend
        f = facts if facts is not None else default_facts()
        self.live = bool(f.get("live"))
        self.wheel = bool(f.get("wheel"))
        self.version = f.get("version") or VERSION
        self.autostarted = autostarted
        self.rc_path = rc_path
        self.clock = clock or (lambda: _dt.datetime.now(_dt.timezone.utc))
        self.net = None
        self.gen = 0
        self.page = None
        self.page_id = None
        self.data = {}
        self.flow = None              # "firstrun" while the first-run steps run
        self.job = None               # a running worker stream
        self.watch = None             # connection watch during an app install
        self.loading = set()
        self.reset_cache()
        self.apps = self._load(appsui.load, [])
        self.countries = self._load(countrymod.load, {"countries": [], "zone_names": {},
                                                      "locale_names": {}})
        self.printers = self._load(self._load_printers, [])

        self.setWindowTitle(_("Welcome to kiriOS"))
        self.setWindowIcon(app_icon())
        brand.apply(self)
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = brand.header()
        outer.addWidget(self.header)
        self.banner_live = self._banner(
            _("You are trying kiriOS. Nothing you do here is saved. To add apps or drivers, "
              "install it with the “Install kiriOS” icon."),
            (_("Install kiriOS"), self.install_kirios))
        self.banner_offline = self._banner(
            _("You are not connected to the internet. Everything here still works except "
              "installing apps and drivers."))
        brand.live(self.banner_live)        # the live session: teal (kiri brand)
        outer.addWidget(self.banner_live)
        outer.addWidget(self.banner_offline)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(self.scroll, 1)
        foot = QFrame()
        foot.setFrameShape(QFrame.Shape.NoFrame)
        h = QHBoxLayout(foot)
        h.setContentsMargins(20, 8, 20, 10)
        self.box = QCheckBox(mn(_("Show this window when I sign in")))
        self.box.setChecked(firstrun.show_on_startup(self.rc_path) is True)
        self.box.toggled.connect(self.box_toggled)
        self.box.setVisible(not self.live)
        h.addWidget(self.box)
        h.addStretch(1)
        self.foot_help = _button(_("Help"), lambda: self.go("help"))
        self.foot_about = _button(_("About kiriOS"), lambda: self.go("about"))
        self.foot_close = _button(_("Close"), self.close)
        for b in (self.foot_help, self.foot_about, self.foot_close):
            h.addWidget(b)
        outer.addWidget(foot)
        self.setCentralWidget(central)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.escape)
        self.banner_live.setVisible(self.live)
        self.banner_offline.setVisible(False)
        self._size_to_screen()
        self.net_timer = None
        if poll:
            self.net_timer = QTimer(self)
            self.net_timer.timeout.connect(self.refresh_net)
            self.net_timer.start(10000)
            QTimer.singleShot(0, self.refresh_net)

    # ---- setup helpers ----------------------------------------------------------------------
    def reset_cache(self):
        self.status = None            # worker "status" answer {id: {...}}
        self.filter_state = None
        self.gfx = None               # (state, info)
        self.gfx_size = None          # bytes, or "updates-first"
        self.locales = None
        self.volumes = None
        self.mountinfo = ""
        self.ready = {}

    @staticmethod
    def _load(fn, default):
        try:
            return fn()
        except (OSError, ValueError, KeyError, TypeError):
            return default

    @staticmethod
    def _load_printers():
        with open(os.path.join(P.DATA, "printers.json"), encoding="utf-8") as f:
            return json.load(f)["brands"]

    def _banner(self, text, button=None):
        f = QFrame()
        f.setFrameShape(QFrame.Shape.StyledPanel)
        h = QHBoxLayout(f)
        h.setContentsMargins(16, 8, 16, 8)
        lab = _label(_warn(text))
        h.addWidget(lab, 1)
        if button:
            h.addWidget(_button(button[0], button[1], True))
        return f

    def _size_to_screen(self):
        w, h = 900, 640
        scr = self.screen()
        if scr is not None:
            g = scr.availableGeometry()
            w, h = min(w, g.width()), min(h, g.height())
        self.resize(w, h)

    # ---- navigation ------------------------------------------------------------------------
    def go(self, page, data_=None):
        if page not in PAGES:
            page = "home"
        if page == "home":
            self.flow = None          # the main page always ends the first-run steps
        self.gen += 1
        self.page_id = page
        self.data = data_ or {}
        w = getattr(self, "p_" + page.replace("-", "_"))(self.data)
        if not isinstance(w, Page):
            return
        w.end()
        self.page = w
        old = self.scroll.takeWidget()
        self.scroll.setWidget(w)
        if old is not None:
            old.hide()
            old.deleteLater()     # not at once: we may be inside one of its signals
        self.update_banners()
        self.focus_first()
        self.kick()

    def reload(self, page_id):
        if self.page_id == page_id:
            self.go(page_id, self.data)

    def guard(self, fn):
        """A callback that does nothing once the user has left the page."""
        g = self.gen

        def call(*a):
            if self.gen == g:
                fn(*a)
        return call

    def open_page(self, name):
        if self.page_id in BUSY_PAGES:
            return
        self.flow = None
        self.go(name if name in OPEN_PAGES else "home")

    def back(self):
        self.go(PARENT.get(self.page_id, "home"))

    def escape(self):
        if self.page_id in BUSY_PAGES:
            return
        if self.page_id == "home":
            self.close()
        elif self.flow == "firstrun" and self.page_id in ("first-hello", "first-country",
                                                          "first-ready"):
            self.firstrun_finish()            # Esc = "Skip, take me to the main page"
        elif self.flow == "firstrun" and self.page_id in ("country", "country-done"):
            self.firstrun_next("country")     # = Cancel / Later: on to the next step
        elif self.flow == "firstrun" and self.page_id == "connection" and \
                self.data.get("step"):
            (self.data.get("then") or self.firstrun_finish)()     # = Skip
        else:
            self.back()

    def focus_first(self):
        """Focus: the widget a rebuilt page asks for (data "focus", an object
        name: the combo box or radio button the user was on), else the page's
        own first widget, else its default (primary) button, else its first
        button."""
        pg = self.page
        w = None
        name = self.data.get("focus") if isinstance(self.data, dict) else None
        if name:
            w = pg.findChild(QWidget, name)
        if w is None:
            w = pg.first
        if w is None or not w.isEnabled():
            btns = [b for b in pg.findChildren(QPushButton)
                    if b.isEnabled() and b.isVisibleTo(pg)]
            w = next((b for b in btns if b.isDefault()), btns[0] if btns else None)
        if w is not None:
            w.setFocus(Qt.FocusReason.OtherFocusReason)

    def update_banners(self):
        self.banner_live.setVisible(self.live)
        self.banner_offline.setVisible(not self.live and self.net is not None and
                                       not cost.online(self.net))

    def refresh_net(self):
        def done(r, _e):
            self.net = r if isinstance(r, dict) else None
            self.update_banners()
        self.backend.in_thread(self.backend.net, done)

    def start(self, argv):
        try:
            return self.backend.start(argv)
        except launch.NotAllowed:
            return False

    def box_toggled(self, on):
        firstrun.set_show_on_startup(bool(on), self.rc_path)

    def closeEvent(self, ev):
        if self.page_id in BUSY_PAGES:
            self.page.status_text(_("Please wait until this has finished, or press Stop."))
            ev.ignore()
            return
        firstrun.on_close(self.autostarted, self.box.isChecked(), self.rc_path)
        super().closeEvent(ev)

    def install_kirios(self):
        self.start(launch.cmd("gtk-launch", launch.INSTALL_DESKTOP_ID))

    # ---- loading facts after a page is shown -----------------------------------------------
    def kick(self):
        p = self.page_id
        if p in ("apps", "admin") and self.filter_state is None:
            self.load_filter()
        if p == "apps" and self.status is None and self.apps:
            self.load_status()
        if p == "graphics":
            if self.gfx is None:
                self.load_gfx()
            elif self.gfx[0] == "change" and self.gfx_size is None:
                self.load_gfx_size()
        if p in ("country", "first-country") and self.locales is None:
            self.load_locales()
        if p == "windows-drive" and self.volumes is None:
            self.load_volumes()
        if p == "first-ready":
            self.load_ready()

    def once(self, key):
        if key in self.loading:
            return False
        self.loading.add(key)
        return True

    def load_filter(self):
        if not self.once("filter"):
            return

        def done(rc, out, _err):
            self.loading.discard("filter")
            self.filter_state = flathubfilter.parse(out) if rc == 0 else "missing"
            self.reload(self.page_id if self.page_id in ("apps", "admin") else "-")
        self.backend.run(launch.cmd("flatpak", "remotes", "--system", "--columns=name,subset"),
                         done, 10000)

    def load_status(self):
        if not self.once("status"):
            return
        box = {}

        def line(d):
            if d.get("event") == "status" and isinstance(d.get("apps"), dict):
                box["apps"] = d["apps"]

        def end(_rc):
            self.loading.discard("status")
            self.status = box.get("apps", {})
            self.reload("apps")
        self.backend.stream(launch.cmd("worker", "status", *[a["id"] for a in self.apps]),
                            line, end)

    def load_gfx(self):
        if not self.once("gfx"):
            return

        def done(rc, out, _err):
            self.loading.discard("gfx")
            self.gfx = graphics.parse_json(rc, out)
            self.gfx_size = None
            self.reload("graphics")
        self.backend.run(launch.cmd("kiri-hwdetect", "--json"), done, 20000)

    def load_gfx_size(self):
        pkgs = graphics.to_download(self.gfx[1])
        if not pkgs:
            self.gfx_size = 0
            self.reload("graphics")
            return
        if not self.once("gfx-size"):
            return

        def done(rc, out, _err):
            self.loading.discard("gfx-size")
            n = graphics.parse_sizes(rc, out)
            self.gfx_size = "updates-first" if n is None else n
            self.reload("graphics")
        self.backend.run(launch.pacman_sizes(pkgs), done, 20000)

    def load_locales(self):
        if not self.once("locales"):
            return

        def done(rc, out, _err):
            self.loading.discard("locales")
            self.locales = countrymod.installed(out) if rc == 0 else set()
            self.reload(self.page_id if self.page_id in ("country", "first-country") else "-")
        self.backend.run(launch.cmd("locale", "-a"), done, 10000)

    def load_volumes(self):
        if not self.once("volumes"):
            return

        def done(rc, out, _err):
            self.loading.discard("volumes")
            self.volumes = ntfs.volumes(ntfs.parse_objects(out)) if rc == 0 else []
            self.mountinfo = self.backend.read_text(P.MOUNTINFO) or ""
            self.reload("windows-drive")
        self.backend.run(launch.udisks_objects(), done, 10000)

    def load_ready(self):
        r = self.ready
        if "protected" not in r:
            r["protected"] = firstrun.protected()
            page, nbytes = firstrun.updates_state()
            r["updates"] = (firstrun.updates_kind(page), nbytes)
        if "graphics" not in r and self.once("ready-gfx"):
            def gdone(rc, _out, _err):
                self.loading.discard("ready-gfx")
                r["graphics"] = graphics.check_outcome(rc)
                self.reload("first-ready")
            self.backend.run(launch.cmd("kiri-hwdetect", "--check"), gdone, 20000)
        if "printing" not in r and self.once("ready-cups"):
            def cdone(rc, out, _err):
                self.loading.discard("ready-cups")
                r["printing"] = rc == 0 and out.strip() in ("enabled", "static",
                                                            "enabled-runtime", "alias")
                self.reload("first-ready")
            self.backend.run(launch.cmd("systemctl", "is-enabled", "cups.socket"), cdone, 10000)

    # ---- home ------------------------------------------------------------------------------
    def p_home(self, _d):
        pg = Page(_("Welcome to kiriOS"), "home")
        pg.para(_("What would you like to do? Every button opens a simple page or the right "
                  "settings window."))
        items = [
            (_("Printer or scanner"), _("Set up a printer, or scan a page"), "printer",
             "printers"),
            (_("Get more apps"), _("OnlyOffice, apps for Teams and WhatsApp, and more"),
             "system-software-install", "apps"),
            (_("Video calls"), _("Zoom, Teams and Google Meet work in Firefox"), "camera-web",
             "calls"),
            (_("Open a shared folder"), _("A folder on another computer in your office"),
             "folder-remote", "shares"),
            (_("A Windows drive won't open"), _("Help for drives used with Windows"),
             "drive-harddisk", "windows-drive"),
            (_("Graphics driver"), _("Check your computer uses the right one"),
             "video-display", "graphics"),
            (_("Country, time and money"), _("Change your country, time zone and formats"),
             "preferences-system-time", "country"),
            (_("Updates and downloads"), _("Office update cache, faster server, USB"),
             "system-software-update", "updates"),
        ]
        btns = []
        for i, (title, desc, icon, page) in enumerate(items):
            b = BigButton(title, desc, icon, lambda _c=False, p=page: self.go(p),
                          "Alt+%d" % (i + 1))
            btns.append(b)
        pg.add(Grid(btns))
        pg.line()
        pg.para(_("For the administrator: these ask for the administrator password"),
                "heading")
        if self.live:
            pg.para(_("Not available while you are trying kiriOS."), "small")
        for text, slot in (
                (_("Show all apps on Flathub"), lambda: self.go("admin")),
                (_("Make this computer the office update cache…"),
                 lambda: self.start(launch.kiri_update("lan"))),
                (_("Users"), lambda: self.start(launch.kcm("kcm_users"))),
                (_("App permissions"), lambda: self.start(launch.kcm("kcm_app-permissions")))):
            pg.buttons([(text, slot, False, not self.live)])
        return pg

    # ---- first-run steps (§4.1) ------------------------------------------------------------
    def start_firstrun(self):
        self.flow = "firstrun"
        self.go("first-hello")

    def firstrun_next(self, after):
        if after == "hello":
            self.go("first-country")
        elif after == "country":
            if cost.needs_question(self.net):
                self.go("connection", {"step": True, "then": lambda: self.firstrun_next("ask")})
            else:
                self.go("first-ready")
        else:
            self.go("first-ready")

    def firstrun_finish(self):
        self.flow = None
        firstrun.on_close(self.autostarted, self.box.isChecked(), self.rc_path)
        self.go("home")

    def p_first_hello(self, _d):
        # TRANSLATORS: "Kia orana" is the Cook Islands Maori greeting; keep it as it is.
        pg = Page(_("Kia orana! Welcome to kiriOS."), "first-hello")
        pg.para(_("We'll check a few things so your computer is ready. This takes about a "
                  "minute."))
        pg.buttons([(_("Start"), lambda: self.firstrun_next("hello"), True),
                    (_("Skip, take me to the main page"), self.firstrun_finish, False)])
        return pg

    def _current_country(self):
        zone = countrymod.current_zone()
        return countrymod.guess(self.countries, zone), zone

    def p_first_country(self, _d):
        pg = Page(_("Is this right?"), "first-country")
        c, zone = self._current_country()
        conf = countrymod.read_locale_conf()
        lang = conf.get("LANG") or countrymod.FALLBACK_LANG
        tloc = _qlocale(conf.get("LC_TIME") or lang)
        mloc = _qlocale(conf.get("LC_MONETARY") or lang)
        now = self.clock()
        zname = data(self.countries.get("zone_names", {}).get(zone, zone or "")) or \
            _("unknown")
        when = countrymod.local_time(zone, now) if zone and self._zone_ok(zone) else now
        pg.para(uitext.first_country_line(data(c["name"]) if c else _("Other"),
                                          tloc.toString(QTime(when.hour, when.minute),
                                                        QLocale.FormatType.ShortFormat),
                                          zname), "strong")
        pg.para(uitext.first_formats_line(
            tloc.toString(QDate(when.year, when.month, when.day), QLocale.FormatType.ShortFormat),
            mloc.toCurrencyString(1234.5), _("A4")))
        pg.buttons([(_("Yes, this is right"), lambda: self.firstrun_next("country"), True),
                    # TRANSLATORS: a button: change the country, time zone and formats.
                    (_("Change"), lambda: self.go("country"), False),
                    # TRANSLATORS: a button: skip this step and go on to the next one.
                    (_("Skip"), lambda: self.firstrun_next("country"), False)])
        return pg

    def _zone_ok(self, zone):
        try:
            countrymod.offset_text(zone)
            return True
        except Exception:
            return False

    def p_first_ready(self, _d):
        pg = Page(_("Your computer is ready"), "first-ready")
        pg.para(_("These checks use only this computer. They don't use the internet."))
        r = self.ready
        g = r.get("graphics")
        if g is None:
            pg.para(_("Checking the graphics driver…"))
        elif g == "ok":
            pg.para(_ok(_("Graphics: the right graphics driver is in use.")))
        elif g == "change":
            pg.para(_warn(_("Graphics: a better graphics driver is available.")))
            pg.buttons([(_("Show me"), lambda: self.go("graphics"), False)])
        else:
            pg.para(_warn(_("Graphics: couldn't check the graphics driver.")))
        pr = r.get("printing")
        if pr is None:
            pg.para(_("Checking the printing service…"))
        elif pr:
            pg.para(_ok(_("Printing: printers on your network and USB printers are found by "
                          "themselves.")))
        else:
            pg.para(_warn(_("Printing: the printing service is off.")))
            pg.buttons([(_("Open printer settings"), self.printer_settings, False)])
        if r.get("protected"):
            pg.para(_ok(_("Safety copies: before every update, kiriOS saves a copy so you can "
                          "go back.")))
        else:
            pg.para(_warn(_("Safety copies are not available on this computer.")))
        kind, nbytes = r.get("updates", ("unknown", 0))
        line = uitext.updates_line(kind, nbytes)
        pg.para(_ok(line) if kind == "uptodate" else _warn(line))
        pg.buttons([(_("Open Updates"), lambda: self.start(launch.kiri_update()), False)])
        pg.line()
        pg.buttons([(_("Finish"), self.firstrun_finish, True)])
        return pg

    # ---- "Is this internet connection unlimited?" (§4.1 step 3, §6.3) ----------------------
    def p_connection(self, d):
        # The question, words and answers of kiri-update (same msgids, design §4.1
        # step 3; tests/test_static.py checks kiri-update still has them).
        pg = Page(_("Is this internet connection unlimited?"), "connection")
        name = (self.net or {}).get("name")
        pg.para(_("Connection: {name}").format(name=name or _("this connection")))
        pg.para(_("Choose “Prepaid / pay per MB” for mobile data, a phone hotspot, a "
                  "pocket Wi-Fi or a prepaid 4G router. kiriOS then never downloads updates on "
                  "this connection without asking."))
        then = d.get("then") or (lambda: self.go("home"))
        items = [(_("Unlimited data"), lambda: self.answer_cost("unlimited", then), False),
                 (_("Prepaid / pay per MB"), lambda: self.answer_cost("metered", then), False),
                 (_("I'm not sure"), lambda: self.answer_cost("metered", then), False)]
        unsure = pg.buttons(items)[2]
        pg.first = unsure             # one key press must never give the riskier answer
        pg.para(_("“I'm not sure” counts as “Prepaid / pay per MB”. You can change "
                  "this later in Updates, Settings."), "small")
        if d.get("step"):
            pg.buttons([(_("Skip"), then, False)])
        else:
            pg.buttons([(_("Cancel"), self.back, False)])
        return pg

    def answer_cost(self, answer, then):
        uuid = (self.net or {}).get("uuid")
        if not uuid or not launch.UUID_RE.fullmatch(uuid):
            then()
            return
        pg = self.page
        pg.setEnabled(False)
        pg.status_text(_("Saving your answer…"))

        def done(rc, _out, _err):
            pg.setEnabled(True)
            net = dict(self.net or {})
            if rc == 0:
                net["saved"] = answer
                net["cost"] = "unmetered" if answer == "unlimited" else "metered"
            else:
                # Not saved (for example the connection changed): treat this one
                # download as paid, never as free.
                net["cost"] = "metered"
            self.net = net
            then()
        self.backend.run(launch.set_connection_cost(uuid, answer), self.guard(done), 0)

    # ---- printers (§5.1) ---------------------------------------------------------------------
    def printer_settings(self):
        if not self.start(launch.kcm("kcm_printer_manager")):
            self.start(launch.cmd("systemsettings", "kcm_printer_manager"))

    def p_printers(self, _d):
        pg = Page(_("Printer or scanner"), "printers")
        pg.para(_("Most printers appear by themselves: on the network, or when you plug them "
                  "in with USB. You don't need a driver disc. Try printing first."))
        pg.action(_("Open printer settings"), None, self.printer_settings)
        pg.action(_("Show print jobs"), None, lambda: self.start(launch.cmd("print-queue")))
        pg.action(_("Scan a page"), None, lambda: self.start(launch.cmd("skanpage")))
        pg.action(_("Add a printer by hand"),
                  _("Only if your printer is not in the printer settings list:"),
                  lambda: self.start(launch.cmd("system-config-printer")))
        pg.action(_("My printer isn't found"), None, lambda: self.go("printer-help"))
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    def p_printer_help(self, d):
        pg = Page(_("My printer isn't found"), "printer-help")
        pg.para(_("1. Check that the printer is switched on. A network printer must be on the "
                  "same network as this computer; a USB printer must be plugged in."))
        pg.para(_("2. Wait a minute, then look again."))
        pg.buttons([(_("Look again"), self.printer_settings, False)])
        pg.para(_("3. Add it by its IP address: in the printer settings choose “Add "
                  "printer” and type the printer's address. Most printers show it on "
                  "their screen under Network or Wi-Fi settings, or print it on a "
                  "“network configuration” page."))
        pg.para(_("4. Help for your printer's brand:"), "strong")
        combo = QComboBox()
        combo.setObjectName("brand")
        combo.setAccessibleName(_("Printer brand"))
        for b in self.printers:
            combo.addItem(data(b["name"]), b["id"])
        sel = d.get("brand") or (self.printers[0]["id"] if self.printers else None)
        idx = max(0, combo.findData(sel))
        combo.setCurrentIndex(idx)
        # activated, not currentIndexChanged: arrowing inside the open list does not
        # rebuild the page, and after a rebuild the focus comes back to the list.
        combo.activated.connect(
            lambda i: self.go("printer-help", {"brand": combo.itemData(i), "focus": "brand"}))
        pg.add(combo)
        brand = next((b for b in self.printers if b["id"] == sel), None)
        if brand:
            pg.para(data(brand["text"]), "info")
            if brand.get("url"):
                text = (_("Open {brand}'s support page").format(brand=data(brand["name"]))
                        if brand["id"] != "other" else _("Open the printer list (OpenPrinting)"))
                pg.buttons([(text, lambda: self.start(launch.firefox(brand["url"])), False)])
            pg.para(_("kiriOS never downloads or installs printer drivers from a website by "
                      "itself."), "small")
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    # ---- video calls (§5.2) ------------------------------------------------------------------
    def p_calls(self, _d):
        pg = Page(_("Video calls"), "calls")
        pg.para(_("Zoom, Microsoft Teams and Google Meet work in Firefox. Open the meeting "
                  "link from your email or calendar and choose “Join from your "
                  "browser”. Nothing needs to be installed."))
        for text, url in ((_("Open Zoom in Firefox"), "https://app.zoom.us/wc"),
                          (_("Open Teams in Firefox"), "https://teams.microsoft.com"),
                          (_("Open Google Meet"), "https://meet.google.com")):
            pg.buttons([(text, lambda _c=False, u=url: self.start(launch.firefox(u)), False)])
        pg.action(_("Test my microphone and speakers"),
                  _("Check that the microphone and speakers work before a call:"),
                  lambda: self.start(launch.kcm("kcm_pulseaudio")))
        pg.para(_("Prefer an app? Unofficial apps for Teams (Portal for Teams) and WhatsApp "
                  "(ZapZap) are in “Get more apps”."))
        pg.buttons([(_("Get more apps"), lambda: self.go("apps"), False)])
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    # ---- shared folders (§5.3) ---------------------------------------------------------------
    def p_shares(self, d):
        pg = Page(_("Open a folder on another computer"), "shares")
        pg.para(_("Type the address your IT person gave you, for example "
                  "\\\\office-pc\\documents."))
        row = QHBoxLayout()
        edit = QLineEdit(d.get("text", ""))
        edit.setAccessibleName(_("Address of the shared folder"))
        edit.setPlaceholderText("\\\\office-pc\\documents")
        row.addWidget(edit, 1)
        pg.first = edit
        # TRANSLATORS: a button (a verb): open the shared folder, drive or app.
        ob = _button(_("Open"), lambda: self.open_share(edit.text()), True)
        row.addWidget(ob)
        pg.v.addLayout(row)
        edit.returnPressed.connect(lambda: self.open_share(edit.text()))
        if d.get("error"):
            pg.para(_warn(_("That doesn't look like a shared-folder address.")), "strong")
        if d.get("opened"):
            pg.para(_ok(_("The folder opens in Dolphin. In Dolphin, right-click the folder and "
                          "choose “Add to Places” to find it again.")), "info")
        pg.para(_("You may be asked for a user name and password. Tick “Remember” to "
                  "save them safely."))
        pg.buttons([(_("Look for shared folders on this network"),
                     lambda: self.start(launch.dolphin(shares.browse_url())), False)])
        pg.para(_("Some networks don't show their computers here. Then type the address."),
                "small")
        recent = firstrun.recent_shares(self.rc_path)
        if recent:
            pg.para(_("Recently opened:"), "strong")
            for url in recent:
                b = pg.buttons([(shares.display(url),
                                 lambda _c=False, u=url: self.open_share(u), False)])[0]
                b.setProperty("kiri_data", True)
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        self._share_edit = edit
        return pg

    def open_share(self, text):
        url = shares.parse(text)
        if url is None:
            self.go("shares", {"text": text, "error": True})
            return
        self.start(launch.dolphin(url))
        firstrun.set_recent_shares(shares.remember(firstrun.recent_shares(self.rc_path), url),
                                   self.rc_path)
        self.go("shares", {"text": text, "opened": True})

    # ---- Windows drives (§8) -----------------------------------------------------------------
    def p_windows_drive(self, _d):
        pg = Page(_("A Windows drive won't open"), "windows-drive")
        pg.para(_("A drive that was used with Windows sometimes won't open, or opens only for "
                  "reading. This happens when Windows did not shut down fully."))
        if self.volumes is None:
            pg.busy(_("Looking for Windows drives…"))
        elif not self.volumes:
            pg.para(_("No Windows drive was found. Plug in the drive, wait a few seconds, then "
                      "look again."), "strong")
        for vol in self.volumes or []:
            st = ntfs.state(vol, self.mountinfo)
            _f, v = pg.card()
            title = _label(uitext.drive_title(vol["label"], uitext.size(vol["size"])), 1, True)
            v.addWidget(title)
            if vol["drive"]:
                v.addWidget(_label(vol["drive"], data_=True))
            v.addWidget(_label(uitext.drive_state(st)))
            if st == "closed":
                # TRANSLATORS: a button (a verb): open the shared folder, drive or app.
                _card_buttons(v, [(_("Open"), lambda _c=False, x=vol: self.mount(x), True)])
            else:
                _card_buttons(v, [(_("Open the folder"),
                                   lambda _c=False, m=vol["mounts"][0]:
                                   self.start(launch.dolphin(m)), True)])
        pg.buttons([(_("Look again"), self.look_again_drives, False),
                    (_("How to fix it for good"),
                     lambda: self.start(launch.guide("windows-drives")), False)])
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    def look_again_drives(self):
        self.volumes = None
        self.go("windows-drive")

    def mount(self, vol, read_only=False):
        pg = self.page
        pg.setEnabled(False)
        pg.status_text(_("Opening the drive…"))

        def done(rc, out, err):
            pg.setEnabled(True)
            mp = ntfs.parse_mount_reply(out) if rc == 0 else None
            if mp is None:
                if read_only:
                    self.go("result", {"title": _("Couldn't open this drive"),
                                       "text": _("Even opening it only for reading did not "
                                                 "work. Show the details to your IT person."),
                                       "details": err or out, "back": "windows-drive"})
                else:
                    self.go("drive-locked", {"vol": vol, "error": err or out})
                return
            self.mountinfo = self.backend.read_text(P.MOUNTINFO) or ""
            vol["mounts"] = [mp]
            ro = ntfs.read_only(self.mountinfo, mp)
            if ro and not read_only:
                self.go("drive-locked", {"vol": vol, "mounted": mp})
                return
            self.start(launch.dolphin(mp))
            self.go("windows-drive")
        self.backend.run(launch.udisks_mount(vol["path"], read_only), self.guard(done), 130000)

    def p_drive_locked(self, d):
        pg = Page(_("Windows is still holding this drive"), "drive-locked")
        kind = ntfs.classify(d.get("error"))
        if kind == "hibernated":
            pg.para(_("Windows was put to sleep or hibernated, so it did not shut down fully. "
                      "Changing files now could damage them."))
        else:
            pg.para(_("Windows did not shut down fully. This happens with “Fast "
                      "Startup” or when Windows was put to sleep or hibernated. Changing "
                      "files now could damage them."))
        if d.get("mounted"):
            pg.para(_ok(_("It was opened read-only: you can read and copy files, but not "
                          "change them.")), "info")
            pg.buttons([(_("Open the folder"),
                         lambda: self.start(launch.dolphin(d["mounted"])), True)])
        else:
            pg.buttons([(_("Open it to read and copy files"),
                         lambda: self.mount(d["vol"], read_only=True), True)])
        pg.para(_("To use it normally:"), "strong")
        pg.para(_("Start Windows, then hold Shift while you click Shut down. To stop this "
                  "happening again, turn off “Fast Startup” in Windows (Control Panel, "
                  "Power Options, “Choose what the power buttons do”)."))
        pg.buttons([(_("Show me step by step"),
                     lambda: self.start(launch.guide("windows-drives")), False)])
        if d.get("error"):
            pg.details(d["error"])
        pg.line()
        pg.buttons([(_("Back"), self.look_again_drives, False)])
        return pg

    # ---- graphics driver (§5.5) --------------------------------------------------------------
    def p_graphics(self, _d):
        pg = Page(_("Graphics driver"), "graphics")
        if self.gfx is None:
            pg.busy(_("Checking your graphics card…"))
            pg.buttons([(_("Back"), self.back, False)])
            return pg
        state, info = self.gfx
        if state == "error":
            pg.para(_warn(_("kiriOS couldn't read your graphics card. Please tell your IT "
                            "person.")), "strong")
            pg.details(str(info.get("text") or "")[-4000:])
            pg.buttons([(_("Check again"), self.recheck_gfx, False),
                        (_("Back"), self.back, False)])
            return pg
        pg.para(_("Graphics found in this computer:"), "strong")
        for g in info["gpus"] or []:
            kind = graphics.plain_kind(g)
            text, is_data = uitext.gpu_line(
                kind, graphics.vendor_name(g.get("vendor")) if kind == "other" else None,
                g.get("description") or "")
            pg.para("• " + text, data_=is_data)
        if not info["gpus"]:
            pg.para(_("No graphics card was found."))
        pg.para(_("Recommended driver: {driver}").format(
            driver=uitext.driver_text(info["driver"])))
        if info.get("hybrid"):
            pg.para(_("This computer has two graphics chips. To start an app on the NVIDIA "
                      "card, right-click it and choose “Run on discrete GPU”."))
        if state == "ok":
            pg.para(_ok(_("Your computer is using the right graphics driver.")), "info")
        else:
            pg.para(_("A better driver is available. It makes the screen faster and videos "
                      "smoother."), "strong")
            ready = isinstance(self.gfx_size, int)
            if self.gfx_size is None:
                pg.para(_("Working out the download size…"))
            elif self.gfx_size == "updates-first":
                pg.para(_warn(_("Install updates first, then try again.")))
                pg.buttons([(_("Open Updates"), lambda: self.start(launch.kiri_update()),
                             False)])
            else:
                pg.para(uitext.driver_download(self.gfx_size))
            if self.live:
                pg.para(_("To install drivers, install kiriOS first."), "small")
            pg.buttons([(_("Install the better driver…"), self.gfx_install_clicked, True,
                         ready and not self.live)])
        tools = graphics.installed_tools()
        if tools:
            # TRANSLATORS: {tool} is an app's brand name (NVIDIA Settings, LACT)
            pg.buttons([(_("Open {tool}").format(tool=name),
                         lambda _c=False, i=tool_id: self.start(launch.gpu_tool(i)), False)
                        for tool_id, name in tools])
        if info["gpus"]:
            pg.details(graphics.it_details(info), _("Details for IT support"))
        pg.line()
        pg.buttons([(_("Check again"), self.recheck_gfx, False), (_("Back"), self.back, False)])
        return pg

    def recheck_gfx(self):
        self.gfx = None
        self.gfx_size = None
        self.go("graphics")

    def busy_check(self, then):
        """kiri-update-busy: exit 1 = an update is running or unfinished (R9)."""
        def done(rc, out, _err):
            if rc not in (0, -2):
                self.go("result", {"title": _("An update is running"),
                                   "text": _("An update is running or did not finish. Try "
                                             "again when it has finished.")
                                   if out.strip() != "reboot-needed" else
                                   _("Restart the computer first, then try again."),
                                   "updates": True, "back": self.page_id})
                return
            then()
        self.backend.run(launch.cmd("kiri-update-busy"), self.guard(done), 20000)

    def gate_net(self, then, kind):
        """The metered/offline rule (§6.3) before a download; then(decision)."""
        def go_on(r, _e):
            if isinstance(r, dict):
                self.net = r
            dec = cost.decide(self.net)
            if dec == "offline":
                self.go("offline", {"kind": kind})
            elif dec == "ask":
                self.go("connection", {"then": lambda: then(cost.decide(self.net))})
            else:
                then(dec)
        self.backend.in_thread(self.backend.net, go_on)

    def gfx_install_clicked(self):
        size = self.gfx_size if isinstance(self.gfx_size, int) else 0

        def after_power(r, _e):
            on_battery, pct = r if isinstance(r, tuple) else (None, None)
            ok, why = power_decision(on_battery, pct)
            if not ok:
                self.go("result", {"title": _("Please plug in the charger"),
                                   "text": uitext.battery_low(pct, why), "back": "graphics"})
                return
            if size:
                self.gate_net(lambda dec: self.gfx_after_net(dec, size), "driver")
            else:
                self.gfx_after_net("ok", 0)

        self.busy_check(lambda: self.backend.in_thread(self.backend.power, after_power))

    def gfx_after_net(self, dec, size):
        if dec == "metered":
            self.go("graphics-paid", {"size": size, "cost": (self.net or {}).get("cost")})
            return
        self.gfx_check_disk(size, allow_metered=False)

    def gfx_check_disk(self, size, allow_metered):
        need = graphics.disk_needed(size)
        free = self.backend.free_bytes("/")
        if free is not None and free < need:
            self.go("result", {"title": _("There isn't enough free space"),
                               "text": uitext.driver_space(need, free), "free_space": True,
                               "back": "graphics"})
            return
        self.go("graphics-confirm", {"size": size, "allow_metered": allow_metered})

    def p_graphics_paid(self, d):
        pg = Page(_("This connection may cost money"), "graphics-paid")
        pg.para(uitext.driver_paid(d.get("cost"), d.get("size", 0)), "warn")
        pg.para(_("You can also wait until you are on an unlimited connection, for example at "
                  "the office or school."))
        pg.buttons([(_("Wait for a free connection"), self.back, True),
                    (_("Download anyway"), lambda: self.gfx_check_disk(d.get("size", 0), True),
                     False)])
        return pg

    def p_graphics_confirm(self, d):
        pg = Page(_("Install the better driver?"), "graphics-confirm")
        first, second = uitext.driver_confirm(d.get("size", 0), self.wheel)
        pg.para(first)
        pg.para(second)
        pg.buttons([(_("Install"), lambda: self.gfx_install(d.get("allow_metered")), True),
                    (_("Cancel"), self.back, False)])
        return pg

    def gfx_install(self, allow_metered):
        self.go("graphics-installing")

        def done(rc, out, err):
            outcome = graphics.install_outcome(rc)
            if outcome == "done":
                self.backend.run(launch.cmd("kiri-hwdetect", "--check"),
                                 lambda c, _o, _e: self.gfx_finished(c, out + err), 20000)
                return
            if outcome == "metered":
                self.go("graphics-paid", {"size": self.gfx_size if isinstance(self.gfx_size,
                                                                              int) else 0,
                                          "cost": "metered"})
                return
            texts = {
                "cancelled": (_("Nothing was changed"),
                              _("The administrator password was not given. Nothing was "
                                "changed.")),
                "internal": (_("Something went wrong"),
                             _("The driver could not be installed because of an internal "
                               "error. Nothing was changed. Show the details to your IT "
                               "person.")),
                "failed": (_("The driver could not be installed"),
                           _("The driver could not be installed. Nothing was changed. Try "
                             "again later.")),
            }
            title, text = texts[outcome]
            self.gfx = None
            self.go("result", {"title": title, "text": text, "details": (out + err)[-4000:],
                               "back": "graphics"})
        self.backend.run(launch.hwdetect_install(bool(allow_metered)), done, 0)

    def gfx_finished(self, check_rc, log):
        self.gfx = None
        if graphics.check_outcome(check_rc) == "change":
            self.go("result", {"title": _("Still not right"),
                               "text": _("The driver was installed, but kiriOS still "
                                         "recommends a change. Ask your IT person."),
                               "details": log[-4000:], "back": "graphics"})
            return
        self.go("graphics-done")

    def p_graphics_installing(self, _d):
        pg = Page(_("Installing the graphics driver"), "graphics-installing")
        pg.busy(_("Installing the driver. Do not switch off the computer."))
        pg.para(_("This can take 5 to 15 minutes on older computers. A safety copy is saved "
                  "first, so you can go back if something goes wrong."))
        return pg

    def p_graphics_done(self, _d):
        pg = Page(_("Done"), "graphics-done")
        pg.para(_ok(_("The driver is installed. Restart the computer to use the new driver.")),
                "strong")
        later = pg.buttons([(_("Restart now"), self.restart, True),
                            # TRANSLATORS: a button: not now, later (restart or sign out).
                            (_("Later"), self.back, False)])[1]
        pg.first = later              # a stray key press must not restart the computer
        return pg

    def restart(self):
        def done(rc, _o, _e):
            if rc != 0:
                self.backend.run(launch.logind_reboot(), lambda *_a: None, 0)
        self.backend.run(launch.logout(reboot=True), done, 30000)

    # ---- apps (§6) -----------------------------------------------------------------------------
    def p_apps(self, _d):
        pg = Page(_("Get more apps"), "apps")
        pg.para(_("These apps come from Flathub on the internet. kiriOS shows the download "
                  "size and asks before anything is downloaded."))
        if self.live:
            pg.para(_("To add apps, install kiriOS first."), "strong")
        for a in appsui.visible(self.apps, self.filter_state):
            st = appsui.card_state(a, self.status) if self.status is not None else "loading"
            _f, v = pg.card()
            v.addWidget(_label(data(a["name"]), 2, True))
            if a.get("unofficial"):
                v.addWidget(_label(_warn(_("Unofficial app: not made by the company whose "
                                           "service it uses.")), bold=True))
            if a.get("needs_unverified"):
                v.addWidget(_label(_warn(_("Not checked by Flathub.")), bold=True))
            v.addWidget(_label(data(a["note"])))
            if st == "installed":
                v.addWidget(_label(_ok(_("Installed"))))
                # TRANSLATORS: a button (a verb): open the shared folder, drive or app.
                _card_buttons(v, [(_("Open"), lambda _c=False, i=a["id"]:
                                   self.start(launch.cmd("flatpak", "run", i)), True)])
            elif st == "unavailable":
                v.addWidget(_label(_warn(_("Not available right now"))))
            elif st == "loading":
                v.addWidget(_label(_("Checking…")))
            else:
                _card_buttons(v, [(_("Install…"), lambda _c=False, x=a:
                                   self.app_install_clicked(x), True, not self.live)])
                v.addWidget(_label(_("Checking the size uses a little data."), data_=False))
        _f, v = pg.card()
        v.addWidget(_label(_("More apps: open Discover"), 2, True))
        v.addWidget(_label(_("Discover does not check whether you are on mobile data. Apps "
                             "there can be large.")))
        _card_buttons(v, [(_("Open Discover"), lambda: self.start(launch.cmd("discover")),
                           False)])
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    def app_install_clicked(self, app):
        if self.live:
            return
        self.busy_check(lambda: self.gate_net(lambda dec: self.app_plan(app, dec), "app"))

    def app_plan(self, app, dec):
        self.go("app-checking", {"app": app})
        box = {}

        def line(d):
            box[d.get("event")] = d

        def end(rc):
            self.job = None
            if self.page_id != "app-checking":
                return
            if "plan" in box:
                self.app_after_plan(app, dec, box["plan"])
            else:
                err = box.get("error") or {}
                self.status = None
                self.go("app-result", {"app": app, "code": err.get("code", "failed"),
                                       "message": err.get("message", "")})
        # Design §2 principle 6: the size check gives up after 60 s (a stalled link)
        # and says so with "Try again"; the install itself has no time limit.
        self.job = self.backend.stream(launch.cmd("worker", "plan", app["id"]), line, end,
                                       PLAN_TIMEOUT_MS)

    def app_after_plan(self, app, dec, plan):
        free = self.backend.free_bytes(P.FLATPAK_DIR)
        if not appsui.space_ok(plan.get("installed", 0), free):
            self.go("app-space", {"app": app, "plan": plan, "free": free})
            return
        if dec == "metered":
            self.go("app-paid", {"app": app, "plan": plan, "cost": (self.net or {}).get("cost")})
        else:
            self.go("app-confirm", {"app": app, "plan": plan, "dec": dec})

    def p_app_checking(self, d):
        pg = Page(_("Checking the size of {app}").format(app=data(d["app"]["name"])),
                  "app-checking")
        pg.busy(_("Checking the size. This uses a little data."))
        pg.buttons([(_("Cancel"), self.app_cancel_check, False)])
        return pg

    def app_cancel_check(self):
        if self.job is not None:
            self.job.stop()
        self.job = None
        self.go("apps")

    def p_app_confirm(self, d):
        app, plan = d["app"], d["plan"]
        pg = Page(_("Install {app}?").format(app=data(app["name"])), "app-confirm")
        pg.para(uitext.app_confirm(data(app["name"]), plan.get("download", 0),
                                   plan.get("installed", 0)))
        if not self.wheel:
            pg.para(_("An administrator password will be asked for."), "strong")
        pg.buttons([(_("Install"), lambda: self.app_install(app, plan, d.get("dec", "ok")),
                     True), (_("Cancel"), self.back, False)])
        return pg

    def p_app_paid(self, d):
        app, plan = d["app"], d["plan"]
        pg = Page(_("This connection may cost money"), "app-paid")
        if d.get("changed"):
            pg.para(_("The connection changed while downloading, so the download was "
                      "stopped. What's already downloaded is kept."), "strong")
        pg.para(uitext.app_paid(d.get("cost"), plan.get("download", 0)), "warn")
        pg.para(uitext.app_confirm(data(app["name"]), plan.get("download", 0),
                                   plan.get("installed", 0)))
        if not self.wheel:
            pg.para(_("An administrator password will be asked for."), "strong")
        pg.buttons([(_("Wait for a free connection"), self.back, True),
                    (_("Download anyway"), lambda: self.app_install(app, plan, "metered"),
                     False)])
        return pg

    def p_app_space(self, d):
        pg = Page(_("There isn't enough free space"), "app-space")
        pg.para(uitext.app_space(data(d["app"]["name"]), d["plan"].get("installed", 0),
                                 d.get("free")))
        pg.buttons([(_("Free up space"), lambda: self.start(launch.kiri_update("free-space")),
                     True), (_("Back"), self.back, False)])
        return pg

    def app_install(self, app, plan, dec):
        # A standard user gets polkit's password dialog before the app is
        # downloaded (only the small Flathub index comes first, well under
        # 1 MB): say so until 1 MB has arrived (Plasma walkthrough; the page
        # said "Downloading… less than 1 MB" behind the dialog).
        waiting = not self.wheel
        self.go("app-installing", {"app": app, "done": 0, "total": plan.get("download", 0),
                                   "waiting": waiting})
        box = {"stopped_for_cost": False, "error": None, "done": False, "waiting": waiting}
        pg = self.page

        def line(d):
            ev = d.get("event")
            if ev in ("ready", "progress"):
                total = int(d.get("total") or 0)
                done = int(d.get("done") or 0)
                if box["waiting"] and done < WAIT_UNTIL_BYTES:
                    return
                box["waiting"] = False
                try:
                    pg.bar.setRange(0, 100)
                    pg.bar.setValue(appsui.percent(done, total))
                    pg.announce(uitext.app_downloading(data(app["name"]), done, total))
                except RuntimeError:
                    pass
            elif ev == "error":
                box["error"] = d
            elif ev == "done":
                box["done"] = True

        def end(rc):
            self.job = None
            self.stop_watch()
            self.status = None
            if box["done"] and rc == 0:
                self.go("app-done", {"app": app})
            elif box["stopped_for_cost"]:
                self.go("app-paid", {"app": app, "plan": plan, "changed": True,
                                     "cost": (self.net or {}).get("cost")})
            else:
                err = box["error"] or {}
                self.go("app-result", {"app": app, "code": err.get("code", "failed"),
                                       "message": err.get("message", "")})

        def watch():
            def got(r, _e):
                if not isinstance(r, dict):
                    return              # a failed snapshot: keep going (kiri-update's rule)
                self.net = r
                self.update_banners()
                if self.job is not None and cost.became_paid(dec, r):
                    box["stopped_for_cost"] = True
                    self.job.stop()
            self.backend.in_thread(self.backend.net, got)

        self.job = None
        stream = self.backend.stream(launch.cmd("worker", "install", app["id"]), line, end)
        if not box["done"] and box["error"] is None and self.page_id == "app-installing":
            self.job = stream
            if dec == "ok":
                self.watch = QTimer(self)
                self.watch.timeout.connect(watch)
                self.watch.start(WATCH_MS)
        self._watch_fn = watch

    def stop_watch(self):
        if self.watch is not None:
            self.watch.stop()
            self.watch.deleteLater()
            self.watch = None

    def p_app_installing(self, d):
        app = d["app"]
        pg = Page(_("Installing {app}").format(app=data(app["name"])), "app-installing")
        if d.get("waiting"):
            pg.status_text(_("Waiting for the administrator password…"))
        else:
            pg.status_text(uitext.app_downloading(data(app["name"]), d.get("done", 0),
                                                  d.get("total", 0)))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setMinimumHeight(18)
        bar.setAccessibleName(_("Download progress"))
        pg.add(bar)
        pg.bar = bar
        pg.para(_("You can keep working. If the power goes off, what's already downloaded is "
                  "kept."))
        pg.buttons([(_("Stop"), self.app_stop, False)])
        return pg

    def app_stop(self):
        if self.job is not None:
            self.job.stop()

    def p_app_done(self, d):
        app = d["app"]
        pg = Page(_("Done"), "app-done")
        pg.para(_ok(uitext.app_done(data(app["name"]), app.get("category", "Office"))),
                "strong")
        # TRANSLATORS: a button (a verb): open the shared folder, drive or app.
        pg.buttons([(_("Open"), lambda: self.start(launch.cmd("flatpak", "run", app["id"])),
                     True), (_("Back"), self.back, False)])
        return pg

    def p_app_result(self, d):
        app = d.get("app") or {"name": ""}
        code = d.get("code", "failed")
        title = _("Not installed") if code != "installed" else _("Already installed")
        pg = Page(title, "app-result")
        pg.para(uitext.app_error(code), "strong")
        if code == "no-space":
            pg.buttons([(_("Free up space"),
                         lambda: self.start(launch.kiri_update("free-space")), False)])
        if d.get("message"):
            pg.details(d["message"])
        items = [(_("Back"), self.back, True)]
        if code in ("network", "cancelled") and app.get("id"):
            items.append((_("Try again"), lambda: self.app_install_clicked(app), False))
        pg.buttons(items)
        return pg

    def p_offline(self, d):
        pg = Page(_("You are not connected to the internet"), "offline")
        if d.get("kind") == "driver":
            pg.para(_("Connect to the internet to download the driver. Nothing was "
                      "downloaded."))
        else:
            pg.para(_("Connect to the internet to install this app. Apps come from Flathub on "
                      "the internet. Nothing was downloaded."))
        pg.buttons([(_("Back"), self.back, True)])
        return pg

    # ---- country (§7) --------------------------------------------------------------------------
    def _country_sel(self, d):
        cur, zone = self._current_country()
        code = d.get("code") or (cur["code"] if cur else "CK")
        c = countrymod.by_code(self.countries).get(code)
        if code == "other" or c is None:
            return None, None, "default"
        z = d.get("zone") if d.get("zone") in c["zones"] else \
            (zone if zone in c["zones"] else c["zones"][0])
        opt = d.get("option") or "default"
        if opt == "second" and not c.get("second"):
            opt = "default"
        if opt == "french" and c.get("kind") != "fr":
            opt = "default"
        return c, z, opt

    def p_country(self, d):
        pg = Page(_("Where is this computer?"), "country")
        if self.live:
            pg.para(_("The installer asks for your country. Install kiriOS first."), "strong")
            pg.buttons([(_("Back"), self.back, False)])
            return pg
        c, zone, opt = self._country_sel(d)
        combo = QComboBox()
        combo.setObjectName("country")
        combo.setAccessibleName(_("Country"))
        pg.first = combo
        for x in countrymod.sorted_countries(self.countries, data):
            combo.addItem(data(x["name"]), x["code"])
        combo.addItem(_("Other…"), "other")
        combo.setCurrentIndex(max(0, combo.findData(c["code"] if c else "other")))
        # activated, not currentIndexChanged: see p_printer_help.
        combo.activated.connect(
            lambda i: self.go("country", {"code": combo.itemData(i), "focus": "country"}))
        pg.add(combo)
        if c is None:
            pg.para(_("Choose your time zone and formats in System Settings."))
            pg.buttons([(_("Date and time settings"),
                         lambda: self.start(launch.kcm("kcm_clock")), False),
                        (_("Region and language settings"),
                         lambda: self.start(launch.kcm("kcm_regionandlang")), False)])
            pg.buttons([(_("Cancel"), self.country_cancel, False)])
            return pg
        names = self.countries.get("zone_names", {})
        if len(c["zones"]) > 1:
            zc = QComboBox()
            zc.setObjectName("zone")
            zc.setAccessibleName(_("Time zone"))
            for z in c["zones"]:
                zc.addItem(uitext.time_zone_line(data(names.get(z, z)),
                                                 countrymod.offset_text(z, self.clock())), z)
            zc.setCurrentIndex(max(0, zc.findData(zone)))
            zc.activated.connect(
                lambda i: self.go("country", {"code": c["code"], "zone": zc.itemData(i),
                                              "option": opt, "focus": "zone"}))
            pg.add(zc)
        else:
            pg.para(uitext.time_zone_line(data(names.get(zone, zone)),
                                          countrymod.offset_text(zone, self.clock())))
        lnames = self.countries.get("locale_names", {})
        ok_default = self.locales is None or countrymod.is_installed(c["default"], self.locales)
        choices = []
        if c.get("kind") == "fr":
            choices = [("default", _("French formats for dates, numbers and money; the desktop "
                                     "stays in English"), ok_default),
                       ("french", _("Use French for everything"), ok_default)]
        if c.get("second"):
            ok2 = self.locales is None or countrymod.is_installed(c["second"], self.locales)
            if not choices:
                choices = [("default", data(lnames.get(c["default"], c["default"])), ok_default)]
            choices.append(("second", uitext.second_choice(data(lnames.get(c["second"],
                                                                         c["second"]))), ok2))
        if choices:
            pg.para(_("More choices:"), "strong")
            group = QButtonGroup(pg)
            for key, text, enabled in choices:
                rb = QRadioButton(mn(text))
                rb.setObjectName("option-" + key)
                rb.setEnabled(enabled)
                rb.setChecked(key == opt)
                group.addButton(rb)
                rb.toggled.connect(lambda on, k=key: on and self.go(
                    "country", {"code": c["code"], "zone": zone, "option": k,
                                "focus": "option-" + k}))
                pg.add(rb)
                if not enabled:
                    pg.para(_("This language isn't installed on this computer."), "small")
        loc = _qlocale(countrymod.preview_locale(c, opt))
        when = countrymod.local_time(zone, self.clock())
        pg.para(_("Preview:"), "strong")
        pv = pg.para(uitext.preview_line(
            loc.toString(QTime(when.hour, when.minute), QLocale.FormatType.ShortFormat),
            loc.toString(QDate(when.year, when.month, when.day), QLocale.FormatType.ShortFormat),
            loc.toCurrencyString(1234.5), _("A4")))
        pv.setObjectName("preview")
        if opt == "french":
            pg.para(_("The desktop and the apps will be in French after you sign out and in "
                      "again."))
        elif not choices:
            # (The choices say it themselves when there are any.)
            pg.para(_("The language of the desktop stays as it is."))
        pg.buttons([(_("Keyboard settings"), lambda: self.start(launch.kcm("kcm_keyboard")),
                     False)])
        usable = ok_default if opt != "second" else \
            (self.locales is None or countrymod.is_installed(c["second"], self.locales))
        if not usable:
            pg.para(_warn(_("This language isn't installed on this computer.")), "strong")
        pg.buttons([(_("Use these settings"), lambda: self.go(
            "country-confirm", {"code": c["code"], "zone": zone, "option": opt}), True,
            usable and self.locales is not None),
                    (_("Cancel"), self.country_cancel, False)])
        return pg

    def country_cancel(self):
        if self.flow == "firstrun":
            self.firstrun_next("country")
        else:
            self.go("home")

    def p_country_confirm(self, d):
        c, zone, opt = self._country_sel(d)
        pg = Page(_("Change the country settings?"), "country-confirm")
        names = self.countries.get("zone_names", {})
        lnames = self.countries.get("locale_names", {})
        pg.para(data(c["name"]), "heading")
        pg.para(uitext.summary_zone(data(names.get(zone, zone)),
                                    countrymod.offset_text(zone, self.clock())))
        fmt = countrymod.preview_locale(c, opt)
        pg.para(uitext.summary_formats(data(lnames.get(fmt, fmt))))
        if opt == "french":
            pg.para(uitext.summary_language(data(lnames.get(c["default"], c["default"]))))
        pg.para(_("This changes the clock and the standard formats for everyone on this "
                  "computer. An administrator password will be asked for."), "warn")
        pg.buttons([(_("Change it"), lambda: self.country_apply(c, zone, opt), True),
                    (_("Cancel"), lambda: self.go("country", d), False)])
        return pg

    def country_apply(self, c, zone, opt):
        conf = countrymod.read_locale_conf()
        items = countrymod.locale_items(c, opt, conf)
        self.go("country-working")
        state = {"zone": False}

        def fail(err):
            title = _("Nothing was changed") if not state["zone"] else \
                _("Only the clock was changed")
            text = _("The administrator password was not given, or the change was refused.") \
                if not state["zone"] else _("The clock has changed, but the formats could not "
                                            "be changed.")
            self.go("result", {"title": title, "text": text, "details": err,
                               "back": "country",
                               # Back keeps the choice the user made (Plasma walkthrough)
                               "back_data": {"code": c["code"], "zone": zone, "option": opt}})

        def locale_done(rc, _out, err):
            if rc != 0:
                fail(err)
                return
            plc = self.backend.read_text(os.path.join(firstrun.config_home(),
                                                      "plasma-localerc")) or ""
            self.go("country-done", {"own": countrymod.own_formats(plc)})

        def zone_done(rc, _out, err):
            if rc != 0:
                fail(err)
                return
            state["zone"] = True
            if countrymod.changes(items, conf):
                self.backend.run(launch.set_locale(items), locale_done, 0)
            else:
                locale_done(0, "", "")

        if zone != countrymod.current_zone():
            self.backend.run(launch.set_timezone(zone), zone_done, 0)
        else:
            zone_done(0, "", "")

    def p_country_working(self, _d):
        pg = Page(_("Changing the settings"), "country-working")
        pg.busy(_("Waiting for the administrator password…"))
        return pg

    def p_country_done(self, d):
        pg = Page(_("Done"), "country-done")
        pg.para(_ok(_("The clock has changed. Dates and money will look new after you sign out "
                      "and in again.")), "strong")
        if d.get("own"):
            pg.para(_("You chose your own formats before. They stay as they are."), "info")
            pg.buttons([(_("Open Region & Language settings"),
                         lambda: self.start(launch.kcm("kcm_regionandlang")), False)])
        later = (lambda: self.firstrun_next("country")) if self.flow == "firstrun" else \
            (lambda: self.go("home"))
        b = pg.buttons([(_("Sign out now"), lambda: self.backend.run(launch.logout(),
                                                                     lambda *_a: None, 30000),
                         True),
                        # TRANSLATORS: a button: not now, later (restart or sign out).
                        (_("Later"), later, False)])
        pg.first = b[1]               # a stray key press must not sign the user out
        return pg

    # ---- updates (§5.4) ------------------------------------------------------------------------
    def p_updates(self, _d):
        pg = Page(_("Updates and downloads"), "updates")
        rows = [
            (_("Updates"), _("See and install updates. kiriOS always asks first and shows the "
                             "size."), None),
            (_("Connect to the office update cache"),
             _("In an office or school, one computer can download updates once for all the "
               "others. Use it to save data."), "lan"),
            (_("Find a faster download server"),
             _("Tries a few download servers near the Pacific and uses the fastest. Uses "
               "about 1 MB."), "mirrors"),
            (_("Update from a USB stick"),
             _("Install updates that another kiriOS computer copied to a USB stick. No "
               "internet needed."), "usb"),
            (_("Copy updates to a USB stick"),
             _("Copy this computer's downloaded updates to a USB stick for other "
               "computers."), "usb-export"),
            (_("Go back to before an update"),
             _("If something stopped working after an update, go back to the safety copy "
               "from before it."), "undo"),
            (_("Free up space"), _("Delete old downloaded updates to free space on the "
                                   "disk."), "free-space"),
        ]
        for text, desc, page in rows:
            pg.action(text, desc, lambda _c=False, p=page: self.start(launch.kiri_update(p)))
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    # ---- admin (§5.6) --------------------------------------------------------------------------
    def p_admin(self, d):
        pg = Page(_("For the administrator"), "admin")
        if self.live:
            pg.para(_("Not available while you are trying kiriOS."), "strong")
            pg.buttons([(_("Back"), self.back, False)])
            return pg
        pg.para(_("Show all apps on Flathub"), "heading")
        pg.para(_("Normally kiriOS shows only apps whose maker Flathub has confirmed "
                  "(“verified”). “Show all apps” also lists apps that nobody has "
                  "checked (for example Zoom). Some, like Zoom, download parts directly from "
                  "the company. Only do this if you know which app you need."))
        st = self.filter_state
        if st is None:
            pg.para(_("Checking…"))
        elif st == "missing":
            pg.para(_warn(_("Flathub is not set up on this computer.")))
        else:
            if st == "on":
                pg.para(_ok(_("Now: only verified apps are shown.")), "strong")
            elif st == "other":
                # flatpak's subset is something else than "verified" or empty: an
                # administrator set it by hand. Only offer the kiriOS default.
                pg.para(_warn(_("Now: the administrator has set a different Flathub "
                                "filter.")), "strong")
            else:
                pg.para(_warn(_("Now: all Flathub apps are shown, including unverified "
                                "ones.")), "strong")
            want_on = st != "on"
            text = _("Show only verified apps") if want_on else _("Show all apps")
            pg.buttons([(text, lambda: self.set_filter(want_on), False)])
            pg.para(_("An administrator password will be asked for."), "small")
        if d.get("msg"):
            pg.para(d["msg"], "info")
        pg.line()
        pg.para(_("More for the administrator"), "heading")
        pg.action(_("Make this computer the office update cache…"), None,
                  lambda: self.start(launch.kiri_update("lan")))
        pg.action(_("Users"), None, lambda: self.start(launch.kcm("kcm_users")))
        pg.action(_("App permissions"), None,
                  lambda: self.start(launch.kcm("kcm_app-permissions")))
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    def set_filter(self, on):
        pg = self.page
        pg.setEnabled(False)
        pg.status_text(_("Waiting for the administrator password…"))

        def refreshed(_rc, _o, _e):
            self.go("admin", {"msg": _("Done. Close Discover and open it again to see the "
                                       "change.")})

        def done(rc, _out, err):
            if rc != 0:
                self.go("admin", {"msg": _("Nothing was changed.")})
                return
            self.filter_state = "on" if on else "off"
            self.status = None
            if cost.decide(self.net) == "ok":
                pg2 = self.page
                pg2.status_text(_("Refreshing the app list…"))
                self.backend.run(launch.cmd("flatpak", *flathubfilter.APPSTREAM_ARGS),
                                 refreshed, 300000)
            else:
                self.go("admin", {"msg": _("Done. The app list will refresh next time you're "
                                           "on an unlimited connection. Then close Discover "
                                           "and open it again.")})
        self.backend.run(launch.cmd("flatpak", *flathubfilter.args_for(on)), done, 0)

    # ---- help and about (§5.7) -----------------------------------------------------------------
    def p_help(self, _d):
        pg = Page(_("Help"), "help")
        pg.action(_("Open the kiriOS guide"),
                  _("The guide is on this computer, so it opens without the internet."),
                  lambda: self.start(launch.guide()))
        pg.action(_("Plasma basics"), _("A short tour of the desktop, from KDE."),
                  lambda: self.start(launch.cmd("plasma-welcome")))
        pg.para(_("Still stuck? Ask the person who looks after your computers. Many windows "
                  "have a “Show details” button: show that to them."))
        pg.line()
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    def p_about(self, _d):
        pg = Page(_("About kiriOS"), "about")
        brand.mono(pg.para(_("kiriOS {version}").format(version=self.version), "heading"))
        pg.para(_("Based on Arch Linux."))
        pg.para(_("kiriOS is made for the Cook Islands and the Pacific."))
        pg.buttons([(_("Back"), self.back, False)])
        return pg

    # ---- a result with a title, a text and details -------------------------------------------
    def p_result(self, d):
        pg = Page(d.get("title") or _("Something went wrong"), "result")
        pg.para(d.get("text") or "", "strong")
        if d.get("updates"):
            pg.buttons([(_("Open Updates"), lambda: self.start(launch.kiri_update()), False)])
        if d.get("free_space"):
            pg.buttons([(_("Free up space"),
                         lambda: self.start(launch.kiri_update("free-space")), False)])
        if d.get("details"):
            pg.details(d["details"])
        back = d.get("back") or "home"
        back_data = d.get("back_data")
        pg.buttons([(_("Back"), lambda: self.go(back, back_data), True)])
        return pg
