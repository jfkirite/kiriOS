"""boot (design §4.7): every boot, before the display manager. Never runs pacman.

1. Locks and leftovers (unconditional: nothing can be running pacman yet).
2. Boot mode from /proc/cmdline. On a snapshot boot: mask snapper-cleanup.timer
   and kiri-update-autocheck.timer for this boot; boot.json mode "safe" (with N)
   or "older-snapshot". Nothing else (writes to / are lost on the overlay).
3. Normal @, by journal phase:
     snapshotting   delete this journal's pre snapshots without post; aborted
     armed          pacman never started: sync.bak back, recovery file and N
                    deleted, aborted (the ONLY place boot deletes a recovery file)
     installing / installed / failed-checks
                    "unfinished-normal": recovery file and N are never removed
                    here; sync.bak is put back if it exists
                    (unprotected: sync.bak is dropped instead; no snapshot,
                    so the install is retried, never put back)
     installed + checks_ok, checks-passed
                    run the remaining pass steps (§4.5 5.2-5.6)
   Orphan tidy (any phase): kiri pre snapshots with no post that the journal
   does not reference; skipped while a recovery file exists or the journal is
   missing/unreadable (the safety copy's snapshot must survive).
4. restored.json in @ -> mode "restored" (shown once). If the journal still
   names that restore's update in a restorable phase (cut after the exch,
   before the journal write), it is moved to "restored" first.
A step that fails stops the later steps that depend on it (NEEDS_EARLIER_OK),
so "aborted" is never written over a half-done cleanup.
5. A leftover @kiri-new is renamed to @kiri-old-*.
"""

import os

from .codes import KiriError
from .paths import P
from . import (bootmode, disk, finish, grubrecovery, install, journal, locks, snapper,
               state, util)


UNFINISHED = ("installing", "installed", "failed-checks")

# Steps that may run only if every earlier step in the same boot succeeded.
# If, say, the recovery file can't be deleted (EROFS, EIO), the journal must
# NOT become "aborted": it stays in its phase, so the next boot (or a restore)
# tries again, and GRUB's default safety copy still has a journal to match.
NEEDS_EARLIER_OK = ("delete-recovery", "delete-pre", "journal-aborted", "complete-pass",
                    "tidy-orphans")


def actions_for(phase, mode, unprotected=False, checks_ok=False):
    """Pure decision table: phase x boot mode -> list of actions."""
    if mode != "normal":
        return ["mask-timers"]
    table = {
        "snapshotting": ["delete-journal-pre", "journal-aborted"],
        "armed": ["restore-sync-bak", "delete-recovery", "delete-pre", "journal-aborted"],
        "installing": ["restore-sync-bak", "unfinished-normal"],
        "installed": ["restore-sync-bak", "unfinished-normal"],
        "failed-checks": ["restore-sync-bak", "unfinished-normal"],
        "checks-passed": ["complete-pass"],
    }
    acts = table.get(phase, [])
    if phase == "installed" and checks_ok:
        # finish's checks passed and the recovery file was being removed:
        # complete the pass (cut between checks_ok and checks-passed).
        acts = ["complete-pass"]
    elif phase in UNFINISHED and unprotected:
        # No snapshot to go back to and pacman may have run: the old sync DBs
        # must not go back over a newer local DB. The unprotected install is
        # retried instead (journal.unprotected_retry).
        acts = ["drop-sync-bak", "unfinished-normal"]
    return acts + ["tidy-orphans", "rename-kiri-new", "restored-json"]


def run_actions(actions, do):
    """Run ``do(act)`` for each action; after a failure, skip every later
    action in NEEDS_EARLIER_OK. Returns [(action, "ok"|"failed"|"skipped")]."""
    out, failed = [], False
    for act in actions:
        if failed and act in NEEDS_EARLIER_OK:
            util.log("boot: %s skipped (an earlier step failed)" % act)
            out.append((act, "skipped"))
            continue
        try:
            do(act)
            out.append((act, "ok"))
        except KiriError as e:
            util.log("boot: %s failed: %s %s" % (act, e.code, e.detail))
            out.append((act, "failed"))
            failed = True
        except Exception as e:                # boot must never fail the system start
            util.log("boot: %s failed: %r" % (act, e))
            out.append((act, "failed"))
            failed = True
    return out


