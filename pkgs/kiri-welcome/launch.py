"""Every program kiri-welcome starts, in one allow-list (design §2 principle 5).

Child processes are always started from an argv list (QProcess or
subprocess, never a shell) whose first element is an absolute path from
PROGRAMS, and whose arguments pass that program's checker below. backend.py
calls require() before it starts anything, so a programming mistake or odd
user text can never start another program or slip in an option.

pkexec appears in exactly two forms (design §9, §15 A10):
  pkexec /usr/bin/kiri-hwdetect --install [--allow-metered]
  pkexec /usr/lib/kiri-update/kiri-update-admin set-connection-cost UUID unlimited|metered

The functions at the bottom build the argv lists the window uses.
"""

import json
import os
import re

from .paths import P

# key -> (absolute path, Arch or kiriOS package that ships it)
PROGRAMS = {
    "kcmshell6": ("/usr/bin/kcmshell6", "kcmutils"),
    "systemsettings": ("/usr/bin/systemsettings", "systemsettings"),
    "print-queue": ("/usr/bin/plasma-print-queue", "print-manager"),
    "skanpage": ("/usr/bin/skanpage", "skanpage"),
    "system-config-printer": ("/usr/bin/system-config-printer", "system-config-printer"),
    "firefox": ("/usr/bin/firefox", "firefox"),
    "dolphin": ("/usr/bin/dolphin", "dolphin"),
    "discover": ("/usr/bin/plasma-discover", "discover"),
    "plasma-welcome": ("/usr/bin/plasma-welcome", "plasma-welcome"),
    "xdg-open": ("/usr/bin/xdg-open", "xdg-utils"),
    "gtk-launch": ("/usr/bin/gtk-launch", "gtk3"),
    "kiri-update": ("/usr/bin/kiri-update", "kiri-update"),
    "kiri-update-busy": ("/usr/lib/kiri-update/kiri-update-busy", "kiri-update"),
    "kiri-hwdetect": ("/usr/bin/kiri-hwdetect", "kiri-hwdetect"),
    "pkexec": ("/usr/bin/pkexec", "polkit"),
    "pacman": ("/usr/bin/pacman", "pacman"),
    "flatpak": ("/usr/bin/flatpak", "flatpak"),
    "worker": ("/usr/lib/kiri-welcome/kiri-welcome-flatpak", "kiri-welcome"),
    "systemctl": ("/usr/bin/systemctl", "systemd"),
    "busctl": ("/usr/bin/busctl", "systemd"),
    "locale": ("/usr/bin/locale", "glibc"),
}
PATHS = {path: key for key, (path, _pkg) in PROGRAMS.items()}

KCMS = ("kcm_printer_manager", "kcm_pulseaudio", "kcm_keyboard", "kcm_clock",
        "kcm_regionandlang", "kcm_users", "kcm_app-permissions")
# Settings page -> package that ships it [verified with pacman -F, Plasma 6.8.4].
KCM_PACKAGES = {"kcm_printer_manager": "print-manager", "kcm_pulseaudio": "plasma-pa",
                "kcm_keyboard": "plasma-desktop", "kcm_clock": "plasma-desktop",
                "kcm_regionandlang": "plasma-workspace", "kcm_users": "plasma-workspace",
                "kcm_app-permissions": "flatpak-kcm"}
UPDATE_PAGES = ("lan", "mirrors", "usb", "usb-export", "undo", "free-space", "settings")
HWDETECT = "/usr/bin/kiri-hwdetect"
ADMIN = "/usr/lib/kiri-update/kiri-update-admin"
INSTALL_DESKTOP_ID = "kiri-install"
# Graphics settings apps kiri-hwdetect may install (desktop id, shown name;
# names are brand names, not translated) [verified with pacman -Fl, 2026-12-10:
# nvidia-settings 620.85.02, lact 0.10.1]. Started with gtk-launch when installed.
GPU_TOOLS = (("nvidia-settings", "NVIDIA Settings"),
             ("io.github.ilya_zlobintsev.LACT", "LACT"))
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PKG_RE = re.compile(r"[a-z0-9@_+][a-z0-9@._+-]{0,127}")
APP_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}")
ZONE_RE = re.compile(r"[A-Z][A-Za-z_]+/[A-Z][A-Za-z_]+")
LOCALE_ITEM_RE = re.compile(r"(LANG|LC_(TIME|NUMERIC|MONETARY|PAPER|MEASUREMENT|ADDRESS|NAME|"
                            r"TELEPHONE|IDENTIFICATION|COLLATE|CTYPE|MESSAGES))="
                            r"([a-z]{2,3}_[A-Z]{2}(\.UTF-8)?|C|C\.UTF-8|POSIX)")
