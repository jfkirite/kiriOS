"""Boot mode from /proc/cmdline (design §4.1 step 7, §4.7).

Not from findmnt: a snapshot boot runs on an overlay root, where FSROOT is "/".

  normal          rootflags subvol=@ (or no subvol at all)
  safe            subvol=@snapshots/N/snapshot and kiri.safe=1 (our recovery entry)
  older-snapshot  subvol=@snapshots/N/snapshot picked by hand from "kiriOS backups"
"""

import re

from .paths import P

_SNAP_RE = re.compile(r"/?@snapshots/([0-9]{1,6})/snapshot/?")


def parse(cmdline: str) -> dict:
    subvol = None
    safe = False
    for tok in cmdline.split():
        if tok == "kiri.safe=1":
            safe = True
        elif tok.startswith("rootflags="):
            for opt in tok[len("rootflags="):].split(","):
                if opt.startswith("subvol="):
                    subvol = opt[len("subvol="):]
    snap = None
    if subvol:
        m = _SNAP_RE.fullmatch(subvol)
        if m:
            snap = int(m.group(1))
    if snap is not None:
        mode = "safe" if safe else "older-snapshot"
    else:
        mode = "normal"
    return {"mode": mode, "subvol": subvol, "snapshot": snap, "safe": safe}


def current() -> dict:
    try:
        with open(P.CMDLINE, encoding="utf-8", errors="replace") as f:
            return parse(f.read())
    except OSError:
        return parse("")


def on_snapshot(info=None) -> bool:
    info = info or current()
    return info["snapshot"] is not None
