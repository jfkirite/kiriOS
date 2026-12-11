"""Conflict check with a prepare-only transaction (design §4.2).

Neither `-Sup` nor `-Sw` checks conflicts [verified 2026-12-09]; only a real
prepare does. So check runs sysupgrade + prepare + release through pyalpm on
the staging dbpath $S (it locks only $S/db.lck) and never commits.

No question callback is installed, so libalpm uses its built-in default answers.
For "X and Y are in conflict. Remove Y?" that default is "no", exactly what
`pacman --noconfirm` answers, so a conflict pacman would stop on makes prepare
fail here too. For "Replace X with Y?" the default is also "no" while pacman
says "yes": a conflict that only appears together with a replacement can be
missed here. That is safe: at install time `--noconfirm` answers "N" to the
conflict, pacman stops before changing anything and §4.4 "pacman fails with
nothing changed" applies (only the download was wasted).
"""

import re

from . import util

_SECTION = re.compile(r"\s*\[([^\]]+)\]\s*$")


def repos_and_ignores(conf_text: str):
    """Repo names in order, plus IgnorePkg/IgnoreGroup from [options]."""
    repos, ignore_pkg, ignore_grp, cur = [], [], [], None
    for line in conf_text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = _SECTION.fullmatch(line)
        if m:
            cur = m.group(1).strip()
            if cur != "options" and cur not in repos:
                repos.append(cur)
            continue
        if cur == "options" and "=" in line:
            k, v = [x.strip() for x in line.split("=", 1)]
            if k == "IgnorePkg":
                ignore_pkg += v.split()
            elif k == "IgnoreGroup":
                ignore_grp += v.split()
    return repos, ignore_pkg, ignore_grp


def classify(message: str) -> str:
    """'blocking' for errors pacman would also stop on, else 'unknown'."""
    m = (message or "").lower()
    if "conflict" in m or "dependenc" in m or "satisfy" in m:
        return "blocking"
    return "unknown"


def prepare_only(dbpath: str, conf_path: str):
    """Return {"status": "ok"|"blocking"|"unknown", "message":..., "data":[...],
    "remove": [names]}."""
    try:
        import pyalpm
    except ImportError:
        return {"status": "unknown", "message": "pyalpm not available", "data": []}
    try:
        with open(conf_path, encoding="utf-8") as f:
            repos, ipkg, igrp = repos_and_ignores(f.read())
        h = pyalpm.Handle("/", dbpath)
        for r in repos:
            h.register_syncdb(r, pyalpm.SIG_DATABASE_OPTIONAL)
        for p in ipkg:
            h.add_ignorepkg(p)
        for g in igrp:
            h.add_ignoregrp(g)
        t = h.init_transaction()
    except Exception as e:     # pyalpm.error or OSError: never block on our own failure
        util.log("conflict check could not start: %s" % e)
        return {"status": "unknown", "message": str(e), "data": []}
    try:
        t.sysupgrade(False)
        try:
            t.prepare()
        except pyalpm.error as e:
            args = list(e.args) if e.args else []
            msg = str(args[0]) if args else str(e)
            data = [str(x) for x in (args[2] if len(args) > 2 and
                                      isinstance(args[2], (list, tuple)) else [])]
            util.log("prepare-only transaction: %s %s" % (msg, data))
            return {"status": classify(msg), "message": msg, "data": data}
        removes = [p.name for p in (t.to_remove or [])]
        return {"status": "ok", "message": "", "data": [], "remove": removes}
    finally:
        try:
            t.release()
        except Exception:
            pass
