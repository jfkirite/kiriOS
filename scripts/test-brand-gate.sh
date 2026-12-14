#!/usr/bin/env bash
# Static brand gate for the "Wordmark only" kiri brand (owner 2026-12-13).
# Read-only: it changes no file and downloads nothing.
#
#   ./scripts/test-brand-gate.sh
#
# 1. Grep gate: no old-mark names ("vaka", "mark-", "k-mark", "k-icon",
#    "k-lockup", "lockup-") in pkgs/**/*.svg, show.qml, kirios.plymouth,
#    branding.desc, kcm-about-distrorc, every PKGBUILD, scripts/ and iso/.
#    Comment lines that say "no vaka" / "vaka removed" are allowed.
#    No reference to a deleted file (kirios-vaka, plymouth-vaka, -detailed,
#    mark-small, icon-on-dark) in the same files.
# 2. Colour lint: every colour in the brand.py files, branding.desc,
#    archiso_head.cfg, kirios.plymouth and kirios-art.py is in the kit
#    palette.json (case-insensitive). Syslinux #AARRGGBB is read as #RRGGBB,
#    fully transparent #00xxxxxx is allowed, Plymouth 0xRRGGBB is read as
#    #RRGGBB. Colours found only in a palette section marked "Legacy" are
#    listed as a warning.
# 3. pkgs/kiri-welcome/brand.py and pkgs/kiri-update/brand.py are identical.
#
# Exit 0 when all pass, 1 when any check fails.
set -uo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT}" || exit 1
SELF="scripts/$(basename "${BASH_SOURCE[0]}")"
PALETTE="docs/branding/kiri-brand/palette.json"
FAIL=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; FAIL=1; }

# Files to check: tracked files only (git), so build output (src/, pkg/,
# render/, work/) never counts. Falls back to find when git is unavailable.
list_files() {
    if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        git ls-files -- 'pkgs/**/*.svg' 'pkgs/*.svg' \
            'pkgs/**/show.qml' 'pkgs/**/kirios.plymouth' 'pkgs/**/branding.desc' \
            'pkgs/**/kcm-about-distrorc' 'pkgs/**/PKGBUILD' 'scripts/' 'iso/'
    else
        find pkgs scripts iso \( -name src -o -name pkg -o -name render -o -name work \) -prune -o -type f \
            \( -path 'pkgs/*' \( -name '*.svg' -o -name show.qml -o -name kirios.plymouth \
               -o -name branding.desc -o -name kcm-about-distrorc -o -name PKGBUILD \) \
               -o -path 'scripts/*' -o -path 'iso/*' \) -print
    fi | grep -vxF "${SELF}" | sort -u
}
mapfile -t FILES < <(list_files)
# Only text files (skip PNG and other binaries in iso/).
TEXT_FILES=()
for f in "${FILES[@]}"; do
    [[ -f "$f" && ! -L "$f" ]] || continue
    grep -Iq . "$f" 2>/dev/null && TEXT_FILES+=("$f")
done
echo ">> Grep gate over ${#TEXT_FILES[@]} text files (of ${#FILES[@]} listed)"

# 1a. Old-mark names. Boundaries keep "wordmark-", "dark-icon" etc. out.
OLD_MARK='vaka|(^|[^a-z0-9])mark-|(^|[^a-z0-9])k-(mark|icon|lockup)|(^|[^a-z0-9])lockup-'
# Known non-brand names that contain "mark-" (a script, not artwork).
ALLOW_NAME='kiri-update-mark-stale'
# Comment lines that only record the removal.
ALLOW_COMMENT='^[^:]*:[0-9]+:[[:space:]]*(#|//|\*|/\*|<!--|;).*(no vaka|vaka removed)'
hits="$(grep -nHiE "${OLD_MARK}" "${TEXT_FILES[@]}" 2>/dev/null \
        | grep -viE "${ALLOW_COMMENT}" \
        | sed -E "s/${ALLOW_NAME}//g" \
        | grep -iE ":[0-9]+:.*(${OLD_MARK})" || true)"
if [[ -n "${hits}" ]]; then
    fail "old-mark names found ($(printf '%s\n' "${hits}" | wc -l) lines):"
    printf '%s\n' "${hits}" | cut -c1-220 | sed 's/^/    /'
else
    pass "no vaka / mark- / k-mark / k-icon / k-lockup / lockup- names"
fi

