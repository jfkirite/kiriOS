"""May another tool install packages right now? (design §2.4)

/usr/lib/kiri-update/kiri-update-busy runs this as ANY user (the lock file,
the journal and boot_id are world-readable). kiri-hwdetect --install calls it
before running pacman, so it can't install from the old sync DBs on top of a
half-updated local DB ("new sync DBs, old local DB" window).

Exit 0 and no output: free. Exit 1 and one word on stdout: busy, with
  locked         kiri-update is running a stage right now
  unfinished     the last update is not finished or repaired
  reboot-needed  a restore swapped the system in this boot; restart first
The caller turns the word into its own plain-English message.
"""

import os
import sys

from .paths import P
from . import journal, locks


def install_gate():
    """None when free, else one of the codes above."""
    if locks.lock_held_by_anyone():
        return "locked"
    if os.path.exists(P.JOURNAL) and not journal.load():
        return "unfinished"                # unreadable journal: be careful
    j = journal.load()
    if journal.restored_this_boot(j):
        return "reboot-needed"
    if j.get("phase") not in journal.IDLE:
        return "unfinished"
    return None


def main() -> int:
    try:
        code = install_gate()
    except Exception:                      # never let a crash look like "free"
        code = "unfinished"
    if code is None:
        return 0
    try:
        print(code, flush=True)
    except OSError:
        pass
    return 1


if __name__ == "__main__":
    sys.exit(main())
