"""install (design §4.4). No network; runs under systemd-inhibit (the helper
re-executes itself under it before taking the lock, so the inhibitor also covers
finish and its DKMS builds).

Journal ordering (each write fsynced BEFORE the step it describes):

    preflight (power, disk, sparse kernels); news gate again; -Sup sum must be 0
    take /var/lib/pacman/db.lck ourselves (O_EXCL) and keep it until the moment
    pacman starts, so no other pacman or kiri-hwdetect runs on the new sync DBs
    with the old local DB; between pacman steps it is taken again
    grub.cfg contains the 09_kiri_recovery snippet (else grub-mkconfig)
    systemctl stop grub-btrfsd
    journal: snapshotting
    N = snapper create --type pre ... kiri-id=<id>
    journal: armed, pre=N
    [grub-btrfs.cfg exists] /etc/grub.d/41_snapshots-btrfs     (submenu lists N)
    *.db(.sig) -> sync.bak.tmp (fsync each) -> rename to sync.bak (never partial)
    staged DBs -> /var/lib/pacman/sync (tmp + rename each, mtimes kept)
    write /boot/grub/kiri-recovery.cfg for N (tmp, fsync, grub-script-check, rename)
    btrfs filesystem sync /
    journal: installing, pacman_log_offset          (the last step before pacman)
    SNAP_PAC_SKIP=y pacman -S --needed --noconfirm <keyrings_first>
    [remedies]  pacman -Rdd --noconfirm <pkg>        (remove-then-install)
    SNAP_PAC_SKIP=y pacman -Su --noconfirm [--overwrite <remedy globs>]
    journal: installed, pacman_rc
    exec helper finish <id>                         (fresh Python + fresh helper;
                                                     our flock is handed over)

Unprotected (no btrfs/snapper, @unprotected instance only): no snapshot and no
recovery entry; the journal starts at "installing". If it stops half-way it
can only go forward: the next unprotected install retries (journal
.unprotected_retry), with nothing to install it just runs finish's checks.

"installed" with pacman_rc 0 in this boot (finish failed to start or crashed):
install runs finish again instead of refusing.
"""

import os
import shutil
import subprocess

from .codes import KiriError
from .paths import P
from . import (check as checkmod, config as configmod, disk, download, grubrecovery, journal,
               lan, locks, news, pacmanparse, preflight, snapper, state, testpause, util)
from .util import PACMAN

INHIBIT_WHAT = ("shutdown:sleep:idle:handle-power-key:handle-suspend-key:"
                "handle-hibernate-key:handle-lid-switch")


def inhibit_argv(helper_argv, why: str):
    return ["systemd-inhibit", "--what=" + INHIBIT_WHAT, "--mode=block", "--who=kiriOS",
            "--why=" + why] + list(helper_argv)


# ---- sync DB backup / staged DBs ------------------------------------------------------

def _db_files(d):
    """The sync DB files install replaces (*.db, *.db.sig). The *.files DBs are
    never touched by install, so they are neither backed up nor put back."""
    try:
        return sorted(f for f in os.listdir(d)
                      if (f.endswith(".db") or f.endswith(".db.sig"))
                      and os.path.isfile(os.path.join(d, f)))
    except OSError:
        return []


def _sync_bak_tmp() -> str:
    return P.SYNC_BAK + ".tmp"


def backup_sync() -> None:
    """sync.bak is complete or absent, never partial: it is built in
    sync.bak.tmp (every file fsynced), then renamed into place."""
    tmp = _sync_bak_tmp()
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp, mode=0o755)
    for f in _db_files(P.PACMAN_SYNC):
        util.copy_preserve(os.path.join(P.PACMAN_SYNC, f), os.path.join(tmp, f))
    util.fsync_dir(tmp)
    if os.path.isdir(P.SYNC_BAK):
        shutil.rmtree(P.SYNC_BAK)
    os.rename(tmp, P.SYNC_BAK)
    util.fsync_dir(P.STATE_DIR)


def drop_sync_bak() -> None:
    for d in (_sync_bak_tmp(), P.SYNC_BAK):
        if os.path.isdir(d):
            shutil.rmtree(d)
    util.fsync_dir(P.STATE_DIR)


