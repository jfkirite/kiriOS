#!/bin/bash
# Maintainer helper (not shipped, not run by the build): regenerates
# arch-mirrorlist-pacific from archlinux.org. Run it from this folder on any
# Linux host with curl, check the diff, then update sha256sums in PKGBUILD
# (updpkgsums or sha256sum) and bump pkgver/pkgrel.
#
# Order: New Zealand, Australia, Singapore (each in archlinux.org's score
# order), then a short global fallback block. Every Server line is active.
set -euo pipefail

url='https://archlinux.org/mirrorlist/?country=NZ&country=AU&country=SG&protocol=https&ip_version=4&use_mirror_status=on'
out=arch-mirrorlist-pacific

# Reliable https fallbacks, all checked on https://archlinux.org/mirrors/status/json/
# (active, 100 % complete, IPv4) when this script was written:
#   geo.mirror.pkgbuild.com       Arch's own GeoDNS mirror
#   losangeles.mirror.pkgbuild.com  Arch's own mirror, US west coast
#   mirrors.ocf.berkeley.edu      US west coast (California)
#   fastly.mirror.pkgbuild.com    Arch's CDN mirror
fallbacks=(
    'https://geo.mirror.pkgbuild.com/$repo/os/$arch'
    'https://losangeles.mirror.pkgbuild.com/$repo/os/$arch'
    'https://mirrors.ocf.berkeley.edu/archlinux/$repo/os/$arch'
    'https://fastly.mirror.pkgbuild.com/$repo/os/$arch'
)

raw=$(curl -sSfL --proto '=https' "$url")

# archlinux.org prints "## <Country>" then "#Server = <url>" for each mirror.
pick() {
    printf '%s\n' "$raw" | awk -v want="$1" '
        /^## / { country = substr($0, 4); next }
        /^#Server = / && country == want { sub(/^#/, ""); print }'
}

nz=$(pick 'New Zealand'); au=$(pick 'Australia'); sg=$(pick 'Singapore')
[[ -n $nz && -n $au && -n $sg ]] || { echo "unexpected mirrorlist format" >&2; exit 1; }

{
    printf '##\n'
    printf '## kiriOS: Pacific-biased Arch Linux mirrorlist\n'
    printf '## Generated on %s (UTC) from:\n' "$(date -u +%Y-%m-%d)"
    printf '##   %s\n' "$url"
    printf '## Order: New Zealand, Australia, Singapore (by archlinux.org mirror score),\n'
    printf '## then global fallbacks.\n'
    printf '##\n'
    printf '## Shipped by kiri-pacific-defaults at /usr/share/kiri/arch-mirrorlist-pacific.\n'
    printf '## The kiriOS installer copies it to /etc/pacman.d/mirrorlist (Phase 4); the\n'
    printf '## "Find faster mirror" button (reflector, Phase 7) can re-rank it later.\n'
    printf '## This package never edits /etc/pacman.d/mirrorlist itself.\n'
    printf '##\n\n'
    printf '## New Zealand\n%s\n\n' "$nz"
    printf '## Australia\n%s\n\n' "$au"
    printf '## Singapore\n%s\n\n' "$sg"
    printf '## Global fallbacks (Arch GeoDNS, US west coast, CDN)\n'
    for f in "${fallbacks[@]}"; do printf 'Server = %s\n' "$f"; done
} > "$out"

echo "wrote $out"
