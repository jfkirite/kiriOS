"""download (design §4.3). The user can stop it; nothing on @ changes.

1. recompute -Sup against $S (the cache may have grown); remove download-* dirs
2. staging keyring $S/gnupg (no-autostart, dirmngr killed before every -Sw);
   keyrings_first downloaded first and populated into $S/gnupg
3. pacman --config G --dbpath $S --gpgdir $S/gnupg -Sw --noconfirm <repo/name...>
   in batches of ~64 MB (each batch synced to disk; see BATCH_BYTES), up to 3
   tries 30 s apart; a file that fails its check is deleted by pacman and fetched
   again (from the mirror if it came from the office cache)
4. apps: FlatpakTransaction with no-deploy
5. progress = plan files in the cache + top-level *.part + the current run's
   download-* dir
6. every 5 s: primary connection changed to a metered/unknown one -> SIGINT
7. 404 -> stale
8. every stop is SIGINT to the whole cgroup/process group; pacman exits at once and
   leaves its download-* dir: this plan's finished and .part files are moved to
   the cachedir root first (salvage_download_dirs), and .part files resume (HTTP Range)
"""

import glob
import os
import signal
import stat
import subprocess
import threading
import time

from .codes import KiriError
from .paths import P
from . import (check as checkmod, config as configmod, keyring, lan, locks, net,
               pacmanparse, preflight, state, testpause, util)
from .util import PACMAN

TRIES = 3
RETRY_WAIT = 30
WATCH_EVERY = 5


class _Stop:
    def __init__(self):
        self.reason = None
        self.proc = None
        self.event = threading.Event()
        self.cancellables = []

    def request(self, reason):
        if self.reason is None:
            self.reason = reason
        self.event.set()
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGINT)    # parent AND the alpm download child
            except ProcessLookupError:
                pass
        for c in list(self.cancellables):        # a running Flatpak pull
            try:
                c.cancel()
            except Exception:
                pass

    def check(self):
        """Raise the stop reason before anything new starts."""
        if self.reason:
            raise KiriError(self.reason)

    def wait(self, seconds) -> None:
        """Sleep that a Stop or a connection change ends at once."""
        self.event.wait(seconds)
        self.check()


def _install_signal_handlers(stop: _Stop):
    # systemd sends KillSignal=SIGINT to every process in the cgroup, pacman
    # included; we only remember why we are stopping (and forward it in case a
    # signal reached us alone).
    def handler(signum, _frame):
        stop.request("stopped")
    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)


def classify_output(text: str) -> str:
    """What went wrong in a failed -Sw run (pure, unit-tested)."""
    t = text.lower()
    if "required key missing from keyring" in t or "unknown public key" in t or \
            "keyring is not writable" in t:
        return "keyring-too-old"
    if "404" in t and ("failed retrieving file" in t or "returned error" in t):
        return "stale"
    if "is corrupted" in t or "invalid or corrupted package" in t or \
            ("signature from" in t and "is invalid" in t):
        return "corrupt"
    return "network"


def plan_files(pkgs):
    return [os.path.basename(p["url"]) for p in pkgs if p.get("url")]


def progress_bytes(pkgs, run_dirs_before) -> int:
    """Bytes on disk of this plan: finished files + top-level .part files + the
    current run's download-* dir (older dirs are ignored)."""
    total = 0
    for p in pkgs:
        name = os.path.basename(p.get("url", ""))
        if not name:
            continue
        for cand in (os.path.join(P.PKG_CACHE, name), os.path.join(P.PKG_CACHE, name + ".part")):
            try:
                total += os.path.getsize(cand)
                break
            except OSError:
                pass
    for d in glob.glob(os.path.join(P.PKG_CACHE, "download-*")):
        if d in run_dirs_before:
            continue
        for f in glob.glob(os.path.join(d, "*")):
            try:
                total += os.path.getsize(f)
            except OSError:
                pass
    return total


