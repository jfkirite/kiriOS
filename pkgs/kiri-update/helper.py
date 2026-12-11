"""/usr/lib/kiri-update/kiri-update-helper: the root entry point (design §2.1).

Verbs (run only by our systemd units):
  check [--instance=metered] [--auto]     kiri-update-check(@metered), -autocheck
  autocheck-allowed                       ExecCondition of kiri-update-autocheck
  download [--instance=metered|system|metered-system] [--system-only|--apps-only]
                                          kiri-update-download(@...)
  install [--instance=unprotected]
  apps [--instance=metered]               kiri-update-apps(@metered)
  finish <journal id>                     internal re-exec after pacman
  restore                                 kiri-update-restore (no arguments)
  boot                                    kiri-update-boot
  not-metered                             ExecCondition for archlinux-keyring-wkd-sync

Refuses unless EUID is 0. It also refuses when INVOCATION_ID is unset, ONLY as
a guard against IT staff running it by hand in a terminal; this is not a
security boundary (root-owned files, unit names and polkit are).

The helper never builds sentences: it prints one JSON line
{"verb", "code", "result"/"detail"} and exits with codes.EXIT[code].
"""

import json
import os
import sys

from .codes import EXIT, KiriError
from .paths import P
from . import locks, state, util

VERBS = ("check", "autocheck-allowed", "download", "install", "apps", "finish", "restore",
         "boot", "not-metered")
# Template instances. download@system / @metered-system download only the
# system part (the window's "App updates" box is unticked); apps@metered is
# "Update apps only" on a metered or unknown connection.
INSTANCES = {"check": ("metered",), "download": ("metered", "system", "metered-system"),
             "install": ("unprotected",), "apps": ("metered",)}


def parse_args(argv):
    """Strict parser -> (verb, opts). Raises KiriError('usage')."""
    if not argv or argv[0] not in VERBS:
        raise KiriError("usage", {"argv": argv[:3]})
    verb, rest = argv[0], argv[1:]
    opts = {"instance": None, "auto": False, "system": True, "apps": True, "id": None}
    if verb == "finish":
        if len(rest) != 1 or not rest[0] or len(rest[0]) > 64 or \
                not all(c.isalnum() or c in "-" for c in rest[0]):
            raise KiriError("usage", {"verb": verb})
        opts["id"] = rest[0]
        return verb, opts
    for a in rest:
        if a.startswith("--instance=") and verb in INSTANCES:
            inst = a.split("=", 1)[1]
            if inst not in INSTANCES[verb]:
                raise KiriError("usage", {"instance": inst[:40]})
            if verb == "download" and inst.endswith("system"):
                opts["apps"] = False
                inst = "metered" if inst.startswith("metered") else None
            opts["instance"] = inst
        elif a == "--auto" and verb == "check":
            opts["auto"] = True
        elif a == "--system-only" and verb == "download":
            opts["apps"] = False
        elif a == "--apps-only" and verb == "download":
            opts["system"] = False
        else:
            raise KiriError("usage", {"arg": a[:40]})
    return verb, opts


def _emit(verb, code, payload):
    out = {"verb": verb, "code": code}
    out.update(payload)
    try:
        print(json.dumps(out, sort_keys=True, default=str), flush=True)
    except OSError:
        pass
    if verb not in ("not-metered", "autocheck-allowed"):
        try:
            state.update(last_result={"verb": verb, "code": code, "time": util.now_iso()})
        except OSError:
            pass
        state.publish(out)


