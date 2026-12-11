"""The country picker (design §7), pure helpers.

Data: /usr/share/kiri-welcome/countries.json (names are msgids). Applying uses
the stock D-Bus services: timedate1.SetTimezone and locale1.SetLocale (polkit
auth_admin_keep, also for wheel; Q6). SetLocale replaces the whole list.

**LANG is never changed** [verified 2026-12-09 in the VM,
docs/test-results/phase7/logs/localed-simplify.log]: Plasma pins each user's
LANG in plasma-localerc at the first sign-in, and localed drops every LC_*
value that equals LANG, so "LANG=X plus every LC_*=X" is written as
"LANG=X" alone and reaches no user who has signed in before (not even the one
running the picker). So a country sets the LC_* format variables (all of them
for English countries; dates, numbers, money and paper for the French
territories' default and for the second-choice native locales), and "French
for everything" (Q5) also sets LC_MESSAGES, which also passes through to
existing users (french-lc-messages.log). Values equal to LANG are left out,
as localed would. kiri-welcome never writes ~/.config/plasma-localerc.
"""

import configparser
import datetime as _dt
import json
import os
import re

from .paths import P

FORMAT_KEYS = ("LC_TIME", "LC_NUMERIC", "LC_MONETARY", "LC_PAPER", "LC_MEASUREMENT",
               "LC_ADDRESS", "LC_NAME", "LC_TELEPHONE", "LC_IDENTIFICATION")
# Formats-only choices change these (dates, numbers, money, paper).
FORMATS_ONLY = ("LC_TIME", "LC_NUMERIC", "LC_MONETARY", "LC_PAPER")
ORDER = ("LANG",) + FORMAT_KEYS + ("LC_CTYPE", "LC_COLLATE", "LC_MESSAGES")
VALUE_RE = re.compile(r"[a-z]{2,3}_[A-Z]{2}(\.UTF-8)?|C|C\.UTF-8|POSIX")
FALLBACK_LANG = "en_NZ.UTF-8"


def load(path=None):
    with open(path or os.path.join(P.DATA, "countries.json"), encoding="utf-8") as f:
        d = json.load(f)
    return d


def by_code(data):
    return {c["code"]: c for c in data["countries"]}


def sorted_countries(data, translate=lambda s: s):
    """Pacific countries (by translated name), then New Zealand, then Australia."""
    groups = {"pacific": 0, "nz": 1, "au": 2}
    return sorted(data["countries"], key=lambda c: (groups.get(c.get("group"), 3),
                                                    translate(c["name"]).casefold()))


def current_zone():
    """The system time zone from the /etc/localtime link (as timedated does)."""
    try:
        target = os.readlink(P.LOCALTIME)
    except OSError:
        return None
    i = target.find("zoneinfo/")
    return target[i + 9:] if i >= 0 else None


def guess(data, zone):
    """The country whose zones include the system time zone, or None ("Other")."""
    for c in data["countries"]:
        if zone in c["zones"]:
            return c
    return None


def read_locale_conf(path=None):
    """KEY=value pairs of /etc/locale.conf (quotes stripped)."""
    out = {}
    try:
        with open(path or P.LOCALE_CONF, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    return out


def normalize(name):
    """en_AU.UTF-8 / en_AU.utf8 -> en_au.utf8 (how `locale -a` names them)."""
    n = (name or "").strip().lower()
    return n.replace(".utf-8", ".utf8")


def installed(locale_a_text):
    return {normalize(x) for x in (locale_a_text or "").split()}


def is_installed(name, installed_set):
    return normalize(name) in installed_set


def _clean(conf):
    """Only values SetLocale's allow-list accepts survive (odd values are dropped)."""
    out = {}
    for k in ORDER:
        v = conf.get(k)
        if not v:
            continue
        v = v.replace(".utf8", ".UTF-8")
        if VALUE_RE.fullmatch(v):
            out[k] = v
    return out


def locale_items(country, option, conf):
    """The SetLocale list for a choice. option: 'default' | 'french' | 'second'."""
    new = _clean(conf)
    new.setdefault("LANG", FALLBACK_LANG)          # kept as it is (see the top)
    loc = country["default"]
    if option == "second":
        keys, value = FORMATS_ONLY, country["second"]
    elif country.get("kind") == "fr" and option != "french":
        keys, value = FORMATS_ONLY, loc
    else:
        keys, value = FORMAT_KEYS, loc
    for k in keys:
        new[k] = value
    if option == "french" and country.get("kind") == "fr":
        new["LC_MESSAGES"] = loc                     # the desktop and apps in French
    elif (new.get("LC_MESSAGES") or "").startswith("fr_"):
        del new["LC_MESSAGES"]                       # back from "French for everything"
    new = _simplify(new)
    return ["%s=%s" % (k, new[k]) for k in ORDER if k in new]


def preview_locale(country, option):
    """The locale whose formats the preview shows."""
    return country["second"] if option == "second" else country["default"]


def needed_locales(country, option):
    if option == "second":
        return [country["second"]]
    return [country["default"]]


def _simplify(d):
    """What localed writes: LC_* values equal to LANG are dropped."""
    lang = d.get("LANG")
    return {k: v for k, v in d.items() if k == "LANG" or v != lang}


def changes(items, conf):
    """True if SetLocale would change /etc/locale.conf."""
    c = _simplify(_clean(conf))
    return ["%s=%s" % (k, c[k]) for k in ORDER if k in c] != list(items)


def offset_text(zone, now=None):
    """'UTC−10', 'UTC+13', 'UTC+5:45' (U+2212 minus) for the zone right now."""
    from zoneinfo import ZoneInfo
    now = now or _dt.datetime.now(_dt.timezone.utc)
    off = now.astimezone(ZoneInfo(zone)).utcoffset() or _dt.timedelta()
    mins = int(off.total_seconds() // 60)
    sign = "+" if mins >= 0 else "−"
    h, m = divmod(abs(mins), 60)
    return "UTC%s%d%s" % (sign, h, (":%02d" % m) if m else "")


def local_time(zone, now=None):
    from zoneinfo import ZoneInfo
    now = now or _dt.datetime.now(_dt.timezone.utc)
    return now.astimezone(ZoneInfo(zone))


def own_formats(plasma_localerc_text):
    """The user chose their own formats in Plasma: [Formats] has keys other than
    LANG (Plasma writes LANG itself at the first sign-in) [verified 2026-12-09]."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read_string(plasma_localerc_text or "")
    except configparser.Error:
        return False
    if not cp.has_section("Formats"):
        return False
    return any(k != "LANG" for k in cp["Formats"])
