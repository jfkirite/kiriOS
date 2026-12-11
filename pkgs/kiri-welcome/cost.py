"""The metered and offline rule for every download kiri-welcome starts
(design §6.3): Flatpak apps, the graphics driver and the app-list refresh.

The facts come from kiri-update (``kiri_update.net.snapshot()``, which uses
``effective_cost()`` and the saved per-connection answers in
/var/lib/kiri-update/connections.json), so the two programs can never
disagree. Unknown counts as metered, and "unknown" is asked first.
"""

CONNECTIVITY_FULL = 4


def online(net):
    return bool(net) and net.get("connectivity") == CONNECTIVITY_FULL


def decide(net):
    """'offline' | 'ok' (unlimited) | 'ask' (cost unknown) | 'metered'."""
    if not online(net):
        return "offline"
    c = net.get("cost")
    if c == "unmetered":
        return "ok"
    if c == "metered":
        return "metered"
    return "ask"


def needs_question(net):
    """First-run step 3 (§4.1): online, the cost is unknown and nobody answered
    for this connection yet (NetworkManager or a saved answer would set it)."""
    return online(net) and bool(net.get("uuid")) and net.get("cost") == "unknown" and \
        not net.get("saved")


def _connection_stop(net):
    """kiri-update's own rule for a download the user did not agree to pay for
    (kiri_update.download.connection_stop, "plain" unit), so the two programs
    cannot drift: stop when the cost is not known to be unmetered. Connectivity
    is not looked at (a short LIMITED/PORTAL recheck by NetworkManager is not a
    cost change; a lost link ends the download with flatpak's own network error)."""
    try:
        from kiri_update.download import connection_stop
    except Exception:                    # pragma: no cover (kiri-update is a depend)
        return net.get("cost") != "unmetered"
    return bool(connection_stop("plain", None, net))


def became_paid(start_decision, net):
    """During an install started on an unlimited connection: did the cost change
    to metered or unknown? (§6.4 step 4). A failed snapshot (None) is ignored,
    as kiri-update's download watch does."""
    if start_decision != "ok" or not isinstance(net, dict):
        return False
    return _connection_stop(net)


def snapshot():
    """kiri-update's network snapshot (runs busctl; call it in a thread)."""
    try:
        from kiri_update import net
        return net.snapshot()
    except Exception:
        return None
