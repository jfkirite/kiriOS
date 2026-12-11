#!/bin/bash
# Build helper for kiri-hwdetect (not installed). Reads NVIDIA's supportedchips.html
# (shipped in nvidia-utils) and writes, into OUTDIR:
#   nvidia-current.ids  device IDs the current driver supports (everything before
#                       the first "legacy_*" anchor)
#   nvidia-580.ids      device IDs in the "legacy_580.xx" section
#   nvidia-older.ids    device IDs only in older legacy sections (470.xx and
#                       before: nouveau only), minus any ID in the two lists above
#   nvidia-names.tsv    "<id><TAB><product name>" (first name seen per ID, all sections)
#   nvidia-ids.source   the driver version the lists came from
# IDs are lowercase 4-hex, sorted, unique. Exits non-zero if the page looks wrong.
#
# Usage: extract-nvidia-ids.sh SUPPORTEDCHIPS.HTML OUTDIR
set -euo pipefail

html=${1:?usage: extract-nvidia-ids.sh SUPPORTEDCHIPS.HTML OUTDIR}
out=${2:?usage: extract-nvidia-ids.sh SUPPORTEDCHIPS.HTML OUTDIR}
[[ -r $html ]] || { echo "extract-nvidia-ids: cannot read $html" >&2; exit 1; }
mkdir -p "$out"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# HTML Tidy wraps lines between attributes, so first put every tag on its own line:
# join all lines, then break before each '<'.
tr '\r\n' '  ' < "$html" | sed 's/</\n</g' > "$tmp/tags"

# Section-aware pass. The section changes only at <a name="..."> anchors:
#   start .. first legacy_* anchor  -> current
#   legacy_580.xx                   -> 580
#   any other legacy_*              -> older
#   subsys (footnote)               -> end
LC_ALL=C awk -v dir="$tmp" '
BEGIN { sec = "current"; legacy_seen = 0; s580_seen = 0; want_name = "" }
/^<a[ \t]/ && match($0, /name="[^"]*"/) {
    a = substr($0, RSTART + 6, RLENGTH - 7)
    if (a ~ /^legacy_/) {
        legacy_seen = 1
        if (a == "legacy_580.xx") { sec = "580"; s580_seen = 1 } else sec = "older"
    } else if (a == "subsys") {
        sec = "end"
    }
    next
}
/^<tr[ \t]/ && match($0, /id="devid[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]/) {
    id = tolower(substr($0, RSTART + 9, 4))
    want_name = ""
    if (sec == "current") print id > (dir "/cur")
    else if (sec == "580") print id > (dir "/580")
    else if (sec == "older") print id > (dir "/old")
    if (sec != "end") {
        # Only rows without a subsystem suffix name the chip itself.
        if (match($0, /id="devid[0-9A-Fa-f]+"/) && !(id in named)) want_name = id
    }
    next
}
/^<td>/ && want_name != "" {
    n = substr($0, 5)
    gsub(/&nbsp;/, " ", n); gsub(/&amp;/, "and", n); gsub(/[ \t]+/, " ", n)
    sub(/^ /, "", n); sub(/ $/, "", n)
    if (n != "") { named[want_name] = 1; printf "%s\t%s\n", want_name, n > (dir "/names") }
    want_name = ""
    next
}
END {
    if (!legacy_seen) { print "extract-nvidia-ids: no legacy_* anchor found" > "/dev/stderr"; exit 2 }
    if (!s580_seen)   { print "extract-nvidia-ids: no legacy_580.xx anchor found" > "/dev/stderr"; exit 2 }
}' "$tmp/tags"

touch "$tmp/cur" "$tmp/580" "$tmp/old" "$tmp/names"
LC_ALL=C sort -u "$tmp/cur" > "$out/nvidia-current.ids"
LC_ALL=C sort -u "$tmp/580" > "$out/nvidia-580.ids"
# An ID listed for a newer driver is never "older".
LC_ALL=C sort -u "$tmp/old" | LC_ALL=C comm -23 - <(LC_ALL=C sort -u "$tmp/cur" "$tmp/580")     > "$out/nvidia-older.ids"
LC_ALL=C sort -s -t "$(printf '\t')" -k1,1 -u "$tmp/names" > "$out/nvidia-names.tsv"

# Driver version, from the sentence "follow the link for the 620.85.02 driver".
ver=$(grep -o 'link for the [0-9][0-9.]* driver' "$tmp/tags" | head -n1 | grep -o '[0-9][0-9.]*[0-9]' || true)
printf 'nvidia-utils supportedchips.html, driver %s\n' "${ver:-unknown}" > "$out/nvidia-ids.source"

# Sanity checks: the build must fail rather than ship a wrong list.
fail=0
for f in nvidia-current.ids nvidia-580.ids nvidia-older.ids; do
    n=$(wc -l < "$out/$f")
    if (( n < 50 )); then echo "extract-nvidia-ids: $f has only $n IDs (need >= 50)" >&2; fail=1; fi
    if grep -qvx '[0-9a-f]\{4\}' "$out/$f"; then echo "extract-nvidia-ids: $f has malformed lines" >&2; fail=1; fi
done
need() { # need FILE ID: ID must be listed in FILE
    grep -qx "$2" "$out/$1" || { echo "extract-nvidia-ids: $2 missing from $1" >&2; fail=1; }
}
never() { # never ID: ID must be in neither the current nor the 580 list
    if grep -qx "$1" "$out/nvidia-current.ids" "$out/nvidia-580.ids"; then
        echo "extract-nvidia-ids: $1 (GTX 780, legacy 470) must not be listed" >&2; fail=1
    fi
}
need nvidia-current.ids 1e89   # RTX 2060 (Turing)
need nvidia-current.ids 2882   # RTX 4060 (Ada)
need nvidia-580.ids 13c2       # GTX 970 (Maxwell)
need nvidia-580.ids 1b80       # GTX 1080 (Pascal)
need nvidia-580.ids 1d81       # Titan V (Volta)
never 1004                     # GTX 780 (Kepler) -> nouveau
need nvidia-older.ids 1004     # ... and it is a known older card
exit "$fail"
