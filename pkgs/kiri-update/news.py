"""Arch news (design §4.6). Since 2026-12-10 the news NEVER holds an update
(owner decision: Arch-only updates, no [kiri] repo on installed systems, no
maintainer review); gate() only reports the latest headline. The text below
describes the retired review gate, kept for the record:

The signed policy is the authority; the feed only ADDS holds. The system update
is held when any of these is true:
  1. kiri-hold-system is in the policy's provides;
  2. any kiri-news-hold-<slug> is in the provides (unless remedies.json clears it
     with a remedy that applies to this plan);
  3. any feed item (fresh, or cached from any earlier fetch, or from a USB stick)
     was published after the kiri-news-reviewed MOMENT (UTC date and time; a bare
     date means 00:00 UTC, so an item published later on the reviewed day is
     never counted as reviewed); plus the "gap rule": when a full feed's oldest
     item is newer than the last successful fetch, items may have been missed,
     and the hold lasts until the review covers that oldest item;
  4. the newest BUILDDATE in the staged core/extra DBs is more than 7 days
     (grace) after kiri-news-reviewed. This rule uses only signed [kiri] data
     and the databases being installed, so it protects offline PCs and USB
     updates even when the feed can't be fetched.
A missing policy (no reviewed date) holds too. The title regex only marks an
item "urgent" for the maintainers; every item counts for rule 3.
"""

import datetime as _dt
import email.utils
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from .paths import P
from . import util

GRACE_DAYS = 7
FEED_MAX_BYTES = 1 << 20
FULL_FEED = 10          # the Arch feed carries exactly the latest 10 items [verified]
URGENT_RE = re.compile(r"manual intervention|intervention required|breaking change", re.I)
PKG_VER_RE = re.compile(r"([a-z0-9@._+-]+)\s*>=\s*[0-9]")


# ---- parsing ----------------------------------------------------------------

