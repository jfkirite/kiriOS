"""Parsers for pacman 7.1 output (LC_ALL=C) and for sync database files.

All pure functions, unit-tested with fixtures in tests/fixtures/.
"""

import re
import tarfile

PRINT_FORMAT = "%r|%n|%v|%s|%l"     # repo|name|version|download size|file location

_NAME_RE = re.compile(r"[a-z0-9@_+][a-z0-9@._+-]*")
_VER_RE = re.compile(r"[A-Za-z0-9:._+~-]+")
_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "TiB": 1024 ** 4}


def valid_pkgname(n: str) -> bool:
    return bool(n) and len(n) <= 128 and bool(_NAME_RE.fullmatch(n))


def parse_print(text: str):
    """Lines from ``-Sup --print-format '%r|%n|%v|%s|%l'``.

    pacman prints size 0 and a file:// location for files already in a
    cachedir (§4.2), so the sum of sizes is what is left to download."""
    out = []
    for line in text.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 5:
            continue
        repo, name, ver, size, loc = parts
        if not (valid_pkgname(name) and _VER_RE.fullmatch(ver) and size.isdigit()
                and re.fullmatch(r"[a-z0-9_-]{1,64}", repo)):
            continue
        out.append({"repo": repo, "name": name, "version": ver, "size": int(size),
                    "url": loc, "cached": loc.startswith("file://")})
    return out


def parse_qu(text: str):
    """``pacman -Qu`` lines "name old -> new [ignored]" -> {name: (old, new)}."""
    out = {}
    for line in text.splitlines():
        m = re.fullmatch(r"(\S+) (\S+) -> (\S+)(?: \[ignored\])?", line.strip())
        if m and valid_pkgname(m.group(1)):
            out[m.group(1)] = (m.group(2), m.group(3))
    return out


def parse_removals(debug_text: str):
    """Packages pacman will remove (Replaces= or conflict resolution). pacman
    7.1 prints no "replacing"/"removing" line; with --debug it prints
    "debug: adding '<name>' to remove list" [verified 2026-12-09]."""
    names = []
    for m in re.finditer(r"adding '([^']+)' to remove list", debug_text):
        n = m.group(1)
        if valid_pkgname(n) and n not in names:
            names.append(n)
    return names


def parse_replacements(debug_text: str):
    """Names pacman searched replacements for (informational)."""
    return sorted(set(m.group(1) for m in
                      re.finditer(r"searching for replacements for (\S+)", debug_text)
                      if valid_pkgname(m.group(1))))


def parse_size(s: str) -> int:
    m = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*(B|KiB|MiB|GiB|TiB)\s*", s or "")
    if not m:
        raise ValueError("bad size %r" % s)
    return int(round(float(m.group(1)) * _UNITS[m.group(2)]))


def parse_info(text: str):
    """``pacman -Si``/``-Qi`` blocks -> list of {field: value} dicts.

    Continuation lines (wrapped lists) start with whitespace."""
    blocks, cur, key = [], {}, None
    for line in text.splitlines():
        if not line.strip():
            if cur:
                blocks.append(cur)
            cur, key = {}, None
            continue
        m = re.match(r"([A-Za-z][A-Za-z ]*?)\s*: (.*)$", line)
        if m and not line[0].isspace():
            key = m.group(1).strip()
            cur[key] = m.group(2).strip()
        elif key and line[0].isspace():
            cur[key] = (cur[key] + "  " + line.strip()).strip()
    if cur:
        blocks.append(cur)
    return blocks


def info_list(value: str):
    """A list field ("a  b>=1  c" or "None") -> list of strings."""
    if not value or value == "None":
        return []
    return [x for x in value.split() if x != "None"]