def restore_sync_bak() -> bool:
    """Put the pre-update sync DBs back (pacman never started, or a repair).
    Only a complete sync.bak is used; a leftover sync.bak.tmp (power cut while
    it was written, so the live DBs were not replaced yet) is just removed."""
    tmp = _sync_bak_tmp()
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
        util.fsync_dir(P.STATE_DIR)
    if not os.path.isdir(P.SYNC_BAK):
        return False
    keep = set(_db_files(P.SYNC_BAK))
    for f in keep:
        util.copy_preserve(os.path.join(P.SYNC_BAK, f), os.path.join(P.PACMAN_SYNC, f))
    for f in _db_files(P.PACMAN_SYNC):
        if f not in keep:
            util.remove(os.path.join(P.PACMAN_SYNC, f))
    util.fsync_dir(P.PACMAN_SYNC)
    shutil.rmtree(P.SYNC_BAK)
    util.fsync_dir(P.STATE_DIR)
    util.log("sync databases put back from sync.bak")
    return True


def install_staged_dbs() -> None:
    for f in os.listdir(P.S_SYNC):
        if f.endswith(".db") or f.endswith(".db.sig"):
            util.copy_preserve(os.path.join(P.S_SYNC, f), os.path.join(P.PACMAN_SYNC, f), 0o644)


# ---- "nothing changed" --------------------------------------------------------------

def nothing_changed_decision(log_text: str, local_now: dict, local_snapshot) -> bool:
    """Pure: pacman failed with nothing changed only if pacman.log shows no
    "transaction started" after our offset AND the local DB matches snapshot N's
    (names and versions). Without a snapshot only the log decides."""
    if pacmanparse.transaction_started(log_text):
        return False
    if local_snapshot is None:
        return True
    return local_now == local_snapshot


def nothing_changed(j) -> bool:
    log_text = pacmanparse.pacman_log_since(P.PACMAN_LOG, int(j.get("pacman_log_offset", 0)))
    snap_local = None
    if j.get("pre"):
        snap_local = pacmanparse.local_packages(
            os.path.join(P.SNAPSHOTS, str(j["pre"]), "snapshot", "var/lib/pacman/local"))
    return nothing_changed_decision(log_text, pacmanparse.local_packages(P.PACMAN_LOCAL),
                                    snap_local)


def grub_btrfsd(action: str) -> None:
    util.run(["systemctl", action, "grub-btrfsd.service"], timeout=120)


def abort_cleanup(j, reason) -> dict:
    """pacman provably did not change anything: undo our own steps."""
    restore_sync_bak()
    if grubrecovery.remove():
        disk.btrfs_sync("/")
    if j.get("pre"):
        snapper.delete(j["pre"])
    grub_btrfsd("start")
    return journal.transition(j, "aborted", reasons=[reason])


# ---- pacman ---------------------------------------------------------------------

def pacman_argv(args):
    return ["stdbuf", "-oL"] + PACMAN + list(args)


def step_kind(args) -> str:
    """What one pacman step does, for the progress shown (pure): the keyrings_first
    `-S` step ("keyrings"), a remedy's `-Rdd` ("remove") or the upgrade itself."""
    return {"-S": "keyrings", "-Rdd": "remove"}.get(args[0], "upgrade")


