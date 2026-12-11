"""Office/school LAN cache, client side (design §6).

At every check and download the helper writes G = /run/kiri-update/pacman.conf:
a copy of /etc/pacman.conf plus, when an office cache answers, CacheServer lines
for [core], [extra] and [multilib] (installed systems have no [kiri] since 2026-12-10), plus ParallelDownloads from update.conf.
/etc/pacman.conf itself is never changed. CacheServer is never used for
databases and isn't dropped on a 404 [verified], so a laptop away from the
office gets G without CacheServer and never waits on a dead cache.

G is a root-read pacman config, so an injected line (XferCommand!) would be root
code execution: addresses are validated with re.fullmatch, ports 1-65535, and
the writer builds every line itself and refuses whitespace/control characters.
"""

import datetime as _dt
import ipaddress
import re
import subprocess
import urllib.request

from .codes import KiriError
from .paths import P
from . import config as configmod, state, util

PORT = 9129
_HOST_RE = re.compile(r"[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?")
_CTRL = re.compile(r"[\s\x00-\x1f\x7f]")


def validate_address(s: str) -> str:
    """'host' or 'host:port' typed by IT. Raises KiriError('invalid')."""
    if not isinstance(s, str) or not _HOST_RE.fullmatch(s):
        raise KiriError("invalid", {"address": "format"})
    host, _, port = s.partition(":")
    if port:
        if not 1 <= int(port) <= 65535:
            raise KiriError("invalid", {"address": "port"})
    if host.startswith("-") or host.startswith(".") or ".." in host:
        raise KiriError("invalid", {"address": "host"})
    return s


def split_address(s: str):
    host, _, port = validate_address(s).partition(":")
    return host, int(port) if port else PORT


def _unescape_avahi(s: str) -> str:
    return re.sub(r"\\([0-9]{3})", lambda m: chr(int(m.group(1))), s)


def parse_avahi(text: str):
    """``avahi-browse -rptk _kiri-cache._tcp`` resolved lines ('=') -> list of
    {name, address, port, uplink_unlimited}. Bad addresses/ports are ignored."""
    out = []
    for line in text.splitlines():
        f = line.split(";")
        if len(f) < 9 or f[0] != "=" or f[2] != "IPv4":
            continue
        name, addr, port = _unescape_avahi(f[3]), f[7], f[8]
        try:
            ipaddress.IPv4Address(addr)
        except ValueError:
            continue
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            continue
        txt = f[9] if len(f) > 9 else ""
        out.append({"name": name[:63], "address": addr, "port": int(port),
                    "uplink_unlimited": '"uplink=unlimited"' in txt})
    return out


def pinned_key(entry) -> str:
    safe = re.sub(r"[^A-Za-z0-9 ._-]", "_", entry["name"])[:63]
    return "%s@%s:%d" % (safe, entry["address"], entry["port"])


def choose(entries, pinned: str):
    """(entry or None, new_pin or None, other_found). First result is pinned; a
    different server later is not used (the Settings page asks an admin)."""
    if not entries:
        return None, None, False
    if not pinned:
        return entries[0], pinned_key(entries[0]), False
    for e in entries:
        if pinned_key(e) == pinned:
            return e, None, False
    return None, None, True


def render_conf(base_text: str, host: str = None, port: int = PORT, parallel: int = 3) -> str:
    """Build G from /etc/pacman.conf text. CacheServer lines are added right
    after the [core], [extra] and [multilib] headers; ParallelDownloads is set in
    [options]."""
    if host is not None:
        if _CTRL.search(host) or not _HOST_RE.fullmatch(host) or not 1 <= int(port) <= 65535:
            raise KiriError("invalid", {"address": "host"})
    if not 1 <= int(parallel) <= 10:
        raise KiriError("invalid", {"parallel": parallel})
    out, cur, set_parallel = [], None, False
    lines = base_text.splitlines()
    for line in lines:
        m = re.match(r"\s*\[([^\]]+)\]\s*$", line)
        if m:
            if cur == "options" and not set_parallel:
                out.append("ParallelDownloads = %d" % int(parallel))
                set_parallel = True
            cur = m.group(1).strip()
            out.append(line)
            if host is not None and cur in ("core", "extra", "multilib"):
                out.append("CacheServer = http://%s:%d/repo/archlinux/$repo/os/$arch" % (host, port))
            continue
        if cur == "options" and re.match(r"\s*#?\s*ParallelDownloads\s*=", line):
            if not set_parallel:
                out.append("ParallelDownloads = %d" % int(parallel))
                set_parallel = True
            continue
        out.append(line)
    if cur == "options" and not set_parallel:
        out.append("ParallelDownloads = %d" % int(parallel))
    return "\n".join(out) + "\n"


def _answers(host: str, port: int) -> bool:
    url = "http://%s:%d/repo/archlinux/core/os/x86_64/core.db" % (host, port)
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "kiri-update"})
        with urllib.request.urlopen(req, timeout=2) as r:
            return 200 <= r.status < 400
    except Exception:
        return False


def bad_today() -> bool:
    return state.load().get("lan_bad_date") == _dt.date.today().isoformat()


def mark_bad() -> None:
    state.update(lan_bad_date=_dt.date.today().isoformat())
    util.log("office cache gave damaged files; not used again until tomorrow")


def find_cache(cfg):
    """(host, port, info) of a usable cache, or (None, None, info)."""
    mode = cfg.get("lan.mode")
    info = {"mode": mode}
    if mode == "off" or bad_today():
        info["skipped"] = "off" if mode == "off" else "bad-today"
        return None, None, info
    if mode == "address":
        addr = cfg.get("lan.address")
        if not addr:
            return None, None, info
        host, port = split_address(addr)
    else:
        try:
            out = util.run(["avahi-browse", "-rptk", "_kiri-cache._tcp"], timeout=3).stdout or ""
        except (OSError, subprocess.TimeoutExpired) as e:
            out = getattr(e, "stdout", None) or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", "replace")
        entry, new_pin, other = choose(parse_avahi(out), cfg.get("lan.pinned"))
        info["other_server"] = other
        if entry is None:
            return None, None, info
        if new_pin:
            configmod.set_value("lan.pinned", new_pin)
        host, port = entry["address"], entry["port"]
        info["uplink_unlimited"] = entry["uplink_unlimited"]
    if not _answers(host, port):
        info["answering"] = False
        return None, None, info
    info["answering"] = True
    return host, port, info


def write_runtime_conf(cfg, use_cache: bool = True):
    """Write G and return (path, info)."""
    with open(P.PACMAN_CONF, encoding="utf-8") as f:
        base = f.read()
    host = port = None
    info = {"mode": cfg.get("lan.mode")}
    if use_cache:
        host, port, info = find_cache(cfg)
    text = render_conf(base, host, port or PORT, cfg.getint("download.parallel"))
    util.atomic_write_text(P.RUNTIME_CONF, text, 0o644)
    info["cache"] = "%s:%d" % (host, port) if host else None
    return P.RUNTIME_CONF, info
