"""/usr/lib/kiri-update/kiri-update-admin: pkexec target with validated
arguments (design §9). One polkit action per verb (matched on argv[1] with the
org.freedesktop.policykit.exec.argv1 annotation):

  undo N                                  auth_admin_keep  (pre/single snapshot of root)
  set KEY VALUE                           auth_admin_keep  (allow-listed keys only)
  set-protected KEY VALUE                 auth_admin       (feed URL, nonadmin_can_install)
  lan-cache auto|off|forget-pinned        auth_admin_keep
  lan-cache address HOST[:PORT]           auth_admin_keep
  cache-server on|off CONNECTION-UUID [unlimited]   auth_admin_keep
  rank-mirrors                            auth_admin_keep
  usb-import DIR                          auth_admin_keep  (under /run/media/<caller>/)
  free-space downloads|backups|aggressive auth_admin_keep
  set-connection-cost UUID unlimited|metered   any active local user, no password;
                                          UUID must be the active primary connection
  start-install system|apps               auth_admin_keep  (install / apps unit, for
                                          users polkit does not let start them directly)
  start-unprotected                       auth_admin_keep  (install@unprotected: no safety copies)
  start-paid check|download|download-system|apps   auth_admin_keep  (the @metered units)

The start-* verbs exist so that the password dialog shows kiriOS's own
plain-English, translatable message (org.kirios.update.policy) instead of
systemd's "Authentication is required to start '<unit>'". They only start a
fixed unit (systemctl start --no-block); the helper in that unit enforces every
rule itself, exactly as when the window starts it over D-Bus.

Everything is checked here again, whatever polkit decided: fixed verbs, exact
argument counts, enums, numbers ^[0-9]{1,6}$, host and path rules.
"""

import json
import os
import pwd
import re
import subprocess
import sys

from .codes import EXIT, KiriError
from .paths import P
from . import config as configmod, locks, util

N_RE = re.compile(r"[0-9]{1,6}")
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
VERBS = ("undo", "set", "set-protected", "lan-cache", "cache-server", "rank-mirrors",
         "usb-import", "free-space", "set-connection-cost", "start-install",
         "start-unprotected", "start-paid")

# start-* verbs: argument -> the one unit it may start.
START_UNITS = {
    "start-install": {"system": "kiri-update-install.service",
                      "apps": "kiri-update-apps.service"},
    "start-unprotected": {None: "kiri-update-install@unprotected.service"},
    "start-paid": {"check": "kiri-update-check@metered.service",
                   "download": "kiri-update-download@metered.service",
                   "download-system": "kiri-update-download@metered-system.service",
                   "apps": "kiri-update-apps@metered.service"},
}

# Verbs that change the system: refused after a restore until the reboot.
REBOOT_FIRST = ("undo", "rank-mirrors", "usb-import", "free-space")

AVAHI_SRC = "/usr/share/kiri-cache-server/kiri-cache.service"
AVAHI_DST = "/etc/avahi/services/kiri-cache.service"
PACOLOCO_CONF = "/etc/kiri/pacoloco.yaml"
CACHE_TOOL = "/usr/lib/kiri-cache-server/kiri-cache-server"
# The connection the admin chose (root-side; kiri-cache-server opens the port
# only for its subnet).
OFFICE_CONN = "/var/lib/kiri-cache-server/connection"
ZONE = "kiri-office"
NOT_OFFICE_TYPES = ("vpn", "wireguard", "loopback", "tun", "ip-tunnel")


