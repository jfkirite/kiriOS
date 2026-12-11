"""Flatpak apps through the same ask-first updater (design §4.2 "Flatpak plan",
§4.3 step 4, §4.5 step 5.7, "apps").

libflatpak's FlatpakTransaction through python-gobject (Flatpak-1.0.typelib is
in the flatpak package). For the plan, an update is added for every installed
ref, the sizes of ALL operations are summed in the "ready" signal (new runtime
branches, related refs such as Locale and GL extensions, EOL rebases), and
"ready" returns False to abort before anything is pulled: run() then raises
FLATPAK_ERROR_ABORTED (code 4), which means "check complete". The sizes are an
upper bound (shown as "up to"). Appstream is not refreshed here.

Pull uses no-deploy, deploy uses no-pull (ostree deploys are atomic, so apps
need no snapshot).
"""

from .codes import KiriError
from . import plan as planmod, preflight, util


def _gi():
    import gi
    gi.require_version("Flatpak", "1.0")
    from gi.repository import Flatpak, GLib
    return Flatpak, GLib


def summarize(ops):
    """Pure: total download size of planned operations (skipped ones excluded)."""
    live = [o for o in ops if not o.get("skipped")]
    return {"ops": live, "download_bytes": sum(int(o.get("download_size", 0)) for o in live),
            "installed_bytes": sum(int(o.get("installed_size", 0)) for o in live),
            "upper_bound": True}


def _transaction(Flatpak, inst):
    t = Flatpak.Transaction.new_for_installation(inst, None)
    t.set_no_interaction(True)
    t.connect("end-of-lifed-with-rebase", lambda *a: True)     # follow EOL rebases
    t.connect("add-new-remote", lambda *a: False)              # never add remotes
    return t


def plan_system():
    """Operations for the system installation (the GUI does --user itself)."""
    try:
        Flatpak, GLib = _gi()
        inst = Flatpak.Installation.new_system(None)
        refs = inst.list_installed_refs(None)
    except Exception as e:
        util.log("flatpak plan unavailable: %s" % e)
        return None
    if not refs:
        return summarize([])
    t = _transaction(Flatpak, inst)
    for r in refs:
        try:
            t.add_update(r.format_ref(), None, None)
        except GLib.Error as e:
            util.log("flatpak: cannot plan %s: %s" % (r.format_ref(), e.message))
    collected = []

    def ready(tr):
        for op in tr.get_operations():
            collected.append({
                "ref": op.get_ref(),
                "type": op.get_operation_type().value_nick,
                "remote": op.get_remote(),
                "download_size": int(op.get_download_size()),
                "installed_size": int(op.get_installed_size()),
                "skipped": bool(getattr(op, "get_is_skipped", lambda: False)()),
            })
        return False          # abort: nothing is pulled

    t.connect("ready", ready)
    try:
        t.run(None)
    except GLib.Error as e:
        if not e.matches(Flatpak.error_quark(), Flatpak.Error.ABORTED):
            util.log("flatpak plan failed: %s" % e.message)
            return None
    return summarize(collected)


def _cancellable(stop):
    """A Gio.Cancellable registered with download's _Stop (None without one)."""
    if stop is None:
        return None
    from gi.repository import Gio
    c = Gio.Cancellable.new()
    stop.cancellables.append(c)
    if stop.reason:
        c.cancel()
    return c


def _run_ops(ops, no_deploy=False, no_pull=False, stop=None):
    Flatpak, GLib = _gi()
    inst = Flatpak.Installation.new_system(None)
    t = _transaction(Flatpak, inst)
    t.set_no_deploy(no_deploy)
    t.set_no_pull(no_pull)
    errors = []

    def op_error(_t, op, err, _details):
        errors.append("%s: %s" % (op.get_ref(), err.message))
        return False

    t.connect("operation-error", op_error)
    added = 0
    for o in ops:
        if o.get("type") != "update":
            continue          # new runtimes / related refs come along with their app
        try:
            t.add_update(o["ref"], None, None)
            added += 1
        except GLib.Error as e:
            errors.append("%s: %s" % (o["ref"], e.message))
    if not added:
        return
    cancellable = _cancellable(stop)
    try:
        t.run(cancellable)
    except GLib.Error as e:
        errors.append(e.message)
    finally:
        if cancellable is not None and cancellable in stop.cancellables:
            stop.cancellables.remove(cancellable)
    if stop is not None and stop.reason:
        raise KiriError(stop.reason)
    if errors:
        raise KiriError("flatpak-failed", {"errors": errors[:20]})


def pull(ops, stop=None):
    """``stop``: download's _Stop; a Stop or a connection change cancels the pull."""
    _run_ops(ops, no_deploy=True, stop=stop)


def deploy(ops):
    _run_ops(ops, no_pull=True)
    util.run(["flatpak", "uninstall", "--system", "--unused", "--noninteractive", "-y"],
             timeout=1800)


def run(cfg, plan, instance=None) -> dict:
    """kiri-update-apps.service: apps only (System unticked or held)."""
    flat = (plan or {}).get("flatpak") or {}
    ops = flat.get("ops") or []
    if not ops:
        return {"apps": "nothing"}
    preflight.power_rule(cfg)
    need = 0 if flat.get("pulled") else int(flat.get("download_bytes", 0))
    if need:
        preflight.disk_rule(need, int(flat.get("installed_bytes", 0)), False)
        snap = preflight.network(instance)   # metered rules for any part still to download
        from .download import _Stop, _pull_apps
        _pull_apps(ops, _Stop(), instance, snap.get("uuid"))
    deploy(ops)
    return {"apps": "deployed", "download_bytes": need}


def disk_needed(flat) -> int:
    return planmod.disk_required(int(flat.get("download_bytes", 0)),
                                 int(flat.get("installed_bytes", 0)), False)
