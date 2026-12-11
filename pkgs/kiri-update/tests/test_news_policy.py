"""News gate and policy parsing (design §2.2, §4.4 "Remedies", §4.6), including a
FORGED extra.db that contains kiri-update-policy."""

import datetime as dt
import unittest

from kutest import fixture
from kiri_update import news, policy

UTC = dt.timezone.utc

SI_FORGED_AND_REAL = """\
Repository      : extra
Name            : kiri-update-policy
Version         : 2099.01.01-1
Provides        : kiri-news-reviewed=20991231

Repository      : kiri
Name            : kiri-update-policy
Version         : 2026.12.09-1
Provides        : kiri-news-reviewed=20261209  kiri-news-hold-valkey-replaces-redis
                  kiri-hold-system
"""

SI_ONLY_FORGED = """\
Repository      : core
Name            : kiri-update-policy
Version         : 2099.01.01-1
Provides        : kiri-news-reviewed=20991231
"""


def items():
    return news.parse_feed(fixture("arch-news.xml").encode())


def pol(reviewed="2026-12-09", holds=(), hold_system=False, reviewed_at=None):
    p = {"reviewed": reviewed, "holds": list(holds), "hold_system": hold_system}
    if reviewed_at:
        p["reviewed_at"] = reviewed_at
    return p


def ts(y, m, d):
    return int(dt.datetime(y, m, d, 12, tzinfo=UTC).timestamp())


class TestPolicy(unittest.TestCase):
    def test_forged_block_ignored(self):
        p, warnings = policy.parse_policy_info(SI_FORGED_AND_REAL)
        self.assertEqual(p["repo"], "kiri")
        self.assertEqual(p["reviewed"], "2026-12-09")
        self.assertEqual(p["holds"], ["valkey-replaces-redis"])
        self.assertTrue(p["hold_system"])
        self.assertEqual(warnings, [{"code": "forged-policy", "repo": "extra"}])

    def test_only_forged_gives_no_policy(self):
        p, warnings = policy.parse_policy_info(SI_ONLY_FORGED)
        self.assertIsNone(p)
        self.assertEqual(warnings[0]["code"], "forged-policy")

    def test_forged_names_in_sl(self):
        sl = [("core", "pacman", "1"), ("extra", "kiri-update-policy", "9"),
              ("kiri", "kiri-update-policy", "1"), ("extra", "kiri-meta", "1")]
        self.assertEqual(policy.forged_names(sl),
                         [("extra", "kiri-meta"), ("extra", "kiri-update-policy")])

    def test_provides(self):
        p = policy.parse_provides(["kiri-news-reviewed=20261201", "kiri-news-reviewed=20261209",
                                   "kiri-news-reviewed=notadate", "kiri-news-hold-Bad_Slug",
                                   "kiri-news-hold-good-slug"])
        self.assertEqual(p["reviewed"], "2026-12-09")
        self.assertEqual(p["holds"], ["good-slug"])
        self.assertFalse(p["hold_system"])

    def test_local_fallback(self):
        p = policy.parse_local_policy("Name            : kiri-update-policy\n"
                                      "Version         : 2026.12.09-1\n"
                                      "Provides        : kiri-news-reviewed=20261209\n")
        self.assertEqual(p["repo"], "local")
        self.assertEqual(p["reviewed"], "2026-12-09")


class TestReviewedMoment(unittest.TestCase):
    """The same-day gap (HANDOFF 3c): an item published later on the reviewed UTC
    day must not count as reviewed."""

    def test_parse_timestamp_and_legacy(self):
        p = policy.parse_provides(["kiri-news-reviewed=20261209",
                                   "kiri-news-reviewed-at=20261209.2215"])
        self.assertEqual(p["reviewed"], "2026-12-09")
        self.assertEqual(p["reviewed_at"], "2026-12-09T22:15:00+00:00")
        p = policy.parse_provides(["kiri-news-reviewed=20261209.2215"])
        self.assertEqual(p["reviewed"], "2026-12-09")
        self.assertEqual(p["reviewed_at"], "2026-12-09T22:15:00+00:00")
        p = policy.parse_provides(["kiri-news-reviewed=20261209"])
        self.assertEqual(p["reviewed_at"], "2026-12-09T00:00:00+00:00")
        p = policy.parse_provides(["kiri-news-reviewed=20261209.2215",
                                   "kiri-news-reviewed=20261209.0900"])
        self.assertEqual(p["reviewed_at"], "2026-12-09T22:15:00+00:00")
        for bad in ("20261209.2515", "20261209.22", "20261209T2215", "2026120.2215"):
            self.assertIsNone(policy.parse_provides(["kiri-news-reviewed=" + bad])["reviewed"],
                              bad)

    def item(self, when):
        return {"guid": "g-" + when, "title": "Same day", "link": "", "slug": "same-day",
                "published": when}

    def test_si_block_with_timestamp(self):
        p, w = policy.parse_policy_info("Repository      : kiri\n"
                                        "Name            : kiri-update-policy\n"
                                        "Version         : 2026.12.09-2\n"
                                        "Provides        : kiri-news-reviewed=20261209  "
                                        "kiri-news-reviewed-at=20261209.2215\n")
        self.assertEqual((p["reviewed_at"], w), ("2026-12-09T22:15:00+00:00", []))


