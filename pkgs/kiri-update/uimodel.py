"""What the updater window and tray show, decided from files only (design §3).

The window never runs pacman and never touches root files: root work goes
through the systemd units and kiri-update-admin (uibackend). Everything it
shows comes from world-readable files the root side writes:

  /run/kiri-update/status.json     summary, last result, backups (state.publish)
  /run/kiri-update/progress.json   download / install progress
  /run/kiri-update/boot.json       boot mode (safe, older-snapshot, restored, ...)
  /var/lib/kiri-update/plan.json   the plan (packages, sizes, hold, apps)
  /var/lib/kiri-update/state.json  last check, data use per month
  /var/log/kiri-update/journal.json  the install journal
  /etc/kiri/update.conf            settings

plus the running kiri-update-* units, NetworkManager and UPower (read by
uibackend). No Qt here: decide() is a pure function the unit tests drive.
"""

import datetime as _dt
import json
import os
import pwd

from .paths import P
from . import config as configmod, journal as journalmod, usb, util

USER_STATE_NAME = "kiri-update/user.json"

# Units the window starts, and the job kind each one is.
UNIT_KIND = {
    "kiri-update-check.service": "check",
    "kiri-update-check@metered.service": "check",
    "kiri-update-autocheck.service": "autocheck",
    "kiri-update-download.service": "download",
    "kiri-update-download@metered.service": "download",
    "kiri-update-download@system.service": "download",
    "kiri-update-download@metered-system.service": "download",
    "kiri-update-install.service": "install",
    "kiri-update-install@unprotected.service": "install",
    "kiri-update-apps.service": "apps",
    "kiri-update-apps@metered.service": "apps",
    "kiri-update-restore.service": "restore",
}
# Units a user may stop (design §9: a download changes nothing).
STOPPABLE = ("kiri-update-check.service", "kiri-update-check@metered.service",
             "kiri-update-download.service", "kiri-update-download@metered.service",
             "kiri-update-download@system.service",
             "kiri-update-download@metered-system.service",
             "kiri-update-apps.service", "kiri-update-apps@metered.service")
# Job priority when several kiri-update units are active at once.
_JOB_ORDER = ("restore", "install", "apps", "download", "check", "autocheck")

STALE_DAYS = 3


# ---- user-side state (~/.local/state/kiri-update/user.json) ---------------------------

def user_state_path():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"),
                                                           ".local", "state")
    return os.path.join(base, USER_STATE_NAME)


def load_user(path=None) -> dict:
    d = util.read_json(path or user_state_path(), {})
    return d if isinstance(d, dict) else {}


def save_user(d: dict, path=None) -> None:
    path = path or user_state_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except OSError:
        pass


# ---- USB sticks with kiriOS updates (design §7) ----------------------------------------

USB_SEEN_MAX = 20


def media_dir():
    """/run/media/<user>, where udisks mounts the user's USB sticks."""
    try:
        user = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        user = os.environ.get("USER") or str(os.getuid())
    return os.path.join(P.MEDIA, user)


def mounted_sticks():
    """[(label, path)] of USB drives and memory cards mounted under /run/media/<user>/.
    Internal disks that the desktop also mounts there (a Windows partition, a
    second hard disk) are left out: usb.removable(), the same check as usb-import."""
    d = media_dir()
    out = []
    try:
        names = sorted(os.listdir(d)) if d else []
    except OSError:
        names = []
    for n in names:
        path = os.path.join(d, n)
        if os.path.isdir(path) and (os.path.ismount(path) or P.root) and usb.removable(path):
            out.append((n, path))
    return out


def sticks_with_updates():
    """[(label, kiriOS-updates dir, manifest "created")] of the user's mounted
    sticks that carry kiriOS updates (a manifest.json, written last by the export)."""
    out = []
    for label, path in mounted_sticks():
        m = os.path.join(path, "kiriOS-updates", "manifest.json")
        if os.path.isfile(m) and not os.path.islink(m):
            try:
                with open(m, encoding="utf-8") as f:
                    created = json.load(f).get("created")
            except (OSError, ValueError, AttributeError):
                created = None
            out.append((label, os.path.join(path, "kiriOS-updates"), created))
    return out


def stick_key(stick) -> str:
    """One stick with one set of updates: a stick made again later is new."""
    _label, path, created = stick
    return "%s|%s" % (path, created or "")