def salvage_download_dirs(pkgs) -> int:
    """Before the download-XXXXXX dirs are removed: move this plan's files out.

    pacman 7.1 keeps a run's finished files (and the .part of the file it is on)
    in its download-XXXXXX dir and moves them only when the run ends normally.
    After a Stop (SIGINT) pacman exits at once and the dir stays; removing it
    threw away up to one batch and every .part file, so the next run fetched
    them again from the start [VM test download-stop, 2026-12-09]. Finished
    files and their .sig go to the cachedir root (the next -Sw and the install
    verify them again); a .part goes there too, so the next run resumes it
    (HTTP Range). Only regular files named after this plan are moved, never
    over an existing file. Returns the number of files moved."""
    wanted = set(plan_files(pkgs))
    moved = 0
    for d in glob.glob(os.path.join(P.PKG_CACHE, "download-*")):
        if os.path.islink(d) or not os.path.isdir(d):
            continue
        try:
            entries = os.listdir(d)
        except OSError:
            continue
        for f in entries:
            if f.endswith(".part"):
                base = f[:-len(".part")]
            elif f.endswith(".sig"):
                base = f[:-len(".sig")]
            else:
                base = f
            if base not in wanted:
                continue
            src, dst = os.path.join(d, f), os.path.join(P.PKG_CACHE, f)
            try:
                st = os.lstat(src)
                if not stat.S_ISREG(st.st_mode):
                    continue
                if f.endswith(".part"):
                    if os.path.lexists(os.path.join(P.PKG_CACHE, base)):
                        continue
                    try:
                        if os.lstat(dst).st_size >= st.st_size:
                            continue
                    except FileNotFoundError:
                        pass
                elif os.path.lexists(dst):
                    continue
                os.replace(src, dst)
                moved += 1
            except OSError:
                pass
    return moved


def _clean_download_dirs(pkgs) -> None:
    n = salvage_download_dirs(pkgs)
    if n:
        util.log("kept %d downloaded or partly downloaded file(s) from pacman's download dir" % n)
    locks.remove_download_dirs(P.PKG_CACHE, P.S_SYNC)


def connection_stop(
instance, start_uuid, snap) -> bool:
    """Pure (§5, §10): must a running download stop for this network state?

    Plain unit (the user never agreed to pay for data): stop as soon as the
    connection is not known to be unmetered, whatever its UUID (NM's Metered
    flag flipped, the user saved "metered", or the primary connection went away).
    @metered (the user chose to use this connection): stop only when the
    primary connection changed to another one that is not unmetered."""
    if instance != "metered":
        return snap.get("cost") != "unmetered"
    uuid = snap.get("uuid")
    return bool(start_uuid) and bool(uuid) and uuid != start_uuid and \
        snap.get("cost") != "unmetered"


def _check_connection(stop, instance, uuid):
    try:
        snap = net.snapshot()
    except Exception:
        return
    if connection_stop(instance, uuid, snap):
        util.log("connection is now %s (%s): pausing the download"
                 % (snap.get("name"), snap.get("cost")))
        stop.request("paused-connection-changed")


def _watch(stop, done_evt, instance, uuid, pkgs, total, base_done, dirs_before):
    while not done_evt.wait(WATCH_EVERY):
        try:
            util.atomic_write_json(P.PROGRESS, {
                "stage": "download", "total": total, "updated": util.now_iso(),
                "done": max(0, progress_bytes(pkgs, dirs_before) - base_done)}, 0o644)
        except OSError:
            pass
        _check_connection(stop, instance, uuid)


def _watch_apps(stop, done_evt, instance, uuid, wakeup_fd):
    """During a Flatpak pull the main thread is inside C code, so Python's
    SIGINT handler can't run until it returns. The signal still lands on the
    wakeup fd: this thread sees it and cancels the pull."""
    import select
    while not done_evt.is_set():
        try:
            ready, _w, _x = select.select([wakeup_fd], [], [], WATCH_EVERY)
        except (OSError, ValueError):
            ready = []
        if done_evt.is_set():
            return
        if ready:
            try:
                data = os.read(wakeup_fd, 64)
            except OSError:
                data = b""
            if any(b in (signal.SIGINT, signal.SIGTERM) for b in data):
                stop.request("stopped")
                return
        _check_connection(stop, instance, uuid)


