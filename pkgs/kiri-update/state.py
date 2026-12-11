"""state.json, plan.json, the notify marker and the status the GUI reads.

/var/lib/kiri-update (on @) holds state.json, plan.json, plan.stale, notify,
connections.json and news/. They roll back with the system (§4 "State").
/run/kiri-update/status.json is a world-readable summary for the GUI and tray.
"""

import os

from .paths import P
from . import journal, util


# ---- state.json ------------------------------------------------------------

def load() -> dict:
    s = util.read_json(P.STATE, {})
    return s if isinstance(s, dict) else {}


def save(s: dict) -> None:
    util.atomic_write_json(P.STATE, s, 0o644)


def update(**fields) -> dict:
    s = load()
    s.update(fields)
    save(s)
    return s


def add_data_use(nbytes: int, kind: str = "system") -> None:
    """Data use per month, shown in the window ("Updates used 1.1 GB this month")."""
    if nbytes <= 0:
        return
    s = load()
    use = s.setdefault("data_use", {})
    m = use.setdefault(util.month_key(), {})
    m[kind] = int(m.get(kind, 0)) + int(nbytes)
    # Keep a year of history.
    for k in sorted(use)[:-13]:
        del use[k]
    save(s)


# ---- plan.json -------------------------------------------------------------

def load_plan():
    p = util.read_json(P.PLAN, None)
    return p if isinstance(p, dict) else None


def save_plan(plan: dict) -> bool:
    """Write plan.json; returns True if the user-visible content changed."""
    old = load_plan() or {}
    util.atomic_write_json(P.PLAN, plan, 0o644)
    util.remove(P.PLAN_STALE)
    return _summary(old) != _summary(plan)


def _summary(p):
    return (sorted((x.get("name"), x.get("version")) for x in p.get("packages", [])),
            p.get("hold", {}).get("held"), (p.get("blocked") or {}).get("code"),
            sorted(o.get("ref", "") for o in (p.get("flatpak") or {}).get("ops", [])))


def plan_is_stale() -> bool:
    return os.path.exists(P.PLAN_STALE)


def notify() -> None:
    """Touch the notify marker; the user's kiri-update-notify.path starts the tray."""
    util.touch_atomic(P.NOTIFY)


# ---- status for the GUI -----------------------------------------------------

def backups(limit: int = 10):
    """Finished kiri updates, newest first, for the window's "Undo an update"
    list: [{"pre", "post", "date"}]. Read from /.snapshots/*/info.xml, which only
    root (and wheel, through snapper) can read, so the GUI gets it from here."""
    from . import snapper
    infos = snapper.scan_infos(P.SNAPSHOTS)
    by_num = {s["number"]: s for s in infos}
    out = []
    for pre, post in snapper.kiri_pairs(infos):
        out.append({"pre": pre, "post": post, "date": by_num[pre].get("date") or None})
    out.sort(key=lambda b: b["pre"], reverse=True)
    return out[:limit]


def publish(result=None) -> None:
    """Write /run/kiri-update/status.json (0644). Never fails a stage."""
    try:
        j = journal.load()
        plan = load_plan() or {}
        st = {
            "updated": util.now_iso(),
            "journal": {k: j.get(k) for k in ("id", "phase", "pre", "started", "reasons",
                                               "unprotected")},
            "boot": util.read_json(P.BOOT_JSON, {}),
            "plan": {k: plan.get(k) for k in ("created", "download_bytes", "installed_bytes",
                                              "restart_needed", "hold", "blocked",
                                              "downloaded", "count", "removals")},
            "plan_stale": plan_is_stale(),
            "state": {k: load().get(k) for k in ("last_check", "last_full_update", "data_use",
                                                 "lan_bad_date", "last_result")},
            "backups": backups(),
        }
        if result is not None:
            st["result"] = result
        util.atomic_write_json(P.STATUS, st, 0o644)
    except Exception as e:     # status is a convenience; never break a stage
        util.log("status not published: %s" % e)