def parse_sl(text: str):
    """``pacman -Sl repo...`` -> list of (repo, name, version)."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and valid_pkgname(parts[1]):
            out.append((parts[0], parts[1], parts[2]))
    return out


def db_desc(path: str, name: str):
    """{FIELD: [values]} of package ``name`` in a sync DB, or None."""
    with tarfile.open(path, "r:*") as tf:
        for m in tf:
            if not m.isfile() or not m.name.endswith("/desc") or \
                    not m.name.startswith(name + "-"):
                continue
            f = tf.extractfile(m)
            if f is None:
                continue
            fields, key = {}, None
            for raw in f.read(1 << 20).decode("utf-8", "replace").splitlines():
                if raw.startswith("%") and raw.endswith("%"):
                    key = raw.strip("%")
                    fields[key] = []
                elif key and raw:
                    fields[key].append(raw)
            if fields.get("NAME", [""])[0] == name:
                return fields
    return None


def db_entries(path: str):
    """Yield (name, version, builddate) from a sync DB (gzip/zstd tar of desc
    files). Python's tarfile reads gzip; zstd DBs are not used by Arch today."""
    with tarfile.open(path, "r:*") as tf:
        for m in tf:
            if not m.isfile() or not m.name.endswith("/desc"):
                continue
            f = tf.extractfile(m)
            if f is None:
                continue
            fields, key = {}, None
            for raw in f.read().decode("utf-8", "replace").splitlines():
                if raw.startswith("%") and raw.endswith("%"):
                    key = raw.strip("%")
                    fields[key] = []
                elif key and raw:
                    fields[key].append(raw)
            try:
                bd = int(fields.get("BUILDDATE", ["0"])[0])
            except ValueError:
                bd = 0
            yield (fields.get("NAME", [""])[0], fields.get("VERSION", [""])[0], bd)


def db_newest_builddate(path: str) -> int:
    newest = 0
    for _n, _v, bd in db_entries(path):
        newest = max(newest, bd)
    return newest


def local_newest_builddate(local_dir: str) -> int:
    """Newest %BUILDDATE% of the installed packages (the clock rule, §4.1 step 3)."""
    import os
    newest = 0
    try:
        entries = os.listdir(local_dir)
    except OSError:
        return 0
    for e in entries:
        try:
            with open(os.path.join(local_dir, e, "desc"), encoding="utf-8",
                      errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines):
            if line == "%BUILDDATE%" and i + 1 < len(lines):
                try:
                    newest = max(newest, int(lines[i + 1]))
                except ValueError:
                    pass
                break
    return newest


def local_packages(local_dir: str):
    """{name: version} from /var/lib/pacman/local (dir names are name-ver-rel)."""
    import os
    out = {}
    try:
        entries = os.listdir(local_dir)
    except OSError:
        return out
    for e in entries:
        m = re.fullmatch(r"(.+)-([^-]+-[^-]+)", e)
        if m and os.path.isdir(os.path.join(local_dir, e)):
            out[m.group(1)] = m.group(2)
    return out


def pacman_log_since(path: str, offset: int) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def transaction_started(log_text: str) -> bool:
    return "[ALPM] transaction started" in log_text


_ACTIONS = r"(upgrading|installing|removing|reinstalling|downgrading)"
_PROGRESS_BAR = re.compile(r"\s*\(\s*([0-9]+)/([0-9]+)\)\s+" + _ACTIONS + r"\s+(\S+)")
# pacman 7.1 with --noprogressbar (and no TTY, as under our units) prints only
# "upgrading firefox..." with no "(n/m)" [K4, 2026-12-09]; the counter is then
# kept by the caller (ProgressCounter).
_PLAIN = re.compile(_ACTIONS + r" (\S+?)\.\.\.\s*$")


def progress_line(line: str):
    """"(12/37) upgrading firefox" -> (12, 37, 'upgrading', 'firefox');
    "upgrading firefox..." -> (None, None, 'upgrading', 'firefox')."""
    m = _PROGRESS_BAR.match(line)
    if m:
        return int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)
    m = _PLAIN.match(line.strip())
    if m:
        return None, None, m.group(1), m.group(2)
    return None


def hooks_line(line: str) -> bool:
    """pacman's hook phase starts (it prints the hook descriptions, never
    "running 'x.hook'"; that form is only in pacman.log)."""
    return line.strip().startswith(":: Running ") and "hooks" in line


class ProgressCounter:
    """Turns pacman's package lines into (n, of, action, package)."""

    def __init__(self, total: int):
        self.total = max(0, int(total or 0))
        self.n = 0

    def feed(self, line: str):
        pr = progress_line(line)
        if pr is None:
            return None
        n, of, action, pkg = pr
        if n is None:
            self.n += 1
            n, of = self.n, max(self.total, self.n)
        else:
            self.n = n
        return n, of, action, pkg


UPDATE_REPOS = ("core", "extra", "multilib", "kiri")


def conf_repos(text: str):
    """The repos kiri-update knows (core, extra, multilib, kiri) that are
    switched on in a pacman.conf text, in file order. [kiri] is left switched
    off on test builds (no hosted repo yet) and [multilib] may be missing on
    older installs, so nothing may assume either is there."""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*\[([^\]]+)\]\s*$", line)
        if m and m.group(1).strip() in UPDATE_REPOS and m.group(1).strip() not in out:
            out.append(m.group(1).strip())
    return out