def unseen_sticks(s, user):
    seen = set((user or {}).get("usb_seen") or [])
    return [st for st in (s.get("usb") or []) if stick_key(st) not in seen]


def mark_sticks_seen(user, sticks) -> bool:
    """Remember sticks the user has already been shown (or just made on this PC),
    so the tray does not offer them again. Returns True if anything changed."""
    seen = list(user.get("usb_seen") or [])
    changed = False
    for st in sticks:
        k = stick_key(st)
        if k not in seen:
            seen.append(k)
            changed = True
    if changed:
        user["usb_seen"] = seen[-USB_SEEN_MAX:]
    return changed


# ---- reading the files -------------------------------------------------------------

def _json(path, default):
    v = util.read_json(path, default)
    return v if isinstance(v, type(default)) else default


def read_files() -> dict:
    """Everything the window needs from disk (cheap; read every second)."""
    try:
        cfg = configmod.load()
    except Exception:
        cfg = configmod.Config({s: dict(d) for s, d in configmod.DEFAULTS.items()})
    return {
        "live": os.path.exists(P.ARCHISO),
        "status": _json(P.STATUS, {}),
        "progress": _json(P.PROGRESS, {}),
        "boot": _json(P.BOOT_JSON, {}),
        "plan": util.read_json(P.PLAN, None),
        "plan_stale": os.path.exists(P.PLAN_STALE),
        "state": _json(P.STATE, {}),
        "journal": journalmod.load(),
        "config": cfg,
        "boot_id": util.boot_id(),
        "protected": protected(),
        "usb": sticks_with_updates(),
    }


def protected() -> bool:
    """/ is btrfs with a snapper "root" config (same rule as disk.protected)."""
    try:
        with open(P.PROC + "/self/mounts", encoding="utf-8") as f:
            fs = None
            for line in f:
                parts = line.split()
                if len(parts) > 2 and parts[1] == "/":
                    fs = parts[2]
    except OSError:
        fs = None
    return fs == "btrfs" and os.path.exists(P.root + "/etc/snapper/configs/root")


# ---- small facts -------------------------------------------------------------------

def job_of(running):
    """(kind, unit) of the most important active kiri-update unit, or (None, None)."""
    best = None
    for u in running or ():
        k = UNIT_KIND.get(u)
        if k and (best is None or _JOB_ORDER.index(k) < _JOB_ORDER.index(best[0])):
            best = (k, u)
    return best or (None, None)


def flatpak_ops(plan):
    f = (plan or {}).get("flatpak") or {}
    return [o for o in f.get("ops") or [] if not o.get("skipped")]


def app_updates(plan):
    """Flatpak updates (apps, and runtimes and extensions: one per ref)."""
    return [o for o in flatpak_ops(plan) if o.get("type", "update") == "update"]


def is_app(op) -> bool:
    """A real app ("app/org.libreoffice.LibreOffice/..."), not a runtime,
    Locale or GL extension that apps share."""
    return str(op.get("ref") or "").startswith("app/")


def real_apps(plan):
    return [o for o in app_updates(plan) if is_app(o)]


def shared_parts(plan):
    return [o for o in app_updates(plan) if not is_app(o)]


def apps_shown_count(plan) -> int:
    """What the user counts as app updates: real apps, or 1 for "shared app
    parts" when only runtimes/extensions change."""
    n = len(real_apps(plan))
    return n if n or not shared_parts(plan) else 1


def app_id(ref) -> str:
    parts = str(ref or "").split("/")
    return parts[1] if len(parts) > 1 else str(ref or "")


def app_name(ref, langs=None) -> str:
    """The name people know ("LibreOffice"): Name[lang]= or Name= from the app's
    exported .desktop file (world-readable), else the last part of its ID."""
    aid = app_id(ref)
    if langs is None:
        langs = []
        for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
            v = os.environ.get(var)
            if v:
                for x in v.split(":"):
                    x = x.split(".")[0]
                    if x and x not in ("C", "POSIX"):
                        langs += [x, x.split("_")[0]]
                break
    for base in ("/var/lib/flatpak/exports/share/applications",
                 os.path.expanduser("~/.local/share/flatpak/exports/share/applications")):
        path = os.path.join(P.root + base if base.startswith("/var") else base,
                            aid + ".desktop")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read(65536)
        except OSError:
            continue
        names, in_entry = {}, False
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("["):
                in_entry = s == "[Desktop Entry]"
                continue
            if in_entry and s.startswith("Name") and "=" in s:
                k, v = s.split("=", 1)
                k = k.strip()
                if k == "Name":
                    names[None] = v.strip()
                elif k.startswith("Name[") and k.endswith("]"):
                    names[k[5:-1]] = v.strip()
        for lg in list(langs) + [None]:
            if names.get(lg):
                return names[lg]
    tail = aid.rsplit(".", 1)[-1]
    return tail or aid


