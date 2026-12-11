"""Preflight: the checks every stage runs (design §4.1).

1. our lock (locks.OurLock, taken by the helper around every stage)
2. pacman's locks (stale rule)
3. clock not clearly wrong: refused only when it is more than CLOCK_SLACK (2 days)
   before the newest installed BuildDate (dead CMOS battery, years off). A small
   gap is normal: packages may be built hours before the install, and a build
   machine's clock can run ahead.
4. network (check, download): metered/unknown refused by the plain units
5. power (install, apps, restore)
6. disk (download, install; skipped on an overlay root)
7. file system and boot mode (only restore runs on a snapshot boot)
8. kernel files GRUB can read (install, before the snapshot)
"""

import time

from .codes import KiriError
from .paths import P
from . import bootmode, disk, locks, net, pacmanparse, plan as planmod, power


CLOCK_SLACK = 2 * 24 * 3600


def clock_decision(now: float, newest_builddate: int) -> bool:
    """True when the clock is good enough. Only a clock clearly in the past
    (more than CLOCK_SLACK before the newest installed BuildDate) is refused."""
    return newest_builddate <= 0 or now >= newest_builddate - CLOCK_SLACK


def clock() -> None:
    newest = pacmanparse.local_newest_builddate(P.PACMAN_LOCAL)
    if not clock_decision(time.time(), newest):
        raise KiriError("clock", {"newest_builddate": newest, "now": int(time.time())})


def not_on_snapshot(stage: str) -> dict:
    info = bootmode.current()
    if info["snapshot"] is not None:
        raise KiriError("safe-boot", {"stage": stage, "snapshot": info["snapshot"]})
    return info


def not_pending_reboot(stage: str) -> None:
    """After a restore on the running system the old root is still mounted as /
    (it is now @kiri-old-*): anything written to / before the reboot is lost
    or goes to the wrong root. Refuse every stage that changes the system."""
    from . import journal
    if journal.restored_this_boot(journal.load()):
        raise KiriError("reboot-needed", {"stage": stage})


def network(instance) -> dict:
    snap = net.snapshot()
    d = net.network_decision(snap["cost"], snap["connectivity"], instance)
    if d != "ok":
        raise KiriError(d, {"cost": snap["cost"], "uuid": snap["uuid"], "name": snap["name"]})
    return snap


def power_rule(cfg, require_ac=False) -> None:
    ok, info = power.check(cfg.battery_min, require_ac)
    if not ok:
        raise KiriError("battery", info)


def disk_rule(remaining_download: int, installed_total: int, kernel: bool) -> dict:
    need = planmod.disk_required(remaining_download, installed_total, kernel)
    ok, info = planmod.disk_decision(disk.free_bytes("/"), need)
    if not ok:
        raise KiriError("disk", info)
    return info


def pacman_locks() -> None:
    locks.clear_staging_lock()
    locks.clear_real_lock_if_stale()
