"""Shared helpers for the kiri-welcome tests (not installed)."""

import array
import ast
import gettext
import io
import json
import os
import re
import shutil
import struct
import tempfile
import unittest

from kiri_welcome.paths import P

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
UI_FILES = ("uitext.py", "uiwindow.py", "uimain.py")
MARK_L, MARK_R = "⟦", "⟧"


class RootTest(unittest.TestCase):
    """A fake root with the package's data files; XDG_CONFIG_HOME in it too."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kiri-welcome-test-")
        P.rebase(self.tmp, data=PKG)
        self.old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = os.path.join(self.tmp, "home", ".config")
        os.makedirs(os.environ["XDG_CONFIG_HOME"], exist_ok=True)
        os.makedirs(os.path.join(self.tmp, "etc"), exist_ok=True)
        self.set_zone("Pacific/Rarotonga")
        self.write("etc/locale.conf", "LANG=en_NZ.UTF-8\nLC_TIME=en_NZ.UTF-8\n")

    def tearDown(self):
        P.rebase("")
        if self.old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self.old_xdg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel, text):
        path = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def set_zone(self, zone):
        link = os.path.join(self.tmp, "etc", "localtime")
        if os.path.lexists(link):
            os.remove(link)
        os.symlink("/usr/share/zoneinfo/" + zone, link)

    @property
    def rc(self):
        return os.path.join(os.environ["XDG_CONFIG_HOME"], "kiri-welcomerc")


# ---- translatable strings -----------------------------------------------------------------

def source_msgids(files=UI_FILES):
    out = set()
    for name in files:
        with open(os.path.join(PKG, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            args = node.args
            if node.func.id in ("_", "N_") and args and isinstance(args[0], ast.Constant) \
                    and isinstance(args[0].value, str):
                out.add(args[0].value)
            # pgettext(context, msgid): stored as "context\x04msgid", as in a .mo file.
            if node.func.id == "pgettext" and len(args) >= 2 and all(
                    isinstance(a, ast.Constant) and isinstance(a.value, str) for a in args[:2]):
                out.add(args[0].value + "\x04" + args[1].value)
            if node.func.id == "ngettext" and len(args) >= 2 and all(
                    isinstance(a, ast.Constant) and isinstance(a.value, str) for a in args[:2]):
                out.add((args[0].value, args[1].value))
    return out


def data_msgids():
    out = set()
    with open(os.path.join(PKG, "apps.json"), encoding="utf-8") as f:
        for a in json.load(f)["apps"]:
            out |= {a["name"], a["note"], a["category"]}
    with open(os.path.join(PKG, "countries.json"), encoding="utf-8") as f:
        c = json.load(f)
    out |= {x["name"] for x in c["countries"]}
    out |= set(c["zone_names"].values()) | set(c["locale_names"].values())
    with open(os.path.join(PKG, "printers.json"), encoding="utf-8") as f:
        for b in json.load(f)["brands"]:
            out |= {b["name"], b["text"]}
    return out


def _unquote(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def pot_msgids(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    entries, cur, key = [], {}, None
    for line in lines + [""]:
        if not line.strip():
            if cur:
                entries.append(cur)
            cur, key = {}, None
            continue
        if line.startswith("#"):
            continue
        m = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?) "(.*)"$', line)
        if m:
            key = m.group(1)
            cur[key] = _unquote(m.group(2))
        elif line.startswith('"') and key:
            cur[key] += _unquote(line[1:-1])
    out = set()
    for e in entries:
        if e.get("msgid"):
            mid = e["msgid"] if "msgctxt" not in e else e["msgctxt"] + "\x04" + e["msgid"]
            out.add((mid, e["msgid_plural"]) if "msgid_plural" in e else mid)
    return out


# ---- a fake locale (every string wrapped in a marker, macrons on vowels, ~40 % longer) ----

_MACRON = str.maketrans("aeiouAEIOU", "āēīōūĀĒĪŌŪ")


def pseudo(s, form=None):
    parts = re.split(r"(\{[a-z_]+\})", s)
    body = "".join(p if p.startswith("{") else p.translate(_MACRON) for p in parts)
    # Padding in short words, like real text (a long unbroken run could not wrap).
    pad = " ".join(["~~~~"] * max(1, len(s) * 2 // 25))
    return MARK_L + (form + ":" if form else "") + body + pad + MARK_R


def make_mo(catalog):
    keys = sorted(catalog)
    ids = strs = b""
    offsets = []
    for k in keys:
        kb, vb = k.encode("utf-8"), catalog[k].encode("utf-8")
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b"\0"
        strs += vb + b"\0"
    n = len(keys)
    keystart = 7 * 4 + 16 * n
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    head = struct.pack("Iiiiiii", 0x950412de, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    return head + array.array("i", koffsets).tobytes() + \
        array.array("i", voffsets).tobytes() + ids + strs


def pseudo_translations():
    cat = {"": "Content-Type: text/plain; charset=UTF-8\n"
               "Plural-Forms: nplurals=3; plural=(n==1 ? 0 : n==2 ? 1 : 2);\n"}
    for m in source_msgids() | data_msgids():
        if isinstance(m, tuple):
            cat[m[0] + "\0" + m[1]] = "\0".join(
                (pseudo(m[0], "1"), pseudo(m[1], "2"), pseudo(m[1], "n")))
        else:
            cat[m] = pseudo(m.split("\x04")[-1])
    return gettext.GNUTranslations(io.BytesIO(make_mo(cat)))


def null_translations():
    return gettext.NullTranslations()