def system_count(plan) -> int:
    if not plan or plan.get("installed"):
        return 0
    return int(plan.get("count") or 0)


def apps_bytes(plan) -> int:
    f = (plan or {}).get("flatpak") or {}
    return 0 if f.get("pulled") else int(f.get("download_bytes") or 0)


def system_bytes(plan) -> int:
    """What is still to download for the system part (0 once downloaded)."""
    if not plan or plan.get("downloaded") or not system_count(plan):
        return 0
    return int(plan.get("download_bytes") or 0)


def remaining_bytes(plan) -> int:
    return system_bytes(plan) + apps_bytes(plan)


def data_used_this_month(state, now=None) -> int:
    key = util.month_key(now) if now is not None else util.month_key()
    m = ((state or {}).get("data_use") or {}).get(key) or {}
    return sum(int(v) for v in m.values() if isinstance(v, (int, float)))


def plan_age_days(plan, now):
    d = util.parse_iso((plan or {}).get("created"))
    if d is None:
        return None
    return (now - d).total_seconds() / 86400.0


def days_since_check(state, now):
    d = util.parse_iso((state or {}).get("last_check"))
    if d is None:
        return None
    return int((now - d).total_seconds() // 86400)


def restored_this_boot(s) -> bool:
    j = s.get("journal") or {}
    return j.get("phase") == "restored" and bool(j.get("restored_boot_id")) and \
        j.get("restored_boot_id") == s.get("boot_id")


def needs_connection_answer(net, user) -> bool:
    """The connection's cost is unknown (NM only guesses) and the user was not
    asked about it yet (design §5: asked once per connection UUID)."""
    if not net or not net.get("uuid") or net.get("cost") != "unknown":
        return False
    return net["uuid"] not in set((user or {}).get("asked", []))


def finish_pending(j, boot_id, mode) -> bool:
    """The package manager finished without error in THIS boot, but finish has not run
    (same rule as install.finish_pending and restore.decision's
    "finish-pending"): the install unit finishes it; restore refuses."""
    return (j or {}).get("phase") == "installed" and j.get("pacman_rc") == 0 and         bool(j.get("id")) and bool(boot_id) and j.get("boot_id") == boot_id and         (mode or "normal") == "normal"


# ---- the page decision ---------------------------------------------------------------

def decide(s, user=None, now=None):
    """(page id, data) for the window, from read_files() plus "running"
    (active unit names), "net" and "power". Pages are listed in uiwindow."""
    user = user or {}
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if s.get("live"):
        return "live", {}
    boot = s.get("boot") or {}
    j = s.get("journal") or {}
    plan = s.get("plan")
    kind, unit = job_of(s.get("running"))
    if kind == "restore":
        return "restoring", {"unit": unit}
    if kind == "install":
        return "installing", {"unit": unit}
    if kind == "apps":
        return "apps-running", {"unit": unit}
    if kind == "download":
        return "downloading", {"unit": unit}
    if kind in ("check", "autocheck"):
        return "checking", {"unit": unit}

    mode = boot.get("mode")
    if mode == "safe":
        return "safe-boot", {"snapshot": boot.get("snapshot"), "started": j.get("started")}
    if restored_this_boot(s):
        return "reboot-needed", {}
    if mode == "older-snapshot":
        return "older-snapshot", {"snapshot": boot.get("snapshot")}

    phase = j.get("phase")
    if phase in ("armed", "installing", "installed", "failed-checks") and j.get("unprotected"):
        # No safety copy to go back to: the only way out is finishing the
        # update (install@unprotected retries these phases, journal.UNPROTECTED_RETRY).
        return "unfinished-unprotected", {}
    if finish_pending(j, s.get("boot_id"), mode):
        return "finish-pending", {}
    if phase == "failed-checks":
        return "failed-checks", {"reasons": j.get("reasons")}
    if phase in ("armed", "installing", "installed"):
        return "unfinished", {"started": j.get("started")}

    if mode == "restored" and user.get("ack_restored") != s.get("boot_id"):
        return "repaired", {"restored": boot.get("restored") or {}}

    if phase in ("done", "checks-passed") and j.get("boot_id") == s.get("boot_id") and \
            (plan or {}).get("restart_needed") and user.get("ack_finished") != j.get("id"):
        return "finished", {"restart": True, "id": j.get("id")}

    if plan is None or not (s.get("state") or {}).get("last_check"):
        return "never-checked", {}
    sys_n = system_count(plan)
    apps = app_updates(plan)
    if sys_n == 0 and not apps:
        return "uptodate", {}
    if sys_n and (plan.get("blocked") or {}).get("code") == "needs-maintainer":
        return "needs-maintainer", {"apps": len(apps)}
    if sys_n and (plan.get("hold") or {}).get("held"):
        return "hold", {"apps": len(apps), "reasons": plan["hold"].get("reasons") or []}
    return "plan", {"stale": bool(s.get("plan_stale")) or
                    (plan_age_days(plan, now) or 0) > STALE_DAYS}


# ---- the tray --------------------------------------------------------------------------

def attention(s, user=None, now=None):
    """(key, title, message) when the tray should show itself, else None.

    The key changes when there is something new, so each notification pops up
    once; the icon stays while the attention lasts."""
    from .uitext import _, not_checked_for, tray_ready
    user = user or {}
    now = now or _dt.datetime.now(_dt.timezone.utc)
    page, data = decide(s, user, now)
    j = s.get("journal") or {}
    plan = s.get("plan") or {}
    if page in ("downloading", "installing", "restoring", "apps-running"):
        return ("job-" + page, None, None)
    if page == "safe-boot":
        return ("safe-" + str(data.get("snapshot")), _("Your computer started from the safety "
                                                        "copy"),
                _("The last update did not finish. Click to repair the computer."))
    if page in ("unfinished", "unfinished-unprotected", "failed-checks", "finish-pending"):
        return ("unfinished-" + str(j.get("id")), _("The last update did not finish"),
                _("Click to see what to do."))
    if page == "reboot-needed":
        return ("reboot-" + str(s.get("boot_id")), _("Restart the computer"),
                _("Restart the computer to finish going back to the earlier version."))
    if page == "older-snapshot":
        return ("older-" + str(s.get("boot_id")), _("You started an older version of kiriOS"),
                _("Click for more information."))
    if page == "repaired":
        return ("repaired-" + str(s.get("boot_id")), _("Your computer is repaired"),
                _("Click to finish the update."))
    if page == "finished":
        return ("finished-" + str(data.get("id")), _("Restart the computer"),
                _("All updates are installed. Restart the computer to finish."))
    usb = unseen_sticks(s, user)
    if usb and not s.get("live"):
        # Design §7: a stick with kiriOS updates was plugged in. Only offered;
        # nothing is copied or installed until the user chooses to.
        return ("usb-" + stick_key(usb[0]), _("Updates found on this USB stick"),
                _("Open Updates to install them from the stick."))
    if needs_connection_answer(s.get("net"), user) and \
            s["config"].get("check.schedule") != "manual":
        return ("ask-" + s["net"]["uuid"], _("Is this internet connection unlimited?"),
                _("Click to answer. kiriOS only checks for updates by itself on unlimited "
                  "connections."))
    if page == "plan":
        n = system_count(plan) + apps_shown_count(plan)
        size = remaining_bytes(plan)
        msg = tray_ready(n, size, downloaded=size == 0, cost=(s.get("net") or {}).get("cost"))
        return ("plan-" + str(plan.get("created")), _("Updates are ready"), msg)
    remind = s["config"].getint("check.remind_after_days")
    days = days_since_check(s.get("state"), now)
    if page in ("uptodate", "never-checked", "hold", "needs-maintainer") and days is not None \
            and days >= remind:
        return ("remind-%d" % (days // 7), _("Check for updates"), not_checked_for(days))
    return None
