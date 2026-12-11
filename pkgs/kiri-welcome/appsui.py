"""Get more apps (design §6), pure helpers: the app list, card states, the
worker's JSON lines and the disk rule.

Only IDs from the root-owned /usr/share/kiri-welcome/apps.json are ever used:
the worker refuses anything else, and the GUI never accepts an ID, ref,
.flatpakref or remote from anywhere.
"""

import json
import os
import shutil

from .paths import P

GB = 1000 ** 3
SPARE = GB                 # free space left over after an install (§6.4)


def load(path=None):
    with open(path or os.path.join(P.DATA, "apps.json"), encoding="utf-8") as f:
        return json.load(f)["apps"]


def visible(apps, filter_state):
    """Zoom (needs_unverified) only when the Flathub filter is off (§5.6)."""
    return [a for a in apps if not a.get("needs_unverified") or filter_state == "off"]


def by_id(apps):
    return {a["id"]: a for a in apps}


def card_state(app, status):
    """'installed' | 'available' | 'unavailable' from the worker's status line.
    Without status (worker failed) an app counts as available: the size check
    finds out for sure."""
    st = (status or {}).get(app["id"]) or {}
    if st.get("installed"):
        return "installed"
    if st.get("available") is False or st.get("eol"):
        return "unavailable"
    return "available"


def parse_line(line):
    """One JSON line from kiri-welcome-flatpak, or None."""
    try:
        d = json.loads(line)
    except (TypeError, ValueError):
        return None
    return d if isinstance(d, dict) and isinstance(d.get("event"), str) else None


def free_bytes(path=None):
    p = path or P.FLATPAK_DIR
    while p and not os.path.exists(p):
        p = os.path.dirname(p)
    try:
        return shutil.disk_usage(p or "/").free
    except OSError:
        return None


def space_ok(installed_bytes, free):
    """Free space on /var/lib/flatpak >= installed size + 1 GB."""
    if free is None:
        return True
    return free >= int(installed_bytes or 0) + SPARE


ERROR_CODES = ("no-space", "network", "cancelled", "not-authorised", "not-available",
               "failed")


def percent(done, total):
    if not total:
        return 0
    return max(0, min(100, int(100 * done / total)))