SNAPSHOT_BOOT_TIMERS = ("snapper-cleanup.timer", "kiri-update-autocheck.timer")


def mask_timers_argvs():
    """Stop first, then mask for this boot, then clear any failed state.
    `mask --runtime --now` on a timer that is already running masks it under
    the running timer: systemd then reports "Unit to trigger vanished" and the
    timer ends "failed (resources)", so the safety copy was "degraded"
    [K0/K3, 2026-12-09]."""
    t = list(SNAPSHOT_BOOT_TIMERS)
    return [["systemctl", "stop"] + t,
            ["systemctl", "mask", "--runtime"] + t,
            ["systemctl", "reset-failed"] + t]


def _mask_timers():
    for argv in mask_timers_argvs():
        util.run(argv, timeout=60)


def run() -> dict:
    locks.boot_cleanup()
    info = bootmode.current()
    j = journal.load()
    mode = info["mode"]
    out = {"mode": mode, "snapshot": info["snapshot"], "phase": j.get("phase"),
           "updated": util.now_iso()}
    if mode == "normal":
        rec = util.read_json(P.RESTORED, None)
        if isinstance(rec, dict):
            try:
                j = reconcile_restored(j, rec)
            except Exception as e:
                util.log("boot: could not mark the journal restored: %r" % e)
    box = {"j": j}

    def do(act):
        box["j"] = _do(act, box["j"], out)

    steps = run_actions(actions_for(j.get("phase"), mode, bool(j.get("unprotected")),
                                    bool(j.get("checks_ok"))), do)
    j = box["j"]
    if any(r == "failed" for _a, r in steps):
        out["failed_steps"] = [a for a, r in steps if r == "failed"]
    if mode == "safe" and j.get("pre") is not None and j.get("pre") != info["snapshot"]:
        out["warning"] = "snapshot-differs-from-journal"
    out["phase"] = j.get("phase")
    util.atomic_write_json(P.BOOT_JSON, out, 0o644)
    state.publish()
    return out


def _do(act, j, out):
    if act == "mask-timers":
        _mask_timers()
    elif act == "delete-journal-pre":
        nums = snapper.snapshots_of_journal_id(snapper.list_snapshots(), j.get("id"))
        if nums:
            snapper.delete(*nums)
    elif act == "journal-aborted":
        j = journal.transition(j, "aborted", reasons=["power-cut-before-pacman"])
    elif act == "restore-sync-bak":
        install.restore_sync_bak()
    elif act == "drop-sync-bak":
        install.drop_sync_bak()
    elif act == "delete-recovery":
        if grubrecovery.remove():
            disk.btrfs_sync("/")
    elif act == "delete-pre":
        if j.get("pre") is not None:
            snapper.delete(j["pre"])
    elif act == "unfinished-normal":
        out["mode"] = "unfinished-normal"
        state.notify()
    elif act == "complete-pass":
        j = finish.complete_pass(j)
    elif act == "tidy-orphans":
        if disk.protected():
            nums = snapper.orphans(snapper.list_snapshots(), j,
                                   grubrecovery.referenced_snapshot(), grubrecovery.present())
            if nums:
                util.log("boot: deleting orphan pre snapshots %s" % nums)
                snapper.delete(*nums)
    elif act == "rename-kiri-new":
        if disk.protected():
            from . import restore
            with restore.top_mount() as T:
                if os.path.isdir(os.path.join(T, "@kiri-new")):
                    restore.rename_leftover_new(T)
    elif act == "restored-json":
        rec = util.read_json(P.RESTORED, None)
        if rec is not None:
            out["mode"] = "restored"
            out["restored"] = rec
            os.replace(P.RESTORED, P.RESTORED_ACK)
            state.notify()
    return j


def reconcile_restored(j, rec):
    """A cut after the exch but before the journal write leaves the restored
    system with a journal that still says installing/installed/...: the
    restored.json inside the new @ proves the restore happened."""
    if rec.get("journal_id") and rec.get("journal_id") == j.get("id") and \
            j.get("phase") in journal.RESTORABLE:
        n = rec.get("snapshot")
        j = journal.transition(j, "restored", restored_snapshot=n,
                               reasons=["restore-finished-at-boot"])
    return j
