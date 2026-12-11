"""How the updater window reaches the system (design §2.1, §9).

The window never runs pacman and never writes a root-owned file. It does root
work in exactly two ways:

* starting and stopping the fixed kiri-update-*.service units through
  systemd's D-Bus API (StartUnit/StopUnit), when polkit allows it without a
  password, and
* running /usr/lib/kiri-update/kiri-update-admin through pkexec with fixed
  verbs (the admin side validates every argument again). Starting a unit
  that needs the administrator password also goes this way (start_route):
  pkexec then shows kiriOS's own plain-English, translated polkit message
  ("This uses mobile data, which may cost money") instead of systemd's
  technical "Authentication is required to start 'kiri-update-…service'".

Everything else is read-only: which units are active (busctl), NetworkManager
and UPower (the same readers the root side uses), and the files listed in
uimodel. Restarting the computer goes through Plasma's logout dialog
(org.kde.Shutdown), with logind as the fallback.

FakeBackend records calls for the offscreen tests.
"""

import json
import os
import subprocess
import threading
import time
import urllib.request

ADMIN = "/usr/lib/kiri-update/kiri-update-admin"
SYSTEMD = ("org.freedesktop.systemd1", "/org/freedesktop/systemd1",
           "org.freedesktop.systemd1.Manager")
UNIT_PATTERNS = ("kiri-update-*.service", "pacoloco.service")
# The boot service stays "active" all the time (RemainAfterExit); it is not a job.
NOT_JOBS = ("kiri-update-boot.service",)
RUNNING_STATES = ("activating", "active", "reloading", "deactivating")

_ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/bin", "LC_ALL": "C", "LANG": "C"}


# Units that need the administrator password unless polkit lets this user
# start them directly (50-kiri-update.rules, 49-kiri-update-nonadmin.rules):
# unit -> (kiri-update-admin verb, argument).
PAID = {"kiri-update-check@metered.service": ("start-paid", "check"),
        "kiri-update-download@metered.service": ("start-paid", "download"),
        "kiri-update-download@metered-system.service": ("start-paid", "download-system"),
        "kiri-update-apps@metered.service": ("start-paid", "apps")}
INSTALLS = {"kiri-update-install.service": ("start-install", "system"),
            "kiri-update-apps.service": ("start-install", "apps")}
UNPROTECTED = "kiri-update-install@unprotected.service"


def start_route(unit, wheel, nonadmin_install):
    """None: StartUnit over D-Bus (polkit says yes without a password), else the
    kiri-update-admin arguments that start the unit after pkexec's password
    dialog (same rules as 50-kiri-update.rules and 49-kiri-update-nonadmin.rules)."""
    if unit == UNPROTECTED:
        return ["start-unprotected"]
    if unit in INSTALLS:
        return None if (wheel or nonadmin_install) else list(INSTALLS[unit])
    if unit in PAID:
        return None if wheel else list(PAID[unit])
    return None


def in_wheel() -> bool:
    import grp
    try:
        gid = grp.getgrnam("wheel").gr_gid
    except KeyError:
        return False
    return gid in os.getgroups() or gid == os.getgid()


def nonadmin_install_on() -> bool:
    from .paths import P
    return os.path.exists(P.NONADMIN_MARKER)


def _busctl_json(args, timeout=8):
    try:
        r = subprocess.run(["busctl", "--json=short"] + list(args), capture_output=True,
                           text=True, timeout=timeout, env=dict(os.environ, **_ENV))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def parse_list_units(obj):
    """{unit name: ActiveState} from busctl's ListUnitsByPatterns JSON."""
    out = {}
    try:
        rows = obj["data"][0]
    except (KeyError, IndexError, TypeError):
        return out
    for row in rows:
        if isinstance(row, list) and len(row) > 3 and isinstance(row[0], str):
            out[row[0]] = row[3]
    return out


def running_units(states):
    return sorted(u for u, st in states.items()
                  if st in RUNNING_STATES and u.startswith("kiri-update-") and u not in NOT_JOBS)


def parse_admin_output(exit_code, stdout):
    """(code, payload) from kiri-update-admin's JSON line, or a window code."""
    if exit_code == 126:
        return "auth-cancelled", None
    if exit_code == 127:
        return "not-allowed", None
    for line in reversed((stdout or "").strip().splitlines()):
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and "code" in obj:
            return obj["code"], obj.get("result") if obj["code"] == "ok" else obj.get("detail")
    return ("ok", None) if exit_code == 0 else ("internal", {"exit": exit_code})


def dbus_error_code(name: str) -> str:
    if name in ("org.freedesktop.DBus.Error.AccessDenied",
                "org.freedesktop.DBus.Error.InteractiveAuthorizationRequired"):
        return "auth-failed"
    if name in ("org.freedesktop.DBus.Error.NoReply", "org.freedesktop.DBus.Error.Timeout"):
        return "no-answer"
    return "start-failed"


