"""Free up space (design §4.8): `kiri-update-admin free-space LEVEL`.

  downloads   paccache -rk2 and -ruk0, both with --ignore for every package in a
              downloaded-but-not-installed plan (nothing the user paid for goes)
  backups     delete the oldest kiri update pairs beyond the newest 2, and the
              @kiri-old-* roots. These can't be brought back (the GUI says so).
  aggressive  also paccache -rk1 (explicit choice only)
"""

from .codes import KiriError
from . import snapper, state, util

LEVELS = ("downloads", "backups", "aggressive")


def pending_names(plan):
    if not plan or not plan.get("downloaded") or plan.get("installed"):
        return []
    return sorted({p["name"] for p in plan.get("packages", [])})


def pairs_to_delete(pairs, keep: int = 2):
    """Pure: oldest pairs beyond the newest ``keep``."""
    pairs = sorted(pairs)
    return pairs[:-keep] if keep and len(pairs) > keep else ([] if keep else pairs)


def run(level: str) -> dict:
    if level not in LEVELS:
        raise KiriError("invalid", {"level": level})
    ign = pending_names(state.load_plan())
    ignore = ["--ignore", ",".join(ign)] if ign else []
    out = {"level": level}
    util.run(["paccache", "-rk2"] + ignore, timeout=1800)
    util.run(["paccache", "-ruk0"] + ignore, timeout=1800)
    if level == "aggressive":
        util.run(["paccache", "-rk1"] + ignore, timeout=1800)
    if level in ("backups", "aggressive"):
        doomed = pairs_to_delete(snapper.kiri_pairs(snapper.list_snapshots()))
        nums = [n for pair in doomed for n in pair]
        if nums:
            snapper.delete(*nums)
        out["deleted_snapshots"] = nums
        from . import restore
        with restore.top_mount() as T:
            out["deleted_old_roots"] = restore.delete_all_old_roots(T)
    return out
