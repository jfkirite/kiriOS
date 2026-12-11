"""Result codes.

The root helper never builds sentences (design §3): it returns one of these
codes (plus numbers, package names and ISO dates) and the GUI turns them into
plain-English, translated text. Each code has a fixed process exit status so
systemd units and pkexec callers can tell them apart.
"""

# code -> exit status. 0 is success; 1 is reserved for ExecCondition "skip".
EXIT = {
    "ok": 0,
    "skip": 1,               # ExecCondition: do not run (not an error)
    "usage": 2,
    "internal": 3,
    "not-root": 4,
    "no-invocation-id": 5,
    "live-session": 6,
    "locked": 10,            # "An update is already running"
    "busy": 11,              # another pacman is running
    "metered": 12,           # plain unit on a metered/unknown connection (0 bytes used)
    "offline": 13,
    "clock": 14,
    "battery": 15,
    "disk": 16,
    "safe-boot": 17,         # only restore runs on a snapshot boot
    "unprotected": 18,       # needs the @unprotected instance (or the reverse)
    "hold": 19,              # news / fleet hold
    "needs-maintainer": 20,  # conflict before commit
    "download-failed": 21,
    "stale": 22,             # 404: mirror already replaced a version
    "keyring-too-old": 23,
    "no-plan": 24,
    "plan-changed": 25,
    "checks-failed": 26,
    "restore-refused": 27,
    "recovery-entry-failed": 28,
    "repo-error": 29,
    "paused-connection-changed": 30,
    "stopped": 31,           # user pressed Stop (SIGINT)
    "not-downloaded": 32,
    "pacman-failed": 33,
    "invalid": 34,           # admin: rejected argument
    "not-installed": 35,
    "usb-missing-files": 36,
    "usb-older": 37,
    "usb-bad": 38,
    "flatpak-failed": 39,
    "unfinished": 40,        # an earlier update is not finished/repaired
    "reboot-needed": 41,     # a restore swapped @ in this boot; restart first
    "cache-server-failed": 42,   # admin cache-server on: a step failed, all undone
    "firewall-off": 43,          # admin cache-server on: firewalld is not running
}


class KiriError(Exception):
    """A stage stopped with a result code (and optional machine-readable detail)."""

    def __init__(self, code: str, detail=None):
        if code not in EXIT:
            raise ValueError("unknown result code %r" % code)
        super().__init__(code)
        self.code = code
        self.detail = detail

    @property
    def exit_status(self) -> int:
        return EXIT[self.code]