def _run_pacman(cmd, stop, watch_args):
    """Run one pacman -Sw in its own process group; returns (rc, output)."""
    stop.check()                                   # never start a new pacman after a stop
    dirs_before = set(glob.glob(os.path.join(P.PKG_CACHE, "download-*")))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors="replace", env=dict(util.BASE_ENV), start_new_session=True)
    stop.proc = proc
    if stop.reason:                                # the stop came while pacman was starting
        stop.request(stop.reason)
    done_evt = threading.Event()
    t = threading.Thread(target=_watch, args=(stop, done_evt) + watch_args + (dirs_before,),
                         daemon=True)
    t.start()
    testpause.point("download")
    out = proc.stdout.read()
    rc = proc.wait()
    done_evt.set()
    stop.proc = None
    return rc, out


def _quarantine(names, since):
    """After "required key missing", pacman leaves unverified files in the cache.
    They are moved aside (hygiene; the real install re-verifies anyway) and moved
    back before the next try, so nothing is downloaded twice."""
    os.makedirs(P.QUARANTINE, exist_ok=True)
    for n in names:
        for f in (n, n + ".sig"):
            src = os.path.join(P.PKG_CACHE, f)
            try:
                if os.path.getmtime(src) >= since:
                    os.replace(src, os.path.join(P.QUARANTINE, f))
            except OSError:
                pass


def _unquarantine():
    for f in glob.glob(os.path.join(P.QUARANTINE, "*")):
        try:
            os.replace(f, os.path.join(P.PKG_CACHE, os.path.basename(f)))
        except OSError:
            pass


def verify_plan_dbs(plan) -> None:
    now = {k: v[0] for k, v in checkmod.db_fingerprint().items()}
    if plan.get("db") and now != plan["db"]:
        raise KiriError("plan-changed", {"reason": "staged-dbs-changed"})


def same_packages(plan_pkgs, pkgs) -> bool:
    return sorted((p["name"], p["version"]) for p in plan_pkgs) == \
        sorted((p["name"], p["version"]) for p in pkgs)


def _cached_paths(G, names):
    r = util.run(PACMAN + ["--config", G, "--dbpath", P.STAGING, "-Sp", "--print-format", "%l"]
                 + list(names), timeout=120)
    return [ln[len("file://"):] for ln in r.stdout.splitlines() if ln.startswith("file://")]


def _sw(G, args, stop, watch_args):
    keyring.kill_daemons()
    cmd = PACMAN + ["--config", G, "--dbpath", P.STAGING, "--gpgdir", P.S_GNUPG,
                    "--logfile", "/dev/null", "--noconfirm"] + args
    return _run_pacman(cmd, stop, watch_args)


# pacman 7.1 keeps every finished file of one -Sw run in its download-XXXXXX
# dir and moves them to the cache only when the whole run ends. After a power
# cut (or SIGTERM) the dir is left behind and boot removes it, so ONE -Suw for
# the whole plan lost everything: K1 cut a 2.15 GB download at 30 % (662 MB)
# and only 1.3 MB (the separate keyring run) survived [K1, 2026-12-09]. So the
# plan is fetched in batches of about this size; after each batch the files
# are in the cache root and synced, and a cut loses at most one batch.
BATCH_BYTES = 64 * 1024 * 1024


def batches(pkgs, limit=BATCH_BYTES):
    """Pure: the packages still to download ("repo/name"), in plan order,
    grouped so each group is about ``limit`` bytes (at least one package)."""
    out, cur, size = [], [], 0
    for p in pkgs:
        if not p.get("size"):
            continue
        if cur and size + p["size"] > limit:
            out.append(cur)
            cur, size = [], 0
        cur.append("%s/%s" % (p["repo"], p["name"]))
        size += p["size"]
    if cur:
        out.append(cur)
    return out