def validate(argv):
    """Strict validation -> (verb, args). Raises KiriError('invalid'/'usage')."""
    if not argv or argv[0] not in VERBS:
        raise KiriError("usage")
    verb, a = argv[0], argv[1:]

    def need(n):
        if len(a) != n:
            raise KiriError("usage", {"verb": verb})

    if verb == "undo":
        need(1)
        if not N_RE.fullmatch(a[0]) or int(a[0]) == 0:
            raise KiriError("invalid", {"n": a[0][:10]})
        return verb, [int(a[0])]
    if verb == "set":
        need(2)
        if a[0] not in configmod.SET_KEYS:
            raise KiriError("invalid", {"key": a[0][:40]})
        return verb, [a[0], configmod.validate(a[0], a[1])]
    if verb == "set-protected":
        need(2)
        if a[0] not in configmod.PROTECTED_KEYS:
            raise KiriError("invalid", {"key": a[0][:40]})
        return verb, [a[0], configmod.validate(a[0], a[1])]
    if verb == "lan-cache":
        if a and a[0] in ("auto", "off", "forget-pinned"):
            need(1)
            return verb, a
        if a and a[0] == "address":
            need(2)
            from .lan import validate_address
            return verb, ["address", validate_address(a[1])]
        raise KiriError("invalid", {"lan-cache": (a or [""])[0][:20]})
    if verb == "cache-server":
        if len(a) not in (2, 3) or a[0] not in ("on", "off") or not UUID_RE.fullmatch(a[1]) or \
                (len(a) == 3 and a[2] not in ("unlimited", "limited")):
            raise KiriError("invalid", {"verb": verb})
        return verb, [a[0], a[1].lower(), a[2] if len(a) == 3 else "limited"]
    if verb == "rank-mirrors":
        need(0)
        return verb, []
    if verb == "usb-import":
        need(1)
        return verb, [a[0]]          # full path rules in usb.validate_dir (needs the caller)
    if verb == "free-space":
        need(1)
        from .space import LEVELS
        if a[0] not in LEVELS:
            raise KiriError("invalid", {"level": a[0][:20]})
        return verb, a
    if verb == "set-connection-cost":
        need(2)
        if not UUID_RE.fullmatch(a[0]) or a[1] not in ("unlimited", "metered"):
            raise KiriError("invalid", {"verb": verb})
        return verb, [a[0].lower(), a[1]]
    if verb in START_UNITS:
        if verb == "start-unprotected":
            need(0)
            return verb, [START_UNITS[verb][None]]
        need(1)
        if a[0] not in START_UNITS[verb]:
            raise KiriError("invalid", {"verb": verb})
        return verb, [START_UNITS[verb][a[0]]]
    raise KiriError("usage")


def caller_name() -> str:
    uid = os.environ.get("PKEXEC_UID", "")
    if not uid.isdigit():
        raise KiriError("invalid", {"reason": "not-started-by-pkexec"})
    return pwd.getpwuid(int(uid)).pw_name


# ---- verbs -------------------------------------------------------------------------

def set_nonadmin_install(value: str) -> None:
    """The marker selects the polkit rules variant (polkit JS can't read files)."""
    if value == "true":
        try:
            with open(P.NONADMIN_RULES_SRC, "rb") as f:
                rules = f.read()
            util.atomic_write_bytes(P.NONADMIN_RULES_DST, rules, 0o644)
            util.atomic_write_text(P.NONADMIN_MARKER, "true\n", 0o644)
        except OSError as e:
            util.remove(P.NONADMIN_RULES_DST)
            util.remove(P.NONADMIN_MARKER)
            raise KiriError("internal", {"reason": "nonadmin-rules", "error": str(e)[:200]})
    else:
        util.remove(P.NONADMIN_RULES_DST)
        util.remove(P.NONADMIN_MARKER)


def set_nonadmin_setting(value: str) -> str:
    """The rules file and marker first, update.conf last, so the three never
    disagree: if any step fails, the earlier ones are put back."""
    key = "install.nonadmin_can_install"
    old = configmod.load().get(key)
    set_nonadmin_install(value)
    try:
        return configmod.set_value(key, value)
    except BaseException:
        try:
            set_nonadmin_install(old)
        except Exception as e:
            util.log("could not put the non-admin install rules back: %r" % e)
        raise


# ---- the office update cache (kiri-cache-server) ------------------------------------

class _Step(Exception):
    def __init__(self, step, out=None):
        super().__init__(step)
        self.step = step
        self.out = (out or "").strip()[-300:]


