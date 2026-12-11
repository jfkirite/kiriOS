"""Clock rule (design §4.1 step 3): refuse only a clearly wrong clock.

Real-PC finding 2026-12-10: the build machine's clock ran 10 hours ahead, so
a correct clock on a fresh install was "before" the newest BuildDate and the
Updates window said "The date and time are wrong"."""

import unittest

from kiri_update import preflight

DAY = 24 * 3600
BUILD = 1_800_000_000


class TestClockDecision(unittest.TestCase):
    def test_no_builddate(self):
        self.assertTrue(preflight.clock_decision(0, 0))

    def test_after_builddate(self):
        self.assertTrue(preflight.clock_decision(BUILD + 5, BUILD))

    def test_hours_before_builddate_is_fine(self):
        # builder clock 10 h ahead of the real time
        self.assertTrue(preflight.clock_decision(BUILD - 10 * 3600, BUILD))
        self.assertTrue(preflight.clock_decision(BUILD - 47 * 3600, BUILD))

    def test_exactly_two_days_is_fine(self):
        self.assertTrue(preflight.clock_decision(BUILD - 2 * DAY, BUILD))

    def test_clearly_wrong_clock_refused(self):
        self.assertFalse(preflight.clock_decision(BUILD - 2 * DAY - 1, BUILD))
        self.assertFalse(preflight.clock_decision(BUILD - 3 * DAY, BUILD))

    def test_dead_cmos_battery_refused(self):
        # a dead battery resets the clock to the firmware date, years back
        self.assertFalse(preflight.clock_decision(BUILD - 5 * 365 * DAY, BUILD))
        self.assertFalse(preflight.clock_decision(0, BUILD))


if __name__ == "__main__":
    unittest.main()
