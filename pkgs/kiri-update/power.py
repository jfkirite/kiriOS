"""Battery rule (design §4.1 step 5, goal 6).

Install, apps and restore need AC power or more than ``battery_min_percent``
(hard floor 50 %) on the battery. An install on a system without snapshots
(ext4, the @unprotected instance) needs AC power.

UPower is read over D-Bus with busctl. If UPower can't be reached, sysfs
(/sys/class/power_supply) is used; a PC with no battery at all is on AC.
"""

import json
import os

from .paths import P
from . import util

UP = "org.freedesktop.UPower"


def decision(on_battery, percentage, min_percent, require_ac=False):
    """(ok, reason). on_battery None = unknown."""
    if on_battery is False:
        return True, "ac"
    if on_battery is None:
        return False, "unknown"
    if require_ac:
        return False, "needs-ac"
    if percentage is not None and percentage > min_percent:
        return True, "battery-ok"
    return False, "battery-low"


def _busctl(path, iface, prop):
    r = util.run(["busctl", "--system", "--json=short", "get-property", UP, path, iface, prop],
                 timeout=10)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout).get("data")
    except ValueError:
        return None


def _sysfs():
    """(on_battery, percentage) from sysfs, or (None, None)."""
    try:
        names = os.listdir(P.POWER_SUPPLY)
    except OSError:
        return None, None
    ac_online, batteries = None, []
    for n in names:
        d = os.path.join(P.POWER_SUPPLY, n)
        try:
            with open(os.path.join(d, "type")) as f:
                typ = f.read().strip()
        except OSError:
            continue
        if typ == "Mains":
            try:
                with open(os.path.join(d, "online")) as f:
                    ac_online = (ac_online or False) or f.read().strip() == "1"
            except OSError:
                pass
        elif typ == "Battery":
            try:
                with open(os.path.join(d, "scope")) as f:
                    if f.read().strip() == "Device":      # mouse/keyboard batteries
                        continue
            except OSError:
                pass
            try:
                with open(os.path.join(d, "capacity")) as f:
                    batteries.append(float(f.read().strip()))
            except (OSError, ValueError):
                batteries.append(None)
    if not batteries:
        return False, None                 # desktop: no battery
    if ac_online:
        return False, None
    pct = [b for b in batteries if b is not None]
    return (True if ac_online is False else None), (min(pct) if pct else None)


def read():
    """(on_battery, percentage)."""
    ob = _busctl("/org/freedesktop/UPower", UP, "OnBattery")
    if isinstance(ob, bool):
        pct = None
        if ob:
            pct = _busctl("/org/freedesktop/UPower/devices/DisplayDevice", UP + ".Device",
                          "Percentage")
            pct = float(pct) if isinstance(pct, (int, float)) else None
        return ob, pct
    return _sysfs()


def check(min_percent: int, require_ac=False):
    ob, pct = read()
    ok, reason = decision(ob, pct, min_percent, require_ac)
    return ok, {"reason": reason, "on_battery": ob, "percent": pct, "min": min_percent}
