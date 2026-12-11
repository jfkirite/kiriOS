"""Restore a snapshot as the normal system (design §8.3).

Used for "Repair and restart" after a power cut (from the safety copy), "Put it
back" after failed checks or on the normal system after an interrupted update,
and the admin verb "undo N".

  mount the top level (subvolid=5) at /run/kiri-update/top = T
  check T/@snapshots/N/snapshot: exists, read-only, info.xml <num>N</num>
  T/@kiri-new = WRITABLE snapshot of it, next to @   (never exch the ro snapshot)
  remove db.lck and kiri-recovery.cfg from it, rmdir empty nested-subvolume stubs
  write var/lib/kiri-update/restored.json in it; btrfs filesystem sync
  check ro=false on @kiri-new        (a ro subvolume would swap in silently)
  note get-default (must be 5, else set-default to the new @ after the swap)
  exch T/@ T/@kiri-new               ATOMIC (renameat2 RENAME_EXCHANGE)
  T/@kiri-new (now the old root) -> T/@kiri-old-<date>; kept 7 days
  journal: restored; the GUI reboots right away

Every crash point is consistent: before the swap the old @ and its recovery file
are untouched; after it, @ is the restored system. Never fstab/rootflags subvolid=.
"""

import contextlib
import datetime as _dt
import os
import re

from .codes import KiriError
from .paths import P
from . import journal, snapper, testpause, util

OLD_PREFIX = "@kiri-old-"
KEEP_OLD_DAYS = 7


# ---- pure decisions -----------------------------------------------------------------

def decision(j: dict, boot: dict, boot_id: str = None):
    """May the no-argument restore unit run? -> (ok, N or None, reason).

    reason 'fallback' means: the journal names no N, but the safety copy was
    booted; the caller must verify N from info.xml (newest kiri pre without post).

    'finish-pending': pacman finished without error in THIS boot and finish has
    not run yet (it is starting, or it failed to start). Any local user may
    start the restore unit without a password, so it must not undo a good
    update here; the install unit runs finish again instead."""
    ph, pre = j.get("phase"), j.get("pre")
    if ph == "done":
        return False, None, "update-finished"
    if ph == "installed" and j.get("pacman_rc") == 0 and boot["mode"] == "normal" and \
            boot_id and j.get("boot_id") == boot_id:
        return False, None, "finish-pending"
    if ph in journal.RESTORABLE and pre is not None:
        if boot["mode"] == "safe":
            if boot["snapshot"] == pre:
                return True, pre, "journal"
            return False, None, "snapshot-mismatch"
        if boot["mode"] == "normal":
            return True, pre, "journal"           # unfinished-normal or failed checks
        return False, None, "older-snapshot-boot"
    if ph in journal.RESTORABLE and pre is None:
        if j.get("unprotected"):
            return False, None, "no-snapshot"
    if boot["mode"] == "safe" and boot["snapshot"] and (not ph or pre is None):
        return True, boot["snapshot"], "fallback"
    return False, None, "nothing-to-restore"


def fallback_ok(infos, n: int) -> bool:
    """N must be a pre snapshot of config root with kiri=update and the newest
    such snapshot without a post."""
    return snapper.newest_kiri_pre_without_post(infos) == n


def parse_get_default(text: str):
    m = re.search(r"ID\s+([0-9]+)", text or "")
    return int(m.group(1)) if m else None


def parse_subvol_id(show_text: str):
    m = re.search(r"Subvolume ID:\s+([0-9]+)", show_text or "")
    return int(m.group(1)) if m else None


def old_root_expired(name: str, now: _dt.datetime, days: int = KEEP_OLD_DAYS) -> bool:
    m = re.fullmatch(re.escape(OLD_PREFIX) + r"([0-9]{8})-([0-9]{6})", name)
    if not m:
        return False
    when = _dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    return now - when > _dt.timedelta(days=days)


# ---- top-level mount ---------------------------------------------------------------

def root_device() -> str:
    for target in (P.SNAPSHOTS, "/var/log", "/"):
        r = util.run(["findmnt", "-no", "SOURCE,FSTYPE", "--target", target], timeout=20)
        line = (r.stdout or "").strip().splitlines()
        if r.returncode == 0 and line:
            parts = line[0].split()
            if len(parts) == 2 and parts[1] == "btrfs":
                return re.sub(r"\[.*\]$", "", parts[0])
    raise KiriError("internal", {"reason": "no-btrfs-device"})


@contextlib.contextmanager
def top_mount():
    T = P.TOP
    os.makedirs(T, exist_ok=True)
    dev = root_device()
    r = util.run(["mount", "-o", "subvolid=5", dev, T], timeout=60)
    if r.returncode != 0:
        raise KiriError("internal", {"mount": r.stderr.strip()})
    try:
        yield T
    finally:
        util.run(["umount", T], timeout=120)


def _btrfs(*args, timeout=600):
    return util.run(["btrfs"] + list(args), timeout=timeout)


def _is_ro(path) -> bool:
    r = _btrfs("property", "get", "-ts", path, "ro", timeout=60)
    return r.returncode == 0 and r.stdout.strip() == "ro=true"