def cache_answers(host: str, port: int, timeout=2.0) -> bool:
    """"Test" button for an office cache address: does anything answer?
    (Only shows that something answers; packages are still signature-checked.)"""
    url = "http://%s:%d/repo/archlinux/core/os/x86_64/core.db" % (host, port)
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 400
    except Exception:
        return False


# ---- reading the system (any user, no root) -----------------------------------------

def read_units():
    obj = _busctl_json(["--system", "call"] + list(SYSTEMD) +
                       ["ListUnitsByPatterns", "asas", "0", str(len(UNIT_PATTERNS))] +
                       list(UNIT_PATTERNS))
    return parse_list_units(obj) if obj is not None else {}


def read_net():
    from . import net
    try:
        return net.snapshot()
    except Exception:
        return None


def read_power():
    from . import power
    try:
        return power.read()
    except Exception:
        return (None, None)


def unit_file_state(unit):
    """"enabled", "disabled", ... (systemd's GetUnitFileState) or None."""
    obj = _busctl_json(["--system", "call"] + list(SYSTEMD) + ["GetUnitFileState", "s", unit])
    try:
        v = obj["data"][0]
    except (KeyError, IndexError, TypeError):
        return None
    return v if isinstance(v, str) else None


def cache_server_info():
    """([active connections], pacoloco switched on?) for the office-cache page;
    run in a thread (several D-Bus calls)."""
    st = unit_file_state("pacoloco.service")
    return active_connections(), (None if st is None else st == "enabled")


def active_connections():
    """[{"uuid", "name", "type"}] of NetworkManager's active connections."""
    nm = "org.freedesktop.NetworkManager"
    obj = _busctl_json(["--system", "get-property", nm, "/org/freedesktop/NetworkManager", nm,
                        "ActiveConnections"])
    out = []
    for path in (obj or {}).get("data") or []:
        item = {}
        for key, prop in (("uuid", "Uuid"), ("name", "Id"), ("type", "Type")):
            v = _busctl_json(["--system", "get-property", nm, path, nm + ".Connection.Active",
                              prop])
            item[key] = (v or {}).get("data")
        if isinstance(item.get("uuid"), str) and item.get("type") != "loopback":
            out.append(item)
    return out


class Poller:
    """Reads units every second and the network and battery every 5 s, in a
    thread, so a slow D-Bus answer never freezes the window."""

    def __init__(self, interval=1.0, slow_every=5):
        self.interval, self.slow_every = interval, slow_every
        self._lock = threading.Lock()
        self._data = {"units": {}, "net": None, "power": (None, None), "time": 0}
        self._stop = threading.Event()
        self._kick = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self._t.start()

    def stop(self):
        self._stop.set()
        self._kick.set()

    def kick(self):
        """Read again now (after starting or stopping a unit)."""
        self._kick.set()

    def data(self):
        with self._lock:
            return dict(self._data)

    def _loop(self):
        i = 0
        while not self._stop.is_set():
            units = read_units()
            upd = {"units": units, "time": time.monotonic()}
            if i % self.slow_every == 0:
                upd["net"] = read_net()
                upd["power"] = read_power()
            with self._lock:
                self._data.update(upd)
            i += 1
            self._kick.wait(self.interval)
            self._kick.clear()


# ---- doing things (Qt) ------------------------------------------------------------------

def reply_error(watcher):
    """(name, message) of a finished D-Bus call's error, or None when it succeeded.
    PyQt6's QDBusPendingCallWatcher has no isError()/error() (Qt's C++ one does):
    calling them raised AttributeError, so no answer from systemd ever reached the
    window (found in a real Plasma session, 2026-12-09). QDBusPendingReply has them."""
    from PyQt6.QtDBus import QDBusPendingReply
    r = QDBusPendingReply(watcher)
    if not r.isError():
        return None
    e = r.error()
    return (e.name() or "", e.message() or "")


