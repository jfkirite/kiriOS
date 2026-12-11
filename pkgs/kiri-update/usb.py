"""Update from a USB stick, and make an update stick (design §7).

Export (runs as the user; the cache and sync DBs are world-readable) writes
<stick>/kiriOS-updates/{sync/,pkg/,news/arch-news.xml,manifest.json}, the
manifest LAST. Import (pkexec kiri-update-admin usb-import DIR) validates the
path, checks the manifest, copies the stick's DBs into $S (kiri.db must verify
against kiri.db.sig), plans with the stick as a second cachedir, refuses if any
file is missing (never a partial upgrade), runs the news gate with the stick's
signed kiri.db as the authority (its arch-news.xml can only ADD holds), copies
the files into the cache and writes plan.json with download_bytes=0. The normal
install then runs with no network.

Trust: anything can write to a mounted stick, so only signed data decides. The
manifest hashes catch accidents (a stick pulled out early), not tampering.
"""

import datetime as _dt
import glob
import json
import os
import re
import shutil
import stat
import time

from .codes import KiriError
from .paths import P
from . import pacmanparse, util

DIRNAME = "kiriOS-updates"
DB_NAMES = ("core.db", "extra.db", "kiri.db", "kiri.db.sig")
# Every DB name a stick may carry; db_names() says which this PC needs.
ALL_DB_NAMES = ("core.db", "extra.db", "multilib.db", "kiri.db", "kiri.db.sig")


def db_names():
    """The sync DBs of the repos switched on in /etc/pacman.conf, in its order
    (+ kiri.db.sig). [multilib] and [kiri] are optional (test builds leave
    [kiri] off); unreadable conf -> the classic DB_NAMES."""
    try:
        with open(P.PACMAN_CONF, encoding="utf-8") as f:
            repos = pacmanparse.conf_repos(f.read())
    except OSError:
        return DB_NAMES
    if not repos:
        return DB_NAMES
    names = [r + ".db" for r in repos]
    if "kiri" in repos:
        names.append("kiri.db.sig")
    return tuple(names)
PKG_RE = re.compile(r"[A-Za-z0-9@._+-]+-[^-/]+-[^-/]+-(x86_64|any)\.pkg\.tar\.(zst|xz)(\.sig)?")


# ---- validation (pure / filesystem only) -------------------------------------------------

def valid_file_name(name: str) -> bool:
    return name in ALL_DB_NAMES or bool(PKG_RE.fullmatch(name))


# FAT32 and exFAT (the file systems of nearly every USB stick) refuse ":" in a
# file name, and Arch package files with an epoch have one ("mesa-1:26.3.1-3-
# x86_64.pkg.tar.zst"). On the stick, ":" is written as "%3A" (as in the
# mirrors' URLs); the import turns it back. Arch package names and versions
# never contain "%", so the mapping is exact. (VM test, 2026-12-09.)
def stick_name(name: str) -> str:
    return name.replace(":", "%3A")


def real_name(name: str) -> str:
    return name.replace("%3A", ":")


def validate_dir(path: str, caller: str) -> str:
    """The stick dir must be under /run/media/<caller>/ with no symlink in any
    component (checked with lstat), and end in kiriOS-updates."""
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", caller or ""):
        raise KiriError("invalid", {"reason": "caller"})
    if not isinstance(path, str) or not path.startswith("/") or "\0" in path:
        raise KiriError("invalid", {"reason": "path"})
    parts = [p for p in path.split("/") if p]
    if any(p in (".", "..") for p in parts):
        raise KiriError("invalid", {"reason": "dot-component"})
    base = P.MEDIA + "/" + caller
    real = P.root + path if P.root and not path.startswith(P.root) else path
    if not (real + "/").startswith(base + "/") or real.rstrip("/") == base:
        raise KiriError("invalid", {"reason": "not-under-run-media"})
    cur = ""
    for p in [x for x in real.split("/") if x]:
        cur += "/" + p
        try:
            st = os.lstat(cur)
        except OSError:
            raise KiriError("invalid", {"reason": "missing"})
        if stat.S_ISLNK(st.st_mode):
            raise KiriError("invalid", {"reason": "symlink"})
    if os.path.basename(real.rstrip("/")) != DIRNAME:
        real = os.path.join(real, DIRNAME)
        if not os.path.isdir(real) or os.path.islink(real):
            raise KiriError("usb-bad", {"reason": "no-kiriOS-updates"})
    return real.rstrip("/")


