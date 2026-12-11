"""snapper wrappers and info.xml parsing (design §4.4, §4.5, §4.7, §8.3).

Our pairs: a "pre" snapshot before the install and a "post" after the checks,
both with userdata important=yes,kiri=update,kiri-id=<journal id>. snap-pac is
skipped for our own pacman runs (SNAP_PAC_SKIP=y).

On a safety boot (overlay root) `snapper -c root` doesn't work on "/", so the
restore checks use the snapshot's info.xml on a top-level mount instead.
"""

import json
import os
import re
import xml.etree.ElementTree as ET

from .codes import KiriError
from . import util

CONFIG = "root"


def _userdata(jid: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", jid or ""):
        raise KiriError("internal", {"bad-journal-id": jid})
    return "important=yes,kiri=update,kiri-id=%s" % jid


def create_pre(jid: str) -> int:
    r = util.run(["snapper", "-c", CONFIG, "create", "--type", "pre", "--print-number",
                  "--cleanup-algorithm", "number", "--description", "Before update",
                  "--userdata", _userdata(jid)], timeout=600)
    out = r.stdout.strip()
    if r.returncode != 0 or not out.isdigit():
        raise KiriError("internal", {"snapper": r.stderr.strip()[-500:]})
    return int(out)


def create_post(pre: int, jid: str) -> int:
    r = util.run(["snapper", "-c", CONFIG, "create", "--type", "post", "--pre-number", str(int(pre)),
                  "--print-number", "--cleanup-algorithm", "number",
                  "--description", "After update", "--userdata", _userdata(jid)], timeout=600)
    if r.returncode != 0:
        raise KiriError("internal", {"snapper": r.stderr.strip()[-500:]})
    out = r.stdout.strip()
    return int(out) if out.isdigit() else -1


def delete(*numbers) -> bool:
    nums = [str(int(n)) for n in numbers if n is not None]
    if not nums:
        return True
    r = util.run(["snapper", "-c", CONFIG, "delete"] + nums, timeout=900)
    if r.returncode != 0:
        util.log("snapper delete %s failed: %s" % (" ".join(nums), r.stderr.strip()))
    return r.returncode == 0


def parse_list_json(text: str):
    """``snapper --jsonout -c root list`` -> [{number, type, pre, userdata, date}]."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    rows = data.get(CONFIG, []) if isinstance(data, dict) else []
    out = []
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("number"), int):
            continue
        ud = r.get("userdata") or {}
        out.append({"number": r["number"], "type": r.get("type"),
                    "pre": r.get("pre-number"), "userdata": ud if isinstance(ud, dict) else {},
                    "date": r.get("date", "")})
    return out


def list_snapshots():
    r = util.run(["snapper", "--jsonout", "-c", CONFIG, "list"], timeout=120)
    return parse_list_json(r.stdout) if r.returncode == 0 else []


def _is_kiri(s) -> bool:
    return s.get("userdata", {}).get("kiri") == "update"


def kiri_pre_without_post(snaps):
    posts = {s["pre"] for s in snaps if s["type"] == "post"}
    return [s for s in snaps if s["type"] == "pre" and _is_kiri(s) and s["number"] not in posts]


def orphans(snaps, journal: dict, recovery_n=None, recovery_present=False):
    """kiri=update pre snapshots with no post that the journal does not
    reference (§4.7 "Orphan tidy"). The journal's own N is kept whenever the
    journal is in a phase that may still need it.

    Nothing is tidied while the journal is missing or unreadable (it may have
    lost its last write on @log: K3b) or while a recovery file exists (GRUB
    boots its snapshot by default); the snapshot a recovery file names is
    never a candidate either."""
    from .journal import IDLE
    if not journal.get("phase") or recovery_present or recovery_n is not None:
        return []
    keep = set()
    if journal.get("phase") not in IDLE and journal.get("pre") is not None:
        keep.add(journal["pre"])
    return [s["number"] for s in kiri_pre_without_post(snaps) if s["number"] not in keep]


def snapshots_of_journal_id(snaps, jid):
    return [s["number"] for s in kiri_pre_without_post(snaps)
            if s.get("userdata", {}).get("kiri-id") == jid]


def kiri_pairs(snaps):
    """[(pre, post)] of our update pairs, oldest first."""
    pres = {s["number"]: s for s in snaps if s["type"] == "pre" and _is_kiri(s)}
    pairs = [(s["pre"], s["number"]) for s in snaps
             if s["type"] == "post" and s["pre"] in pres]
    return sorted(pairs)


# ---- info.xml ----------------------------------------------------------------

def parse_info_xml(text: str):
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    if root.tag != "snapshot":
        return None
    try:
        num = int((root.findtext("num") or "").strip())
    except ValueError:
        return None
    ud, key = {}, None
    for u in root.findall("userdata"):
        k = (u.findtext("key") or "").strip()
        v = (u.findtext("value") or "").strip()
        if k:
            ud[k] = v
    pre = root.findtext("pre_num")
    return {"number": num, "type": (root.findtext("type") or "").strip(),
            "pre": int(pre) if pre and pre.strip().isdigit() else None,
            "userdata": ud, "date": (root.findtext("date") or "").strip()}


def scan_infos(snapshots_dir: str):
    out = []
    try:
        names = os.listdir(snapshots_dir)
    except OSError:
        return out
    for n in names:
        if not n.isdigit():
            continue
        try:
            with open(os.path.join(snapshots_dir, n, "info.xml"), encoding="utf-8") as f:
                info = parse_info_xml(f.read())
        except OSError:
            continue
        if info and info["number"] == int(n):
            out.append(info)
    return out


def newest_kiri_pre_without_post(infos):
    c = kiri_pre_without_post(infos)
    return max((s["number"] for s in c), default=None)