class TestRemedies(unittest.TestCase):
    def entry(self, ops, **kw):
        e = {"news": "valkey-replaces-redis", "status": "cleared-with-remedy", "ops": ops}
        e.update(kw)
        return e

    def test_valid(self):
        valid, errors = policy.validate_remedies([self.entry([
            {"op": "overwrite", "globs": ["/usr/lib/python3.14/site-packages/foo/*"]},
            {"op": "remove-then-install", "remove": "redis", "install": "valkey"},
            {"op": "restart-needed"}])])
        self.assertEqual(errors, [])
        self.assertEqual(len(valid[0]["ops"]), 3)
        self.assertEqual(policy.validate_remedies({"remedies": []}), ([], []))

    def test_rejections(self):
        bad_globs = ["*", "/*", "/usr/*", "/usr/**", "/usr/../etc/shadow", "/var/lib/x",
                     "relative/path", "/usr/lib/x y", "/etc/$(id)", "/usr/./x", "/opt/" + "a" * 300]
        for g in bad_globs:
            v, e = policy.validate_remedies([self.entry([{"op": "overwrite", "globs": [g]}])])
            self.assertEqual(v, [], g)
            self.assertTrue(e, g)
        for op in ({"op": "shell", "cmd": "rm -rf /"}, {"op": "remove-then-install",
                                                         "remove": "a b", "install": "c"},
                   {"op": "remove-then-install", "remove": "x", "install": "x"},
                   {"op": "overwrite", "globs": []}, "restart-needed"):
            self.assertEqual(policy.validate_remedies([self.entry([op])])[0], [], op)
        self.assertEqual(policy.validate_remedies([self.entry([], )])[0], [])
        self.assertEqual(policy.validate_remedies([self.entry([{"op": "restart-needed"}],
                                                              status="cleared")])[0], [])
        self.assertEqual(policy.validate_remedies([self.entry([{"op": "restart-needed"}],
                                                              news="../x")])[0], [])
        self.assertEqual(policy.load_remedies_text("{not json"), ([], ["bad-json"]))
        self.assertEqual(policy.validate_remedies("x"), ([], ["not-a-list"]))

    def test_applies(self):
        e = policy.validate_remedies([self.entry([
            {"op": "remove-then-install", "remove": "redis", "install": "valkey"}])])[0][0]
        self.assertTrue(policy.remedy_applies(e, ["valkey"], ["redis"]))
        self.assertFalse(policy.remedy_applies(e, ["firefox"], ["redis"]))
        self.assertFalse(policy.remedy_applies(e, ["valkey"], ["firefox"]))


class TestFeed(unittest.TestCase):
    def test_parse(self):
        it = items()
        self.assertEqual(len(it), 10)
        self.assertEqual(it[0]["slug"], "openssh-restart")
        self.assertEqual(news.item_date(it[0]), dt.date(2026, 12, 7))

    def test_urgent(self):
        it = {i["slug"]: i for i in items()}
        self.assertTrue(news.urgent(it["foo-bar-manual-intervention"]))
        self.assertFalse(news.urgent(it["openssh-restart"]))
        self.assertTrue(news.urgent(it["openssh-restart"], ["openssh"]))
        self.assertFalse(news.urgent(it["valkey-replaces-redis"]))

    def test_too_large(self):
        with self.assertRaises(ValueError):
            news.parse_feed(b"x" * (news.FEED_MAX_BYTES + 1))


class TestGate(unittest.TestCase):
    """Since 2026-12-10 the news is information only: nothing is ever held."""
    def codes(self, g):
        return sorted({r["code"] for r in g["reasons"]})

    def test_never_holds(self):
        for g in (news.gate(None, []), news.gate(pol("2026-12-06"), items()),
                  news.gate(pol(hold_system=True, holds=["x-y"]), [],
                            staged_newest_builddate=ts(2026, 12, 9)),
                  news.gate(pol("2026-10-05"), [], gap_oldest="2026-10-10T08:00:00+00:00")):
            self.assertFalse(g["held"], g)
            self.assertEqual((g["reasons"], g["remedies"]), ([], []))

    def test_latest_headline(self):
        g = news.gate(None, items())
        self.assertEqual(g["latest"]["date"], "2026-12-07")
        self.assertEqual(g["latest"]["link"], "https://archlinux.org/news/")
        self.assertIsNone(news.gate(None, [])["latest"])
        stick = [{"guid": "usb-1", "title": "Stick item", "link": "", "slug": "stick",
                  "published": "2026-12-20T00:00:00+00:00"}]
        self.assertEqual(news.gate(None, items(), stick_items=stick)["latest"]["title"],
                         "Stick item")

    def test_urgent_still_marked(self):
        g = news.gate(None, items())
        self.assertTrue(g["urgent"])


class TestGapRule(unittest.TestCase):
    def test_gap_holds_until_reviewed(self):
        it = items()          # full feed (10), oldest item 2026-10-10
        first = news.merge({}, it, dt.datetime(2026, 12, 9, tzinfo=UTC))
        self.assertEqual(first["gap_oldest"], "2026-10-10T08:00:00+00:00")    # no earlier fetch
        # Offline for months: last fetch long before the oldest item -> gap.
        c = {"last_fetch": "2026-09-01T00:00:00+00:00", "seen": {}}
        c = news.merge(c, it, dt.datetime(2026, 12, 9, tzinfo=UTC))
        self.assertEqual(c["gap_oldest"], "2026-10-10T08:00:00+00:00")

    def test_no_gap_when_fetched_recently(self):
        c = {"last_fetch": "2026-12-01T00:00:00+00:00", "seen": {}}
        c = news.merge(c, items(), dt.datetime(2026, 12, 9, tzinfo=UTC))
        self.assertIsNone(c.get("gap_oldest"))
        self.assertEqual(len(news.cached_items(c)), 10)

    codes = TestGate.codes


if __name__ == "__main__":
    unittest.main()
