#!/bin/bash
# Unit tests for kiri-update (not installed). Run from check() in the PKGBUILD,
# or by hand on the builder: bash pkgs/kiri-update/tests/run-tests.sh
#   KIRI_UPDATE_LIB  directory that contains the kiri_update package
#                    (default: assembled from the *.py files next to tests/)
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
pkg=$(dirname "$here")
lib=${KIRI_UPDATE_LIB:-}
if [[ -z $lib ]]; then
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    mkdir -p "$tmp/kiri_update"
    cp "$pkg"/*.py "$tmp/kiri_update/"
    lib=$tmp
fi
[[ -f $lib/kiri_update/helper.py ]] || { echo "run-tests: no kiri_update in $lib" >&2; exit 2; }

cd "$here"
PYTHONPATH="$lib:$here" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m unittest discover -s "$here" -p 'test_*.py' -v
