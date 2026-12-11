# TEST ONLY: open the real Updates window offscreen (real backend: system D-Bus,
# NetworkManager, status files), press "Check for updates" like a user, and
# report the page the window shows; save a PNG (base64 on stdout).
import base64, os, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, "/usr/lib/kiri-update")
from PyQt6.QtWidgets import QApplication
app = QApplication(["kiri-update"])
from kiri_update import uiwindow, uibackend
w = uiwindow.Window(uibackend.Backend())
w.resize(800, 640); w.show()
for _ in range(30):
    app.processEvents(); time.sleep(0.1)
print("K: page-before=%s" % w.page.objectName())
action = sys.argv[1] if len(sys.argv) > 1 else "check"
if action == "check":
    w.check_now()
elif action.startswith("page:"):
    w.go(action[5:], {})
for _ in range(30):
    app.processEvents(); time.sleep(0.1)
print("K: page-after=%s" % w.page.objectName())
print("K: net=%s" % (w.s or {}).get("net"))
from PyQt6.QtWidgets import QLabel, QAbstractButton
print("K: texts=%s" % " | ".join(l.text() for l in w.findChildren(QLabel) if l.isVisible() and l.text().strip())[:600])
print("K: buttons=%s" % [b.text() for b in w.findChildren(QAbstractButton) if b.isVisible()])
out = "/tmp/xt-gui.png"
w.grab().save(out)
print("PNG64:" + base64.b64encode(open(out, "rb").read()).decode())
print("K: job=%s" % getattr(w, "job", None))
