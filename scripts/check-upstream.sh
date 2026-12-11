#!/usr/bin/env bash
# Check the upstream programs we build into [kiri] (pkgs/aur/) for newer releases.
# Prints a markdown table; the weekly packages workflow puts it in the job summary.
# Updating a package stays a manual, reviewed step (CLAUDE.md §2 rule 10:
# review, pin checksums, build from the official source in a clean chroot).
set -euo pipefail
cd "$(dirname "$0")/.."

ver() { grep -m1 '^pkgver=' "pkgs/aur/$1/PKGBUILD" | cut -d= -f2; }
# Newest plain version tag (optionally prefixed with v) of a git repository.
tag() { git ls-remote --tags --refs "$1" 2>/dev/null | sed 's#.*refs/tags/v\{0,1\}##' \
        | grep -E '^[0-9]+(\.[0-9]+)+$' | sort -V | tail -1; }
nvidia580() { curl -fsSL https://download.nvidia.com/XFree86/Linux-x86_64/ \
        | grep -oE "580\.[0-9]+\.[0-9]+" | sort -uV | tail -1; }

echo "| Package | Ours | Newest upstream | |"
echo "|---|---|---|---|"
row() { local mark=""; [[ -n "$3" && "$2" != "$3" ]] && mark="**update available**"
        [[ -z "$3" ]] && mark="could not check"; echo "| $1 | $2 | ${3:--} | $mark |"; }
row brlaser            "$(ver brlaser)"            "$(tag https://github.com/Owl-Maintain/brlaser)"
row splix              "$(ver splix)"              "$(tag https://github.com/OpenPrinting/splix)"
row calamares          "$(ver calamares)"          "$(tag https://codeberg.org/Calamares/calamares)"
row ckbcomp            "$(ver ckbcomp)"            "$(tag https://salsa.debian.org/installer-team/console-setup)"
row nvidia-580xx-utils "$(ver nvidia-580xx-utils)" "$(nvidia580)"
echo "| epson-inkjet-printer-escpr | $(ver epson-inkjet-printer-escpr) | - | check Epson's download page by hand |"
echo
echo "Calamares, KDE Frameworks/Qt and the NVIDIA driver also need a rebuild when Arch moves"
echo "Qt/KF6 or linux-lts: if Calamares fails to start on a test ISO, bump its pkgrel and rebuild."
