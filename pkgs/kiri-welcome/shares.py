"""Shared-folder addresses (design §5.3), pure and strict.

Accepted forms:  \\\\host\\share[\\path]   //host/share[/path]
                 smb://[user@]host[:port][/share[/path]]   host/share[/path]   host
The host is a host name, an IPv4 address or a bracketed IPv6 address. Share
and folder names may hold any printable text (macrons, spaces) but no control
characters, no ".." and no leading "-". The result is an smb:// URL with every
folder name percent-encoded, passed to Dolphin after "--" (never as an
option). Anything else is refused.
"""

import ipaddress
import re
import urllib.parse

HOST_LABEL = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,62})")
USER_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
MAX_LEN = 1024


def _host_ok(h):
    if not h or len(h) > 253:
        return None
    if h.startswith("[") and h.endswith("]"):
        try:
            ipaddress.IPv6Address(h[1:-1])
        except ValueError:
            return None
        return h
    if re.fullmatch(r"[0-9.]+", h):
        try:
            ipaddress.IPv4Address(h)
        except ValueError:
            return None
        return h
    labels = h.rstrip(".").split(".")
    if all(HOST_LABEL.fullmatch(lab) for lab in labels) and not h.startswith("-"):
        return h.lower()
    return None


def _part_ok(p):
    return p != "" and p != "." and ".." not in p and not p.startswith("-") and \
        not any(ord(c) < 32 or 127 <= ord(c) < 160 for c in p) and "\\" not in p


# Direction marks and line separators: they make an address look different
# from what it is, so such text is refused.
BIDI = "‎‏‪‫‬‭‮⁦⁧⁨⁩  ﻿"


def parse(text):
    """The smb:// URL for an address, or None if it doesn't look like one."""
    if not isinstance(text, str):
        return None
    t = text.strip(" \t\r\n")
    if not t or len(t) > MAX_LEN or any(ord(c) < 32 or 127 <= ord(c) < 160 or c in BIDI
                                        for c in t):
        return None
    user = port = None
    low = t.lower()
    if low.startswith("smb://"):
        rest = t[6:]
        auth, _sep, path = rest.partition("/")
        if "@" in auth:
            user, _at, auth = auth.rpartition("@")
            if not USER_RE.fullmatch(user):
                return None
        host = auth
        if host.startswith("["):
            close = host.find("]")
            if close < 0:
                return None
            if host[close + 1:].startswith(":"):
                port = host[close + 2:]
            elif host[close + 1:]:
                return None
            host = host[:close + 1]
        elif ":" in host:
            host, _c, port = host.partition(":")
        parts = path.split("/")
    elif t.startswith("\\\\"):
        bits = t[2:].split("\\")
        host, parts = bits[0], bits[1:]
    elif t.startswith("//"):
        bits = t[2:].split("/")
        host, parts = bits[0], bits[1:]
    elif "\\" in t or ":" in t or t.startswith("/"):
        return None
    else:
        bits = t.split("/")
        host, parts = bits[0], bits[1:]
    host = _host_ok(host)
    if host is None:
        return None
    if port is not None:
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            return None
        port = str(int(port))
    # Trailing separators are fine ("\\pc\docs\"); empty parts in the middle are not.
    while parts and parts[-1] == "":
        parts.pop()
    if any(not _part_ok(p) for p in parts):
        return None
    url = "smb://"
    if user:
        url += user + "@"
    url += host
    if port:
        url += ":" + port
    if parts:
        url += "/" + "/".join(urllib.parse.quote(p, safe="") for p in parts)
    return url


def browse_url():
    return "smb://"


# ---- recent addresses (~/.config/kiri-welcomerc [Shares] Recent=, no passwords) ------------

MAX_RECENT = 5


def remember(recent, url):
    out = [url] + [u for u in (recent or []) if u != url]
    return out[:MAX_RECENT]


def display(url):
    """\\\\host\\share\\path for showing a remembered smb:// URL to people."""
    if not url.startswith("smb://"):
        return url
    rest = url[6:]
    auth, _s, path = rest.partition("/")
    host = auth.rpartition("@")[2]
    parts = [urllib.parse.unquote(p) for p in path.split("/") if p]
    return "\\\\" + "\\".join([host] + parts)
