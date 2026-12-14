"""kiri brand look for the kiriOS apps (docs/branding/kiri-brand, 2026-12-10).

A night header with the kiriOS wordmark; coral primary buttons with night text;
lagoon (teal) for live and progress states. UI text stays in the system font
(Noto Sans on kiriOS); version strings use JetBrains Mono when it is installed.
The same file is shipped by kiri-welcome and kiri-update (keep both in step).
"""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPalette, QPixmap
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel

NIGHT, DEEP, LINE, MUTE, SAND = "#0A0C12", "#141824", "#262B38", "#9AA3B2", "#F6EFE3"
CORAL, CORAL_SHADE, CORAL_LIGHT = "#F2784B", "#B4441E", "#F59A78"
LAGOON, DEEP_LAGOON, OCEAN = "#3CC8C4", "#0A6E70", "#0B3954"

# The kiriOS wordmark ("kiri" sand + "OS" coral), rendered by kiri-branding (48 px high
# at 2x). KIRI_LOCKUP_PNG: tests/previews.
LOCKUP = os.environ.get("KIRI_LOCKUP_PNG") or "/usr/share/kiri-branding/kirios-wordmark-96.png"
MONO = "JetBrains Mono"

STYLE = f"""
QFrame#kiriHeader {{ background: {NIGHT}; border: none; border-bottom: 3px solid {LINE}; }}
QFrame#kiriHeader QLabel {{ color: {SAND}; background: transparent; }}
QFrame#kiriHeader QLabel#kiriHeaderTitle {{ color: {MUTE}; }}
QPushButton[kiriPrimary="true"] {{
    background: {CORAL}; color: {NIGHT}; border: 1px solid {CORAL_SHADE};
    border-radius: 6px; padding: 6px 18px; }}
QPushButton[kiriPrimary="true"]:hover {{ background: {CORAL_LIGHT}; }}
QPushButton[kiriPrimary="true"]:pressed {{ background: {CORAL_SHADE}; color: {SAND}; }}
QPushButton[kiriPrimary="true"]:focus {{ border: 2px solid {NIGHT}; }}
QPushButton[kiriPrimary="true"]:disabled {{ background: #F7C7B4; color: #4A4D55; border-color: #E5AE98; }}
QProgressBar {{ border: 1px solid #C5CAD3; border-radius: 5px; background: #EEF1F4;
    color: {NIGHT}; text-align: center; }}
QProgressBar::chunk {{ background: {LAGOON}; border-radius: 4px; }}
QFrame#kiriLive {{ background: #E3F7F6; border: none; border-left: 5px solid {LAGOON}; }}
QFrame#kiriLive QLabel {{ color: {NIGHT}; background: transparent; }}
"""


def apply(widget):
    """The brand style sheet and accent colours for a top-level window."""
    widget.setStyleSheet(STYLE)
    pal = QPalette(widget.palette())
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        pal.setColor(group, QPalette.ColorRole.Highlight, QColor(CORAL))
        pal.setColor(group, QPalette.ColorRole.HighlightedText, QColor(NIGHT))
    pal.setColor(QPalette.ColorRole.Link, QColor(DEEP_LAGOON))
    widget.setPalette(pal)


def primary(button):
    """Mark a button as the page's main action (coral, night text)."""
    button.setProperty("kiriPrimary", True)
    return button


def live(frame):
    """A live/teal notice (for example: this is the live session)."""
    frame.setObjectName("kiriLive")
    return frame


def mono(label):
    """Version text in JetBrains Mono (falls back to the system monospace)."""
    f = QFont(label.font())
    f.setFamilies([MONO, "monospace"])
    f.setStyleHint(QFont.StyleHint.Monospace)
    label.setFont(f)
    return label


def header(title=None):
    """The night header bar: kiriOS wordmark, optional title on the right."""
    bar = QFrame()
    bar.setObjectName("kiriHeader")
    bar.setFrameShape(QFrame.Shape.NoFrame)
    h = QHBoxLayout(bar)
    h.setContentsMargins(20, 10, 20, 10)
    logo = QLabel()
    logo.setObjectName("kiriLockup")
    logo.setAccessibleName("kiriOS")
    pm = QPixmap(LOCKUP) if os.path.isfile(LOCKUP) else QPixmap()
    if not pm.isNull():
        pm.setDevicePixelRatio(pm.height() / 48.0)
        logo.setPixmap(pm)
    else:
        logo.setText("kiriOS")
        logo.setProperty("kiri_data", True)     # a name, not text to translate
        f = QFont(logo.font())
        f.setPointSizeF(f.pointSizeF() + 8)
        f.setWeight(QFont.Weight.ExtraBold)
        logo.setFont(f)
    logo.setMinimumHeight(48)
    h.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
    h.addStretch(1)
    if title:
        t = QLabel(title)
        t.setObjectName("kiriHeaderTitle")
        f = QFont(t.font())
        f.setPointSizeF(f.pointSizeF() + 3)
        t.setFont(f)
        h.addWidget(t, 0, Qt.AlignmentFlag.AlignVCenter)
    return bar
