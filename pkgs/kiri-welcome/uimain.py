"""/usr/bin/kiri-welcome: the "Welcome to kiriOS" window (docs/PHASE7-DESIGN.md).

  kiri-welcome                  open the window on the main page
  kiri-welcome --page=NAME      open it on home | printers | apps | calls | shares |
                                windows-drive | graphics | country | updates | admin | help
  kiri-welcome --autostart      first sign-in (/etc/xdg/autostart): the first-run steps,
                                about 5 seconds after the desktop starts; exits without
                                a window in the live session, in a non-user session,
                                while the installer runs, or while an update repair
                                is pending (the repair has priority)

One window per user: a second start hands its request to the running window
over a local socket and exits. Refuses to run as root.
"""

import fcntl
import json
import os
import sys
import time

_LOCK = []


def socket_name():
    """The single-instance socket: a full path in the user's private runtime
    directory (0700), never a bare name, which Qt would put in the shared /tmp
    where another account could take it first. Without XDG_RUNTIME_DIR (not a
    normal desktop session) the old per-uid name is the fallback."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base and os.path.isdir(base):
        return os.path.join(base, "kiri-welcome.sock")
    return "kiri-welcome-%d" % os.getuid()


def lock_path():
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(base, "kiri-welcome-%d.lock" % os.getuid())


def take_instance_lock(path=None):
    fd = os.open(path or lock_path(), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    _LOCK.append(fd)
    return True


def parse_args(argv):
    opts = {"autostart": False, "page": None}
    for a in argv:
        if a == "--autostart":
            opts["autostart"] = True
        elif a.startswith("--page="):
            opts["page"] = a.split("=", 1)[1]
        elif a in ("-h", "--help"):
            opts["help"] = True
        else:
            raise SystemExit("kiri-welcome: unknown option %s" % a)
    return opts


def refuse_root(euid=None):
    """Design §2 principle 1: the GUI never runs as root."""
    euid = os.geteuid() if euid is None else euid
    return euid == 0


def autostart_reason(backend=None):
    """Why --autostart should exit silently, or None (design §10.1)."""
    from . import launch, live
    if live.is_live():
        return "live"
    rc, out = None, ""
    if os.path.exists(launch.PROGRAMS["kiri-update-busy"][0]):
        from .backend import Backend
        rc, out = (backend or Backend()).run_sync(launch.cmd("kiri-update-busy"))
    return live.autostart_skip(False, os.environ.get("XDG_SESSION_CLASS"),
                               live.calamares_running(), rc, out)


def use_translations():
    from . import uitext
    uitext.use_translations()
    try:
        from kiri_update import uitext as ku
        ku.use_translations()
    except ImportError:                      # pragma: no cover
        pass


def bring_forward(win):
    """Show the window in front when a second start (the menu, KRunner or
    another app's "kiri-welcome --page=…") hands its page over. On Plasma
    (Wayland) a window already open behind other windows can't raise itself
    for another process: KWin only flashes its taskbar entry. Showing it again
    as a new window brings it forward (Phase 7 Plasma walkthrough,
    docs/test-results/phase7/gui-plasma.md)."""
    if win.isVisible() and not win.isActiveWindow():
        win.hide()
    win.show()
    win.raise_()
    win.activateWindow()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opts = parse_args(argv)
    if opts.get("help"):
        print(__doc__.strip())
        return 0
    if refuse_root():
        print("kiri-welcome: Don't run this as root.", file=sys.stderr)
        return 1
    from . import paths
    paths.apply_test_override()
    use_translations()
    if opts["autostart"] and autostart_reason() is not None:
        return 0

    from PyQt6.QtCore import QTimer
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    from PyQt6.QtWidgets import QApplication

    from .uitext import _
    app = QApplication(sys.argv[:1])
    app.setApplicationName("kiri-welcome")
    app.setApplicationDisplayName(_("Welcome to kiriOS"))
    app.setDesktopFileName("org.kirios.Welcome")

    sock_name = socket_name()
    if not take_instance_lock():
        for _attempt in range(40):
            sock = QLocalSocket()
            sock.connectToServer(sock_name)
            if sock.waitForConnected(500):
                sock.write(json.dumps(opts).encode() + b"\n")
                sock.waitForBytesWritten(1000)
                sock.disconnectFromServer()
                return 0
            time.sleep(0.25)
        return 0

    from . import backend as backendmod, uiwindow
    uiwindow.install_qt_formatting()
    QLocalServer.removeServer(sock_name)
    server = QLocalServer()
    if not server.listen(sock_name):
        print("kiri-welcome: can't listen on %s: %s (a second start can't hand over its "
              "page)" % (sock_name, server.errorString()), file=sys.stderr)
    be = backendmod.Backend()
    win = uiwindow.Window(be, autostarted=opts["autostart"])
    be.parent = win

    def on_error(etype, value, tb):
        import traceback
        traceback.print_exception(etype, value, tb)
        try:
            win.go("result", {"title": _("Something went wrong"),
                              "text": _("Something went wrong in this window. Nothing "
                                               "was changed. Please tell your IT person."),
                              "details": "%s: %s" % (etype.__name__, value)})
        except Exception:
            pass
    sys.excepthook = on_error

    def show():
        win.show()
        win.raise_()
        win.activateWindow()

    def incoming():
        c = server.nextPendingConnection()
        if c is None:
            return

        def read():
            try:
                req = json.loads(bytes(c.readAll()).decode() or "{}")
            except ValueError:
                req = {}
            if req.get("autostart"):
                return                      # the window is already there
            win.open_page(req.get("page") or "home")
            bring_forward(win)
        c.readyRead.connect(read)

    server.newConnection.connect(incoming)
    if opts["autostart"]:
        win.start_firstrun()
        QTimer.singleShot(5000, show)       # after the desktop settles (no sleep)
    else:
        win.go(opts["page"] if opts["page"] in uiwindow.OPEN_PAGES else "home")
        show()
    return app.exec()