BLOCK_RE = re.compile(r"/org/freedesktop/UDisks2/block_devices/[A-Za-z0-9_]{1,64}")
WEB_URL_RE = re.compile(r"https://[A-Za-z0-9.-]+(/[A-Za-z0-9._~/%?=&#+-]*)?")
GUIDE_URL_RE = re.compile(r"file:///usr/share/doc/kirios/user-guide\.html(#[a-z0-9-]{1,40})?")

UDISKS = ("org.freedesktop.UDisks2",)
_BUS_SYS = "--system"


class NotAllowed(ValueError):
    pass


def _safe_text(s):
    return isinstance(s, str) and s != "" and not any(ord(c) < 32 or ord(c) == 127 for c in s)


def app_ids():
    """The Flatpak IDs in the root-owned apps.json (the only IDs ever used)."""
    try:
        with open(os.path.join(P.DATA, "apps.json"), encoding="utf-8") as f:
            return [a["id"] for a in json.load(f)["apps"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def country_zones():
    try:
        with open(os.path.join(P.DATA, "countries.json"), encoding="utf-8") as f:
            return {z for c in json.load(f)["countries"] for z in c["zones"]}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def _dolphin_target(t):
    if not _safe_text(t):
        return False
    if t.startswith("smb://"):
        return " " not in t
    return t.startswith("/") and "/../" not in t + "/"


def _check_busctl(a):
    a = list(a)
    if a[:3] == [_BUS_SYS, "--json=short", "call"] and a[3:] == [
            "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
            "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"]:
        return True
    if a[:4] == [_BUS_SYS, "--json=short", "--timeout=120", "call"] and len(a) >= 10:
        rest = a[4:]
        if rest[0] == "org.freedesktop.UDisks2" and BLOCK_RE.fullmatch(rest[1]) and \
                rest[2:5] == ["org.freedesktop.UDisks2.Filesystem", "Mount", "a{sv}"]:
            return rest[5:] in (["0"], ["1", "options", "s", "ro"])
        return False
    if a[:3] == [_BUS_SYS, "--timeout=300", "call"] and len(a) >= 8:
        rest = a[3:]
        if rest[:4] == ["org.freedesktop.timedate1", "/org/freedesktop/timedate1",
                        "org.freedesktop.timedate1", "SetTimezone"]:
            return rest[4:] and rest[4] == "sb" and len(rest) == 7 and \
                rest[5] in country_zones() and rest[6] == "true"
        if rest[:4] == ["org.freedesktop.locale1", "/org/freedesktop/locale1",
                        "org.freedesktop.locale1", "SetLocale"]:
            if len(rest) < 7 or rest[4] != "asb" or not rest[5].isdigit():
                return False
            n = int(rest[5])
            items = rest[6:-1]
            return 1 <= n <= 13 and len(items) == n and rest[-1] == "true" and \
                all(LOCALE_ITEM_RE.fullmatch(i) for i in items) and \
                len({i.split("=")[0] for i in items}) == n
        return False
    if a == ["--user", "call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logout"] or \
            a == ["--user", "call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown",
                  "logoutAndReboot"]:
        return True
    return a == [_BUS_SYS, "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                 "org.freedesktop.login1.Manager", "Reboot", "b", "true"]


def _check_flatpak(a):
    a = list(a)
    if a == ["remotes", "--system", "--columns=name,subset"]:
        return True
    if a in (["remote-modify", "--system", "--subset=", "flathub"],
             ["remote-modify", "--system", "--subset=verified", "flathub"]):
        return True
    if a == ["update", "--appstream", "--system", "--noninteractive", "flathub"]:
        return True
    return len(a) == 2 and a[0] == "run" and a[1] in app_ids()


def _check_worker(a):
    a = list(a)
    ids = app_ids()
    if a and a[0] == "status":
        return all(x in ids for x in a[1:])
    return len(a) == 2 and a[0] in ("plan", "install") and a[1] in ids


def _check_pkexec(a):
    a = list(a)
    if a in ([HWDETECT, "--install"], [HWDETECT, "--install", "--allow-metered"]):
        return True
    return len(a) == 4 and a[:2] == [ADMIN, "set-connection-cost"] and \
        bool(UUID_RE.fullmatch(a[2])) and a[3] in ("unlimited", "metered")


def _check_pacman(a):
    a = list(a)
    return a[:4] == ["-Sp", "--print-format", "%s %f", "--"] and len(a) > 4 and \
        all(PKG_RE.fullmatch(p) for p in a[4:])


CHECKS = {
    "kcmshell6": lambda a: len(a) == 1 and a[0] in KCMS,
    "systemsettings": lambda a: len(a) == 1 and a[0] in KCMS,
    "print-queue": lambda a: not a,
    "skanpage": lambda a: not a,
    "system-config-printer": lambda a: not a,
    "discover": lambda a: not a,
    "plasma-welcome": lambda a: not a,
    "firefox": lambda a: len(a) == 2 and a[0] == "--" and bool(WEB_URL_RE.fullmatch(a[1])),
    "dolphin": lambda a: len(a) == 3 and a[:2] == ["--new-window", "--"] and
    _dolphin_target(a[2]),
    "xdg-open": lambda a: len(a) == 1 and bool(GUIDE_URL_RE.fullmatch(a[0])),
    "gtk-launch": lambda a: list(a) == [INSTALL_DESKTOP_ID] or
    (len(a) == 1 and a[0] in [t[0] for t in GPU_TOOLS]),
    "kiri-update": lambda a: not a or (len(a) == 1 and a[0].startswith("--page=") and
                                       a[0][7:] in UPDATE_PAGES),
    "kiri-update-busy": lambda a: not a,
    "kiri-hwdetect": lambda a: list(a) in (["--json"], ["--check"]),
    "pkexec": _check_pkexec,
    "pacman": _check_pacman,
    "flatpak": _check_flatpak,
    "worker": _check_worker,
    "systemctl": lambda a: list(a) == ["is-enabled", "cups.socket"],
    "busctl": _check_busctl,
    "locale": lambda a: list(a) == ["-a"],
}


def require(argv):
    """Raise NotAllowed unless argv is an allowed program with allowed arguments."""
    if not isinstance(argv, (list, tuple)) or not argv:
        raise NotAllowed("empty command")
    key = PATHS.get(argv[0])
    if key is None:
        raise NotAllowed("program not in the allow-list: %r" % (argv[0],))
    args = list(argv[1:])
    if not all(isinstance(x, str) for x in args) or not CHECKS[key](args):
        raise NotAllowed("arguments not allowed for %s: %r" % (key, args))
    return list(argv)


def allowed(argv):
    try:
        require(argv)
        return True
    except NotAllowed:
        return False


def cmd(key, *args):
    return require([PROGRAMS[key][0]] + [str(a) for a in args])


# ---- the commands the window uses ------------------------------------------------------

def kcm(name):
    return cmd("kcmshell6", name)


def firefox(url):
    return cmd("firefox", "--", url)


def dolphin(target):
    return cmd("dolphin", "--new-window", "--", target)


def kiri_update(page=None):
    return cmd("kiri-update", "--page=" + page) if page else cmd("kiri-update")


def hwdetect_install(allow_metered=False):
    return cmd("pkexec", HWDETECT, "--install", *(["--allow-metered"] if allow_metered else []))


def set_connection_cost(uuid, cost):
    return cmd("pkexec", ADMIN, "set-connection-cost", uuid, cost)


def pacman_sizes(pkgs):
    return cmd("pacman", "-Sp", "--print-format", "%s %f", "--", *pkgs)


def gpu_tool(desktop_id):
    return cmd("gtk-launch", desktop_id)


def guide(anchor=None):
    return cmd("xdg-open", "file://" + "/usr/share/doc/kirios/user-guide.html" +
               ("#" + anchor if anchor else ""))


def udisks_objects():
    return cmd("busctl", _BUS_SYS, "--json=short", "call", "org.freedesktop.UDisks2",
               "/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager",
               "GetManagedObjects")


def udisks_mount(block_path, read_only=False):
    opts = ["1", "options", "s", "ro"] if read_only else ["0"]
    return cmd("busctl", _BUS_SYS, "--json=short", "--timeout=120", "call",
               "org.freedesktop.UDisks2", block_path, "org.freedesktop.UDisks2.Filesystem",
               "Mount", "a{sv}", *opts)


def set_timezone(zone):
    return cmd("busctl", _BUS_SYS, "--timeout=300", "call", "org.freedesktop.timedate1",
               "/org/freedesktop/timedate1", "org.freedesktop.timedate1", "SetTimezone", "sb",
               zone, "true")


def set_locale(items):
    return cmd("busctl", _BUS_SYS, "--timeout=300", "call", "org.freedesktop.locale1",
               "/org/freedesktop/locale1", "org.freedesktop.locale1", "SetLocale", "asb",
               str(len(items)), *items, "true")


def logout(reboot=False):
    return cmd("busctl", "--user", "call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown",
               "logoutAndReboot" if reboot else "logout")


def logind_reboot():
    return cmd("busctl", _BUS_SYS, "call", "org.freedesktop.login1", "/org/freedesktop/login1",
               "org.freedesktop.login1.Manager", "Reboot", "b", "true")
