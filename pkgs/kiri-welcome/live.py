"""Live session and first-login checks (design §10.1, §11)."""

import os

from .paths import P


def is_live():
    """The live/installer USB session (archiso, or kiri-live-overrides' launcher)."""
    return os.path.exists(P.ARCHISO) or os.path.exists(P.INSTALL_LAUNCHER)


def calamares_running(proc=None):
    proc = proc or P.PROC
    try:
        names = os.listdir(proc)
    except OSError:
        return False
    for n in names:
        if not n.isdigit():
            continue
        try:
            with open(os.path.join(proc, n, "comm"), encoding="utf-8") as f:
                if f.read().strip() == "calamares":
                    return True
        except OSError:
            continue
    return False


def autostart_skip(live, session_class, calamares, busy_rc, busy_out):
    """Why --autostart exits silently without writing anything, or None.

    busy_rc/busy_out: kiri-update-busy's exit code and output ("locked",
    "unfinished", "reboot-needed"); "unfinished" means the update repair
    window has priority, so the welcome waits for the next sign-in. A session
    class is only checked when the session sets one (a systemd user service
    started from Plasma's autostart may not see it)."""
    if live:
        return "live"
    if session_class and session_class != "user":
        return "session-class"
    if calamares:
        return "calamares"
    if busy_rc not in (0, None) and (busy_out or "").strip() == "unfinished":
        return "update-unfinished"
    return None
