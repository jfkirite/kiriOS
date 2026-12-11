"""kiri-update-policy: the maintainers' decisions (design §2.2, §4.4 "Remedies").

The policy is read ONLY from the [kiri] repo of the signed kiri.db:
`pacman -Si --dbpath $S kiri/kiri-update-policy`, and the Repository field must
be "kiri". Arch's core/extra databases are unsigned, so a bad mirror or a
tampered USB stick could add a fake kiri-update-policy (or any kiri-* name) to
them: such names are ignored and logged as a warning.

provides= carries:
  kiri-news-reviewed-at=YYYYMMDD.HHMM   every Arch news item published up to this
                                UTC moment is reviewed
  kiri-news-reviewed=YYYYMMDD   the same review as a bare UTC date, kept for
                                kiri-update -14 and older; THIS updater reads a
                                bare date as the START of that UTC day (00:00),
                                so an item published later that day is never
                                counted as reviewed (HANDOFF 3c, "same-day gap").
                                The later of the two values wins.
  kiri-news-hold-<slug>         a reviewed item that still needs a fix (held)
  kiri-hold-system              fleet-wide brake

remedies.json (in the package, read with bsdtar without installing it) holds
typed, allow-listed fixes. Nothing in it is ever executed as shell.
"""

import datetime as _dt
import json
import re

from . import pacmanparse

POLICY_PKG = "kiri-update-policy"
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")
_GLOB_CHARS = re.compile(r"[A-Za-z0-9/_.+*?\[\]@,:-]+")
GLOB_PREFIXES = ("/usr/", "/etc/", "/opt/")
OPS = ("overwrite", "remove-then-install", "restart-needed")


REVIEWED_RE = re.compile(r"([0-9]{8})(?:\.([0-9]{4}))?")


def parse_reviewed(v):
    """'YYYYMMDD.HHMM' (UTC) or legacy 'YYYYMMDD' (= 00:00 UTC that day) ->
    aware datetime, or None."""
    m = REVIEWED_RE.fullmatch(v or "")
    if not m:
        return None
    try:
        return _dt.datetime.strptime(m.group(1) + (m.group(2) or "0000"),
                                     "%Y%m%d%H%M").replace(tzinfo=_dt.timezone.utc)
    except ValueError:
        return None


def parse_provides(provides):
    reviewed, holds, hold_system = None, [], False
    for p in provides:
        if p == "kiri-hold-system" or p.startswith("kiri-hold-system="):
            hold_system = True
        elif p.startswith("kiri-news-reviewed=") or p.startswith("kiri-news-reviewed-at="):
            d = parse_reviewed(p.split("=", 1)[1])
            if d is None:
                continue
            reviewed = max(reviewed, d) if reviewed else d
        elif p.startswith("kiri-news-hold-"):
            slug = p[len("kiri-news-hold-"):].split("=", 1)[0]
            if SLUG_RE.fullmatch(slug) and slug not in holds:
                holds.append(slug)
    # "reviewed" (the UTC date) is for texts and the grace rule; "reviewed_at" (the
    # full UTC moment) is what feed items are compared with.
    return {"reviewed": reviewed.date().isoformat() if reviewed else None,
            "reviewed_at": reviewed.isoformat() if reviewed else None,
            "holds": sorted(holds),
            "hold_system": hold_system}


def parse_policy_info(si_text: str, expect_repo: str = "kiri"):
    """Pick the kiri-update-policy block from ``-Si`` output.

    Returns (policy or None, warnings). Blocks from any other repo are ignored."""
    warnings, found = [], None
    for b in pacmanparse.parse_info(si_text):
        if b.get("Name") != POLICY_PKG:
            continue
        repo = b.get("Repository", "")
        if repo != expect_repo:
            warnings.append({"code": "forged-policy", "repo": repo})
            continue
        pol = parse_provides(pacmanparse.info_list(b.get("Provides", "")))
        pol["version"] = b.get("Version")
        pol["repo"] = repo
        found = pol
    return found, warnings