def parse_feed(data: bytes):
    if len(data) > FEED_MAX_BYTES:
        raise ValueError("feed too large")
    root = ET.fromstring(data)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        guid = (it.findtext("guid") or link).strip()
        pub = (it.findtext("pubDate") or "").strip()
        try:
            when = email.utils.parsedate_to_datetime(pub)
            if when.tzinfo is None:
                when = when.replace(tzinfo=_dt.timezone.utc)
            when = when.astimezone(_dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        m = re.search(r"/news/([a-z0-9-]+)/?$", link)
        items.append({"guid": guid[:300], "title": title[:300], "link": link[:300],
                      "slug": m.group(1) if m else None,
                      "published": when.replace(microsecond=0).isoformat()})
    return items


def item_date(item) -> _dt.date:
    return util.parse_iso(item["published"]).date()


def urgent(item, plan_names=()) -> bool:
    t = item.get("title", "")
    if URGENT_RE.search(t):
        return True
    names = set(plan_names)
    return any(m.group(1) in names for m in PKG_VER_RE.finditer(t))


# ---- the gate (pure) ------------------------------------------------------------

def _date(s):
    if not s:
        return None
    if isinstance(s, _dt.date):
        return s
    return _dt.date.fromisoformat(s)


def reviewed_moment(policy):
    """The UTC moment the policy covers: "reviewed_at", or 00:00 UTC of the
    "reviewed" date (policies and plans written before reviewed_at existed)."""
    if not policy:
        return None
    at = util.parse_iso(policy.get("reviewed_at"))
    if at is not None:
        return at.astimezone(_dt.timezone.utc)
    d = _date(policy.get("reviewed"))
    if d is None:
        return None
    return _dt.datetime.combine(d, _dt.time(0, 0), _dt.timezone.utc)


def gap_moment(gap_oldest):
    """gap_oldest is a full timestamp; an older cache may hold a bare date, read as
    the END of that day (it can only hold longer, never less)."""
    if not gap_oldest:
        return None
    s = str(gap_oldest)
    if len(s) == 10:
        d = _date(s)
        return _dt.datetime.combine(d, _dt.time(23, 59, 59), _dt.timezone.utc)
    return util.parse_iso(s)


NEWS_PAGE = "https://archlinux.org/news/"


def gate(policy, items, gap_oldest=None, staged_newest_builddate=0, remedies=(),
         plan_names=(), local_names=(), stick_items=(), grace_days=GRACE_DAYS):
    """Arch news is INFORMATION ONLY (owner decision 2026-12-10: installed
    systems update straight from Arch and no maintainer reviews the news, so
    nothing is ever held). Returns {"held": False, "reasons": [], "remedies": [],
    "urgent": [guids], "latest": {"title", "date", "link"} | None}; the window
    shows "Arch Linux news: <latest title>" with a link to NEWS_PAGE.
    The other arguments are kept so older callers keep working."""
    urgent_ids, seen, latest = [], set(), None
    for it in list(items) + list(stick_items):
        if it["guid"] in seen:
            continue
        seen.add(it["guid"])
        if urgent(it, plan_names):
            urgent_ids.append(it["guid"])
        if latest is None or util.parse_iso(it["published"]) > util.parse_iso(latest["published"]):
            latest = it
    info = None
    if latest is not None:
        info = {"title": latest["title"], "date": item_date(latest).isoformat(),
                "link": NEWS_PAGE}
    return {"held": False, "reasons": [], "remedies": [], "urgent": urgent_ids, "latest": info}


# ---- cache of seen items + gap rule ------------------------------------------------

def merge(cache: dict, items, fetched_at: _dt.datetime) -> dict:
    """Add freshly fetched items to the cache (keyed by guid) and apply the gap
    rule. Returns the new cache."""
    cache = dict(cache or {})
    seen = dict(cache.get("seen", {}))
    prev = util.parse_iso(cache.get("last_fetch"))
    for it in items:
        seen[it["guid"]] = it
    if items and len(items) >= FULL_FEED:
        oldest = min(util.parse_iso(i["published"]) for i in items)
        if prev is None or oldest > prev:
            old_gap = gap_moment(cache.get("gap_oldest"))
            if old_gap is None or oldest > old_gap:
                cache["gap_oldest"] = oldest.astimezone(_dt.timezone.utc).replace(
                    microsecond=0).isoformat()
    # Keep the newest 200 items.
    keep = sorted(seen.values(), key=lambda i: i["published"], reverse=True)[:200]
    cache["seen"] = {i["guid"]: i for i in keep}
    cache["last_fetch"] = fetched_at.replace(microsecond=0).isoformat()
    return cache


def cached_items(cache: dict):
    return list((cache or {}).get("seen", {}).values())


# ---- fetching -------------------------------------------------------------------

def fetch(url: str, cache: dict, timeout: int = 30):
    """If-Modified-Since fetch (the feed has no ETag). Returns (new cache, bytes used).
    On any error the cache is returned unchanged (rule 4 still applies)."""
    req = urllib.request.Request(url, headers={"User-Agent": "kiri-update"})
    if cache.get("last_modified"):
        req.add_header("If-Modified-Since", cache["last_modified"])
    now = _dt.datetime.now(_dt.timezone.utc)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(FEED_MAX_BYTES + 1)
            lm = resp.headers.get("Last-Modified")
        items = parse_feed(data)
        util.atomic_write_bytes(P.NEWS_FEED, data, 0o644)
        cache = merge(cache, items, now)
        if lm:
            cache["last_modified"] = lm
        return cache, len(data)
    except urllib.error.HTTPError as e:
        if e.code == 304:
            cache = dict(cache)
            cache["last_fetch"] = now.replace(microsecond=0).isoformat()
            return cache, 0
        util.log("news feed: HTTP %s" % e.code)
    except Exception as e:
        util.log("news feed not fetched: %s" % e)
    return cache, 0


def load_cache() -> dict:
    c = util.read_json(P.NEWS_STATE, {})
    return c if isinstance(c, dict) else {}


def save_cache(cache: dict) -> None:
    util.atomic_write_json(P.NEWS_STATE, cache, 0o644)
