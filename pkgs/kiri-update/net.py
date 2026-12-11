"""Metered connections (design §5).

NetworkManager `Metered`: 0 unknown, 1 yes, 2 no, 3 guess-yes, 4 guess-no.
An ordinary wired link reports 4 ("no (guessed)"), so it counts as UNKNOWN and
the user is asked once per connection UUID. The answer is kept by kiri-update
in /var/lib/kiri-update/connections.json (written only by root); NetworkManager
settings are never written.

Effective cost:  NM 1 -> metered; NM 2 -> unmetered; else the saved answer;
                 else NM 3 -> metered; else unknown. Unknown counts as metered.
"""

import datetime as _dt
import json
import re

from .paths import P
from . import util

NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

CONNECTIVITY_FULL = 4
CONNECTIVITY_NONE = 1


# ---- pure decisions (unit-tested) ------------------------------------------------

def effective_cost(nm_metered, saved) -> str:
    if nm_metered == 1:
        return "metered"
    if nm_metered == 2:
        return "unmetered"
    if saved == "unlimited":
        return "unmetered"
    if saved == "metered":
        return "metered"
    if nm_metered == 3:
        return "metered"
    return "unknown"


def network_decision(cost: str, connectivity, instance) -> str:
    """For check/download: 'ok', 'metered' (plain unit refuses, 0 bytes) or 'offline'."""
    if connectivity == CONNECTIVITY_NONE:
        return "offline"
    if instance == "metered":
        return "ok"
    return "ok" if cost == "unmetered" else "metered"


_INTERVAL = {"daily": _dt.timedelta(days=1), "weekly": _dt.timedelta(days=7)}


def autocheck_decision(schedule, last_check, now, connectivity, cost, nm_metered,
                       assume_unmetered_when_unsure, lan_uplink_unlimited=False):
    """(allowed, reason) for the timer's ExecCondition (§5)."""
    if schedule not in _INTERVAL:
        return False, "manual"
    if last_check is not None:
        # One hour of slack for the timer's RandomizedDelaySec.
        if now - last_check < _INTERVAL[schedule] - _dt.timedelta(hours=1):
            return False, "not-due"
    if connectivity != CONNECTIVITY_FULL:
        return False, "no-internet"
    if cost == "unmetered":
        return True, "unmetered"
    if assume_unmetered_when_unsure and nm_metered == 4 and cost == "unknown":
        return True, "assumed-unmetered"
    if lan_uplink_unlimited and cost == "unknown":
        return True, "office-cache-unlimited"
    return False, "metered"


# ---- saved answers -------------------------------------------------------------

def load_saved() -> dict:
    d = util.read_json(P.CONNECTIONS, {})
    return d if isinstance(d, dict) else {}


def saved_answer(uuid):
    if not uuid:
        return None
    v = load_saved().get(uuid)
    if isinstance(v, dict) and v.get("cost") in ("unlimited", "metered"):
        return v["cost"]
    return None


def save_answer(uuid: str, cost: str, name: str = "") -> None:
    if not UUID_RE.fullmatch(uuid or "") or cost not in ("unlimited", "metered"):
        raise ValueError("bad connection answer")
    d = load_saved()
    d[uuid.lower()] = {"cost": cost, "name": name[:64], "saved": util.now_iso()}
    util.atomic_write_json(P.CONNECTIONS, d, 0o644)


# ---- NetworkManager over D-Bus (busctl) ----------------------------------------------

def _get_prop(path, iface, prop):
    r = util.run(["busctl", "--system", "--json=short", "get-property", NM, path, iface, prop],
                 timeout=10)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout).get("data")
    except ValueError:
        return None


def snapshot() -> dict:
    """Current network facts: metered, connectivity, primary connection UUID/name."""
    metered = _get_prop(NM_PATH, NM, "Metered")
    connectivity = _get_prop(NM_PATH, NM, "Connectivity")
    primary = _get_prop(NM_PATH, NM, "PrimaryConnection")
    uuid = name = None
    if isinstance(primary, str) and primary not in ("", "/"):
        uuid = _get_prop(primary, NM + ".Connection.Active", "Uuid")
        name = _get_prop(primary, NM + ".Connection.Active", "Id")
    if isinstance(uuid, str):
        uuid = uuid.lower() if UUID_RE.fullmatch(uuid) else None
    else:
        uuid = None
    saved = saved_answer(uuid)
    return {
        "nm_metered": metered if isinstance(metered, int) else None,
        "connectivity": connectivity if isinstance(connectivity, int) else None,
        "uuid": uuid, "name": name if isinstance(name, str) else None,
        "saved": saved,
        "cost": effective_cost(metered if isinstance(metered, int) else None, saved),
    }