# ---- removable drives only (Phase 7 walkthrough) ----------------------------------------
#
# Plasma also automounts internal disks under /run/media/<user> (a Windows NTFS
# partition, a second hard disk), and those must never be offered as an "update
# stick". A drive counts as removable when UDisks2 would call it removable or
# USB: the kernel's "removable" flag (UDisks2 Drive.Removable / MediaRemovable,
# set for USB sticks and card readers), a USB connection anywhere in its sysfs
# path (UDisks2 ConnectionBus "usb", so USB hard disks count too), or an SD card
# in an mmc slot (type "SD"; built-in eMMC storage has type "MMC" and does not).
# The SATA "hotplug" flag is NOT used: many internal SATA ports report it.
# The window (as the user) and the root helper (usb-import) use the same check,
# read straight from /proc and /sys (no D-Bus, no subprocess).

def _unescape_mount(s: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def mount_of(path: str):
    """(MAJ:MIN, source) of the mount that holds path, from mountinfo, or None.
    The deepest mount point wins; of equal ones the last (it is on top)."""
    rel = path[len(P.root):] if P.root and path.startswith(P.root + "/") else path
    rel = "/" + rel.strip("/")
    best = None
    try:
        with open(P.MOUNTINFO, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    for ln in lines:
        left, sep, right = ln.partition(" - ")
        a, b = left.split(), right.split()
        if not sep or len(a) < 5 or len(b) < 2:
            continue
        mp = _unescape_mount(a[4])
        if rel == mp or rel.startswith(mp.rstrip("/") + "/"):
            if best is None or len(mp) >= len(best[0]):
                best = (mp, a[2], _unescape_mount(b[1]))
    return None if best is None else (best[1], best[2])


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(256).strip()
    except OSError:
        return ""


def _sys_dir(majmin: str, source: str):
    """The sysfs directory of a mount's block device, or None."""
    if re.fullmatch(r"[0-9]+:[0-9]+", majmin or ""):
        d = os.path.join(P.SYS_DEV_BLOCK, majmin)
        if os.path.exists(d):
            return d
    # btrfs and some others show an anonymous 0:N: use the source device's name.
    if source.startswith("/dev/"):
        name = os.path.basename(os.path.realpath(P.root + source))
        if re.fullmatch(r"[A-Za-z0-9._-]+", name):
            d = os.path.join(P.SYS_BLOCK, name)
            if os.path.exists(d):
                return d
    return None


def drive_is_removable(sysdir: str, depth: int = 0) -> bool:
    """A block device (partition or whole disk, by its sysfs directory) is on a
    removable drive. Encrypted or mapped devices: every device under it must be."""
    if depth > 4:
        return False
    real = os.path.realpath(sysdir)
    if os.path.exists(os.path.join(real, "partition")):
        real = os.path.dirname(real)
    try:
        slaves = sorted(os.listdir(os.path.join(real, "slaves")))
    except OSError:
        slaves = []
    if slaves:
        return all(drive_is_removable(os.path.join(P.SYS_BLOCK, s), depth + 1) for s in slaves)
    if _read(os.path.join(real, "removable")) == "1":
        return True
    if re.search(r"/usb[0-9]+/", real):
        return True
    return os.path.basename(real).startswith("mmcblk") and \
        _read(os.path.join(real, "device", "type")) == "SD"


def removable(path: str) -> bool:
    """The file system under path is on a USB drive or memory card (not an
    internal disk that the desktop happened to mount)."""
    m = mount_of(path)
    if m is None:
        return False
    d = _sys_dir(*m)
    return d is not None and drive_is_removable(d)


def _open_nofollow(path):
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb")


def _copy_nofollow(src: str, dst: str) -> None:
    """Stream a file off the stick (O_NOFOLLOW) via tmp + fsync + rename."""
    tmp = dst + ".kiri-usb"
    with _open_nofollow(src) as fi, open(tmp, "wb") as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
        fo.flush()
        os.fsync(fo.fileno())
    os.chmod(tmp, 0o644)
    os.replace(tmp, dst)


def copy_db_keep_mtime(src: str, dst: str, now_ns: int = None) -> None:
    """Copy a sync DB off the stick (O_NOFOLLOW) KEEPING its mtime: pacman
    sends the mtime as If-Modified-Since, so a DB with the import time as its
    mtime would get "304 not modified" online and stay stale for good
    (Verification results, pacman fact 1). A future mtime is clamped to now."""
    now_ns = time.time_ns() if now_ns is None else now_ns
    with _open_nofollow(src) as fi, open(dst, "wb") as fo:
        st = os.fstat(fi.fileno())
        shutil.copyfileobj(fi, fo, 1 << 20)
        fo.flush()
        os.fsync(fo.fileno())
    m = min(st.st_mtime_ns, now_ns)
    os.utime(dst, ns=(m, m))


def check_manifest(d: str):
    """Load and check manifest.json and every listed file's sha256."""
    try:
        with _open_nofollow(os.path.join(d, "manifest.json")) as f:
            m = json.loads(f.read(4 << 20).decode("utf-8"))
    except (OSError, ValueError):
        raise KiriError("usb-bad", {"reason": "manifest"})
    if not isinstance(m, dict) or m.get("format") != 1 or m.get("arch") != "x86_64":
        raise KiriError("usb-bad", {"reason": "manifest-format"})
    files = m.get("files")
    if not isinstance(files, dict) or not files:
        raise KiriError("usb-bad", {"reason": "manifest-files"})
    bad = []
    for rel, sha in files.items():
        sub, _, name = rel.partition("/")
        if sub not in ("sync", "pkg") or not valid_file_name(name) or \
                not re.fullmatch(r"[0-9a-f]{64}", str(sha)):
            raise KiriError("usb-bad", {"reason": "manifest-entry", "entry": rel[:100]})
        try:
            if util.sha256_file(os.path.join(d, sub, name), follow_symlinks=False) != sha:
                bad.append(rel)
        except OSError:
            bad.append(rel)
    if bad:
        raise KiriError("usb-bad", {"reason": "checksum", "files": bad[:20]})
    for db in db_names():
        if "sync/" + db not in files:
            raise KiriError("usb-bad", {"reason": "missing-db", "db": db})
    return m


def stick_not_older(stick_newest: int, local_newest: int) -> bool:
    return stick_newest >= local_newest


# ---- export (as the user) --------------------------------------------------------------

def _vercmp(a: str, b: str) -> int:
    try:
        import pyalpm
        return pyalpm.vercmp(a, b)
    except ImportError:                    # pragma: no cover (pyalpm is a dependency)
        return 0 if a == b else 1


def outdated_packages(local=None):
    """Installed packages that this PC's own sync DBs have in a newer version
    (what `pacman -Qu` lists), read straight from the files: the window runs
    the export as the user and never runs pacman itself."""
    local = pacmanparse.local_packages(P.PACMAN_LOCAL) if local is None else local
    seen = {}
    for db in [n for n in db_names() if n.endswith(".db")]:   # pacman.conf order: first wins
        f = os.path.join(P.PACMAN_SYNC, db)
        if not os.path.exists(f):
            continue
        try:
            for n, v, _bd in pacmanparse.db_entries(f):
                if n in local and n not in seen:
                    seen[n] = v
        except Exception as e:
            util.log("could not read %s: %s" % (db, e))
            raise KiriError("usb-bad", {"reason": "sync-db-unreadable", "db": db})
    return sorted(n for n, v in seen.items() if _vercmp(v, local[n]) > 0)


def export_files():
    """(package files to copy, sync DB files, bytes needed) for this PC."""
    if outdated_packages():
        raise KiriError("unfinished", {"reason": "update-this-computer-first"})
    local = pacmanparse.local_packages(P.PACMAN_LOCAL)
    want = []
    for f in glob.glob(os.path.join(P.PKG_CACHE, "*.pkg.tar.*")):
        name = os.path.basename(f)
        if name.endswith(".sig") or not PKG_RE.fullmatch(name):
            continue
        for n, v in local.items():
            if name.startswith("%s-%s-" % (n, v)):
                want.append(f)
                break
    dbs = [os.path.join(P.PACMAN_SYNC, n) for n in db_names()]
    need = sum(os.path.getsize(f) for f in want + dbs if os.path.exists(f)) + \
        sum(os.path.getsize(f + ".sig") for f in want if os.path.exists(f + ".sig"))
    return sorted(want), dbs, need


def export_size(stick_root: str) -> dict:
    """For "This needs 1.3 GB. The stick has 14 GB free." before copying."""
    want, _dbs, need = export_files()
    return {"bytes": need, "free": shutil.disk_usage(stick_root).free, "packages": len(want)}


def export(stick_root: str, news_file: str = None) -> dict:
    """Write kiriOS-updates/ on a mounted stick. Refuses if this PC isn't up to date."""
    want, dbs, need = export_files()
    free = shutil.disk_usage(stick_root).free
    if need > free:
        raise KiriError("disk", {"required": need, "free": free})
    out = os.path.join(stick_root, DIRNAME)
    util.remove(os.path.join(out, "manifest.json"))     # incomplete until the manifest is back
    files = {}
    for sub in ("sync", "pkg", "news"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    for f in dbs:
        if not os.path.exists(f):
            raise KiriError("usb-bad", {"reason": "missing-db", "db": os.path.basename(f)})
        shutil.copy2(f, os.path.join(out, "sync"))
        files["sync/" + os.path.basename(f)] = util.sha256_file(f)
    for f in want:
        for x in (f, f + ".sig"):
            if os.path.exists(x):
                name = stick_name(os.path.basename(x))
                shutil.copy2(x, os.path.join(out, "pkg", name))
                files["pkg/" + name] = util.sha256_file(x)
    if news_file and os.path.exists(news_file):
        shutil.copy2(news_file, os.path.join(out, "news", "arch-news.xml"))
    manifest = {"format": 1, "arch": "x86_64",
                "created": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
                "files": files}
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    return {"files": len(files), "bytes": need}


# ---- import (root, pkexec) ---------------------------------------------------------------

def import_(path: str, caller: str, cfg) -> dict:
    from . import check as checkmod, keyring, locks, news, preflight, state
    d = validate_dir(path, caller)
    if not removable(d):
        raise KiriError("invalid", {"reason": "not-removable"})
    m = check_manifest(d)
    local_newest = pacmanparse.db_newest_builddate(os.path.join(P.PACMAN_SYNC, "extra.db")) \
        if os.path.exists(os.path.join(P.PACMAN_SYNC, "extra.db")) else 0
    stick_newest = pacmanparse.db_newest_builddate(os.path.join(d, "sync", "extra.db"))
    if not stick_not_older(stick_newest, local_newest):
        raise KiriError("usb-older")
    preflight.not_on_snapshot("usb-import")
    with locks.RealDbLock():
        locks.clear_staging_lock()
        checkmod.ensure_staging()
        keyring.prepare()
        tmpdir = os.path.join(P.STAGING, "usb-incoming")
        shutil.rmtree(tmpdir, ignore_errors=True)
        os.makedirs(tmpdir)
        names = db_names()
        for n in names:
            copy_db_keep_mtime(os.path.join(d, "sync", n), os.path.join(tmpdir, n))
        if "kiri.db" in names:
            v = util.run(["pacman-key", "--gpgdir", P.S_GNUPG, "--verify",
                          os.path.join(tmpdir, "kiri.db.sig"), os.path.join(tmpdir, "kiri.db")],
                         timeout=120)
            keyring.kill_daemons()
            if v.returncode != 0:
                shutil.rmtree(tmpdir, ignore_errors=True)
                raise KiriError("usb-bad", {"reason": "kiri-db-signature"})
        for n in names:
            os.replace(os.path.join(tmpdir, n), os.path.join(P.S_SYNC, n))
        shutil.rmtree(tmpdir, ignore_errors=True)
        from . import lan
        G, _ = lan.write_runtime_conf(cfg, use_cache=False)
        incoming = os.path.join(P.STAGING, "usb-pkg")
        try:
            # The stick's package files are copied (no symlinks, sha256 checked on
            # the copy) into a root-only dir under their real names first: pacman
            # needs the real names (":" is "%3A" on the stick), and nothing on
            # the stick can change between this check and the install.
            copy_stick_packages(d, m, incoming)
            pkgs, blocked = checkmod.query_sup(G, [P.PKG_CACHE, incoming])
            missing = [p["name"] for p in (pkgs or []) if p["size"] > 0]
            if missing:
                raise KiriError("usb-missing-files", {"missing": missing[:50],
                                                      "count": len(missing)})
            stick_items = []
            try:
                with _open_nofollow(os.path.join(d, "news", "arch-news.xml")) as f:
                    stick_items = news.parse_feed(f.read(news.FEED_MAX_BYTES + 1))
            except (OSError, ValueError, Exception):
                stick_items = []
            plan, _b = checkmod.build_plan(G, cfg, online=False,
                                           cachedirs=[P.PKG_CACHE, incoming],
                                           stick_items=stick_items)
            copied = 0
            for p in pkgs or []:
                name = os.path.basename(p["url"])
                if p["url"].startswith("file://" + incoming + "/"):
                    for x in (name, name + ".sig"):
                        s = os.path.join(incoming, x)
                        if os.path.exists(s) and valid_file_name(x):
                            shutil.move(s, os.path.join(P.PKG_CACHE, x))
                            copied += 1
                elif not os.path.exists(os.path.join(P.PKG_CACHE, name)):
                    raise KiriError("usb-missing-files", {"missing": [p["name"]], "count": 1})
        finally:
            shutil.rmtree(incoming, ignore_errors=True)
        plan["download_bytes"] = 0
        plan["downloaded"] = True
        plan["usb"] = {"created": m.get("created"), "copied": copied}
        state.save_plan(plan)
        state.notify()
    return {"copied": copied, "count": plan["count"], "held": plan["hold"]["held"]}


def copy_stick_packages(d: str, manifest: dict, incoming: str) -> int:
    """Copy every package file the manifest lists from <d>/pkg into
    ``incoming`` (root-only), under its real name, refusing if the disk is too
    small or a copy's sha256 differs from the manifest. Returns the bytes copied."""
    from . import disk
    entries = []
    for rel, sha in manifest["files"].items():
        sub, _, name = rel.partition("/")
        if sub == "pkg" and valid_file_name(name):
            entries.append((name, sha))
    need = 0
    for name, _sha in entries:
        st = os.lstat(os.path.join(d, "pkg", name))
        if not stat.S_ISREG(st.st_mode):
            raise KiriError("usb-bad", {"reason": "not-a-file", "files": [name]})
        need += st.st_size
    free = disk.free_bytes(os.path.dirname(incoming))
    if need + (512 << 20) > free:
        raise KiriError("disk", {"required": need + (512 << 20), "free": free,
                                 "missing": need + (512 << 20) - free})
    shutil.rmtree(incoming, ignore_errors=True)
    os.makedirs(incoming, mode=0o700)
    bad = []
    for name, sha in entries:
        dst = os.path.join(incoming, real_name(name))
        _copy_nofollow(os.path.join(d, "pkg", name), dst)
        if util.sha256_file(dst, follow_symlinks=False) != sha:
            bad.append("pkg/" + name)
            util.remove(dst)
    if bad:
        raise KiriError("usb-bad", {"reason": "checksum", "files": bad[:20]})
    return need
