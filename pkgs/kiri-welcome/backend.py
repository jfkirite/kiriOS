"""How the welcome window reaches the rest of the system.

Every program goes through launch.require() (the allow-list) and is started
from an argv list with QProcess: never a shell, never as root (the GUI refuses
to run as root). Slow Python calls (kiri-update's NetworkManager snapshot,
UPower) run in a thread. FakeBackend records calls for the offscreen tests.
"""

import os
import threading

from . import cost, launch

# Programs whose output is parsed: run them with the C locale.
_C_LOCALE = ("pacman", "locale", "busctl", "systemctl", "flatpak")


def _env_for(key):
    from PyQt6.QtCore import QProcessEnvironment
    env = QProcessEnvironment.systemEnvironment()
    if key in _C_LOCALE:
        env.insert("LC_ALL", "C")
    if key == "worker":
        # flatpak's messages in English, so flatpakworker.classify() can sort
        # them (a French desktop would otherwise turn a network error into
        # "failed" and lose "Try again"). UTF-8 for names; LANGUAGE would still
        # pick a catalogue, so it goes.
        env.insert("LC_ALL", "C.UTF-8")
        env.remove("LANGUAGE")
    return env


class Stream:
    """A running worker: write() to its stdin, stop() asks it to cancel."""

    def __init__(self, proc):
        self.proc = proc

    def write(self, data):
        try:
            self.proc.write(data)
        except RuntimeError:
            pass

    def stop(self):
        self.write(b"stop\n")


