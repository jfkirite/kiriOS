"""kiri-welcome-flatpak: size check and install of ONE app from apps.json
(design §6.2, §6.4). Runs as the user, prints JSON lines, keeps GLib off the
Qt thread. The system installation is used (shared by all users); wheel
needs no password (flatpak's rule), others get polkit's admin dialog.

  kiri-welcome-flatpak status ID...   installed? listed in the cached app list?
                                      (no network: FLATPAK_QUERY_FLAGS_ONLY_CACHED)
  kiri-welcome-flatpak plan ID        sizes from a transaction aborted at "ready"
                                      (ABORTED counts as success; ~1 MB of metadata)
  kiri-welcome-flatpak install ID     the same transaction, run for real

Lines: {"event": "status"|"plan"|"ready"|"progress"|"done"|"error", ...}.
A line "stop" on stdin (or SIGINT/SIGTERM) cancels through a GCancellable.
Any ID that is not in /usr/share/kiri-welcome/apps.json is refused.
"""

import json
import signal
import sys
import threading

REMOTE = "flathub"
BRANCH = "stable"


def emit(d, out=None):
    out = out or sys.stdout
    out.write(json.dumps(d, sort_keys=True) + "\n")
    out.flush()


# ---- pure parts (unit-tested without Flatpak) -------------------------------------------

def classify(code_nick, message):
    """A GLib error -> the GUI's error code (appsui.ERROR_CODES or 'installed')."""
    c = (code_nick or "").lower()
    m = (message or "").lower()
    if c in ("aborted", "cancelled") or "cancelled" in m or "canceled" in m:
        return "cancelled"
    if c in ("already-installed",) or "already installed" in m:
        return "installed"
    if c in ("no-space", "out-of-space") or "no space left" in m or "not enough space" in m:
        return "no-space"
    if c in ("permission-denied", "not-authorized") or "not allowed for user" in m or \
            "not authorized" in m or "accessdenied" in m.replace(".", "") or \
            "authentication" in m:
        return "not-authorised"
    if c in ("ref-not-found", "remote-not-found", "not-installed") or "nothing matches" in m \
            or "no remote refs" in m or "end-of-life" in m or "not found" in m:
        return "not-available"
    if c in ("network-unreachable", "host-unreachable", "timed-out", "connection-refused",
             "host-not-found") or any(w in m for w in (
                 "could not resolve", "couldn't resolve", "timeout", "timed out", "network",
                 "failed to connect", "connection", "server returned status")):
        return "network"
    return "failed"


class Progress:
    """Overall bytes for the bar, weighted by each operation's download size."""

    def __init__(self, sizes):
        self.sizes = dict(sizes)          # ref -> download bytes
        self.total = sum(self.sizes.values())
        self.finished = 0
        self.current = None

    def start(self, ref):
        self.current = ref

    def update(self, transferred):
        cur = min(int(transferred or 0), self.sizes.get(self.current, 0) or int(transferred or 0))
        return min(self.total, self.finished + cur) if self.total else self.finished + cur

    def finish(self, ref):
        self.finished += self.sizes.get(ref, 0)
        self.current = None
        return min(self.finished, self.total) if self.total else self.finished


def check_ids(ids, allowed):
    return bool(ids) and all(i in allowed for i in ids)


# ---- Flatpak -----------------------------------------------------------------------------

def _gi():
    import gi
    gi.require_version("Flatpak", "1.0")
    from gi.repository import Flatpak, Gio, GLib
    return Flatpak, Gio, GLib


def _nick(Flatpak, Gio, e):
    """The enum nick of a GLib error ("aborted", "no-space", ...), or ""."""
    try:
        if e.matches(Flatpak.error_quark(), e.code):
            return Flatpak.Error(e.code).value_nick
        if e.matches(Gio.io_error_quark(), e.code):
            return Gio.IOErrorEnum(e.code).value_nick
    except Exception:
        pass
    return ""


def _error(Flatpak, Gio, e):
    msg = getattr(e, "message", str(e))
    emit({"event": "error", "code": classify(_nick(Flatpak, Gio, e), msg), "message": msg})


def status(ids):
    Flatpak, Gio, GLib = _gi()
    inst = Flatpak.Installation.new_system(None)
    arch = Flatpak.get_default_arch()
    out = {}
    for i in ids:
        d = {"installed": False, "available": None, "eol": None}
        try:
            inst.get_installed_ref(Flatpak.RefKind.APP, i, arch, BRANCH, None)
            d["installed"] = True
        except GLib.Error:
            pass
        try:
            r = inst.fetch_remote_ref_sync_full(REMOTE, Flatpak.RefKind.APP, i, arch, BRANCH,
                                                Flatpak.QueryFlags.ONLY_CACHED, None)
            d["available"] = True
            d["eol"] = r.get_eol() or r.get_eol_rebase() or None
        except GLib.Error as e:
            if classify(_nick(Flatpak, Gio, e), e.message) == "not-available":
                d["available"] = False
        out[i] = d
    emit({"event": "status", "apps": out})
    return 0


