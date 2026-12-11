"""The graphics driver page (design §5.5), pure helpers.

kiri-hwdetect --json runs as the user (20 s timeout). The download size comes
from `pacman -Sp --print-format '%s %f' -- <missing>` as the user against the
local sync databases [verified 2026-12-09: no root needed, works while
another process holds db.lck, lists dependencies, cached files print size 0,
no sync DB -> "target not found", exit 1]. The install itself is
`pkexec /usr/bin/kiri-hwdetect --install [--allow-metered]`.
"""

import json
import os
import re

from .paths import P

GB = 1000 ** 3

# PCI vendor ids of virtual machine display adapters (Phase 7 walkthrough: the page
# said "Other graphics device (vendor 1af4, model 1050)" in a VM). 1af4 Red Hat
# virtio, 1234 QEMU/Bochs standard VGA, 15ad VMware, 80ee VirtualBox, 1b36 QEMU
# (QXL), 1414 Microsoft (Hyper-V).
VM_VENDORS = frozenset(("1af4", "1234", "15ad", "80ee", "1b36", "1414"))
_HEX4 = re.compile(r"[0-9a-f]{4}")

# kiri-hwdetect exit codes (its --help) and the metered refusal added in Phase 7 (Q4).
E_OK, E_USAGE, E_DATA, E_NOTROOT, E_PACMAN, E_CHANGE, E_METERED = 0, 1, 2, 3, 4, 10, 11


def parse_json(rc, text):
    """(state, info). state: 'ok' | 'change' | 'error'."""
    if rc != 0:
        return "error", {"rc": rc, "text": text}
    try:
        d = json.loads(text)
    except (TypeError, ValueError):
        return "error", {"rc": rc, "text": text}
    if not isinstance(d, dict) or not isinstance(d.get("gpus"), list):
        return "error", {"rc": rc, "text": text}
    info = {
        "gpus": [_gpu(g) for g in d["gpus"] if isinstance(g, dict)],
        "driver": d.get("driver") if isinstance(d.get("driver"), str) else "none",
        "hybrid": bool(d.get("hybrid")),
        "missing": [p for p in d.get("missing") or [] if isinstance(p, str)],
        "missing_optional": [p for p in d.get("missing_optional") or [] if isinstance(p, str)],
        "remove": [p for p in d.get("remove") or [] if isinstance(p, str)],
    }
    change = bool(d.get("change_needed")) or bool(info["missing"] or info["remove"])
    return ("change" if change else "ok"), info


def _gpu(g):
    """One GPU from kiri-hwdetect --json, cleaned: slot, vendor, device, kind, description."""
    out = {k: str(g.get(k) or "")[:200] for k in ("slot", "vendor", "device", "kind",
                                                   "description")}
    for k in ("vendor", "device"):
        out[k] = out[k].lower().removeprefix("0x")
        if not _HEX4.fullmatch(out[k]):
            out[k] = ""
    return out


def is_vm(gpu):
    return gpu.get("vendor") in VM_VENDORS


def plain_kind(gpu):
    """'vm' (a virtual machine display) or 'other' (another maker; never needs an
    extra driver) for kiri-hwdetect's kind "other"; else 'known' (Intel, AMD,
    NVIDIA, or a kind this version doesn't know: kiri-hwdetect's own words)."""
    if gpu.get("kind") != "other":
        return "known"
    return "vm" if is_vm(gpu) else "other"


def vendor_name(vendor, path=None):
    """The maker's name for a PCI vendor id from hwdata's pci.ids, or None."""
    vendor = (vendor or "").lower()
    if not _HEX4.fullmatch(vendor):
        return None
    try:
        with open(path or P.PCI_IDS, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line[:1] in ("\t", "#") or not line.strip():
                    continue
                if line.startswith("C "):              # the device classes come after the vendors
                    break
                if line[:4].lower() == vendor and line[4:6] == "  ":
                    name = line[6:].strip()
                    return name[:80] or None
    except OSError:
        pass
    return None


def it_details(info):
    """What IT support needs: slot, PCI ids, kind and kiri-hwdetect's description."""
    lines = []
    for g in info.get("gpus") or []:
        lines.append("%s  %s:%s  %s  %s" % (g.get("slot") or "?", g.get("vendor") or "?",
                                            g.get("device") or "?", g.get("kind") or "?",
                                            g.get("description") or ""))
    lines.append("driver: %s%s" % (info.get("driver") or "none",
                                   " (hybrid)" if info.get("hybrid") else ""))
    return "\n".join(lines)


def installed_tools():
    """[(desktop id, name)] of the graphics settings apps that are installed
    (launch.GPU_TOOLS whose .desktop file exists)."""
    from .launch import GPU_TOOLS
    return [(i, n) for i, n in GPU_TOOLS
            if os.path.exists(os.path.join(P.APPLICATIONS, i + ".desktop"))]


def to_download(info):
    return list(info.get("missing") or []) + list(info.get("missing_optional") or [])


def parse_sizes(rc, text):
    """Total download in bytes from pacman -Sp '%s %f', or None (no sync DB,
    unknown package: the user must install updates first)."""
    if rc != 0:
        return None
    total = 0
    seen = False
    for line in (text or "").splitlines():
        f = line.split(" ", 1)
        if not f or not f[0].isdigit():
            continue
        total += int(f[0])
        seen = True
    return total if seen else None


def disk_needed(download):
    """Free space on / before the install: the packages twice (cache + unpacked)
    plus room for a DKMS build and the safety copy's changes."""
    return 2 * int(download) + GB


def install_outcome(rc):
    """kiri-hwdetect --install (through pkexec) exit code -> outcome."""
    if rc == E_OK:
        return "done"
    if rc in (126, 127):
        return "cancelled"
    if rc == E_METERED:
        return "metered"
    if rc == E_PACMAN:
        return "failed"
    if rc in (E_NOTROOT, E_USAGE, E_DATA):
        return "internal"
    return "failed"


def check_outcome(rc):
    """kiri-hwdetect --check exit code -> 'ok' | 'change' | 'error'."""
    return {E_OK: "ok", E_CHANGE: "change"}.get(rc, "error")
