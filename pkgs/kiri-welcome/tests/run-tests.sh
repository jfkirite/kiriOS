#!/bin/bash
# Tests for kiri-welcome (not installed). Run from check() in the PKGBUILD, or
# by hand on the builder: bash pkgs/kiri-welcome/tests/run-tests.sh
#   KIRI_WELCOME_LIB  directory that contains the kiri_welcome package
#                     (default: assembled from the *.py files next to tests/)
#   KIRI_UPDATE_LIB   directory that contains kiri_update (default: the
#                     installed /usr/lib/kiri-update, else ../kiri-update/*.py)
#   KIRI_WELCOME_SHOTS  write the offscreen screenshots there (PNG)
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
pkg=$(dirname "$here")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
lib=${KIRI_WELCOME_LIB:-}
if [[ -z $lib ]]; then
    mkdir -p "$tmp/w/kiri_welcome"
    cp "$pkg"/*.py "$tmp/w/kiri_welcome/"
    lib=$tmp/w
fi
[[ -f $lib/kiri_welcome/uiwindow.py ]] || { echo "run-tests: no kiri_welcome in $lib" >&2; exit 2; }
ulib=${KIRI_UPDATE_LIB:-}
if [[ -z $ulib ]]; then
    if [[ -f /usr/lib/kiri-update/kiri_update/net.py ]]; then
        ulib=/usr/lib/kiri-update
    else
        mkdir -p "$tmp/u/kiri_update"
        cp "$pkg"/../kiri-update/*.py "$tmp/u/kiri_update/"
        ulib=$tmp/u
    fi
fi
export KIRI_UPDATE_LIB=$ulib
cd "$here"
PYTHONPATH="$lib:$ulib:$here" PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen \
    python3 -m unittest discover -s "$here" -p 'test_*.py' -v
