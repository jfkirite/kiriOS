"""Test-only pause points for the K-tests (design §12, "Kill").

Honoured only when /etc/kiri/update-test-mode exists (the test harness creates
it in its VM images; no package ships it). Then, if the environment variable
KIRI_UPDATE_TEST_PAUSE (set by a test drop-in for the unit) names this point
(comma-separated list), the helper logs "KIRI-PAUSE <name>" to the journal and
waits until /run/kiri-update/continue-<name> exists.

Point names used by the stages:
  snapshotting      journal "snapshotting", before snapper create
  grub-btrfs        before /etc/grub.d/41_snapshots-btrfs runs
  armed-dbs         journal "armed", staged DBs copied, before the recovery file
  recovery-written  recovery file written, before journal "installing"
  installing        journal "installing", before pacman
  after-pacman      pacman done, before finish
  finish-dkms       in finish, before dkms autoinstall
  checks-passed     finish: journal "checks-passed", before the pass steps
  restore-before-exch, restore-after-exch   restore, around the swap
  download          download running (after the first pacman start)
"""

import os
import re
import sys
import time

from .paths import P

_NAME = re.compile(r"[a-z0-9-]{1,40}")


def _wanted(name: str) -> bool:
    if not os.path.exists(P.TEST_MODE):
        return False
    want = os.environ.get("KIRI_UPDATE_TEST_PAUSE", "")
    return name in [w.strip() for w in want.split(",") if _NAME.fullmatch(w.strip())]


def point(name: str, poll: float = 0.5) -> None:
    if not _wanted(name):
        return
    flag = os.path.join(P.RUN_DIR, "continue-" + name)
    print("KIRI-PAUSE %s" % name, file=sys.stderr, flush=True)
    while not os.path.exists(flag):
        time.sleep(poll)
    try:
        os.unlink(flag)
    except OSError:
        pass
    print("KIRI-CONTINUE %s" % name, file=sys.stderr, flush=True)
