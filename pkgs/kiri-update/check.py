"""check (design §4.2). The system's pacman state is not changed.

    install -d -m 0755 $S/sync; ln -sfn /var/lib/pacman/local $S/local
    [first run] cp -p /var/lib/pacman/sync/*.db* $S/sync/     (kept mtimes are REQUIRED)
    pacman --config G --dbpath $S -Sy                          (conditional, ~15 KB if unchanged)
    pacman --config G --dbpath $S -Sup --print-format ...      (full plan incl. new deps)
    same with --debug                                          (removals)
    prepare-only pyalpm transaction on $S                      (conflicts)
    pacman --dbpath $S -Qu, -Si                                (old versions, installed sizes)
    kiri/kiri-update-policy from [kiri] only + remedies.json   (policy)
    news gate, Flatpak plan  ->  plan.json, notify

Never writes to /var/lib/pacman/sync. build_plan() is shared with the USB import.
"""

import glob
import os
import re
import shutil

from .codes import KiriError
from .paths import P
from . import (config as configmod, conflicts, keyring, lan, locks, net, news,
               pacmanparse, plan as planmod, policy as policymod, preflight, state, util)
from .util import PACMAN, PACMAN_Q


# ---- staging dbpath --------------------------------------------------------------------

def ensure_staging() -> None:
    """$S and $S/sync must be 0755 root: pacman 7.1 downloads as DownloadUser=alpm
    into a download-XXXX dir inside them [verified: 0700 fails]."""
    for d in (os.path.dirname(P.STAGING), P.STAGING, P.S_SYNC):
        os.makedirs(d, exist_ok=True)
        os.chmod(d, 0o755)
    if not (os.path.islink(P.S_LOCAL) and os.readlink(P.S_LOCAL) == P.PACMAN_LOCAL):
        tmp = P.S_LOCAL + ".tmp"
        util.remove(tmp)
        os.symlink(P.PACMAN_LOCAL, tmp)
        os.replace(tmp, P.S_LOCAL)
    # First run: seed with mtimes kept, so unchanged DBs are not fetched again.
    for f in glob.glob(os.path.join(P.PACMAN_SYNC, "*.db")) + \
            glob.glob(os.path.join(P.PACMAN_SYNC, "*.db.sig")):
        dst = os.path.join(P.S_SYNC, os.path.basename(f))
        if not os.path.exists(dst):
            util.copy_preserve(f, dst, 0o644)
    if os.geteuid() == 0 and not P.root:
        r = util.run(["runuser", "-u", "alpm", "--", "test", "-x", P.S_SYNC], timeout=30)
        if r.returncode != 0:
            raise KiriError("internal", {"reason": "staging-not-searchable-by-alpm"})


def db_fingerprint() -> dict:
    out = {}
    for f in sorted(glob.glob(os.path.join(P.S_SYNC, "*.db")) +
                    glob.glob(os.path.join(P.S_SYNC, "*.db.sig"))):
        out[os.path.basename(f)] = (util.sha256_file(f), os.path.getsize(f))
    return out


def changed_bytes(before: dict, after: dict) -> int:
    return sum(size for name, (sha, size) in after.items()
               if before.get(name, (None, 0))[0] != sha)


def sync_dbs(G: str) -> int:
    """pacman -Sy against $S. Returns the bytes of changed DB files."""
    before = db_fingerprint()
    r = util.run(PACMAN + ["--config", G, "--dbpath", P.STAGING, "--gpgdir", P.S_GNUPG,
                           "--logfile", "/dev/null", "-Sy"], timeout=1800)
    util.sync_fs(P.S_SYNC)        # durable before plan.json records their sha256
    after = db_fingerprint()
    used = changed_bytes(before, after)
    if r.returncode != 0:
        raise KiriError("repo-error", {"stderr": r.stderr.strip()[-1500:], "bytes": used})
    return used


