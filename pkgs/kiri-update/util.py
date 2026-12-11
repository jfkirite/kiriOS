"""Small helpers shared by every stage.

* Every state write is tmp + fsync + rename + fsync of the directory (§4 "State").
* Every command runs with LC_ALL=C, a fixed PATH and an argument list (never a
  shell string), so output is parseable and nothing is interpreted twice.
"""

import datetime as _dt
import hashlib
import json
import os
import subprocess
import sys
import tempfile

from .paths import P

BASE_ENV = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/bin",
    "LC_ALL": "C",
    "LANG": "C",
    "HOME": "/root",
}

# Every pacman call that can download or change packages (-S, -U, -R): no
# progress bar, no colour.
PACMAN = ["pacman", "--noprogressbar", "--color", "never"]
# Query and database operations (-Q, -D, -T, -F): pacman 7.1 rejects
# --noprogressbar there ("error: invalid option '--noprogressbar'", exit 1, no
# stdout), which made finish's -Qu look empty and its -Dk fail [K0, 2026-12-09].
PACMAN_Q = ["pacman", "--color", "never"]


# ---- logging -----------------------------------------------------------------

def log(msg: str) -> None:
    """Log to stderr (the unit's journal, SyslogIdentifier=kiri-update) and to
    /var/log/kiri-update/kiri-update.log on @log (for "Details for IT support")."""
    line = "%s %s" % (now_iso(), msg)
    try:
        print(msg, file=sys.stderr, flush=True)
    except OSError:
        pass
    try:
        os.makedirs(P.LOG_DIR, exist_ok=True)
        with open(P.LOGFILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass   # a read-only overlay or full disk must not stop a stage


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def parse_iso(s):
    if not s:
        return None
    try:
        d = _dt.datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    return d


def month_key(when=None) -> str:
    when = when or _dt.datetime.now(_dt.timezone.utc)
    return when.strftime("%Y-%m")


# ---- atomic files --------------------------------------------------------------

def sync_fs(path: str) -> bool:
    """Make everything written to the file system that holds ``path`` durable
    (syncfs). pacman never fsyncs the sync DBs or the packages it downloads;
    on btrfs they only reach the disk at the next commit (up to 30 s). A
    power cut right after a check or download then lost the staged DBs and
    every downloaded package while plan.json (fsynced, on @) still described
    them [K1, 2026-12-09]."""
    try:
        return run(["sync", "-f", path], timeout=600).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def fsync_dir(path: str) -> None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write_bytes(path: str, data: bytes, mode: int = 0o644) -> None:
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", dir=d)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    fsync_dir(d)


def atomic_write_text(path: str, text: str, mode: int = 0o644) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), mode)


def atomic_write_json(path: str, obj, mode: int = 0o644) -> None:
    atomic_write_text(path, json.dumps(obj, indent=2, sort_keys=True) + "\n", mode)


def read_json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def touch_atomic(path: str) -> None:
    """Create/replace a marker file atomically (its content is the time)."""
    atomic_write_text(path, now_iso() + "\n")


def remove(path: str) -> bool:
    try:
        os.unlink(path)
        return True
    except FileNotFoundError:
        return False


def copy_preserve(src: str, dst: str, mode=None) -> None:
    """Copy keeping the mtime (pacman sends it as If-Modified-Since, §4.2), via
    tmp + fsync + rename."""
    d = os.path.dirname(dst)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(dst) + ".", dir=d)
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as inp:
            while True:
                b = inp.read(1 << 20)
                if not b:
                    break
                out.write(b)
            out.flush()
            os.fsync(out.fileno())
        st = os.stat(src)
        os.chmod(tmp, mode if mode is not None else (st.st_mode & 0o7777))
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    fsync_dir(d)


def sha256_file(path: str, follow_symlinks: bool = True) -> str:
    flags = os.O_RDONLY | (0 if follow_symlinks else os.O_NOFOLLOW)
    fd = os.open(path, flags)
    h = hashlib.sha256()
    with os.fdopen(fd, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def boot_id() -> str:
    """This boot's random id (changes on every boot), "" if unreadable."""
    try:
        with open(P.BOOT_ID, encoding="ascii") as f:
            v = f.read().strip()
    except (OSError, ValueError):
        return ""
    return v if len(v) <= 64 else ""


# ---- commands -------------------------------------------------------------------

def run(cmd, *, env=None, input=None, timeout=None, capture=True, cwd=None):
    """Run an argument list with LC_ALL=C. Returns CompletedProcess (text)."""
    e = dict(BASE_ENV)
    if env:
        e.update(env)
    return subprocess.run(
        cmd, env=e, input=input, timeout=timeout, cwd=cwd, text=True, errors="replace",
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def have(cmd: str) -> bool:
    for d in BASE_ENV["PATH"].split(":"):
        if os.access(os.path.join(d, cmd), os.X_OK):
            return True
    return False
