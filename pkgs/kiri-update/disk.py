"""Disk space, file system and kernel-file checks (design §4.1 steps 6-8)."""

import glob
import os
import re

from .paths import P
from . import util


def parse_btrfs_free(text: str):
    """"Free (estimated):  <bytes>  (min: ...)" from ``btrfs filesystem usage -b``."""
    m = re.search(r"Free \(estimated\):\s+([0-9]+)", text)
    return int(m.group(1)) if m else None


def free_bytes(path: str = "/") -> int:
    if fs_type(path) == "btrfs":
        r = util.run(["btrfs", "filesystem", "usage", "-b", path], timeout=60)
        v = parse_btrfs_free(r.stdout) if r.returncode == 0 else None
        if v is not None:
            return v
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize


def fs_type(path: str = "/") -> str:
    r = util.run(["findmnt", "-no", "FSTYPE", "--target", path], timeout=20)
    return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""


def protected() -> bool:
    """True when / is btrfs with a snapper "root" config (normal kiriOS installs)."""
    return fs_type("/") == "btrfs" and os.path.exists(P.root + "/etc/snapper/configs/root")


def btrfs_sync(path: str = "/") -> None:
    r = util.run(["btrfs", "filesystem", "sync", path], timeout=300)
    if r.returncode != 0:
        util.log("btrfs filesystem sync %s failed: %s" % (path, r.stderr.strip()))
        os.sync()


# ---- sparse kernels (GRUB 2.16 can't read a btrfs file that ends in a hole) ------------

def is_sparse(path: str) -> bool:
    st = os.stat(path)
    return st.st_blocks * 512 < st.st_size


def rewrite_nonsparse(path: str) -> None:
    """Rewrite with every block allocated (like cp --sparse=never) + rename."""
    d = os.path.dirname(path)
    tmp = os.path.join(d, ".%s.kiri-nonsparse" % os.path.basename(path))
    st = os.stat(path)
    with open(path, "rb") as inp, open(tmp, "wb") as out:
        while True:
            b = inp.read(1 << 20)
            if not b:
                break
            out.write(b)          # zeros are written as data: no holes
        out.flush()
        os.fsync(out.fileno())
    os.chmod(tmp, st.st_mode & 0o7777)
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.replace(tmp, path)
    util.fsync_dir(d)


def fix_sparse_kernels() -> list:
    fixed = []
    for k in sorted(glob.glob(os.path.join(P.BOOT, "vmlinuz-*"))):
        if os.path.isfile(k) and not os.path.islink(k) and is_sparse(k):
            util.log("rewriting sparse kernel %s" % k)
            rewrite_nonsparse(k)
            fixed.append(k)
    if fixed:
        btrfs_sync("/")
    return fixed


# ---- kernel version string in a bzImage ------------------------------------------

def kernel_version(path: str):
    """The version string the kernel image carries (x86 boot protocol: a 16-bit
    pointer at 0x20E to a string at pointer + 0x200)."""
    try:
        with open(path, "rb") as f:
            hdr = f.read(0x210)
            if len(hdr) < 0x210 or hdr[0x202:0x206] != b"HdrS":
                return None
            off = int.from_bytes(hdr[0x20E:0x210], "little") + 0x200
            f.seek(off)
            raw = f.read(256)
    except OSError:
        return None
    s = raw.split(b"\0", 1)[0].decode("ascii", "replace")
    return s.split(" ", 1)[0] if s else None