def _exists_subvol(path) -> bool:
    return _btrfs("subvolume", "show", path, timeout=60).returncode == 0


# ---- housekeeping --------------------------------------------------------------------

def cleanup_old_roots(T: str, now=None) -> list:
    now = now or _dt.datetime.now()
    gone = []
    for name in sorted(os.listdir(T)):
        if old_root_expired(name, now):
            r = _btrfs("subvolume", "delete", "-R", os.path.join(T, name), timeout=3600)
            if r.returncode == 0:
                gone.append(name)
            else:
                util.log("could not delete %s: %s" % (name, r.stderr.strip()))
    return gone


def delete_all_old_roots(T: str) -> list:
    gone = []
    for name in sorted(os.listdir(T)):
        if name.startswith(OLD_PREFIX):
            if _btrfs("subvolume", "delete", "-R", os.path.join(T, name),
                      timeout=3600).returncode == 0:
                gone.append(name)
    return gone


def rename_leftover_new(T: str) -> bool:
    new = os.path.join(T, "@kiri-new")
    if os.path.isdir(new):
        dst = os.path.join(T, OLD_PREFIX + _dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
        os.rename(new, dst)
        util.log("renamed leftover @kiri-new to %s" % os.path.basename(dst))
        return True
    return False


# ---- the restore ----------------------------------------------------------------------

def restore(n: int, mode: str, j: dict) -> dict:
    """mode 'repair' (kiri=update pre only) or 'undo' (pre or single)."""
    if not isinstance(n, int) or n <= 0:
        raise KiriError("restore-refused", {"reason": "bad-number"})
    with top_mount() as T:
        snapdir = os.path.join(T, "@snapshots", str(n))
        snap = os.path.join(snapdir, "snapshot")
        try:
            with open(os.path.join(snapdir, "info.xml"), encoding="utf-8") as f:
                info = snapper.parse_info_xml(f.read())
        except OSError:
            info = None
        if not info or info["number"] != n:
            raise KiriError("restore-refused", {"reason": "no-such-snapshot", "n": n})
        if mode == "repair" and (info["type"] != "pre" or
                                 info["userdata"].get("kiri") != "update"):
            raise KiriError("restore-refused", {"reason": "not-a-kiri-pre", "n": n})
        if mode == "undo" and info["type"] not in ("pre", "single"):
            raise KiriError("restore-refused", {"reason": "not-pre-or-single", "n": n})
        if not os.path.isdir(snap) or not _is_ro(snap):
            raise KiriError("restore-refused", {"reason": "snapshot-not-readonly", "n": n})

        new = os.path.join(T, "@kiri-new")
        if _exists_subvol(new):
            _btrfs("subvolume", "delete", "-R", new, timeout=3600)
        r = _btrfs("subvolume", "snapshot", snap, new, timeout=600)
        if r.returncode != 0:
            raise KiriError("internal", {"snapshot": r.stderr.strip()})
        for rel in ("var/lib/pacman/db.lck", "boot/grub/kiri-recovery.cfg",
                    "boot/grub/kiri-recovery.cfg.tmp"):
            util.remove(os.path.join(new, rel))
        for rel in ("var/lib/machines", "var/lib/portables"):
            try:
                os.rmdir(os.path.join(new, rel))   # only if empty (a nested-subvolume stub)
            except OSError:
                pass
        record = {"snapshot": n, "mode": mode, "restored": util.now_iso(),
                  "journal_id": j.get("id"), "snapshot_date": info.get("date")}
        util.atomic_write_json(os.path.join(new, "var/lib/kiri-update/restored.json"), record)
        _btrfs("filesystem", "sync", T)

        if _is_ro(new):
            raise KiriError("internal", {"reason": "kiri-new-is-readonly"})
        default = parse_get_default(_btrfs("subvolume", "get-default", T).stdout)

        testpause.point("restore-before-exch")
        r = util.run(["exch", os.path.join(T, "@"), new], timeout=60)
        if r.returncode != 0:
            raise KiriError("internal", {"exch": r.stderr.strip()})
        # The swap is only on disk after the next btrfs commit (up to 30 s):
        # a cut before it booted the old @ again with @kiri-new beside it and
        # the user had to repair a second time [K10, 2026-12-09].
        _btrfs("filesystem", "sync", T)
        util.log("restore: @ is now snapshot %d" % n)
        testpause.point("restore-after-exch")

        if default not in (None, 5):
            new_id = parse_subvol_id(_btrfs("subvolume", "show", os.path.join(T, "@")).stdout)
            if new_id:
                _btrfs("subvolume", "set-default", str(new_id), T)
        old = os.path.join(T, OLD_PREFIX + _dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
        os.rename(new, old)
        _btrfs("filesystem", "sync", T)
    fields = {"restored_snapshot": n, "restored_boot_id": util.boot_id()}
    if j.get("phase") in journal.IDLE or journal.allowed(j.get("phase"), "restored"):
        journal.transition(j, "restored", **fields)
    else:
        journal.write(dict(j, phase="restored", updated=util.now_iso(), **fields))
    return record