def _transaction(Flatpak, inst, interactive):
    t = Flatpak.Transaction.new_for_installation(inst, None)
    # No interaction for the size check. The install must allow polkit's
    # password dialog for non-wheel users (no_interaction would refuse them).
    t.set_no_interaction(not interactive)
    t.connect("add-new-remote", lambda *a: False)       # never add remotes
    return t


def _op_dict(op):
    return {"ref": op.get_ref(), "type": op.get_operation_type().value_nick,
            "download_size": int(op.get_download_size()),
            "installed_size": int(op.get_installed_size()),
            "skipped": bool(getattr(op, "get_is_skipped", lambda: False)())}


def _cancellable(Gio):
    c = Gio.Cancellable.new()

    def on_signal(_sig, _frame):
        c.cancel()

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)

    def watch_stdin():
        for line in sys.stdin:
            if line.strip() == "stop":
                c.cancel()
                return

    threading.Thread(target=watch_stdin, daemon=True).start()
    return c


def _summarize(ops):
    try:
        from kiri_update.apps import summarize
    except ImportError:                    # pragma: no cover (kiri-update is a depend)
        live = [o for o in ops if not o.get("skipped")]
        return {"download_bytes": sum(o["download_size"] for o in live),
                "installed_bytes": sum(o["installed_size"] for o in live)}
    return summarize(ops)


def plan(app_id):
    Flatpak, Gio, GLib = _gi()
    inst = Flatpak.Installation.new_system(None)
    t = _transaction(Flatpak, inst, interactive=False)
    ops = []

    def ready(tr):
        ops.extend(_op_dict(o) for o in tr.get_operations())
        return False                       # abort: nothing is pulled

    t.connect("ready", ready)
    c = _cancellable(Gio)
    try:
        t.add_install(REMOTE, "app/%s/%s/%s" % (app_id, Flatpak.get_default_arch(), BRANCH), None)
        t.run(c)
    except GLib.Error as e:
        if not (e.matches(Flatpak.error_quark(), Flatpak.Error.ABORTED) and ops) or \
                c.is_cancelled():
            _error(Flatpak, Gio, e)
            return 1
    s = _summarize(ops)
    emit({"event": "plan", "download": int(s["download_bytes"]),
          "installed": int(s["installed_bytes"]), "ops": len(ops)})
    return 0


def install(app_id):
    Flatpak, Gio, GLib = _gi()
    inst = Flatpak.Installation.new_system(None)
    t = _transaction(Flatpak, inst, interactive=True)
    box = {"progress": None, "errors": []}

    def ready(tr):
        sizes = {}
        for o in tr.get_operations():
            d = _op_dict(o)
            if not d["skipped"]:
                sizes[d["ref"]] = d["download_size"]
        box["progress"] = Progress(sizes)
        emit({"event": "ready", "total": box["progress"].total})
        return True

    def new_operation(_t, op, progress):
        p = box["progress"]
        if p is None:
            return
        p.start(op.get_ref())
        progress.set_update_frequency(500)

        def changed(pr):
            emit({"event": "progress", "done": p.update(pr.get_bytes_transferred()),
                  "total": p.total})
        progress.connect("changed", changed)

    def operation_done(_t, op, _commit, _result):
        p = box["progress"]
        if p is not None:
            emit({"event": "progress", "done": p.finish(op.get_ref()), "total": p.total})

    def operation_error(_t, op, err, _details):
        box["errors"].append(err)
        return False                       # stop the transaction

    t.connect("ready", ready)
    t.connect("new-operation", new_operation)
    t.connect("operation-done", operation_done)
    t.connect("operation-error", operation_error)
    c = _cancellable(Gio)
    try:
        t.add_install(REMOTE, "app/%s/%s/%s" % (app_id, Flatpak.get_default_arch(), BRANCH), None)
        t.run(c)
    except GLib.Error as e:
        if c.is_cancelled():
            emit({"event": "error", "code": "cancelled", "message": e.message})
            return 1
        _error(Flatpak, Gio, box["errors"][0] if box["errors"] else e)
        return 1
    if box["errors"]:
        _error(Flatpak, Gio, box["errors"][0])
        return 1
    emit({"event": "done"})
    return 0


def main(argv, allowed_ids):
    if len(argv) < 1 or argv[0] not in ("status", "plan", "install"):
        emit({"event": "error", "code": "failed", "message": "usage"})
        return 2
    ids = argv[1:]
    if not check_ids(ids, allowed_ids) or (argv[0] != "status" and len(ids) != 1):
        emit({"event": "error", "code": "failed", "message": "not an app from apps.json"})
        return 2
    try:
        if argv[0] == "status":
            return status(ids)
        if argv[0] == "plan":
            return plan(ids[0])
        return install(ids[0])
    except ImportError as e:
        emit({"event": "error", "code": "failed", "message": str(e)})
        return 3
