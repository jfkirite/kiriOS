"""/etc/kiri/update.conf (design §5), and the allow-lists for changing it (§9).

The file is a small INI file. Reading is forgiving (bad values fall back to
the defaults and are logged); writing goes only through ``set_value`` with a
validated key and value, and keeps the admin's comments.
"""

import configparser
import re

from .codes import KiriError
from .paths import P
from . import util

DEFAULTS = {
    "check": {"schedule": "weekly", "assume_unmetered_when_unsure": "false",
              "remind_after_days": "14"},
    "download": {"parallel": "3"},
    "install": {"battery_min_percent": "50", "nonadmin_can_install": "false"},
    "news": {"feed": "https://archlinux.org/feeds/news/"},
    "lan": {"mode": "auto", "address": "", "pinned": ""},
    "flatpak": {"include_in_updates": "true"},
}

BATTERY_FLOOR = 50          # hard floor: can be raised, never lowered (§5)

# Keys `kiri-update-admin set` may change (auth_admin_keep, §9).
SET_KEYS = {"check.schedule", "check.remind_after_days", "lan.mode", "download.parallel",
            "flatpak.include_in_updates", "install.battery_min_percent"}
# Keys `kiri-update-admin set-protected` may change (auth_admin, no keep, §9).
PROTECTED_KEYS = {"news.feed", "install.nonadmin_can_install"}
# Keys only the helper itself writes.
INTERNAL_KEYS = {"lan.address", "lan.pinned"}

_BOOL = {"true": "true", "yes": "true", "1": "true", "false": "false", "no": "false", "0": "false"}
_FEED_RE = re.compile(r"https://[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?(/[A-Za-z0-9._~/%+-]*)?")


def validate(key: str, value: str) -> str:
    """Return the normalised value, or raise KiriError('invalid')."""
    if not isinstance(value, str) or any(c in value for c in "\r\n\t\0") or len(value) > 300:
        raise KiriError("invalid", {"key": key})
    v = value.strip()
    if key == "check.schedule":
        if v not in ("daily", "weekly", "manual"):
            raise KiriError("invalid", {"key": key})
        return v
    if key == "check.remind_after_days":
        return str(_int_in(key, v, 1, 365))
    if key == "check.assume_unmetered_when_unsure" or key == "flatpak.include_in_updates" \
            or key == "install.nonadmin_can_install":
        if v.lower() not in _BOOL:
            raise KiriError("invalid", {"key": key})
        return _BOOL[v.lower()]
    if key == "download.parallel":
        return str(_int_in(key, v, 1, 10))
    if key == "install.battery_min_percent":
        return str(_int_in(key, v, BATTERY_FLOOR, 100))
    if key == "lan.mode":
        if v not in ("auto", "address", "off"):
            raise KiriError("invalid", {"key": key})
        return v
    if key == "news.feed":
        if not _FEED_RE.fullmatch(v):
            raise KiriError("invalid", {"key": key})
        return v
    if key == "lan.address":
        from .lan import validate_address
        return validate_address(v) if v else ""
    if key == "lan.pinned":
        if v and not re.fullmatch(r"[A-Za-z0-9 ._-]{0,63}@[0-9.]{7,15}:[0-9]{1,5}", v):
            raise KiriError("invalid", {"key": key})
        return v
    raise KiriError("invalid", {"key": key})


def _int_in(key, v, lo, hi):
    if not re.fullmatch(r"[0-9]{1,4}", v):
        raise KiriError("invalid", {"key": key})
    n = int(v)
    if not lo <= n <= hi:
        raise KiriError("invalid", {"key": key})
    return n


class Config:
    def __init__(self, values):
        self.values = values

    def get(self, key: str) -> str:
        sec, name = key.split(".", 1)
        return self.values[sec][name]

    def getbool(self, key):
        return self.get(key) == "true"

    def getint(self, key):
        return int(self.get(key))

    @property
    def battery_min(self) -> int:
        return max(BATTERY_FLOOR, self.getint("install.battery_min_percent"))


def load(path=None) -> Config:
    path = path or P.CONF
    values = {s: dict(d) for s, d in DEFAULTS.items()}
    cp = configparser.ConfigParser(interpolation=None)
    try:
        with open(path, encoding="utf-8") as f:
            cp.read_file(f)
    except (OSError, configparser.Error) as e:
        if not isinstance(e, FileNotFoundError):
            util.log("update.conf unreadable, using defaults: %s" % e)
        return Config(values)
    for sec, keys in DEFAULTS.items():
        for name in keys:
            if cp.has_option(sec, name):
                raw = cp.get(sec, name)
                try:
                    values[sec][name] = validate(sec + "." + name, raw)
                except KiriError:
                    util.log("update.conf: ignoring bad value for %s.%s" % (sec, name))
    return Config(values)


def set_value(key: str, value: str, path=None) -> str:
    """Validate and write one key, keeping comments and other lines."""
    if key not in SET_KEYS | PROTECTED_KEYS | INTERNAL_KEYS:
        raise KiriError("invalid", {"key": key})
    value = validate(key, value)
    path = path or P.CONF
    sec, name = key.split(".", 1)
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    out, cur, done, sec_seen = [], None, False, False
    for line in lines:
        m = re.match(r"\s*\[([^\]]+)\]\s*$", line)
        if m:
            if cur == sec and not done:
                out.append("%s = %s" % (name, value))
                done = True
            cur = m.group(1).strip()
            sec_seen = sec_seen or cur == sec
            out.append(line)
            continue
        if cur == sec and not done and re.match(r"\s*%s\s*=" % re.escape(name), line):
            out.append("%s = %s" % (name, value))
            done = True
            continue
        out.append(line)
    if not done:
        if cur == sec:
            out.append("%s = %s" % (name, value))
        else:
            if out and out[-1].strip():
                out.append("")
            out.append("[%s]" % sec)
            out.append("%s = %s" % (name, value))
    util.atomic_write_text(path, "\n".join(out) + "\n", 0o644)
    return value
