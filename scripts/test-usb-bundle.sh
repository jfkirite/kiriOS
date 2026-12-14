#!/usr/bin/env bash
# Checks scripts/make-usb-bundle.sh against the local test repo (repo/test).
# No downloads, no build, no root: it only writes a bundle into a temp folder.
#
#   ./scripts/test-usb-bundle.sh
#
# Exit 0 when every check passes.
set -uo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT}" || exit 1
MAKE=scripts/make-usb-bundle.sh
pass=0 fail=0
check() {  # check NAME CMD...
    local name="$1"; shift
    if "$@" >/dev/null 2>&1; then pass=$((pass + 1)); echo "PASS  ${name}"
    else fail=$((fail + 1)); echo "FAIL  ${name}"; fi
}
[[ -f repo/test/kiri.db ]] || { echo "No built repo/test (run build-packages.sh --test-key first)."; exit 2; }
O="$(mktemp -d)"
trap 'rm -rf "${O}"' EXIT

check "refuses without --out" bash -c "! bash ${MAKE} --repo repo/test --test-key"
check "refuses the test repo without --test-key" bash -c "! bash ${MAKE} --repo repo/test --out '${O}'"
check "refuses an unknown package" bash -c "! bash ${MAKE} --repo repo/test --test-key --out '${O}' kiri-nonexistent"
check "writes a bundle" bash "${MAKE}" --repo repo/test --test-key --out "${O}"
D="$(ls -d "${O}"/kirios-update-* 2>/dev/null | head -n1)"
check "bundle folder exists" test -d "${D}"
check "install script, README, SHA256SUMS, kiri.asc" bash -c "cd '${D}' && test -f install-kiri-update.sh -a -f README.txt -a -f SHA256SUMS -a -f kiri.asc"
check "install script parses" bash -n "${D}/install-kiri-update.sh"
check "SHA256SUMS matches" bash -c "cd '${D}' && sha256sum --quiet -c SHA256SUMS"
check "every package has its .sig" bash -c "cd '${D}' && for p in *.pkg.tar.zst; do test -f \"\$p.sig\" || exit 1; done"
check "live-ISO-only packages left out" bash -c "! ls '${D}' | grep -qE '^kiri-(calamares-config|live-overrides)-'"
check "one version per package" bash -c "cd '${D}' && ls *.pkg.tar.zst | sed -E 's/-[^-]+-[^-]+-any\.pkg\.tar\.zst$//' | sort | uniq -d | grep -q . && exit 1 || exit 0"
check "kiri-update and kiri-update-policy both present" bash -c "ls '${D}' | grep -qE '^kiri-update-[0-9]' && ls '${D}' | grep -qE '^kiri-update-policy-[0-9]'"
check "install script needs root" bash -c "grep -q 'EUID} -eq 0' '${D}/install-kiri-update.sh'"
check "install script uses LocalFileSigLevel = Required" grep -q 'LocalFileSigLevel = Required' "${D}/install-kiri-update.sh"
check "install script trusts only the PC's kiri-keyring" grep -q '/usr/share/pacman/keyrings/kiri-trusted' "${D}/install-kiri-update.sh"
check "a second bundle on the same day is refused" bash -c "! bash ${MAKE} --repo repo/test --test-key --out '${O}'"
echo
echo "${pass} passed, ${fail} failed"
(( fail == 0 ))
