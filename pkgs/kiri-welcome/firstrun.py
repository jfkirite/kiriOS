"""First-run steps and the per-user settings file (design §4.1, §10.1).

~/.config/kiri-welcomerc (KConfig format, read by Plasma's autostart condition
kiri-welcomerc:General:ShowOnStartup:true; missing = true, so every user sees
the window once):
  [General] ShowOnStartup=true|false
  [Shares]  Recent=smb://...,smb://...   (no passwords)
"""

import configparser
import os

from .paths import config_home

RC_NAME = "kiri-welcomerc"


def rc_path():
    return os.path.join(config_home(), RC_NAME)


def _read(path):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        pass
    return cp


def _write(cp, path):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            cp.write(f, space_around_delimiters=False)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def show_on_startup(path=None):
    """True / False when the file says so, None when it doesn't (= Plasma's default true)."""
    cp = _read(path or rc_path())
    v = cp.get("General", "ShowOnStartup", fallback=None)
    if v is None:
        return None
    return v.strip().lower() == "true"


def set_show_on_startup(value, path=None):
    path = path or rc_path()
    cp = _read(path)
    if not cp.has_section("General"):
        cp.add_section("General")
    cp.set("General", "ShowOnStartup", "true" if value else "false")
    return _write(cp, path)


def on_close(autostarted, box_ticked, path=None):
    """Finishing or closing the autostarted window switches it off, unless the
    user ticked "Show this window when I sign in" (Q15). Opening from the menu
    changes nothing here (the box writes its own value when clicked)."""
    if autostarted and not box_ticked:
        return set_show_on_startup(False, path)
    return None


def recent_shares(path=None):
    cp = _read(path or rc_path())
    v = cp.get("Shares", "Recent", fallback="")
    return [x for x in v.split(",") if x.startswith("smb://")]


def set_recent_shares(urls, path=None):
    path = path or rc_path()
    cp = _read(path)
    if not cp.has_section("Shares"):
        cp.add_section("Shares")
    cp.set("Shares", "Recent", ",".join(u for u in urls if "," not in u))
    return _write(cp, path)


# ---- step 4, "Your computer is ready": local data only, no network ----------------------

def updates_state():
    """(page, bytes) from kiri-update's own files (its tray's reader). A missing
    /run/kiri-update/status.json just means nothing ran yet this boot."""
    try:
        from kiri_update import uimodel
        s = uimodel.read_files()
        s.update(running=[], net=None, power=(None, None), units={})
        page, _data = uimodel.decide(s, uimodel.load_user())
        return page, uimodel.remaining_bytes(s.get("plan"))
    except Exception:
        return "unknown", 0


def protected():
    try:
        from kiri_update import uimodel
        return bool(uimodel.protected())
    except Exception:
        return False


def updates_kind(page):
    """'uptodate' | 'ready' | 'never' | 'attention' | 'unknown' for the ready list."""
    if page == "uptodate":
        return "uptodate"
    if page in ("plan", "downloaded"):
        return "ready"
    if page == "never-checked":
        return "never"
    if page == "unknown":
        return "unknown"
    return "attention"