def _sw_batches(G, pkgs, stop, watch):
    """-Sw per batch; each finished batch is made durable before the next."""
    rc, out = 0, ""
    for b in batches(pkgs):
        stop.check()
        # -dd: a batch is not a complete transaction (poppler without the
        # poppler-glib that needs its version); -Sup already resolved the plan.
        rc, out = _sw(G, ["-Sw", "--nodeps", "--nodeps"] + b, stop, watch)
        util.sync_fs(P.PKG_CACHE)
        if rc != 0:
            break
    return rc, out


def _refresh_keys(stop) -> None:
    """"Keys out of date" (§4.3 step 3, §10): refresh the STAGING keyring over
    WKD once, on the connection this download was already allowed to use,
    then try again. The real keyring is never touched."""
    stop.check()
    util.log("keys out of date: refreshing the staging keyring (WKD), then trying again")
    ok = keyring.wkd_refresh()
    stop.check()
    if not ok:
        raise KiriError("keyring-too-old", {"reason": "wkd-refresh"})


def system_download(cfg, plan, snap, stop, instance=None) -> int:
    """Download the system part. Returns bytes downloaded."""
    G, _info = lan.write_runtime_conf(cfg)
    locks.remove_download_dirs(P.PKG_CACHE, P.S_SYNC)
    locks.clear_staging_lock()
    _unquarantine()
    pkgs, blocked = checkmod.query_sup(G)
    if blocked or pkgs is None or not same_packages(plan["packages"], pkgs):
        raise KiriError("plan-changed", {"reason": "package-set"})
    remaining = pacmanparse_sum(pkgs)
    preflight.disk_rule(remaining, plan.get("installed_bytes", 0), plan.get("kernel_in_plan"))
    keyring.prepare()
    used_before = remaining
    try:
        tries, corrupt_retry, keys_refreshed = 0, False, False
        while True:
            stop.check()
            names = plan_files(pkgs)
            watch = (instance, snap.get("uuid"), pkgs, remaining,
                     progress_bytes(pkgs, set(glob.glob(os.path.join(P.PKG_CACHE, "download-*")))))
            if plan.get("keyrings_first"):
                rc, out = _sw(G, ["-Sw", "--needed"] + list(plan["keyrings_first"]), stop, watch)
                stop.check()
                if rc != 0:
                    kind = classify_output(out)
                    if kind == "keyring-too-old" and not keys_refreshed:
                        keys_refreshed = True
                        _refresh_keys(stop)
                        continue
                    # The keyring files come through the office cache too: a damaged
                    # one gets the same fallback as the main batches (it raised
                    # download-failed here) [VM test lan-cache rogue, 2026-12-09].
                    if kind == "corrupt" and _info.get("cache") and not corrupt_retry:
                        util.log("download: office cache gave a damaged keyring file: %s"
                                 % out.strip()[-400:])
                        lan.mark_bad()
                        G, _info = lan.write_runtime_conf(cfg, use_cache=False)
                        corrupt_retry = True
                        continue
                    if kind == "network":
                        tries += 1
                        if tries < TRIES:
                            stop.wait(RETRY_WAIT)
                            _clean_download_dirs(pkgs)
                            continue
                    raise KiriError("keyring-too-old" if kind == "keyring-too-old"
                                    else "download-failed", {"output": out[-1500:]})
                keyring.extract_keyrings(_cached_paths(G, plan["keyrings_first"]))
                if not keyring.populate():
                    raise KiriError("keyring-too-old", {"reason": "populate"})
            stop.check()
            started = time.time()
            rc, out = _sw_batches(G, pkgs, stop, watch)
            stop.check()
            if rc == 0:
                break
            kind = classify_output(out)
            util.log("download try %d failed (%s): %s" % (tries + 1, kind, out.strip()[-800:]))
            if kind == "keyring-too-old":
                _quarantine(names, started)
                if not keys_refreshed:
                    keys_refreshed = True
                    _refresh_keys(stop)
                    _unquarantine()
                    continue
                raise KiriError("keyring-too-old", {"output": out[-1500:]})
            if kind == "stale":
                raise KiriError("stale", {"output": out[-1500:]})
            if kind == "corrupt" and _info.get("cache") and not corrupt_retry:
                lan.mark_bad()
                G, _info = lan.write_runtime_conf(cfg, use_cache=False)
                corrupt_retry = True
                continue
            tries += 1
            if tries >= TRIES:
                raise KiriError("download-failed", {"output": out[-1500:], "kind": kind})
            stop.wait(RETRY_WAIT)
            _clean_download_dirs(pkgs)
            pkgs, _b = checkmod.query_sup(G)
            pkgs = pkgs or []
    finally:
        keyring.kill_daemons()
        _clean_download_dirs(pkgs)
        # Also after a stop: what was downloaded must survive a power cut
        # before plan.json says "downloaded" (or the next run counts it).
        util.sync_fs(P.PKG_CACHE)
        try:
            after, _b = checkmod.query_sup(lan.write_runtime_conf(cfg, use_cache=False)[0])
            left = pacmanparse_sum(after or [])
        except KiriError:
            left = used_before
        state.add_data_use(max(0, used_before - left))
    if left:
        raise KiriError("download-failed", {"left": left})
    return max(0, used_before - left)


