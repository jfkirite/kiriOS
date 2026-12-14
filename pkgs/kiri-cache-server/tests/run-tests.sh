#!/bin/bash
# Unit tests for kiri-cache-server (not installed). Run from check() in the
# PKGBUILD, or by hand: bash pkgs/kiri-cache-server/tests/run-tests.sh
# Ends with a count line like the other suites ("N passed, M failed").
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export KIRI_CACHE_SERVER_SRC=${KIRI_CACHE_SERVER_SRC:-$(dirname "$here")}
sh -n "$KIRI_CACHE_SERVER_SRC/50-kiri-cache-server"
cd "$here"
log=$(mktemp)
trap 'rm -f "$log"' EXIT
rc=0
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s "$here" -p 'test_*.py' -v 2>&1 | tee "$log" || rc=$?
ran=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\} in .*/\1/p' "$log" | tail -n1)
bad=0
for n in $(grep -E '^FAILED \(' "$log" | grep -oE '(failures|errors)=[0-9]+' | cut -d= -f2); do
    bad=$((bad + n))
done
if [[ -z $ran ]]; then
    echo "no test count (unittest did not finish)"
    exit $(( rc ? rc : 1 ))
fi
echo
echo "$((ran - bad)) passed, ${bad} failed"
exit "$rc"