def _run(argv, timeout=60):
    try:
        return util.run(argv, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(argv, 127, "", str(e))


def _ok(argv, step, timeout=60):
    r = _run(argv, timeout)
    if r.returncode != 0:
        raise _Step(step, (r.stderr or "") + (r.stdout or ""))
    return r


def _nmcli_fields(line):
    """nmcli -t escapes ':' as '\\:' in values."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def active_office_candidate(uuid) -> bool:
    """The UUID is an active, real network connection (not a VPN or loopback)."""
    r = _run(["nmcli", "-t", "-f", "UUID,TYPE,STATE", "connection", "show", "--active"])
    for line in (r.stdout or "").splitlines():
        f = _nmcli_fields(line)
        if len(f) >= 3 and f[0].lower() == uuid:
            return f[1] not in NOT_OFFICE_TYPES and f[2] == "activated"
    return False


def office_profiles():
    """UUIDs of every saved connection that is in the kiri-office zone."""
    r = _run(["nmcli", "-t", "-f", "UUID", "connection", "show"])
    out = []
    for u in (r.stdout or "").split():
        if UUID_RE.fullmatch(u):
            z = _run(["nmcli", "-g", "connection.zone", "connection", "show", u])
            if (z.stdout or "").strip() == ZONE:
                out.append(u.lower())
    return out


def _unit_is(prop):
    return (_run(["systemctl", prop, "pacoloco.service"]).stdout or "").strip()


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _put(path, text):
    if text is None:
        util.remove(path)
    else:
        util.atomic_write_text(path, text, 0o644)


def _should_run() -> bool:
    """kiri-cache-server's own rule: not while this PC's link is metered."""
    r = _ok([CACHE_TOOL, "should-run"], "should-run")
    try:
        return bool(json.loads((r.stdout or "").strip().splitlines()[-1])["run"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise _Step("should-run", r.stdout)


def cache_server_off():
    _run(["systemctl", "disable", "--now", "pacoloco.service"], timeout=120)
    for u in office_profiles():
        _run(["nmcli", "connection", "modify", u, "connection.zone", ""])
    util.remove(OFFICE_CONN)
    util.remove(AVAHI_DST)
    if os.path.exists(CACHE_TOOL):
        _run([CACHE_TOOL, "firewall", "--close"])
    return {"cache_server": "off"}


def cache_server_on(uuid, uplink):
    if not active_office_candidate(uuid):
        raise KiriError("invalid", {"reason": "not-an-office-connection"})
    if (_run(["firewall-cmd", "--state"]).stdout or "").strip() != "running":
        raise KiriError("firewall-off")
    prev = {"enabled": _unit_is("is-enabled") == "enabled",
            "active": _unit_is("is-active") in ("active", "activating"),
            "zones": office_profiles(), "conn": _read(OFFICE_CONN), "avahi": _read(AVAHI_DST)}
    try:
        # Only the chosen connection may be in the office zone.
        for u in prev["zones"]:
            if u != uuid:
                _ok(["nmcli", "connection", "modify", u, "connection.zone", ""], "zone-other")
        if uuid not in prev["zones"]:
            _ok(["nmcli", "connection", "modify", uuid, "connection.zone", ZONE], "zone")
            _ok(["nmcli", "connection", "up", uuid], "connection-up", timeout=120)
        _put(OFFICE_CONN, uuid + "\n")
        _ok(["systemctl", "enable", "pacoloco.service"], "enable", timeout=120)
        run_now = _should_run()
        if run_now and prev["active"]:
            # Running already (for another connection): open the port for this
            # connection's subnet only, closing the old one.
            _ok([CACHE_TOOL, "firewall"], "firewall")
        elif run_now:
            _ok(["systemctl", "start", "pacoloco.service"], "start", timeout=180)
        else:
            _run(["systemctl", "stop", "--no-block", "pacoloco.service"])
        with open(AVAHI_SRC, encoding="utf-8") as f:
            text = f.read()
        if uplink != "unlimited":
            text = re.sub(r"\s*<txt-record>uplink=unlimited</txt-record>", "", text)
        _put(AVAHI_DST, text)
    except (_Step, OSError) as e:
        step = e.step if isinstance(e, _Step) else "file"
        out = e.out if isinstance(e, _Step) else str(e)
        util.log("cache-server on failed at %s: %s; putting everything back" % (step, out))
        _cache_server_rollback(prev)
        raise KiriError("cache-server-failed", {"step": step, "output": out})
    return {"cache_server": "on", "paused": not run_now}


def _cache_server_rollback(prev):
    try:
        if not prev["enabled"]:
            _run(["systemctl", "disable", "--now", "pacoloco.service"], timeout=120)
        elif not prev["active"]:
            _run(["systemctl", "stop", "pacoloco.service"], timeout=120)
        now = office_profiles()
        for u in now:
            if u not in prev["zones"]:
                _run(["nmcli", "connection", "modify", u, "connection.zone", ""])
        for u in prev["zones"]:
            if u not in now:
                _run(["nmcli", "connection", "modify", u, "connection.zone", ZONE])
        _put(OFFICE_CONN, prev["conn"])
        _put(AVAHI_DST, prev["avahi"])
        if os.path.exists(CACHE_TOOL):
            _run([CACHE_TOOL, "firewall"] if prev["enabled"] and prev["active"]
                 else [CACHE_TOOL, "firewall", "--close"])
    except Exception as e:                      # never hide the first error
        util.log("cache-server rollback: %r" % e)


def cache_server(onoff, uuid, uplink):
    if not os.path.exists(PACOLOCO_CONF) or not os.path.exists(AVAHI_SRC):
        raise KiriError("not-installed", {"package": "kiri-cache-server"})
    if onoff == "on":
        return cache_server_on(uuid, uplink)
    return cache_server_off()


def start_unit(unit):
    r = _run(["systemctl", "start", "--no-block", unit], timeout=60)
    if r.returncode != 0:
        raise KiriError("internal", {"unit": unit, "output": (r.stderr or "").strip()[-300:]})
    return {"started": unit}


def run(verb, args):
    if verb == "set-connection-cost":
        from . import net
        caller_name()
        snap = net.snapshot()
        if snap["uuid"] != args[0]:
            raise KiriError("invalid", {"reason": "not-the-active-connection"})
        net.save_answer(args[0], args[1], snap.get("name") or "")
        if os.path.exists(CACHE_TOOL):
            # The office cache pauses on mobile data: re-check it with the new answer.
            _run([CACHE_TOOL, "dispatch", "-", "cost-changed"])
        return {"saved": args[1]}
    if verb in START_UNITS:
        return start_unit(args[0])
    if verb == "set":
        return {args[0]: configmod.set_value(args[0], args[1])}
    if verb == "set-protected":
        if args[0] == "install.nonadmin_can_install":
            return {args[0]: set_nonadmin_setting(args[1])}
        return {args[0]: configmod.set_value(args[0], args[1])}
    if verb == "lan-cache":
        if args[0] == "forget-pinned":
            configmod.set_value("lan.pinned", "")
        elif args[0] == "address":
            configmod.set_value("lan.address", args[1])
            configmod.set_value("lan.mode", "address")
        else:
            configmod.set_value("lan.mode", args[0])
        return {"lan": args}
    with locks.OurLock():
        if verb in REBOOT_FIRST:
            from . import preflight
            preflight.not_pending_reboot(verb)
        if verb == "undo":
            from . import journal, preflight, restore
            j = journal.load()
            if j.get("phase") not in journal.IDLE:
                raise KiriError("unfinished", {"phase": j.get("phase")})
            preflight.not_on_snapshot("undo")
            preflight.power_rule(configmod.load())
            return restore.restore(args[0], "undo", j)
        if verb == "cache-server":
            return cache_server(*args)
        if verb == "rank-mirrors":
            from . import mirrors, preflight
            preflight.network(None)       # refuses metered/unknown links: it downloads ~1 MB
            return mirrors.rank()
        if verb == "usb-import":
            from . import usb
            return usb.import_(args[0], caller_name(), configmod.load())
        if verb == "free-space":
            from . import space
            return space.run(args[0])
    raise KiriError("usage")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    verb = argv[0] if argv else ""
    try:
        if os.geteuid() != 0:
            raise KiriError("not-root")
        os.umask(0o022)
        verb, args = validate(argv)
        result = run(verb, args)
        print(json.dumps({"verb": verb, "code": "ok", "result": result}, default=str))
        from . import state
        state.publish()
        return 0
    except KiriError as e:
        util.log("admin %s: %s %s" % (verb, e.code, e.detail))
        print(json.dumps({"verb": verb, "code": e.code, "detail": e.detail}, default=str))
        return e.exit_status
    except Exception:
        import traceback
        util.log("admin %s: internal error: %s" % (verb, traceback.format_exc()[-3000:]))
        print(json.dumps({"verb": verb, "code": "internal"}))
        return EXIT["internal"]