def _pull_apps(ops, stop, instance, uuid) -> None:
    """Flatpak pull with the same Stop and metered watch as the system part."""
    from . import apps as appsmod
    r, w = os.pipe()
    os.set_blocking(w, False)
    old_fd = signal.set_wakeup_fd(w)
    done_evt = threading.Event()
    t = threading.Thread(target=_watch_apps, args=(stop, done_evt, instance, uuid, r),
                         daemon=True)
    try:
        t.start()
        appsmod.pull(ops, stop)
    finally:
        done_evt.set()
        signal.set_wakeup_fd(old_fd)
        t.join(WATCH_EVERY + 1)
        os.close(r)
        os.close(w)
    stop.check()


def pacmanparse_sum(pkgs) -> int:
    return sum(p["size"] for p in pkgs)


def run(instance=None, system=True, apps=True) -> dict:
    cfg = configmod.load()
    preflight.not_on_snapshot("download")
    plan = state.load_plan()
    if not plan:
        raise KiriError("no-plan")
    if state.plan_is_stale():
        raise KiriError("plan-changed", {"reason": "pacman-ran"})
    stop = _Stop()
    _install_signal_handlers(stop)
    result = {"system_bytes": 0, "apps": None}
    want_system = system and plan.get("count", 0) > 0
    if want_system and plan["hold"]["held"]:
        raise KiriError("hold", {"reasons": plan["hold"]["reasons"]})
    if want_system and plan.get("blocked"):
        raise KiriError("needs-maintainer", plan["blocked"])
    with locks.RealDbLock():
        preflight.clock()
        snap = preflight.network(instance)
        verify_plan_dbs(plan)
        if want_system:
            result["system_bytes"] = system_download(cfg, plan, snap, stop, instance)
            plan["downloaded"] = True
            plan["downloaded_at"] = util.now_iso()
            state.save_plan(plan)
    if apps and cfg.getbool("flatpak.include_in_updates") and (plan.get("flatpak") or {}).get("ops"):
        stop.check()
        try:
            _pull_apps(plan["flatpak"]["ops"], stop, instance, snap.get("uuid"))
            plan["flatpak"]["pulled"] = util.now_iso()
            state.save_plan(plan)
            result["apps"] = "pulled"
        except KiriError as e:
            if stop.reason:
                raise KiriError(stop.reason)
            result["apps"] = e.code
    util.remove(P.PROGRESS)
    return result