# ---- plan ----------------------------------------------------------------------------

def _sup(G, cachedirs=(), debug=False):
    cmd = PACMAN + ["--config", G, "--dbpath", P.STAGING]
    for c in cachedirs:
        cmd += ["--cachedir", c]
    cmd += ["-Sup", "--print-format", pacmanparse.PRINT_FORMAT]
    if debug:
        cmd.append("--debug")
    return util.run(cmd, timeout=900)


def query_sup(G, cachedirs=()):
    r = _sup(G, cachedirs)
    if r.returncode != 0:
        err = r.stderr.strip()
        if "satisfy" in err or "conflict" in err or "dependenc" in err:
            return None, {"code": "needs-maintainer", "stderr": err[-1500:]}
        raise KiriError("repo-error", {"stderr": err[-1500:]})
    return pacmanparse.parse_print(r.stdout), None


def installed_sizes(G, pkgs) -> dict:
    out = {}
    targets = ["%s/%s" % (p["repo"], p["name"]) for p in pkgs]
    for i in range(0, len(targets), 200):
        r = util.run(PACMAN + ["--config", G, "--dbpath", P.STAGING, "-Si"] + targets[i:i + 200],
                     timeout=600)
        for b in pacmanparse.parse_info(r.stdout):
            try:
                out[b.get("Name")] = pacmanparse.parse_size(b.get("Installed Size", ""))
            except ValueError:
                pass
    return out


def arch_repos(G):
    """The Arch repos switched on in G ([multilib] only if configured)."""
    try:
        with open(G, encoding="utf-8") as f:
            repos = pacmanparse.conf_repos(f.read())
    except OSError:
        repos = []
    return [r for r in repos if r != "kiri"] or ["core", "extra"]


def read_policy(G):
    """(policy, warnings) from kiri/kiri-update-policy in the staged [kiri] DB;
    falls back to the installed policy package if [kiri] can't be read."""
    r = util.run(PACMAN + ["--config", G, "--dbpath", P.STAGING, "-Si",
                           "kiri/" + policymod.POLICY_PKG], timeout=120)
    pol, warnings = policymod.parse_policy_info(r.stdout)
    sl = util.run(PACMAN + ["--config", G, "--dbpath", P.STAGING, "-Sl"] + arch_repos(G),
                  timeout=300)
    for repo, name in policymod.forged_names(pacmanparse.parse_sl(sl.stdout)):
        warnings.append({"code": "forged-name", "repo": repo, "name": name})
        util.log("WARNING: a package list contains a kiriOS name it should not have: %s/%s"
                 % (repo, name))
    if pol is None:
        q = util.run(PACMAN_Q + ["-Qi", policymod.POLICY_PKG], timeout=60)
        pol = policymod.parse_local_policy(q.stdout)
        if pol is not None:
            warnings.append({"code": "policy-from-installed-package"})
    return pol, warnings


def policy_package_expected():
    """(file name, sha256) of kiri-update-policy from the staged kiri.db, which
    is signed ([kiri] Sync, or the USB import's pacman-key --verify)."""
    try:
        d = pacmanparse.db_desc(os.path.join(P.S_SYNC, "kiri.db"), policymod.POLICY_PKG)
    except Exception as e:
        util.log("kiri.db unreadable: %s" % e)
        return None, None
    if not d:
        return None, None
    fn = (d.get("FILENAME") or [""])[0]
    sha = (d.get("SHA256SUM") or [""])[0].lower()
    if not re.fullmatch(r"[A-Za-z0-9@._+-]+\.pkg\.tar\.(zst|xz|gz)", fn) or \
            not re.fullmatch(r"[0-9a-f]{64}", sha):
        return None, None
    return fn, sha


