#!/bin/bash
# Installer slideshow pages with the kiriOS wordmark (run on the builder from the repo root):
#   bash docs/test-results/rebrand-wordmark/render-slides.sh
# Same method as docs/test-results/slides/README.md (offscreen qml, needs qt6-declarative), but with
# ./runner.qml, which leaves the 15 s auto-advance off (the old runner captured page 1 again as page 10).
set -euo pipefail
CAL=$(mktemp -d); trap 'rm -rf "$CAL"' EXIT
bsdtar -C "$CAL" -xf "$(ls repo/test/calamares-[0-9]*.pkg.tar.zst | tail -1)" 'usr/share/calamares/qml/*'
O=$PWD/docs/test-results/rebrand-wordmark/slides
mkdir -p "$O"
for s in "800 450" "1366 768"; do
  # shellcheck disable=SC2086
  QT_QPA_PLATFORM=offscreen timeout 180 /usr/lib/qt6/bin/qml -I "$CAL/usr/share/calamares/qml" \
    docs/test-results/rebrand-wordmark/runner.qml -- $s "$O" "$PWD/pkgs/kiri-calamares-config/show.qml" 2>&1 | grep -v 'saved' || true
done
ls "$O" | wc -l
