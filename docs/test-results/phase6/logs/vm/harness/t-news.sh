source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test news
N=aged-uefi-Xnews
xboot $N || exit 1
g $N 120 $SP/g-newsfix.sh
CHK='systemctl start kiri-update-check.service; echo "K: check=$(unit_result kiri-update-check.service | cut -c1-200)"
python3 - <<"P"
import json
p = json.load(open("/var/lib/kiri-update/plan.json")); h = p.get("hold") or {}
print("K: held=%s reasons=%s policy=%s" % (h.get("held"), [r.get("code") + ("/" + str(r.get("slug"))) for r in h.get("reasons", [])], (p.get("policy") or {})))
P
journalctl -u xt-feed -o cat --no-pager | grep FEED-REQ | tail -1'
scen() {  # LABEL REPO FEED(item|empty|down) EXPECT-HELD EXPECT-REASON
  gs $N 600 "prep_mirrors $2 >/dev/null; rm -f /var/lib/kiri-update/news/state.json
case $3 in item) cp /run/xt/news/feed-item.xml /run/xt/news/feed.xml; systemctl start xt-feed 2>/dev/null;; empty) cp /run/xt/news/feed-empty.xml /run/xt/news/feed.xml; systemctl start xt-feed 2>/dev/null;; down) systemctl stop xt-feed;; esac
$CHK"
  if grep -q "K: held=$4 " <<<"$GOUT" && grep -q -- "$5" <<<"$GOUT"; then say "PASS: $1: held=$4 ($5)"; else say "FAIL: $1: $(grep 'K: held' <<<"$GOUT")"; fi
}
gs $N 60 'set_metered no'
# control first: pacman -Sy keeps a staged kiri.db when the server copy is older (If-Modified-Since),
# and the fixture repos were built after repo/test
scen "control: shipped policy (reviewed 2026-12-09), empty feed" kiri empty False "held=False"
scen "feed item dated after kiri-news-reviewed (2026-12-10 > 2026-12-09)" pol-feed item True "news-unreviewed"
gs $N 300 'systemctl start kiri-update-apps.service; echo "K: apps=$(unit_result kiri-update-apps.service | cut -c1-200)"'
grep -q '"verb": "apps"' <<<"$GOUT" && ! grep -q '"code": "hold"' <<<"$GOUT" && say "PASS: apps unit not blocked by the system hold ($(grep -o '"code": "[a-z-]*"' <<<"$GOUT" | head -1))" || say "FAIL: apps blocked"
gs $N 300 'systemctl start kiri-update-download.service; echo "K: dl=$(unit_result kiri-update-download.service | cut -c1-200)"; ls /var/cache/pacman/pkg | wc -l'
grep -q '"code": "hold"' <<<"$GOUT" && say "PASS: system download refused while held (code hold)" || say "NOTE: download while held: $(grep 'K: dl' <<<"$GOUT")"
scen "policy bumped (kiri-news-reviewed=20261212), same feed" pol-bump item False "held=False"
scen "kiri-news-hold-kiri-test-item in the policy, empty feed" pol-slug empty True "news-hold/kiri-test-item"
scen "kiri-hold-system in the policy, empty feed" pol-sys empty True "hold-system"
scen "reviewed 2026-11-25, staged DBs up to 2026-12-08, feed unreachable" pol-old down True "dbs-newer-than-review"
xoff $N; xclean $N
verdict