def _pacman(args, total_hint=0):
    """Run pacman (no network: everything is in the cache), stream progress.

    Only the upgrade step reports "install" n of m. The keyrings and remedy
    steps report "prepare" (Plasma run 2026-12-09: the keyring step showed
    "Installing 1 of 1 update" before the real count)."""
    env = dict(util.BASE_ENV, SNAP_PAC_SKIP="y")
    # stdbuf -oL: into a pipe pacman's stdout is block-buffered (4 KB), so the
    # "upgrading x..." lines (and the progress shown) lagged ~100 packages
    # behind [K11, 2026-12-09].
    proc = subprocess.Popen(pacman_argv(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", env=env)
    tail = []
    counter = pacmanparse.ProgressCounter(total_hint)
    kind = step_kind(args)
    if kind != "upgrade":
        util.atomic_write_json(P.PROGRESS, {"stage": "prepare", "step": kind,
                                            "updated": util.now_iso()}, 0o644)
    for line in proc.stdout:
        tail = (tail + [line.rstrip()])[-200:]
        pr = counter.feed(line)
        if kind != "upgrade":
            continue                          # stays "prepare" until the upgrade step
        if pr:
            util.atomic_write_json(P.PROGRESS, {"stage": "install", "n": pr[0], "of": pr[1],
                                                "action": pr[2], "package": pr[3],
                                                "updated": util.now_iso()}, 0o644)
        elif pacmanparse.hooks_line(line):
            util.atomic_write_json(P.PROGRESS, {"stage": "hooks", "updated": util.now_iso()},
                                   0o644)
    rc = proc.wait()
    util.log("pacman %s -> %d" % (" ".join(args[:3]), rc))
    return rc, "\n".join(tail)


def remedy_args(remedies):
    """(remove-first list, extra -Su args, restart forced)."""
    remove, overwrite, restart = [], [], False
    for r in remedies:
        for op in r["ops"]:
            if op["op"] == "overwrite":
                overwrite += op["globs"]
            elif op["op"] == "remove-then-install":
                remove.append(op["remove"])
            elif op["op"] == "restart-needed":
                restart = True
    extra = []
    if overwrite:
        extra = ["--overwrite", ",".join(sorted(set(overwrite)))]
    return remove, extra, restart


def pacman_steps(plan):
    """The pacman runs of one install, in order (pure)."""
    steps = []
    keyrings = plan.get("keyrings_first") or []
    if keyrings:
        steps.append(["-S", "--needed", "--noconfirm"] + list(keyrings))
    remove, extra, _restart = remedy_args((plan.get("hold") or {}).get("remedies") or [])
    if remove:
        steps.append(["-Rdd", "--noconfirm"] + remove)
    steps.append(["-Su", "--noconfirm"] + extra)
    return steps


def step_total(plan, args) -> int:
    """How many package lines one pacman step prints (for "n of m")."""
    keyrings = plan.get("keyrings_first") or []
    if args[0] == "-Su":
        return max(0, int(plan.get("count") or 0) - len(keyrings))
    return len([a for a in args[1:] if not a.startswith("-")])


def run_pacman(plan, real_lock=None, on_step=None):
    """Run the steps. ``real_lock`` (our hold on /var/lib/pacman/db.lck) is
    released immediately before each pacman starts (pacman takes the lock
    itself) and taken again between steps, so no other pacman or kiri-hwdetect
    can run between the staged DBs going live and our transaction."""
    steps = pacman_steps(plan)
    rc, out = 0, ""
    for i, args in enumerate(steps):
        if on_step is not None:
            on_step(i, args)
        if real_lock is not None:
            real_lock.release()
        rc, out = _pacman(args, total_hint=step_total(plan, args))
        if rc != 0:
            return rc, out
        if real_lock is not None and i < len(steps) - 1:
            try:
                real_lock.acquire()
            except KiriError as e:       # someone else got in; the next pacman will say so
                util.log("could not take the pacman lock between steps: %s" % e.code)
    return rc, out


# ---- the stage ---------------------------------------------------------------------

def verify_plan(cfg, plan, allow_empty=False):
    """allow_empty: an unprotected retry may have nothing left to install (the
    earlier pacman run got everything); then only finish's checks run."""
    if not plan:
        raise KiriError("no-plan")
    if state.plan_is_stale():
        raise KiriError("plan-changed", {"reason": "pacman-ran"})
    if not plan.get("count"):
        if allow_empty and not plan.get("blocked"):
            download.verify_plan_dbs(plan)
            return
        raise KiriError("no-plan", {"reason": "nothing-to-install"})
    if plan.get("blocked"):
        raise KiriError("needs-maintainer", plan["blocked"])
    download.verify_plan_dbs(plan)
    # News gate again, from the cached feed (no network here).
    cache = news.load_cache()
    names = [p["name"] for p in plan["packages"]]
    gate = news.gate(plan.get("policy"), news.cached_items(cache), cache.get("gap_oldest"),
                     checkmod.staged_newest_builddate(), (plan.get("hold") or {}).get("remedies")
                     or [], names, pacmanparse.local_packages(P.PACMAN_LOCAL).keys())
    if gate["held"]:
        raise KiriError("hold", {"reasons": gate["reasons"]})
    G, _ = lan.write_runtime_conf(cfg, use_cache=False)
    pkgs, blocked = checkmod.query_sup(G)
    if blocked or pkgs is None or not download.same_packages(plan["packages"], pkgs):
        raise KiriError("plan-changed", {"reason": "package-set"})
    left = sum(p["size"] for p in pkgs)
    if left:
        raise KiriError("not-downloaded", {"left": left})


def finish_pending(j, boot_id=None) -> bool:
    """pacman finished without error IN THIS BOOT but finish never completed (it
    failed to start, lost the lock, or crashed): the install unit runs finish
    again. After a reboot (power cut) pacman's writes may not have reached the
    disk, so that case stays "unfinished" and is repaired from the snapshot."""
    boot_id = util.boot_id() if boot_id is None else boot_id
    return j.get("phase") == "installed" and j.get("pacman_rc") == 0 and \
        bool(j.get("id")) and bool(boot_id) and j.get("boot_id") == boot_id


def exec_finish(j):
    """Fresh Python + fresh helper (Python or kiri-update may have been
    upgraded), keeping our flock across the exec so nothing (restore, the
    autocheck timer) can slip in between pacman and finish."""
    if locks.OurLock.current is not None:
        locks.OurLock.current.keep_across_exec()
    os.execv(P.HELPER, [P.HELPER, "finish", j["id"]])


def run(instance=None):
    cfg = configmod.load()
    preflight.not_on_snapshot("install")
    j = journal.load()
    if finish_pending(j):
        util.log("install: pacman already finished for %s; running finish again" % j["id"])
        exec_finish(j)
    retry = instance == "unprotected" and journal.unprotected_retry(j)
    if j.get("phase") not in journal.IDLE and not retry:
        raise KiriError("unfinished", {"phase": j.get("phase")})
    plan = state.load_plan()
    protected = disk.protected()
    if instance == "unprotected" and protected:
        raise KiriError("unprotected", {"reason": "system-has-snapshots"})
    if instance != "unprotected" and not protected:
        raise KiriError("unprotected", {"reason": "no-snapshots"})
    preflight.clock()
    verify_plan(cfg, plan, allow_empty=retry)
    preflight.power_rule(cfg, require_ac=not protected)
    preflight.disk_rule(0, plan.get("installed_bytes", 0), plan.get("kernel_in_plan"))
    real_lock = locks.RealDbLock()
    real_lock.acquire()                   # held until the moment pacman starts
    try:
        disk.fix_sparse_kernels()
        targets = [p["name"] for p in plan.get("packages", [])]
        if not protected:
            return _run_unprotected(targets, plan, real_lock)
        return _run_protected(targets, plan, real_lock)
    finally:
        real_lock.release()


def _run_unprotected(targets, plan, real_lock):
    j = journal.start(targets, unprotected=True,                # -> installing
                      pacman_log_offset=journal.pacman_log_offset())
    try:
        backup_sync()
        install_staged_dbs()
    except Exception as e:
        # pacman has not started: put the DBs back and close the journal.
        code = e.code if isinstance(e, KiriError) else "internal"
        restore_sync_bak()
        journal.transition(j, "aborted", reasons=[code])
        raise
    if not plan.get("count"):
        # Retry with nothing left to install: only finish's checks remain.
        j = journal.transition(j, "installed", pacman_rc=0)
        real_lock.release()
        exec_finish(j)
    return _pacman_and_finish(j, plan, real_lock)


def _run_protected(targets, plan, real_lock):
    if not grubrecovery.hooked():
        r = util.run(["grub-mkconfig", "-o", P.GRUB_CFG], timeout=900)
        if r.returncode != 0 or not grubrecovery.hooked():
            raise KiriError("recovery-entry-failed", {"reason": "grub-mkconfig"})
    with open(P.GRUB_CFG, encoding="utf-8", errors="replace") as f:
        grubrecovery.render(f.read(), 1)          # fail early, before any snapshot
    grub_btrfsd("stop")

    j = journal.start(targets, unprotected=False)                  # -> snapshotting
    testpause.point("snapshotting")
    try:
        n = snapper.create_pre(j["id"])
    except KiriError:
        grub_btrfsd("start")
        journal.transition(j, "aborted", reasons=["snapper"])
        raise
    j = journal.transition(j, "armed", pre=n)
    try:
        testpause.point("grub-btrfs")
        if os.path.exists(P.GRUB_BTRFS_CFG) and os.access(P.GRUB_BTRFS_SCRIPT, os.X_OK):
            util.run([P.GRUB_BTRFS_SCRIPT], timeout=900)
        backup_sync()
        install_staged_dbs()
        testpause.point("armed-dbs")
        grubrecovery.write(n)
        testpause.point("recovery-written")
        disk.btrfs_sync("/")
    except Exception as e:
        code = e.code if isinstance(e, KiriError) else "internal"
        abort_cleanup(j, code)
        raise
    j = journal.transition(j, "installing", pacman_log_offset=journal.pacman_log_offset())
    testpause.point("installing")
    return _pacman_and_finish(j, plan, real_lock)


def only_keyrings_before(kinds_before) -> bool:
    """Pure: every step before the failed one was the keyrings_first `-S` step
    (a `-Rdd` remedy step is a real change that needs the snapshot)."""
    return all(k == "-S" for k in kinds_before)


def failed_step_nothing_changed(log_text_since_step: str, local_now: dict,
                                local_before_step: dict) -> bool:
    """Pure: the failed pacman step itself changed nothing (no "transaction
    started" in pacman.log since it began, local DB as it was before it)."""
    return not pacmanparse.transaction_started(log_text_since_step) and \
        local_now == local_before_step


def _pacman_and_finish(j, plan, real_lock=None):
    # The keyrings_first step is its own transaction and always comes first, so
    # a later -Su that stops before changing anything (file conflicts are found
    # only at commit) used to count as "changed": pacman.log and the local DB
    # showed the new keyring [VM test remedy, 2026-12-09]. So each step's start
    # is remembered (in-process, like nothing_changed's log offset).
    steps = []

    def on_step(i, args):
        steps.append({"kind": args[0], "offset": journal.pacman_log_offset(),
                      "local": pacmanparse.local_packages(P.PACMAN_LOCAL)})

    rc, out = run_pacman(plan, real_lock, on_step)
    if real_lock is not None:
        real_lock.release()
    j = journal.transition(j, "installed", pacman_rc=rc)
    if rc != 0:
        if real_lock is not None:
            try:
                real_lock.acquire()          # keep others out while we clean up
            except KiriError:
                pass
        code = "needs-maintainer" if "conflict" in out.lower() else "pacman-failed"
        if nothing_changed(j):
            abort_cleanup(j, code)
            raise KiriError(code, {"output": out[-1500:], "changed": False})
        if len(steps) > 1 and only_keyrings_before([s["kind"] for s in steps[:-1]]):
            last = steps[-1]
            if failed_step_nothing_changed(
                    pacmanparse.pacman_log_since(P.PACMAN_LOG, last["offset"]),
                    pacmanparse.local_packages(P.PACMAN_LOCAL), last["local"]):
                # Only the keyrings changed: a newer keyring is safe on its own
                # (it depends only on pacman, §4.4) and is kept.
                util.log("pacman stopped before changing anything; only the keyrings were updated")
                abort_cleanup(j, code)
                raise KiriError(code, {"output": out[-1500:], "changed": False,
                                       "keyrings_updated": True})
        journal.transition(j, "failed-checks", reasons=["pacman-failed"])
        raise KiriError("pacman-failed", {"output": out[-1500:], "changed": True})
    testpause.point("after-pacman")
    util.remove(P.PROGRESS)
    exec_finish(j)
