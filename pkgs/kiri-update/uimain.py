"""/usr/bin/kiri-update: the "Updates" window and the tray icon (design §2.1).

  kiri-update                    open the window
  kiri-update --page=NAME        open the window on lan | usb | usb-export | mirrors |
                                 settings | undo | free-space (Phase 7 welcome app)
  kiri-update --tray-if-needed   tray icon only, and only when something needs
                                 attention; exits at once otherwise (autostart and
                                 the kiri-update-notify user units)
  kiri-update --tray-if-needed --usb-wait=SECONDS
                                 the same, after waiting up to SECONDS for a USB
                                 stick with kiriOS updates to be mounted (user unit
                                 kiri-update-usb.service, started by a udev rule
                                 when a USB drive is plugged in; no Qt is loaded
                                 while it waits)

One process per user: a second start hands its request to the first one over
a local socket and exits, so the autostart entry, the notify path unit and
the menu entry never open two windows or two icons.
"""

import fcntl
import json
import os
import sys
import time


def socket_name():
    """The single-instance socket: a full path in the user's private runtime
    directory (0700), never a bare name, which Qt would put in the shared /tmp
    where another account could take it first (review of kiri-welcome,
    2026-12-09). Without XDG_RUNTIME_DIR the old per-uid name is the fallback."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base and os.path.isdir(base):
        return os.path.join(base, "kiri-update.sock")
    return "kiri-update-%d" % os.getuid()


_LOCK = []          # keeps the instance lock's file open while this process runs


def lock_path():
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return os.path.join(base, "kiri-update-%d.lock" % os.getuid())


def take_instance_lock(path=None):
    """True if this process is the one Updates process of this user.

    At login the autostart tray entry and Plasma's session restore can start
    two copies in the same second; without a lock both found no running copy,
    and the user got two tray icons. The lock (flock, released when the
    process ends, even after a crash) decides which one stays."""
    fd = os.open(path or lock_path(), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    _LOCK.append(fd)
    return True


def parse_args(argv):
    opts = {"tray": False, "page": None, "usb_wait": 0}
    for a in argv:
        if a == "--tray-if-needed":
            opts["tray"] = True
        elif a.startswith("--usb-wait="):
            try:
                opts["usb_wait"] = max(0, min(300, int(a.split("=", 1)[1])))
            except ValueError:
                raise SystemExit("kiri-update: bad value in %s" % a)
        elif a.startswith("--page="):
            opts["page"] = a.split("=", 1)[1]
        elif a in ("-h", "--help"):
            opts["help"] = True
        else:
            raise SystemExit("kiri-update: unknown option %s" % a)
    return opts


def quick_attention():
    """Without Qt: does the tray need to show at all? (Reads files, units, network.)"""
    from . import uibackend, uimodel
    s = uimodel.read_files()
    units = uibackend.read_units()
    s.update(units=units, running=uibackend.running_units(units), net=uibackend.read_net(),
             power=(None, None))
    return uimodel.attention(s, uimodel.load_user()) is not None


def wait_for_stick(seconds, step=1.0, sleep=time.sleep, now=time.monotonic):
    """Wait until a USB stick with kiriOS updates the user has not been shown yet
    is mounted (udisks mounts it a few seconds after the udev event), or until
    `seconds` have passed. Returns True if one was found."""
    from . import uimodel
    user = uimodel.load_user()
    end = now() + seconds
    while True:
        if uimodel.unseen_sticks({"usb": uimodel.sticks_with_updates()}, user):
            return True
        if now() >= end:
            return False
        sleep(step)


def bring_forward(win):
    """Show the window in front. On Plasma (Wayland) a window that is already
    open behind another app's window can't raise itself when another program
    asked for it (kiri-welcome's buttons start "kiri-update --page=…", which
    hands the page over to this process): KWin only makes its taskbar entry
    flash. Showing it again as a new window brings it forward (found in the
    Phase 7 Plasma walkthrough, docs/test-results/phase7/gui-plasma.md)."""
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
    from . import uitext
    uitext.use_translations()
    if os.path.exists("/run/archiso") and opts["tray"]:
        return 0
    if opts["tray"] and opts["usb_wait"] and opts["page"] is None:
        wait_for_stick(opts["usb_wait"])
    if opts["tray"] and not quick_attention():
        return 0

    from PyQt6.QtCore import QTimer
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    from PyQt6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    app.setApplicationName("kiri-update")
    # Plasma shows this as the sender of the tray notifications (else "kiri-update").
    app.setApplicationDisplayName(uitext._("Updates"))
    app.setDesktopFileName("org.kirios.Update")
    app.setQuitOnLastWindowClosed(False)

    sock_name = socket_name()
    if not take_instance_lock():
        # Another copy runs or is just starting: hand the request over to it.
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

    from . import uibackend, uimodel, uitray, uiwindow
    uiwindow.install_qt_formatting()
    QLocalServer.removeServer(sock_name)
    server = QLocalServer()
    if not server.listen(sock_name):
        print("kiri-update: can't listen on %s: %s (a second start can't hand over its "
              "page)" % (sock_name, server.errorString()), file=sys.stderr)

    backend = uibackend.Backend()
    win = uiwindow.Window(backend)
    backend.parent = win

    def on_error(etype, value, tb):
        # PyQt6 aborts the whole process (window and tray) on an exception in a
        # slot unless sys.excepthook handles it: log it and show "Something went
        # wrong" with the details for IT support instead.
        import traceback
        traceback.print_exception(etype, value, tb)
        busy = getattr(on_error, "busy", False)
        if busy:
            return
        on_error.busy = True
        try:
            win.show_result("internal", {"exception": etype.__name__, "where": "window"})
        except Exception:
            pass
        finally:
            on_error.busy = False
    sys.excepthook = on_error

    def open_window(page):
        if page is None and tray.page_for_click() == "ask":
            win.go("ask-connection", {"then": None})
        elif page is None and tray.page_for_click() == "usb":
            win.go("usb-import")
        elif page:
            win.open_page(page)
        bring_forward(win)

    tray = uitray.Tray(uiwindow.app_icon(), open_window, quit_cb=app.quit)

    def tick():
        s = win.s
        if s is None or not backend.poller.data().get("time"):
            return                     # wait for the first reading of units and network
        needed = tray.refresh(s, win.user)
        if not win.isVisible() and not needed and win.job is None:
            app.quit()

    def incoming():
        c = server.nextPendingConnection()
        if c is None:
            return

        def read():
            try:
                req = json.loads(bytes(c.readAll()).decode() or "{}")
            except ValueError:
                req = {}
            if not req.get("tray"):
                open_window(req.get("page"))
        c.readyRead.connect(read)

    server.newConnection.connect(incoming)
    win.refresh()
    if not opts["tray"]:
        open_window(opts["page"])
    t = QTimer()
    t.timeout.connect(tick)
    t.start(1500)
    QTimer.singleShot(300, tick)
    rc = app.exec()
    backend.poller.stop()
    return rc
