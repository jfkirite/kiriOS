"""The updates tray icon (design §3): a StatusNotifierItem through
QSystemTrayIcon (Plasma shows it in the system tray).

It appears only when something needs attention (uimodel.attention): updates
ready ("Updates are ready", "37 updates, about 450 MB to download"), a USB
stick with kiriOS updates that was just plugged in ("Updates found on this USB
stick"; design §7, nothing is copied until the user chooses to), the
"Is this connection unlimited?" question, an unfinished or repaired update, a
restart, or a job that is running (the tooltip shows its progress, so closing
the window never hides what is going on). Each message pops up once; the
icon stays until the attention is over. The tray never starts a download or a
check: it only opens the window.
"""

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from . import uimodel, uitext
from .uitext import _, mn


def progress_tooltip(s):
    """One line for the tooltip while a unit runs, else None."""
    kind, _unit = uimodel.job_of(s.get("running"))
    pr = s.get("progress") or {}
    if kind == "download":
        if pr.get("stage") == "download" and pr.get("total"):
            return uitext.download_progress(pr.get("done") or 0, pr["total"])
        return _("Downloading updates")
    if kind == "install":
        if pr.get("stage") == "install" and pr.get("of"):
            return "%s\n%s" % (uitext.install_progress(pr.get("n") or 0, pr["of"]),
                               uitext.dont_switch_off())
        if pr.get("stage") == "prepare":
            return "%s\n%s" % (uitext.prepare_progress(pr.get("step")),
                               uitext.dont_switch_off())
        return _("Installing updates. Do not switch off the computer.")
    if kind == "restore":
        return _("Putting the computer back…")
    if kind == "apps":
        return _("Updating apps…")
    if kind in ("check", "autocheck"):
        return _("Checking for updates…")
    return None


class Tray:
    def __init__(self, icon, open_window, user_path=None, quit_cb=None):
        self.open_window = open_window
        self.user_path = user_path
        self.icon = QSystemTrayIcon(icon)
        self.icon.setToolTip(_("Updates"))
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(lambda: self.open_window(None))
        menu = QMenu()
        a = QAction(mn(_("Open Updates")), menu)
        a.triggered.connect(lambda: self.open_window(None))
        menu.addAction(a)
        if quit_cb is not None:
            q = QAction(mn(_("Hide until the next login")), menu)
            q.triggered.connect(quit_cb)
            menu.addAction(q)
        self.menu = menu
        self.icon.setContextMenu(menu)
        self.key = None
        self.needed = False

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_window(None)

    def page_for_click(self):
        k = self.key or ""
        if k.startswith("ask-"):
            return "ask"
        if k.startswith("usb-"):
            return "usb"
        return None

    def refresh(self, s, user):
        """Show, update or hide the icon. Returns True while it is needed."""
        att = uimodel.attention(s, user)
        tip = progress_tooltip(s)
        if att is None and tip is None:
            self.needed = False
            self.icon.hide()
            return False
        self.needed = True
        key, title, msg = att if att else ("job", None, None)
        # The tooltip carries the message too ("389 updates, about 2.2 GB to
        # download"), so hovering shows the size without opening the window.
        self.icon.setToolTip(tip or ("%s\n%s" % (title, msg) if title and msg else title)
                             or _("Updates"))
        if not self.icon.isVisible():
            self.icon.show()
        if title and key != user.get("notified"):
            user["notified"] = key
            uimodel.save_user(user, self.user_path)
            if QSystemTrayIcon.supportsMessages():
                self.icon.showMessage(title, msg or "", self.icon.icon(), 15000)
        self.key = key
        return True
