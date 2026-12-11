"""Shared helpers for the kiri-update unit tests (not installed).

RootTest rebases every path in kiri_update.paths.P into a fresh temp dir, so
stages that read and write files can be tested without touching the system.
"""

import os
import shutil
import tempfile
import unittest

from kiri_update.paths import P

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")


def fixture(name: str) -> str:
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


class RootTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kiri-update-test-")
        P.rebase(self.tmp)
        for d in (P.STATE_DIR, P.LOG_DIR, P.RUN_DIR, P.S_SYNC, P.PACMAN_SYNC, P.PACMAN_LOCAL,
                  P.PKG_CACHE, P.GRUB_DIR, os.path.dirname(P.CONF)):
            os.makedirs(d, exist_ok=True)

    def tearDown(self):
        P.rebase("")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, path, text="", mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path, mode)
        return path

    def add_local(self, name, version, builddate=1700000000):
        d = os.path.join(P.PACMAN_LOCAL, "%s-%s" % (name, version))
        self.write(os.path.join(d, "desc"),
                   "%%NAME%%\n%s\n\n%%VERSION%%\n%s\n\n%%BUILDDATE%%\n%d\n\n" %
                   (name, version, builddate))
        return d


# ---- fake drives for the USB pages (Phase 7: removable drives only) -----------------------

_DRIVE_PATHS = {
    # kind: (sysfs path of the whole disk under /sys/devices, removable flag, mmc type)
    "usb-stick": ("pci0000:00/0000:00:14.0/usb2/2-1/2-1:1.0/host6/target6:0:0/6:0:0:0/block",
                  "1", None),
    "usb-disk": ("pci0000:00/0000:00:14.0/usb2/2-2/2-2:1.0/host7/target7:0:0/7:0:0:0/block",
                 "0", None),
    "card-reader": ("pci0000:00/0000:00:1c.0/0000:02:00.0/host8/target8:0:0/8:0:0:0/block",
                    "1", None),
    "internal": ("pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block", "0", None),
    "sd": ("pci0000:00/0000:00:14.5/mmc_host/mmc0/mmc0:aaaa/block", "0", "SD"),
    "emmc": ("pci0000:00/0000:00:1a.0/mmc_host/mmc1/mmc1:0001/block", "0", "MMC"),
}
_drive_count = [0]


def _link(target, link):
    os.makedirs(os.path.dirname(link), exist_ok=True)
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(target, link)


def _fake_disk(kind):
    """Create a fake whole disk + partition 1 in sysfs; returns (partition name, MAJ:MIN)."""
    _drive_count[0] += 1
    n = _drive_count[0]
    where, rm, mmc = _DRIVE_PATHS[kind]
    if mmc:
        disk, part, majmin = "mmcblk%d" % n, "mmcblk%dp1" % n, "179:%d" % (8 * n + 1)
    else:
        disk = "sd" + "abcdefghijklmnopqrstuvwxyz"[n % 26] + ("" if n < 26 else str(n))
        part, majmin = disk + "1", "8:%d" % (16 * (n % 16) + 1)
    base = os.path.join(P.root, "sys/devices", where, disk)
    os.makedirs(os.path.join(base, part), exist_ok=True)
    with open(os.path.join(base, "removable"), "w") as f:
        f.write(rm + "\n")
    with open(os.path.join(base, part, "partition"), "w") as f:
        f.write("1\n")
    if mmc:
        os.makedirs(os.path.join(base, "device"), exist_ok=True)
        with open(os.path.join(base, "device", "type"), "w") as f:
            f.write(mmc + "\n")
    _link(base, os.path.join(P.SYS_BLOCK, disk))
    _link(os.path.join(base, part), os.path.join(P.SYS_BLOCK, part))
    _link(os.path.join(base, part), os.path.join(P.SYS_DEV_BLOCK, majmin))
    return part, majmin


def fake_drive(mountpoint, kind="usb-stick", btrfs=False, luks=False):
    """Mount (in the fake /proc/self/mountinfo and /sys) a drive of the given kind
    at mountpoint (a path under P.root). kind: usb-stick, usb-disk, card-reader,
    internal, sd, emmc. btrfs: the mount shows an anonymous 0:N device; luks: the
    file system is on dm-N whose slave is the partition. A mount point that is
    already in the fake mountinfo is left as it is."""
    mp = mountpoint[len(P.root):] if P.root else mountpoint
    mp = mp.replace("\\", "\\134").replace(" ", "\\040")
    try:
        with open(P.MOUNTINFO) as f:
            if any(ln.split()[4] == mp for ln in f if len(ln.split()) > 4):
                return mountpoint
    except OSError:
        pass
    part, majmin = _fake_disk(kind)
    source = "/dev/" + part
    if luks:
        dm = "dm-%d" % _drive_count[0]
        d = os.path.join(P.root, "sys/devices/virtual/block", dm)
        os.makedirs(os.path.join(d, "slaves"), exist_ok=True)
        _link(os.path.join(P.SYS_BLOCK, part), os.path.join(d, "slaves", part))
        with open(os.path.join(d, "removable"), "w") as f:
            f.write("0\n")
        _link(d, os.path.join(P.SYS_BLOCK, dm))
        majmin = "254:%d" % _drive_count[0]
        _link(d, os.path.join(P.SYS_DEV_BLOCK, majmin))
        source = "/dev/" + dm
    if btrfs:
        majmin = "0:%d" % (40 + _drive_count[0])
    os.makedirs(mountpoint, exist_ok=True)
    os.makedirs(os.path.dirname(P.MOUNTINFO), exist_ok=True)
    with open(P.MOUNTINFO, "a") as f:
        f.write("%d 30 %s / %s rw,nosuid,nodev,relatime shared:%d - %s %s rw\n"
                % (100 + _drive_count[0], majmin, mp, _drive_count[0],
                   "btrfs" if btrfs else "vfat", source))
    return mountpoint