class Backend:
    def __init__(self, parent=None):
        self.parent = parent
        self._keep = set()

    # ---- programs ------------------------------------------------------------------------
    def run(self, argv, cb, timeout_ms=20000):
        """Run argv; cb(rc, stdout, stderr) later in the GUI thread. rc -1 = timed
        out, -2 = could not start."""
        from PyQt6.QtCore import QProcess, QTimer
        argv = launch.require(argv)
        key = launch.PATHS[argv[0]]
        p = QProcess(self.parent)
        p.setProcessEnvironment(_env_for(key))
        p.setProgram(argv[0])
        p.setArguments(argv[1:])
        self._keep.add(p)
        state = {"done": False}
        timer = QTimer(p)
        timer.setSingleShot(True)

        def finish(rc, out, err):
            if state["done"]:
                return
            state["done"] = True
            timer.stop()
            self._keep.discard(p)
            p.deleteLater()
            cb(rc, out, err)

        def finished(code, _status):
            finish(code, bytes(p.readAllStandardOutput()).decode("utf-8", "replace"),
                   bytes(p.readAllStandardError()).decode("utf-8", "replace"))

        def failed(err):
            if err == QProcess.ProcessError.FailedToStart:
                finish(-2, "", "could not start %s" % argv[0])

        def timeout():
            p.kill()
            finish(-1, "", "timed out")

        p.finished.connect(finished)
        p.errorOccurred.connect(failed)
        timer.timeout.connect(timeout)
        if timeout_ms:
            timer.start(timeout_ms)
        p.start()
        return p

    def run_sync(self, argv, timeout=20):
        """Only for the --autostart checks before Qt starts (kiri-update-busy)."""
        import subprocess
        argv = launch.require(argv)
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                               shell=False)
        except (OSError, subprocess.TimeoutExpired):
            return None, ""
        return r.returncode, r.stdout

    def start(self, argv):
        """Start a program on its own (a settings page, Firefox, Dolphin)."""
        from PyQt6.QtCore import QProcess
        argv = launch.require(argv)
        ok = QProcess.startDetached(argv[0], argv[1:])
        return bool(ok[0] if isinstance(ok, tuple) else ok)

    def stream(self, argv, on_line, on_exit, timeout_ms=0):
        """Run the Flatpak worker: on_line(dict) per JSON line, on_exit(rc).
        timeout_ms (0 = none): then on_line gets a "network" error and the worker
        is killed (only for the size check, which changes nothing)."""
        from PyQt6.QtCore import QProcess, QTimer
        from . import appsui
        argv = launch.require(argv)
        p = QProcess(self.parent)
        p.setProcessEnvironment(_env_for(launch.PATHS[argv[0]]))
        p.setProgram(argv[0])
        p.setArguments(argv[1:])
        self._keep.add(p)
        buf = {"b": b""}
        timer = QTimer(p)
        timer.setSingleShot(True)

        def timeout():
            if p.state() == QProcess.ProcessState.NotRunning:
                return
            on_line({"event": "error", "code": "network",
                     "message": "no answer from Flathub within %d s" % (timeout_ms // 1000)})
            p.kill()

        def read():
            buf["b"] += bytes(p.readAllStandardOutput())
            while b"\n" in buf["b"]:
                line, buf["b"] = buf["b"].split(b"\n", 1)
                d = appsui.parse_line(line.decode("utf-8", "replace"))
                if d is not None:
                    on_line(d)

        def finished(code, _status):
            timer.stop()
            read()
            self._keep.discard(p)
            p.deleteLater()
            on_exit(code)

        def failed(err):
            if err == QProcess.ProcessError.FailedToStart:
                timer.stop()
                self._keep.discard(p)
                on_exit(-2)

        p.readyReadStandardOutput.connect(read)
        p.finished.connect(finished)
        p.errorOccurred.connect(failed)
        timer.timeout.connect(timeout)
        if timeout_ms:
            timer.start(timeout_ms)
        p.start()
        return Stream(p)

    # ---- Python readers in a thread ------------------------------------------------------
    def in_thread(self, fn, cb):
        from PyQt6.QtCore import QTimer
        box = {}

        def work():
            try:
                box["r"] = fn()
            except Exception as e:      # handed to cb
                box["e"] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()

        def poll():
            if t.is_alive():
                QTimer.singleShot(100, poll)
            else:
                cb(box.get("r"), box.get("e"))

        QTimer.singleShot(50, poll)

    def net(self):
        return cost.snapshot()

    def power(self):
        try:
            from kiri_update import power
            return power.read()
        except Exception:
            return (None, None)

    def read_text(self, path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return None

    def free_bytes(self, path):
        import shutil
        while path and not os.path.exists(path):
            path = os.path.dirname(path)
        try:
            return shutil.disk_usage(path or "/").free
        except OSError:
            return None


class FakeStream:
    def __init__(self, backend, argv):
        self.backend, self.argv = backend, argv
        self.written = []

    def write(self, data):
        self.written.append(data)

    def stop(self):
        self.write(b"stop\n")
        self.backend.calls.append(("stop", tuple(self.argv)))


class FakeBackend:
    """For the tests: records every call and answers from scripts.

    answers[(key, first argument)] = (rc, stdout, stderr); streams[(key, verb)]
    = ([json lines as dicts], rc). Calls are recorded as argv tuples (after the
    allow-list check, so a test fails if the window builds a forbidden command)."""

    def __init__(self):
        self.calls = []
        self.started = []
        self.answers = {}
        self.streams = {}
        self.pending = []            # (cb, args) of calls held back (hold=True)
        self.hold = False
        self.netval = {"connectivity": 4, "cost": "unmetered", "uuid":
                       "0a1b2c3d-1111-2222-3333-444455556666", "name": "Office Wi-Fi",
                       "nm_metered": 2, "saved": None}
        self.powerval = (False, None)
        self.files = {}
        self.free = 50 * 1000 ** 3
        self.last_stream = None
        self.timeouts = {}           # (key, verb) -> timeout_ms of the last stream()

    def _key(self, argv):
        key = launch.PATHS[argv[0]]
        sub = argv[1] if len(argv) > 1 else ""
        if key == "pkexec":
            sub = os.path.basename(argv[1])
        if key == "busctl":
            sub = next((a for a in argv if a in ("GetManagedObjects", "Mount", "SetTimezone",
                                                  "SetLocale", "logout", "logoutAndReboot",
                                                  "Reboot")), "")
        return key, sub

    def run(self, argv, cb, timeout_ms=20000):
        argv = launch.require(argv)
        self.calls.append(tuple(argv))
        rc, out, err = self.answers.get(self._key(argv), (0, "", ""))
        if self.hold:
            self.pending.append((cb, (rc, out, err)))
        else:
            cb(rc, out, err)

    def release(self):
        p, self.pending = self.pending, []
        for cb, args in p:
            cb(*args)

    def run_sync(self, argv, timeout=20):
        argv = launch.require(argv)
        self.calls.append(tuple(argv))
        rc, out, _err = self.answers.get(self._key(argv), (0, "", ""))
        return rc, out

    def start(self, argv):
        argv = launch.require(argv)
        self.started.append(tuple(argv))
        return True

    def stream(self, argv, on_line, on_exit, timeout_ms=0):
        argv = launch.require(argv)
        self.calls.append(tuple(argv))
        self.timeouts[(launch.PATHS[argv[0]], argv[1])] = timeout_ms
        lines, rc = self.streams.get((launch.PATHS[argv[0]], argv[1]), ([], 0))
        s = FakeStream(self, argv)
        s.on_line, s.on_exit = on_line, on_exit
        self.last_stream = s
        for d in lines:
            on_line(dict(d))
        if rc is not None:
            on_exit(rc)
        return s

    def in_thread(self, fn, cb):
        try:
            r, e = fn(), None
        except Exception as ex:
            r, e = None, ex
        cb(r, e)

    def net(self):
        return None if self.netval is None else dict(self.netval)

    def power(self):
        return self.powerval

    def read_text(self, path):
        return self.files.get(path)

    def free_bytes(self, path):
        return self.free
