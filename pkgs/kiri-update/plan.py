"""Plan maths (design §4.1 step 6, §4.2). Pure functions, unit-tested."""

import fnmatch
import re

GIB = 1024 ** 3
DISK_MARGIN = int(1.5 * GIB)        # always
KERNEL_EXTRA = 1 * GIB              # initramfs + fallback when a kernel is updated

KEYRINGS = ("archlinux-keyring", "kiri-keyring")

# A restart is needed when the plan touches any of these (§4.2).
RESTART_PATTERNS = ("linux", "linux-lts*", "*-ucode", "linux-firmware*", "systemd*", "glibc",
                    "mesa", "nvidia*", "qt6-base", "kwin", "plasma-workspace", "dbus*")

# Kernel packages (they install /usr/lib/modules/<ver> and /boot/vmlinuz-<name>).
_KERNEL_RE = re.compile(r"linux(-lts|-zen|-hardened|-rt|-rt-lts)?")
# Packages whose update needs a fresh initramfs (finish checks its mtime, §4.5).
INITRAMFS_PATTERNS = ("linux", "linux-lts", "linux-zen", "linux-hardened", "linux-rt",
                      "linux-rt-lts", "mkinitcpio*", "linux-firmware*", "*-ucode", "systemd",
                      "nvidia*", "lvm2", "cryptsetup", "btrfs-progs")


def _match(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def keyrings_first(names):
    return [k for k in KEYRINGS if k in set(names)]


def restart_needed(names) -> bool:
    return any(_match(n, RESTART_PATTERNS) for n in names)


def is_kernel(name) -> bool:
    return bool(_KERNEL_RE.fullmatch(name))


def kernel_in_plan(names) -> bool:
    return any(is_kernel(n) for n in names)


def needs_initramfs(names) -> bool:
    return any(_match(n, INITRAMFS_PATTERNS) for n in names)


def download_bytes(pkgs) -> int:
    """Sum of %s: already-cached files count 0 (pacman prints 0 for them)."""
    return sum(int(p.get("size", 0)) for p in pkgs)


def disk_required(remaining_download: int, installed_total: int, kernel: bool) -> int:
    """A pre snapshot pins every old file, so upgrading frees nothing until the
    snapshot is deleted: what is left to download + the FULL installed size of
    every upgraded/new package (not the difference) + 1.5 GiB (+ 1 GiB with a
    kernel). Compression is never counted (§4.1 step 6)."""
    return int(remaining_download) + int(installed_total) + DISK_MARGIN + \
        (KERNEL_EXTRA if kernel else 0)


def disk_decision(free: int, required: int):
    return (free >= required), {"free": int(free), "required": int(required),
                                "missing": max(0, int(required) - int(free))}


def build(pkgs, installed_sizes, qu, removals, local=None):
    """Assemble the system part of plan.json from parsed pacman output.

    pkgs: parse_print() list; installed_sizes: {name: bytes};
    qu: parse_qu() {name: (old, new)}; removals: list of names."""
    local = local or {}
    names = [p["name"] for p in pkgs]
    entries = []
    for p in pkgs:
        e = dict(p)
        e["installed_size"] = int(installed_sizes.get(p["name"], 0))
        old = qu.get(p["name"], (local.get(p["name"]), None))[0]
        e["old_version"] = old
        e["new"] = old is None
        entries.append(e)
    return {
        "packages": entries,
        "count": len(entries),
        "download_bytes": download_bytes(pkgs),
        "installed_bytes": sum(e["installed_size"] for e in entries),
        "keyrings_first": keyrings_first(names),
        "restart_needed": restart_needed(names),
        "kernel_in_plan": kernel_in_plan(names),
        "removals": [r for r in removals if r not in names],
    }
