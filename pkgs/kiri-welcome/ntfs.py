"""Windows (NTFS) drives (design §8), pure helpers.

The window lists NTFS volumes from UDisks2 (busctl GetManagedObjects JSON),
mounts them with UDisks2's Mount() and checks /proc/self/mountinfo after a
successful mount: with ntfs-3g first (kiri-desktop-defaults'
mount_options.conf) a hibernated / Fast Startup volume mounts READ-ONLY with
no error at all [verified 2026-12-09].

A failed mount never says why through UDisks2 (ntfs3's "volume is dirty"
reaches it as a generic "wrong fs type, bad option, bad superblock..."), so
the read-only open is offered for ANY failure on an NTFS volume; the words
only choose the wording. Never: the force option, remove_hiberfile, ntfsfix.
"""

import json

BLOCK = "org.freedesktop.UDisks2.Block"
FS = "org.freedesktop.UDisks2.Filesystem"
DRIVE = "org.freedesktop.UDisks2.Drive"


def _v(props, key, default=None):
    v = (props or {}).get(key)
    if isinstance(v, dict) and "data" in v:
        return v["data"]
    return default if v is None else v


def _bytes_str(v):
    if isinstance(v, list):
        return bytes(b for b in v if isinstance(b, int) and 0 < b < 256).decode(
            "utf-8", "replace")
    return v if isinstance(v, str) else ""


def parse_objects(text):
    """busctl --json=short GetManagedObjects output -> {path: {iface: props}}."""
    try:
        obj = json.loads(text)
    except (TypeError, ValueError):
        return {}
    data = obj.get("data") if isinstance(obj, dict) else None
    if isinstance(data, list) and data:
        data = data[0]
    return data if isinstance(data, dict) else {}


def volumes(objects):
    """NTFS volumes a user may open: [{path, device, label, size, drive, mounts}]."""
    out = []
    for path, ifaces in sorted(objects.items()):
        if not isinstance(ifaces, dict):
            continue
        blk = ifaces.get(BLOCK)
        if not isinstance(blk, dict) or FS not in ifaces:
            continue
        if _v(blk, "IdType") != "ntfs" or _v(blk, "HintIgnore", False):
            continue
        mounts = [_bytes_str(m) for m in (_v(ifaces[FS], "MountPoints", []) or [])]
        mounts = [m for m in mounts if m]
        if "/" in mounts:
            continue                       # the running system: never offered
        drive_path = _v(blk, "Drive", "/")
        drv = (objects.get(drive_path) or {}).get(DRIVE) or {}
        name = " ".join(x for x in (_v(drv, "Vendor", ""), _v(drv, "Model", "")) if x).strip()
        out.append({"path": path, "device": _bytes_str(_v(blk, "Device", [])),
                    "label": _v(blk, "IdLabel", "") or "", "size": int(_v(blk, "Size", 0) or 0),
                    "drive": name, "removable": bool(_v(drv, "Removable", False)),
                    "mounts": mounts})
    return out


def parse_mount_reply(text):
    """busctl --json=short Mount() output -> the mount point, or None."""
    try:
        obj = json.loads(text)
    except (TypeError, ValueError):
        return None
    data = obj.get("data") if isinstance(obj, dict) else None
    if isinstance(data, list) and data and isinstance(data[0], str):
        return data[0]
    return None


def _unescape(s):
    # mountinfo escapes space, tab, newline and backslash as \ooo.
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 4 <= len(s) and s[i + 1:i + 4].isdigit():
            out.append(chr(int(s[i + 1:i + 4], 8)))
            i += 4
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def read_only(mountinfo_text, mount_point):
    """True / False if mount_point is mounted read-only / read-write, None if
    it isn't mounted (last matching line wins, like the kernel's view)."""
    state = None
    for line in (mountinfo_text or "").splitlines():
        f = line.split(" ")
        if len(f) < 6:
            continue
        if _unescape(f[4]) == mount_point:
            state = "ro" in f[5].split(",")
    return state


def state(vol, mountinfo_text):
    """'closed' | 'read-only' | 'open'."""
    if not vol.get("mounts"):
        return "closed"
    ro = read_only(mountinfo_text, vol["mounts"][0])
    return "read-only" if ro else "open"


def classify(error_text):
    """Only for the wording; every NTFS failure offers the read-only open."""
    t = (error_text or "").lower()
    if "hibernat" in t:
        return "hibernated"
    if "dirty" in t or "unclean" in t or "fast startup" in t:
        return "unclean"
    return "other"