class Backend:
    """StartUnit/StopUnit over the system bus and pkexec kiri-update-admin.
    Callbacks run in the Qt main thread."""

    def __init__(self, parent=None):
        from PyQt6.QtDBus import QDBusConnection
        self.parent = parent
        self.system = QDBusConnection.systemBus()
        self.session = QDBusConnection.sessionBus()
        self._keep = []
        self.poller = Poller()
        self.poller.start()

    # systemd ------------------------------------------------------------------
    def _manager_call(self, method, unit, cb):
        from PyQt6.QtDBus import QDBusMessage, QDBusPendingCallWatcher
        msg = QDBusMessage.createMethodCall(SYSTEMD[0], SYSTEMD[1], SYSTEMD[2], method)
        msg.setArguments([unit, "replace"])
        msg.setInteractiveAuthorizationAllowed(True)
        pending = self.system.asyncCall(msg, 10 * 60 * 1000)   # a password dialog may wait
        w = QDBusPendingCallWatcher(pending, self.parent)
        self._keep.append(w)

        def done(watcher):
            try:
                err = reply_error(watcher)
                if err is not None:
                    cb(dbus_error_code(err[0]), {"dbus": err[0], "message": err[1][:300]})
                else:
                    cb("ok", None)
            finally:
                self.poller.kick()
                if watcher in self._keep:
                    self._keep.remove(watcher)
                watcher.deleteLater()

        w.finished.connect(done)

    def start_unit(self, unit, cb):
        route = start_route(unit, in_wheel(), nonadmin_install_on())
        if route:
            self.admin(route, cb)
        else:
            self._manager_call("StartUnit", unit, cb)

    def stop_unit(self, unit, cb):
        self._manager_call("StopUnit", unit, cb)

    # kiri-update-admin --------------------------------------------------------------
    def admin(self, args, cb):
        from PyQt6.QtCore import QProcess
        p = QProcess(self.parent)
        self._keep.append(p)

        def finished(code, _status):
            out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace")
            try:
                cb(*parse_admin_output(code, out))
            finally:
                self.poller.kick()
                if p in self._keep:
                    self._keep.remove(p)
                p.deleteLater()

        def failed(_err):
            if p.state() == QProcess.ProcessState.NotRunning and p in self._keep:
                self._keep.remove(p)
                cb("start-failed", {"pkexec": "could not start"})

        p.finished.connect(finished)
        p.errorOccurred.connect(failed)
        p.start("pkexec", [ADMIN] + [str(a) for a in args])

    # the rest -------------------------------------------------------------------------
    def _async(self, bus, msg, timeout_ms, done):
        """asyncCall + a watcher: the window never waits for an answer."""
        from PyQt6.QtDBus import QDBusPendingCallWatcher
        w = QDBusPendingCallWatcher(bus.asyncCall(msg, timeout_ms), self.parent)
        self._keep.append(w)

        def fin(watcher):
            try:
                done(reply_error(watcher) is not None)
            finally:
                if watcher in self._keep:
                    self._keep.remove(watcher)
                watcher.deleteLater()
        w.finished.connect(fin)

    def reboot(self):
        """Plasma's restart (asks to save work), then logind. Both calls are
        asynchronous: logind may show a password dialog."""
        from PyQt6.QtDBus import QDBusMessage
        m = QDBusMessage.createMethodCall("org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown",
                                          "logoutAndReboot")

        def plasma_done(error):
            if not error:
                return
            m2 = QDBusMessage.createMethodCall("org.freedesktop.login1",
                                               "/org/freedesktop/login1",
                                               "org.freedesktop.login1.Manager", "Reboot")
            m2.setArguments([True])
            m2.setInteractiveAuthorizationAllowed(True)
            self._async(self.system, m2, 10 * 60 * 1000, lambda _e: None)
        self._async(self.session, m, 30 * 1000, plasma_done)

    def open_date_time_settings(self):
        from PyQt6.QtCore import QProcess
        QProcess.startDetached("systemsettings", ["kcm_clock"])

    def open_url(self, url):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))

    def snapshot_extras(self):
        return self.poller.data()

    def active_connections(self):
        return active_connections()

    def cache_server_info(self):
        return cache_server_info()

    def in_thread(self, fn, cb):
        """Run fn() in a thread; cb(result, error) later in the main thread."""
        from PyQt6.QtCore import QTimer
        box = {}

        def work():
            try:
                box["r"] = fn()
            except Exception as e:          # handed to cb, shown as a result code
                box["e"] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()

        def poll():
            if t.is_alive():
                QTimer.singleShot(100, poll)
            else:
                cb(box.get("r"), box.get("e"))

        QTimer.singleShot(100, poll)


class FakeBackend:
    """For the offscreen tests: records every call, answers from a script."""

    def __init__(self):
        self.calls = []
        self.answers = {}           # ("start", unit) / ("admin", verb) -> (code, payload)
        self.connections = [{"uuid": "0a1b2c3d-1111-2222-3333-444455556666",
                             "name": "Office LAN", "type": "802-3-ethernet"}]
        self.extras = {"units": {}, "net": None, "power": (False, None), "time": 0}
        self.pacoloco_enabled = False

    def _answer(self, key, cb):
        code, payload = self.answers.get(key, ("ok", None))
        cb(code, payload)

    def start_unit(self, unit, cb):
        self.calls.append(("start", unit))
        self._answer(("start", unit), cb)

    def stop_unit(self, unit, cb):
        self.calls.append(("stop", unit))
        self._answer(("stop", unit), cb)

    def admin(self, args, cb):
        self.calls.append(("admin",) + tuple(str(a) for a in args))
        self._answer(("admin", args[0]), cb)

    def reboot(self):
        self.calls.append(("reboot",))

    def open_date_time_settings(self):
        self.calls.append(("date-time",))

    def open_url(self, url):
        self.calls.append(("url", url))

    def snapshot_extras(self):
        return dict(self.extras)

    def active_connections(self):
        return list(self.connections)

    def cache_server_info(self):
        return list(self.connections), self.pacoloco_enabled

    def in_thread(self, fn, cb):
        try:
            r, e = fn(), None
        except Exception as ex:
            r, e = None, ex
        cb(r, e)