def parse_local_policy(qi_text: str):
    """Fallback when [kiri] can't be read: the INSTALLED policy package (it came
    from a signed [kiri] package)."""
    for b in pacmanparse.parse_info(qi_text):
        if b.get("Name") == POLICY_PKG:
            pol = parse_provides(pacmanparse.info_list(b.get("Provides", "")))
            pol["version"] = b.get("Version")
            pol["repo"] = "local"
            return pol
    return None


def forged_names(sl_entries, kiri_repo: str = "kiri"):
    """kiri-* names in any repo other than [kiri] (from parse_sl())."""
    return sorted({(repo, name) for repo, name, _v in sl_entries
                   if name.startswith("kiri-") and repo != kiri_repo})


# ---- remedies ---------------------------------------------------------------

def valid_glob(g) -> bool:
    if not isinstance(g, str) or len(g) > 200 or not _GLOB_CHARS.fullmatch(g):
        return False
    prefix = next((p for p in GLOB_PREFIXES if g.startswith(p)), None)
    if prefix is None:
        return False
    parts = g.split("/")
    if ".." in parts or "." in parts:
        return False
    rest = g[len(prefix):]
    # No bare "*": at least one literal path character after the prefix.
    return bool(re.search(r"[A-Za-z0-9_.+@,:-]", rest.split("/")[0])) and \
        not re.fullmatch(r"[.]+", rest.split("/")[0])


def validate_op(op):
    if not isinstance(op, dict) or op.get("op") not in OPS:
        return None
    kind = op["op"]
    if kind == "overwrite":
        globs = op.get("globs")
        if not isinstance(globs, list) or not globs or len(globs) > 50 or \
                not all(valid_glob(g) for g in globs):
            return None
        return {"op": kind, "globs": list(globs)}
    if kind == "remove-then-install":
        rm, inst = op.get("remove"), op.get("install")
        if not (isinstance(rm, str) and isinstance(inst, str) and
                pacmanparse.valid_pkgname(rm) and pacmanparse.valid_pkgname(inst)) or rm == inst:
            return None
        return {"op": kind, "remove": rm, "install": inst}
    return {"op": "restart-needed"}


def validate_remedies(obj):
    """(valid entries, errors). Accepts a list or {"remedies": [...]}.
    An entry with any invalid op is rejected as a whole."""
    errors, valid = [], []
    if isinstance(obj, dict):
        obj = obj.get("remedies", [])
    if not isinstance(obj, list):
        return [], ["not-a-list"]
    for i, e in enumerate(obj):
        if not isinstance(e, dict):
            errors.append("entry %d: not an object" % i)
            continue
        slug = e.get("news")
        if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug):
            errors.append("entry %d: bad news slug" % i)
            continue
        if e.get("status") != "cleared-with-remedy":
            errors.append("entry %d: unknown status" % i)
            continue
        ops = e.get("ops")
        if not isinstance(ops, list) or not ops:
            errors.append("entry %d: no ops" % i)
            continue
        vops = [validate_op(o) for o in ops]
        if any(v is None for v in vops):
            errors.append("entry %d: invalid op" % i)
            continue
        valid.append({"news": slug, "status": "cleared-with-remedy", "ops": vops})
    return valid, errors


def load_remedies_text(text: str):
    try:
        return validate_remedies(json.loads(text))
    except ValueError:
        return [], ["bad-json"]


def remedy_applies(entry, plan_names, local_names) -> bool:
    """A remove-then-install op needs the removed package installed (or planned)
    and the replacement in the plan."""
    plan_names, local_names = set(plan_names), set(local_names)
    for op in entry["ops"]:
        if op["op"] == "remove-then-install":
            if op["remove"] not in local_names | plan_names or op["install"] not in plan_names:
                return False
    return True
