""""Find a faster download server" (design §1 table): about 1 MB, on demand only.

Arch's mirror status (one JSON file) gives the candidates in the region (NZ,
AU, SG); the 4 best by score are tested with their tiny `lastsync` file and one
`core.db` download each, and ordered by measured speed. Never `--sort rate`
(that downloads a database from every mirror). The result replaces
/etc/pacman.d/mirrorlist (the old file is kept as mirrorlist.kiri-bak); global
fallbacks from the previous list stay at the end.
"""

import json
import os
import re
import time
import urllib.request

from .codes import KiriError
from .paths import P
from . import util

STATUS_URL = "https://archlinux.org/mirrors/status/json/"
COUNTRIES = ("NZ", "AU", "SG")
TEST_COUNT = 4
MAX_LAG = 2 * 86400


def candidates(status: dict, countries=COUNTRIES):
    """Pure: https, active, 100 % complete mirrors in the region, best score first."""
    out = []
    for m in status.get("urls", []):
        url = m.get("url", "")
        if m.get("protocol") != "https" or not m.get("active", False):
            continue
        if (m.get("completion_pct") or 0) < 1.0 or m.get("country_code") not in countries:
            continue
        if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?/[A-Za-z0-9._~/-]*", url):
            continue
        score = m.get("score")
        out.append((score if isinstance(score, (int, float)) else 1e9, url.rstrip("/") + "/"))
    out.sort()
    return [u for _s, u in out]


def server_line(base: str) -> str:
    return "Server = %s$repo/os/$arch" % base


def fallbacks(mirrorlist_text: str, exclude):
    """Server lines from the current list that are not regional candidates."""
    ex = {e.rstrip("/") for e in exclude}
    out = []
    for line in mirrorlist_text.splitlines():
        m = re.fullmatch(r"\s*Server\s*=\s*(\S+)\s*", line)
        if m:
            base = m.group(1).replace("$repo/os/$arch", "").rstrip("/")
            if base not in ex and m.group(1) not in out:
                out.append(m.group(1))
    return out


def render(ordered, rest, fallback_servers) -> str:
    lines = ["##", "## kiriOS: Arch Linux mirrorlist, ranked by \"Find a faster download server\"",
             "## on %s. The previous list is in mirrorlist.kiri-bak." % util.now_iso(), "##", "",
             "## Fastest measured"]
    lines += [server_line(u) for u in ordered]
    if rest:
        lines += ["", "## Other mirrors in the region (by archlinux.org score)"]
        lines += [server_line(u) for u in rest]
    if fallback_servers:
        lines += ["", "## Fallbacks"]
        lines += ["Server = %s" % s for s in fallback_servers]
    return "\n".join(lines) + "\n"


def _get(url, limit, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "kiri-update"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit)


def measure(base: str):
    """(seconds for core.db, bytes) or None if the mirror is stale or broken."""
    try:
        last = int(_get(base + "lastsync", 64).strip() or b"0")
        if time.time() - last > MAX_LAG:
            return None
        t0 = time.monotonic()
        data = _get(base + "core/os/x86_64/core.db", 4 << 20, timeout=60)
        return time.monotonic() - t0, len(data)
    except Exception:
        return None


def rank() -> dict:
    try:
        status = json.loads(_get(STATUS_URL, 8 << 20, timeout=60))
    except Exception as e:
        raise KiriError("download-failed", {"reason": "mirror-status", "error": str(e)[:200]})
    cands = candidates(status)
    if not cands:
        raise KiriError("download-failed", {"reason": "no-candidates"})
    tested, used = [], 0
    for u in cands[:TEST_COUNT]:
        r = measure(u)
        if r:
            tested.append((r[0] / max(r[1], 1), u))
            used += r[1]
    if not tested:
        raise KiriError("download-failed", {"reason": "no-mirror-answered"})
    ordered = [u for _t, u in sorted(tested)]
    rest = [u for u in cands if u not in ordered]
    try:
        with open(P.MIRRORLIST, encoding="utf-8") as f:
            old = f.read()
    except OSError:
        old = ""
    text = render(ordered, rest, fallbacks(old, cands))
    if old:
        util.atomic_write_text(P.MIRRORLIST + ".kiri-bak", old, 0o644)
    util.atomic_write_text(P.MIRRORLIST, text, 0o644)
    from . import state
    state.add_data_use(used, "mirrors")
    return {"ordered": ordered, "tested_bytes": used}
