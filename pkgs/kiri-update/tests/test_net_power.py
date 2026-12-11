"""Metered decision table (NM values x saved answers x unit instance) and the
battery table (design §5, §4.1 step 5)."""

import datetime as dt
import os
import unittest

from kutest import RootTest
from kiri_update import net, power
from kiri_update.paths import P

UTC = dt.timezone.utc


class TestEffectiveCost(unittest.TestCase):
    TABLE = {
        # nm_metered: {saved: expected}
        None: {None: "unknown", "unlimited": "unmetered", "metered": "metered"},
        0: {None: "unknown", "unlimited": "unmetered", "metered": "metered"},
        1: {None: "metered", "unlimited": "metered", "metered": "metered"},       # explicit wins
        2: {None: "unmetered", "unlimited": "unmetered", "metered": "unmetered"},  # explicit wins
        3: {None: "metered", "unlimited": "unmetered", "metered": "metered"},
        4: {None: "unknown", "unlimited": "unmetered", "metered": "metered"},     # wired "guess no"
    }

    def test_table(self):
        for nm, row in self.TABLE.items():
            for saved, want in row.items():
                self.assertEqual(net.effective_cost(nm, saved), want, (nm, saved))

    def test_unit_instances(self):
        for cost in ("unmetered", "metered", "unknown"):
            for inst in (None, "metered"):
                got = net.network_decision(cost, 4, inst)
                want = "ok" if (inst == "metered" or cost == "unmetered") else "metered"
                self.assertEqual(got, want, (cost, inst))
        self.assertEqual(net.network_decision("unmetered", 1, None), "offline")
        self.assertEqual(net.network_decision("unmetered", 1, "metered"), "offline")


class TestAutocheck(unittest.TestCase):
    now = dt.datetime(2026, 12, 9, 12, 0, tzinfo=UTC)

    def d(self, **kw):
        a = dict(schedule="weekly", last_check=None, now=self.now, connectivity=4,
                 cost="unmetered", nm_metered=2, assume_unmetered_when_unsure=False)
        a.update(kw)
        return net.autocheck_decision(**a)

    def test_allowed(self):
        self.assertEqual(self.d(), (True, "unmetered"))

    def test_manual_and_not_due(self):
        self.assertEqual(self.d(schedule="manual")[1], "manual")
        self.assertEqual(self.d(last_check=self.now - dt.timedelta(days=2))[1], "not-due")
        self.assertTrue(self.d(last_check=self.now - dt.timedelta(days=7))[0])
        self.assertTrue(self.d(schedule="daily", last_check=self.now - dt.timedelta(hours=23))[0])

    def test_connectivity(self):
        for c in (0, 1, 2, 3, None):
            self.assertEqual(self.d(connectivity=c)[1], "no-internet")

    def test_metered_and_unknown(self):
        self.assertEqual(self.d(cost="metered", nm_metered=1), (False, "metered"))
        self.assertEqual(self.d(cost="unknown", nm_metered=4), (False, "metered"))
        self.assertEqual(self.d(cost="unknown", nm_metered=4, assume_unmetered_when_unsure=True),
                         (True, "assumed-unmetered"))
        # The assume flag only covers NM's "guess no" (4), never unknown (0).
        self.assertFalse(self.d(cost="unknown", nm_metered=0,
                                assume_unmetered_when_unsure=True)[0])
        self.assertTrue(self.d(cost="unknown", nm_metered=0, lan_uplink_unlimited=True)[0])
        self.assertFalse(self.d(cost="metered", nm_metered=1, lan_uplink_unlimited=True)[0])


class TestSavedAnswers(RootTest):
    def test_roundtrip_and_validation(self):
        u = "0f1e2d3c-4b5a-4968-8776-a5b4c3d2e1f0"
        self.assertIsNone(net.saved_answer(u))
        net.save_answer(u, "unlimited", "Office Wi-Fi")
        self.assertEqual(net.saved_answer(u), "unlimited")
        for bad in (("not-a-uuid", "unlimited"), (u, "free")):
            with self.assertRaises(ValueError):
                net.save_answer(*bad)


class TestPower(RootTest):
    def test_table(self):
        cases = [
            ((False, None, 50, False), (True, "ac")),
            ((False, 10.0, 50, True), (True, "ac")),
            ((True, 51.0, 50, False), (True, "battery-ok")),
            ((True, 50.0, 50, False), (False, "battery-low")),   # "above 50 %"
            ((True, 34.0, 50, False), (False, "battery-low")),
            ((True, 99.0, 50, True), (False, "needs-ac")),        # unprotected install
            ((True, None, 50, False), (False, "battery-low")),
            ((None, None, 50, False), (False, "unknown")),
            ((True, 70.0, 80, False), (False, "battery-low")),   # raised minimum
        ]
        for args, want in cases:
            self.assertEqual(power.decision(*args), want, args)

    def _supply(self, name, typ, **vals):
        d = os.path.join(P.POWER_SUPPLY, name)
        self.write(os.path.join(d, "type"), typ + "\n")
        for k, v in vals.items():
            self.write(os.path.join(d, k), str(v) + "\n")

    def test_sysfs_desktop(self):
        os.makedirs(P.POWER_SUPPLY)
        self.assertEqual(power._sysfs(), (False, None))

    def test_sysfs_laptop_on_battery(self):
        self._supply("AC", "Mains", online=0)
        self._supply("BAT0", "Battery", capacity=34)
        self._supply("hidpp_battery_0", "Battery", capacity=5, scope="Device")   # mouse
        self.assertEqual(power._sysfs(), (True, 34.0))

    def test_sysfs_laptop_on_ac(self):
        self._supply("AC", "Mains", online=1)
        self._supply("BAT0", "Battery", capacity=10)
        self.assertEqual(power._sysfs(), (False, None))


if __name__ == "__main__":
    unittest.main()