def _verified_copy(path, want_sha, tmpdir):
    """Copy ``path`` (no symlinks) to a root-only file and check its sha256 on
    the COPY, so a file on a stick can't change between the check and the use."""
    os.makedirs(tmpdir, mode=0o700, exist_ok=True)
    dst = os.path.join(tmpdir, "policy.pkg")
    util.remove(dst)
    src_fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(src_fd, "rb") as fi, \
            os.fdopen(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    if util.sha256_file(dst, follow_symlinks=False) != want_sha:
        util.remove(dst)
        return None
    return dst


def read_remedies(G, cachedirs=(), online=True):
    """Download the policy package itself (a few KB, signature-checked against
    kiri.db with the staging keyring) and read remedies.json with bsdtar
    without installing it. Returns (remedies, errors, bytes).

    Whatever the source (cache or a USB stick), the file is used only if its
    sha256 equals %SHA256SUM% in the signed kiri.db: remedies can clear a hold
    and make root run pacman -Rdd/--overwrite, so they must never come from an
    unverified file."""
    used = 0
    if online:
        r = util.run(PACMAN + ["--config", G, "--dbpath", P.STAGING, "--gpgdir", P.S_GNUPG,
                               "-Sw", "--noconfirm", "--logfile", "/dev/null",
                               "kiri/" + policymod.POLICY_PKG], timeout=600)
        if r.returncode != 0:
            return [], ["policy-download-failed"], 0
    want_name, want_sha = policy_package_expected()
    if not want_name:
        return [], ["policy-not-in-kiri-db"], 0
    cmd = PACMAN + ["--config", G, "--dbpath", P.STAGING]
    for c in cachedirs:
        cmd += ["--cachedir", c]
    r = util.run(cmd + ["-Sp", "--print-format", "%s|%l", "kiri/" + policymod.POLICY_PKG],
                 timeout=120)
    line = (r.stdout.strip().splitlines() or [""])[-1]
    size, _, loc = line.partition("|")
    if not loc.startswith("file://"):
        return [], ["policy-not-cached"], 0
    path = loc[len("file://"):]
    if os.path.basename(path) != want_name:
        return [], ["policy-file-mismatch"], 0
    tmpdir = os.path.join(P.RUN_DIR, "policy-check")
    try:
        copy = _verified_copy(path, want_sha, tmpdir)
    except OSError as e:
        util.log("policy package unreadable: %s" % e)
        return [], ["policy-not-cached"], 0
    if copy is None:
        util.log("WARNING: %s does not match the signed kiri.db; remedies ignored" % path)
        return [], ["policy-checksum"], 0
    try:
        used = os.path.getsize(copy) if online else 0
        x = util.run(["bsdtar", "-xOf", copy, P.POLICY_REMEDIES], timeout=60)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if x.returncode != 0:
        return [], [], used           # no remedies file: nothing to apply
    rem, errors = policymod.load_remedies_text(x.stdout)
    return rem, errors, used


def staged_newest_builddate() -> int:
    newest = 0
    for name in ("core.db", "extra.db"):
        f = os.path.join(P.S_SYNC, name)
        if os.path.exists(f):
            try:
                newest = max(newest, pacmanparse.db_newest_builddate(f))
            except Exception as e:
                util.log("could not read %s: %s" % (name, e))
    return newest


def build_plan(G, cfg, online=True, cachedirs=(), stick_items=(), extra_news_bytes=0):
    """Compute plan.json from the staged DBs. Returns (plan, bytes used)."""
    used = 0
    pkgs, blocked = query_sup(G, cachedirs)
    pkgs = pkgs or []
    dbg = _sup(G, cachedirs, debug=True)
    removals = pacmanparse.parse_removals(dbg.stdout + "\n" + dbg.stderr)
    qu = pacmanparse.parse_qu(util.run(PACMAN_Q + ["--config", G, "--dbpath", P.STAGING, "-Qu"],
                                       timeout=300).stdout)
    local = pacmanparse.local_packages(P.PACMAN_LOCAL)
    sizes = installed_sizes(G, pkgs) if pkgs else {}
    system = planmod.build(pkgs, sizes, qu, removals, local)

    conflict = {"status": "ok"}
    if pkgs and blocked is None:
        conflict = conflicts.prepare_only(P.STAGING, G)

    pol, warnings = read_policy(G)
    remedies = []                       # news never holds (2026-12-10): no remedies

    cache = news.load_cache()
    if online:
        cache, fb = news.fetch(cfg.get("news.feed"), cache)
        used += fb
        news.save_cache(cache)
    names = [p["name"] for p in pkgs]
    gate = news.gate(pol, news.cached_items(cache), cache.get("gap_oldest"),
                     staged_newest_builddate(), remedies, names, local.keys(), stick_items)
    if not pkgs:                        # nothing to install: a hold changes nothing
        gate = dict(gate, held=False, nothing_to_install=True)

    if blocked is None and conflict["status"] == "blocking" and not any(
            op["op"] in ("overwrite", "remove-then-install")
            for r in gate["remedies"] for op in r["ops"]):
        blocked = {"code": "needs-maintainer", "conflict": conflict}

    flat = None
    if online and cfg.getbool("flatpak.include_in_updates"):
        from . import apps
        flat = apps.plan_system()

    plan = dict(system)
    plan.update({
        "created": util.now_iso(),
        "db": {k: v[0] for k, v in db_fingerprint().items()},
        "hold": gate,
        "policy": pol,
        "blocked": blocked,
        "conflict_check": conflict.get("status"),
        "warnings": warnings,
        "flatpak": flat,
        "downloaded": system["download_bytes"] == 0,
        "source": "online" if online else "usb",
    })
    return plan, used


# ---- the stage ----------------------------------------------------------------------------

def run(instance=None, auto=False) -> dict:
    cfg = configmod.load()
    preflight.not_on_snapshot("check")
    with locks.RealDbLock():
        preflight.clock()
        if auto:
            snap = net.snapshot()
            ok, why = auto_allowed(cfg, snap)
            if not ok:
                raise KiriError("metered" if why == "metered" else "offline", {"why": why})
        else:
            snap = preflight.network(instance)
        locks.clear_staging_lock()
        ensure_staging()
        G, laninfo = lan.write_runtime_conf(cfg)
        keyring.prepare()
        used = 0
        try:
            used += sync_dbs(G)
            plan, b = build_plan(G, cfg, online=True)
            used += b
        except KiriError as e:
            state.add_data_use((e.detail or {}).get("bytes", 0) if isinstance(e.detail, dict)
                               else 0)
            raise
        finally:
            keyring.kill_daemons()
        plan["lan"] = laninfo
        plan["connection"] = {"uuid": snap.get("uuid"), "cost": snap.get("cost")}
        state.add_data_use(used)
        state.update(last_check=util.now_iso())
        changed = state.save_plan(plan)
        if changed:
            state.notify()
        return {"download_bytes": plan["download_bytes"], "count": plan["count"],
                "held": plan["hold"]["held"], "blocked": bool(plan["blocked"]),
                "check_bytes": used, "changed": changed}


def auto_allowed(cfg, snap, now=None):
    import datetime as _dt
    now = now or _dt.datetime.now(_dt.timezone.utc)
    last = util.parse_iso(state.load().get("last_check"))
    # An office cache answering does not count; only a pinned cache whose TXT
    # says uplink=unlimited, in mode=auto (§5).
    uplink = False
    if cfg.get("lan.mode") == "auto" and cfg.get("lan.pinned") and snap["cost"] == "unknown":
        host, _port, info = lan.find_cache(cfg)
        uplink = bool(host) and info.get("uplink_unlimited", False)
    return net.autocheck_decision(cfg.get("check.schedule"), last, now, snap["connectivity"],
                                  snap["cost"], snap["nm_metered"],
                                  cfg.getbool("check.assume_unmetered_when_unsure"), uplink)
