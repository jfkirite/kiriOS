#!/bin/bash
# Unit tests for kiri-cache-server (not installed). Run from check() in the
# PKGBUILD, or by hand: bash pkgs/kiri-cache-server/tests/run-tests.sh
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export KIRI_CACHE_SERVER_SRC=${KIRI_CACHE_SERVER_SRC:-$(dirname "$here")}
sh -n "$KIRI_CACHE_SERVER_SRC/50-kiri-cache-server"
cd "$here"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s "$here" -p 'test_*.py' -v
