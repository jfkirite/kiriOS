#!/usr/bin/env bash
# Compare archiso's releng profile at our pinned version (iso-upstream.conf) with the
# latest Arch archiso, and try to carry the upstream changes into iso/kiri-desktop/.
# Phase 8: the weekly upstream-sync workflow runs this and opens a PULL REQUEST with the
# result; nothing is ever merged automatically.
#
#   ./scripts/sync-upstream.sh            report only (markdown on stdout)
#   ./scripts/sync-upstream.sh --apply    also apply what applies cleanly and bump the pin
#
# Needs network to the Arch Linux Archive (old archiso) and the Arch repos (new one).
set -euo pipefail
cd "$(dirname "$0")/.."
APPLY=false; [[ "${1:-}" == --apply ]] && APPLY=true
# shellcheck source=/dev/null
source iso-upstream.conf
OLD="${ARCHISO_VERSION}"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT

curl -fsSL -o "$T/old.pkg.tar.zst" \
    "https://archive.archlinux.org/packages/a/archiso/archiso-${OLD}-any.pkg.tar.zst"
mkdir "$T/old" "$T/new"
bsdtar -xf "$T/old.pkg.tar.zst" -C "$T/old" usr/share/archiso/configs/releng
NEW=$(pacman -Si archiso | awk -F': ' '/^Version/{print $2; exit}')
curl -fsSL -o "$T/new.pkg.tar.zst" "$(pacman -Sp archiso | tail -1)"   # no root needed
bsdtar -xf "$T/new.pkg.tar.zst" -C "$T/new" usr/share/archiso/configs/releng

echo "# archiso releng sync: ${OLD} -> ${NEW}"
echo
if [[ "$OLD" == "$NEW" ]]; then echo "Nothing to do: archiso is still ${OLD}."; exit 0; fi

( cd "$T" && diff -ruN old/usr/share/archiso/configs/releng new/usr/share/archiso/configs/releng ) \
    > "$T/releng.diff" || true
echo "Upstream changed $(grep -c '^diff ' "$T/releng.diff" || true) file(s). Changelog:"
echo "https://gitlab.archlinux.org/archlinux/archiso/-/blob/master/CHANGELOG.rst"
echo
echo '```diff'; cat "$T/releng.diff"; echo '```'
echo
if $APPLY; then
    if patch -p6 -d iso/kiri-desktop --forward --reject-file=- --no-backup-if-mismatch \
            < "$T/releng.diff" > "$T/patch.log" 2>&1; then
        echo "**All upstream changes applied cleanly.**"
    else
        echo "**Some hunks did not apply (conflicts with our changes; see docs/UPSTREAM-DIFF.md):**"
        echo; echo '```'; cat "$T/patch.log"; echo '```'
    fi
    sed -i "s/^ARCHISO_VERSION=.*/ARCHISO_VERSION=\"${NEW}\"/" iso-upstream.conf
    echo; echo "iso-upstream.conf now pins ${NEW}. Build and boot-test the ISO before merging."
fi
