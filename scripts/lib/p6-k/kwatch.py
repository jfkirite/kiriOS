#!/usr/bin/python3
"""kiriOS TEST IMAGES ONLY. Guest-side trigger watcher for scripts/test-update-k.sh.

    kwatch.py TRIGGER FREEZE(yes|no) UNIT

Started by guest-k.sh "arm" as a transient unit (kiri-k-watch) just before UNIT
is started. When TRIGGER is seen it optionally freezes UNIT's cgroup (so the
power cut lands inside the step that was seen), writes the /home canary v2,
and prints "KIRI-TRIG <trigger> <detail> canary=<sha16>" to /dev/ttyS0. The
host waits for that line and kill -9s QEMU.

TRIGGER:
  log:REGEX       a new line of /var/log/pacman.log matches REGEX
  n:N             install progress (n/m) with m > 1 and n >= N
  pct:P           install progress with m > 1 and n/m >= P %
  pkg:NAME        install progress names package NAME ("upgrading NAME")
  dlpct:P         download progress done/total >= P %
  delay:SECONDS   SECONDS after the first "[ALPM] transaction started"
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time

LOG = "/var/log/pacman.log"
PROG = "/run/kiri-update/progress.json"
CAN = "/home/kiri-k-canary.txt"


def ser(msg):
    with open("/dev/ttyS0", "w") as f:
        f.write(msg + "\n")


def prog():
    try:
        with open(PROG) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main():
    trig, freeze, unit = sys.argv[1], sys.argv[2] == "yes", sys.argv[3]
    kind, _, arg = trig.partition(":")
    off = os.path.getsize(LOG)
    buf = ""
    with open("/run/kiri-k/watch.ready", "w") as f:
        f.write(str(off))
    started = None
    detail = ""
    rx = re.compile(arg) if kind == "log" else None
    while True:
        # new pacman.log lines
        try:
            with open(LOG, errors="replace") as f:
                f.seek(off)
                chunk = f.read()
                off = f.tell()
        except OSError:
            chunk = ""
        buf += chunk
        lines = buf.split("\n")
        buf = lines.pop()
        hit = False
        for ln in lines:
            if started is None and "[ALPM] transaction started" in ln:
                started = time.monotonic()
            if rx is not None and rx.search(ln):
                detail = ln.strip()[:160]
                hit = True
                break
        if not hit:
            p = prog() or {}
            if kind in ("n", "pct", "pkg") and p.get("stage") == "install" and (p.get("of") or 0) > 1:
                n, of = int(p.get("n") or 0), int(p.get("of") or 1)
                if kind == "n" and n >= int(arg) or \
                        kind == "pct" and n * 100 >= float(arg) * of or \
                        kind == "pkg" and p.get("package") == arg:
                    hit = True
                    detail = "(%d/%d) %s %s" % (n, of, p.get("action"), p.get("package"))
            elif kind == "dlpct" and p.get("stage") == "download" and (p.get("total") or 0) > 0:
                if p.get("done", 0) * 100 >= float(arg) * p["total"]:
                    hit = True
                    detail = "download %d/%d bytes" % (p["done"], p["total"])
            elif kind == "delay" and started is not None and \
                    time.monotonic() - started >= float(arg):
                hit = True
                detail = "%.1fs after transaction started; progress %s" % (
                    time.monotonic() - started, json.dumps(p)[:120])
        if hit:
            break
        time.sleep(0.05)
    if freeze:
        subprocess.run(["systemctl", "freeze", unit], timeout=30)
    data = "kiri-k canary v2 %s %d\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                          random.getrandbits(48))
    with open(CAN, "w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    sha = hashlib.sha256(data.encode()).hexdigest()[:16]
    # The serial port is slow (115200 baud): the host may read a line while it
    # is still being written, so the canary comes first and the line ends with
    # KIRI-END, which the host waits for.
    ser("KIRI-TRIG canary=%s %s %s%s KIRI-END" % (sha, trig, detail[:100],
                                                   " [frozen]" if freeze else ""))


if __name__ == "__main__":
    main()
