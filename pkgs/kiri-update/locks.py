"""Locks (design §4 "Locks").

* /run/kiri-update/lock: our flock, held by every stage (not by mark-stale).
* $S/db.lck: only kiri-update uses $S. While we hold our flock, any $S/db.lck
  is stale by definition and is removed.
* /var/lib/pacman/db.lck: check and download read the real local DB and write
  the real package cache, so they create the real lock themselves (O_EXCL, fd
  kept, removed at the end and from the SIGINT handler).
* Stale real lock: no process has it open (scan /proc/*/fd) AND no process
  named "pacman" (any user, including alpm) is running. No mtime/btime rule:
  clocks on old PCs jump after boot.
"""

import fcntl
import glob
import os
import shutil
import time

from .codes import KiriError
from .paths import P
from . import util


LOCK_FD_ENV = "KIRI_UPDATE_LOCK_FD"


class OurLock:
    """flock on /run/kiri-update/lock for the life of the stage.

    install hands the SAME lock to the finish it execs (keep_across_exec), so
    no other stage (restore, autocheck) can run between pacman and finish.
    finish adopts it (adopt=True) after checking that the fd really is our
    lock file; otherwise it waits up to ``wait`` seconds for the lock."""

    current = None

    def __init__(self, adopt: bool = False, wait: float = 0):
        self.fd = None
        self.adopt = adopt
        self.wait = wait

    def _adopt(self):
        raw = os.environ.pop(LOCK_FD_ENV, "")
        if not raw.isdigit():
            return None
        fd = int(raw)
        try:
            st, want = os.fstat(fd), os.stat(P.LOCK)
            if (st.st_dev, st.st_ino) != (want.st_dev, want.st_ino):
                return None
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)    # ours already: succeeds
            os.set_inheritable(fd, False)
        except OSError:
            return None
        return fd

    def __enter__(self):
        os.makedirs(P.RUN_DIR, exist_ok=True)
        fd = self._adopt() if self.adopt else None
        if fd is None:
            fd = os.open(P.LOCK, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o644)
            deadline = time.monotonic() + self.wait
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        os.close(fd)
                        raise KiriError("locked")
                    time.sleep(0.5)
        self.fd = fd
        OurLock.current = self
        return self

    def keep_across_exec(self) -> None:
        """Let the lock survive os.execv (the fd number goes in the environment)."""
        if self.fd is None:
            raise KiriError("internal", {"reason": "lock-not-held"})
        os.set_inheritable(self.fd, True)
        os.environ[LOCK_FD_ENV] = str(self.fd)

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if OurLock.current is self:
            OurLock.current = None
        return False


def lock_held_by_anyone() -> bool:
    """True if some process holds our flock (used by kiri-hwdetect via the GUI)."""
    try:
        fd = os.open(P.LOCK, os.O_RDONLY | os.O_CLOEXEC)
    except FileNotFoundError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    finally:
        os.close(fd)


# ---- /proc scanning ---------------------------------------------------------

def _pids():
    for d in os.listdir(P.PROC):
        if d.isdigit():
            yield d


def holders(path: str):
    """PIDs that have ``path`` open (any fd)."""
    real = os.path.realpath(path)
    found = []
    for pid in _pids():
        fddir = os.path.join(P.PROC, pid, "fd")
        try:
            fds = os.listdir(fddir)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(os.path.join(fddir, fd))
            except OSError:
                continue
            if target == real or target == path:
                found.append(int(pid))
                break
    return found


def pacman_running() -> bool:
    """A process named pacman, owned by any user (the alpm download child too)."""
    for pid in _pids():
        try:
            with open(os.path.join(P.PROC, pid, "comm")) as f:
                if f.read().strip() == "pacman":
                    return True
        except OSError:
            continue
    return False


def real_lock_state() -> str:
    """'free', 'stale' or 'busy' for /var/lib/pacman/db.lck."""
    if not os.path.exists(P.PACMAN_LOCK):
        return "free"
    if holders(P.PACMAN_LOCK) or pacman_running():
        return "busy"
    return "stale"


def clear_real_lock_if_stale() -> None:
    st = real_lock_state()
    if st == "busy":
        raise KiriError("busy")
    if st == "stale":
        util.log("removing stale %s (no holder, no pacman running)" % P.PACMAN_LOCK)
        util.remove(P.PACMAN_LOCK)


def clear_staging_lock() -> None:
    if util.remove(P.S_LOCK):
        util.log("removed stale staging lock")


class RealDbLock:
    """Hold /var/lib/pacman/db.lck ourselves during check and download, so IT
    staff's pacman and kiri-hwdetect get pacman's normal "unable to lock
    database" while we read the real local DB and write the real cache."""

    def __init__(self):
        self.fd = None

    def acquire(self):
        clear_real_lock_if_stale()
        try:
            self.fd = os.open(P.PACMAN_LOCK, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
                              0o644)
        except FileExistsError:
            raise KiriError("busy")
        return self

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
            util.remove(P.PACMAN_LOCK)

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()
        return False


# ---- leftovers ----------------------------------------------------------------

def remove_download_dirs(*dirs) -> int:
    """Remove pacman's leftover download-XXXXXX dirs. Top-level *.part files in
    the cachedir are KEPT: after a SIGINT they are the resume state (§4.3 step 8)."""
    n = 0
    for d in dirs:
        for x in glob.glob(os.path.join(d, "download-*")):
            if os.path.isdir(x) and not os.path.islink(x):
                shutil.rmtree(x, ignore_errors=True)
                n += 1
    return n


def boot_cleanup() -> None:
    """At boot nothing can be running pacman yet: remove both locks and the
    download-* leftovers unconditionally (§4 "Locks")."""
    for f in (P.PACMAN_LOCK, P.S_LOCK):
        if util.remove(f):
            util.log("boot: removed %s" % f)
    n = remove_download_dirs(P.S_SYNC, P.PACMAN_SYNC, P.PKG_CACHE)
    if n:
        util.log("boot: removed %d leftover download dirs" % n)