def _dispatch(verb, opts):
    if verb == "not-metered":
        from . import net
        snap = net.snapshot()
        return {"cost": snap["cost"]} if snap["cost"] == "unmetered" else None
    if verb == "autocheck-allowed":
        from . import check, config, net
        ok, why = check.auto_allowed(config.load(), net.snapshot())
        return {"why": why} if ok else None
    # finish adopts the lock install handed over through exec (or waits for it).
    lock = locks.OurLock(adopt=True, wait=60) if verb == "finish" else locks.OurLock()
    with lock:
        if verb in ("check", "download", "install", "apps"):
            from . import preflight
            preflight.not_pending_reboot(verb)
        if verb == "check":
            from . import check
            return check.run(opts["instance"], opts["auto"])
        if verb == "download":
            from . import download
            return download.run(opts["instance"], opts["system"], opts["apps"])
        if verb == "install":
            from . import install
            return install.run(opts["instance"])        # execs "finish" on success
        if verb == "finish":
            from . import finish
            return finish.run(opts["id"])
        if verb == "apps":
            from . import apps, config, preflight
            preflight.not_on_snapshot("apps")
            return apps.run(config.load(), state.load_plan(), opts["instance"])
        if verb == "restore":
            return _restore()
        if verb == "boot":
            from . import boot
            return boot.run()
    raise KiriError("usage")


def _restore():
    from . import bootmode, config, journal, preflight, restore, snapper
    j = journal.load()
    b = bootmode.current()
    ok, n, why = restore.decision(j, b, util.boot_id())
    if not ok:
        raise KiriError("restore-refused", {"reason": why})
    if why == "fallback":
        with restore.top_mount() as T:
            infos = snapper.scan_infos(os.path.join(T, "@snapshots"))
        if not restore.fallback_ok(infos, n):
            raise KiriError("restore-refused", {"reason": "fallback-not-newest-kiri-pre", "n": n})
    preflight.power_rule(config.load())
    return restore.restore(n, "repair", j)


def _maybe_inhibit(verb, argv):
    """install (and the finish it execs) run under systemd-inhibit."""
    if verb != "install" or os.environ.get("KIRI_UPDATE_INHIBITED") == "1":
        return
    from . import i18n, install
    os.environ["KIRI_UPDATE_INHIBITED"] = "1"
    args = install.inhibit_argv([P.HELPER] + list(argv), i18n.inhibit_why())
    os.execvp(args[0], args)


# Verbs that the user (or systemd, KillSignal=SIGINT) may stop. download has
# its own handler (it forwards the stop to pacman and keeps .part files);
# install, finish, restore and boot must never be interrupted half-way.
STOPPABLE = ("check", "apps")


def _raise_stopped(_signum, _frame):
    raise KiriError("stopped")


def install_stop_handler(verb) -> bool:
    if verb not in STOPPABLE:
        return False
    import signal
    signal.signal(signal.SIGINT, _raise_stopped)
    signal.signal(signal.SIGTERM, _raise_stopped)
    return True


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    verb = argv[0] if argv else ""
    try:
        if os.geteuid() != 0:
            raise KiriError("not-root")
        if not os.environ.get("INVOCATION_ID"):
            raise KiriError("no-invocation-id")
        if os.path.exists(P.ARCHISO):
            raise KiriError("live-session")
        verb, opts = parse_args(argv)
        os.umask(0o022)
        _maybe_inhibit(verb, argv)
        install_stop_handler(verb)
        result = _dispatch(verb, opts)
        if verb in ("not-metered", "autocheck-allowed") and result is None:
            _emit(verb, "skip", {})
            return EXIT["skip"]
        _emit(verb, "ok", {"result": result})
        return 0
    except KiriError as e:
        util.log("%s: %s %s" % (verb, e.code, json.dumps(e.detail, default=str)[:2000]
                                if e.detail is not None else ""))
        _emit(verb, e.code, {"detail": e.detail})
        return e.exit_status
    except KeyboardInterrupt:                    # a SIGINT that no handler turned into a code
        util.log("%s: stopped" % verb)
        _emit(verb, "stopped", {"detail": None})
        return EXIT["stopped"]
    except Exception as e:                       # never a traceback without a code
        import traceback
        util.log("%s: internal error: %s" % (verb, traceback.format_exc()[-3000:]))
        _emit(verb, "internal", {"detail": repr(e)[:500]})
        return EXIT["internal"]
