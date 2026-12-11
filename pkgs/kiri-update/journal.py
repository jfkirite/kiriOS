"""The install journal, /var/log/kiri-update/journal.json (design §4.4).

It lives on @log, so it survives a rollback and is writable on a safety boot.
Each phase is written (with fsync) BEFORE the step it describes, so after any
power cut the journal names snapshot N whenever a recovery file or a changed
system could exist:

  snapshotting   maybe an orphan pre snapshot; nothing else changed
  armed          pre snapshot N exists; pacman has provably NOT started
                 (sync DBs and the recovery file may or may not be in place)
  installing     the last write before pacman: anything may have changed
  installed      pacman finished (pacman_rc), finish not yet run
  checks-passed  finish checks passed; pass steps (§4.5 5.2-5.6) may be pending
  failed-checks  finish found a problem; the recovery file is kept
  done           finished
  aborted        nothing on the system was changed (cleaned up)
  restored       a snapshot was made the normal system again (§8.3)
"""

import os
import secrets

from .codes import KiriError
from .paths import P
from . import util

PHASES = ("snapshotting", "armed", "installing", "installed", "checks-passed",
          "failed-checks", "done", "aborted", "restored")

# Phases in which no update is in progress (a new one may start).
IDLE = (None, "done", "aborted", "restored")
# Phases in which the system may have been changed and a restore is allowed (§8.3).
RESTORABLE = ("armed", "installing", "installed", "failed-checks")

_START = {"snapshotting", "installing", "restored"}   # "installing" only for unprotected installs
TRANSITIONS = {
    None: _START,
    "done": _START,
    "aborted": _START,
    "restored": _START,
    "snapshotting": {"armed", "aborted"},
    "armed": {"installing", "aborted", "restored"},
    # installing -> aborted: only an unprotected install whose own steps failed
    # BEFORE pacman started (protected installs abort from "armed").
    "installing": {"installed", "failed-checks", "aborted", "restored"},
    # installed -> aborted: pacman failed and provably changed nothing (§4.4).
    "installed": {"checks-passed", "failed-checks", "aborted", "restored"},
    "checks-passed": {"done"},
    "failed-checks": {"restored"},
}


# An unprotected (no snapshot) install that stopped in one of these phases can
# only go forward: a new unprotected install (pacman -Su again, then finish).
UNPROTECTED_RETRY = ("installing", "installed", "failed-checks")


def unprotected_retry(j: dict) -> bool:
    return bool(j.get("unprotected")) and j.get("phase") in UNPROTECTED_RETRY


def allowed(old, new) -> bool:
    return new in TRANSITIONS.get(old, set())


def new_id() -> str:
    return util.now_iso().replace(":", "").replace("+0000", "Z") + "-" + secrets.token_hex(3)


def load() -> dict:
    j = util.read_json(P.JOURNAL, None)
    if not isinstance(j, dict) or j.get("phase") not in PHASES:
        return {}
    return j


def phase(j=None):
    j = load() if j is None else j
    return j.get("phase")


def write(j: dict) -> None:
    util.atomic_write_json(P.JOURNAL, j, 0o644)


def transition(j: dict, new: str, **fields) -> dict:
    """Move to phase ``new`` (validated) and fsync before returning."""
    old = j.get("phase")
    if not allowed(old, new):
        raise KiriError("internal", {"journal": "%s -> %s" % (old, new)})
    j = dict(j)
    j.update(fields)
    j["phase"] = new
    j["updated"] = util.now_iso()
    hist = list(j.get("history", []))[-30:]
    hist.append([new, j["updated"]])
    j["history"] = hist
    write(j)
    util.log("journal: %s -> %s" % (old, new))
    return j


def start(targets, unprotected: bool, **fields) -> dict:
    """Begin a new install. Refuses unless the last one is finished or repaired,
    except that an unfinished UNPROTECTED install may be retried by another
    unprotected install (there is no snapshot to go back to)."""
    cur = load()
    retry = unprotected and unprotected_retry(cur)
    if cur.get("phase") not in IDLE and not retry:
        raise KiriError("unfinished", {"phase": cur.get("phase")})
    j = {"id": new_id(), "started": util.now_iso(), "targets": sorted(targets),
         "unprotected": bool(unprotected), "pre": None, "boot_id": util.boot_id()}
    if retry:
        j["retry_of"] = cur.get("id")
        util.log("journal: retrying unfinished unprotected install %s" % cur.get("id"))
    first = "installing" if unprotected else "snapshotting"
    j["phase"] = None if retry else cur.get("phase")
    return transition(j, first, **fields)


def restored_this_boot(j: dict) -> bool:
    """A restore swapped @ in THIS boot: the running root is the old one (now
    @kiri-old-*), so nothing may change the system until the reboot."""
    return j.get("phase") == "restored" and bool(j.get("restored_boot_id")) and \
        j.get("restored_boot_id") == util.boot_id()


def pacman_log_offset() -> int:
    try:
        return os.path.getsize(P.PACMAN_LOG)
    except OSError:
        return 0