# 1b. References to deleted files.
DELETED='kirios-vaka|plymouth-vaka|-detailed|mark-small|icon-on-dark'
hits="$(grep -nHiE "${DELETED}" "${TEXT_FILES[@]}" 2>/dev/null || true)"
if [[ -n "${hits}" ]]; then
    fail "references to deleted files:"
    printf '%s\n' "${hits}" | cut -c1-220 | sed 's/^/    /'
else
    pass "no reference to kirios-vaka / plymouth-vaka / -detailed / mark-small / icon-on-dark"
fi

# 2. Colour lint.
echo
echo ">> Colour lint against ${PALETTE}"
COLOUR_FILES=(
    pkgs/kiri-welcome/brand.py
    pkgs/kiri-update/brand.py
    pkgs/kiri-calamares-config/branding.desc
    iso/kiri-desktop/syslinux/archiso_head.cfg
    pkgs/kiri-branding/kirios.plymouth
    docs/branding/kiri-brand/tools/kirios-art.py
)
if [[ ! -f "${PALETTE}" ]]; then
    fail "palette not found: ${PALETTE}"
else
    # Palette colours, upper case; "legacy" = only in a section whose _note says Legacy.
    read -r -d '' PYPAL <<'PY'
import json, re, sys
p = json.load(open(sys.argv[1], encoding="utf-8"))
cur, legacy = set(), set()
# Top-level sections whose _note starts with "Legacy"; a section named
# "<legacy>-..." (e.g. "sail-shade" next to "sail") is legacy too.
legacy_keys = [k for k, v in p.items() if isinstance(v, dict)
               and str(v.get("_note", "")).lower().startswith("legacy")]
def walk(node, is_legacy):
    if isinstance(node, dict):
        note = str(node.get("_note", ""))
        is_legacy = is_legacy or note.lower().startswith("legacy")
        for k, v in node.items():
            walk(v, is_legacy or (node is p and any(k == L or k.startswith(L + "-") for L in legacy_keys)))
    elif isinstance(node, list):
        for v in node:
            walk(v, is_legacy)
    elif isinstance(node, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", node):
        (legacy if is_legacy else cur).add(node.upper())
walk(p, False)
for c in sorted(cur):
    print("C", c)
for c in sorted(legacy - cur):
    print("L", c)
PY
    declare -A PAL=()
    while read -r kind c; do PAL["$c"]="$kind"; done < <(python3 -c "${PYPAL}" "${PALETTE}")
    echo "   palette: ${#PAL[@]} colours"
    for f in "${COLOUR_FILES[@]}"; do
        if [[ ! -f "$f" ]]; then fail "colour file missing: $f"; continue; fi
        misses=(); legacy=()
        # #RRGGBB, #AARRGGBB (syslinux) and 0xRRGGBB (plymouth).
        while IFS=: read -r ln raw; do
            c="${raw^^}"
            case "$c" in
                0X*) c="#${c:2}" ;;
            esac
            if [[ ${#c} -eq 9 ]]; then
                [[ "${c:1:2}" == "00" ]] && continue   # fully transparent
                c="#${c:3}"
            fi
            [[ ${#c} -eq 7 ]] || continue
            case "${PAL[$c]:-}" in
                C) ;;
                L) legacy+=("${ln}:${raw}") ;;
                *) misses+=("${ln}:${raw}") ;;
            esac
        done < <(grep -noE '(#[0-9A-Fa-f]{8}|#[0-9A-Fa-f]{6}|0x[0-9A-Fa-f]{6})\b' "$f")
        if (( ${#misses[@]} )); then
            fail "$f: ${#misses[@]} colour(s) not in palette: ${misses[*]}"
        else
            pass "$f: every colour is in the palette"
        fi
        if (( ${#legacy[@]} )); then
            echo "WARN: $f: colour(s) only in a Legacy palette section: ${legacy[*]}"
        fi
    done
fi

# 3. Identical brand.py.
echo
echo ">> brand.py copies"
if cmp -s pkgs/kiri-welcome/brand.py pkgs/kiri-update/brand.py; then
    pass "pkgs/kiri-welcome/brand.py and pkgs/kiri-update/brand.py are identical"
else
    fail "pkgs/kiri-welcome/brand.py and pkgs/kiri-update/brand.py differ:"
    diff -u pkgs/kiri-welcome/brand.py pkgs/kiri-update/brand.py | head -40
fi

echo
if (( FAIL )); then
    echo "RESULT: FAIL"
    exit 1
fi
echo "RESULT: PASS"
exit 0
