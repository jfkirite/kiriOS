#!/usr/bin/env bash
# End-to-end test of the [kiri] repository on a fresh, minimal Arch root.
#
#   ./scripts/test-repo.sh [--channel test|release] [--keep]
#
# Serves <project>/repo/<channel>/ on 127.0.0.1:8080 (good) and a scratch copy
# on 127.0.0.1:8081 (tampered), pacstraps a clean Arch root with its own new
# pacman keyring and Arch's stock /etc/pacman.conf (from the pacman package),
# then checks:
#   setup      wrong fingerprint refused; failed setup rolls pacman.conf back;
#              correct setup; re-run is a no-op; [kiri] last; mirrorlist content
#   install    pacman -S of one kiri package (KIRI_TEST_PKG, default kiri-update;
#              with its Arch dependencies about 170 packages / 190 MiB come
#              from the Arch mirrors; installing the full kiri-meta desktop is
#              tested by test-meta.sh) and -Syu against the repo
#   keyring    trust coming ONLY from the kiri-keyring package (populate)
#   tamper     wrong package signature, modified package, unsigned database,
#              database signed by an unknown key: each must be refused with the
#              matching pacman error (not just any error)
#   revoke     a key listed in kiri-revoked is disabled and refused
# Exit code 0 only if every check passes. Build the repo first:
#   ./scripts/build-packages.sh --test-key
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${HOME}/kirios-work"
CHANNEL=test
KEEP=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --channel) CHANNEL="$2"; shift ;;
        --keep) KEEP=true ;;
        -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
log() { echo; echo ">> $*"; }

REPO="${PROJECT}/repo/${CHANNEL}"
# Package for the install/tamper checks: what matters here is signatures, not content.
# kiri-update is not small with its dependencies (about 190 MiB from the Arch
# mirrors, audit K-024); set KIRI_TEST_PKG to a kiri package with few Arch
# dependencies (for example kiri-keyring or kiri-pacific-defaults) for a lighter run.
TESTPKG="${KIRI_TEST_PKG:-kiri-update}"
ROOT="${WORK}/testroot"
BAD="${WORK}/repo-tampered"
URL="http://127.0.0.1:8080"
BADURL="http://127.0.0.1:8081"
[[ -f "${REPO}/kiri.db" && -f "${REPO}/kiri.asc" ]] || die "No built repo in ${REPO}. Run build-packages.sh first."
command -v python3 >/dev/null || die "python3 needed for the test web server."

KIRI_REPO_SERVERS=()
# shellcheck source=/dev/null
source <(tr -d '\r' < "${PROJECT}/kiri-repo.conf")

# The key we expect = the one the repo records. In real use the user gets the
# fingerprint from our docs.
FPR="$(cat "${REPO}/kiri.fpr")"
[[ "${FPR}" =~ ^[0-9A-F]{40}$ ]] || die "Could not read the key fingerprint from ${REPO}/kiri.fpr."

results=()
pass() { results+=("PASS  $1"); echo "   PASS: $1"; }
fail() { results+=("FAIL  $1"); echo "   FAIL: $1"; }
check() { local d="$1"; shift; if "$@"; then pass "$d"; else fail "$d"; fi; }
# No prompts (stdin empty) and no command may hang the run.
in_root() { sudo timeout 300 arch-chroot "${ROOT}" "$@" </dev/null; }
key_validity() {   # prints gpg validity letter of FPR in the root's pacman keyring
    in_root gpg --homedir /etc/pacman.d/gnupg --batch --with-colons --list-keys "${FPR}" 2>/dev/null \
        | awk -F: '/^pub:/{print $2; exit}' || true
}

clean_root() {
    [[ -d "${ROOT}" ]] || return 0
    awk -v r="${ROOT}" 'index($2,r"/")==1 || $2==r {print $2}' /proc/mounts | sort -r |
        while read -r m; do sudo umount -R -l "$m" || true; done
    sudo rm -rf --one-file-system "${ROOT}"
}

pids=()
cleanup() {
    for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done
    ${KEEP} || clean_root
    rm -rf "${BAD}"
}
trap cleanup EXIT

# ---- web servers (both health-checked) -------------------------------------------
for port in 8080 8081; do
    ss -ltnH "sport = :${port}" | grep -q . && die "Port ${port} is already in use (an old test server?). Stop it and retry."
done
rm -rf "${BAD}"; mkdir -p "${BAD}"
python3 -m http.server 8080 --bind 127.0.0.1 --directory "${REPO}" >/dev/null 2>&1 & pids+=($!)
python3 -m http.server 8081 --bind 127.0.0.1 --directory "${BAD}" >/dev/null 2>&1 & pids+=($!)
echo probe > "${BAD}/probe"
for i in {1..20}; do
    curl -fsS -o /dev/null "${URL}/kiri.db" 2>/dev/null && curl -fsS -o /dev/null "${BADURL}/probe" 2>/dev/null && break
    sleep 0.5
done
curl -fsS -o /dev/null "${URL}/kiri.db" || die "Good server did not start on 8080."
curl -fsS -o /dev/null "${BADURL}/probe" || die "Tamper server did not start on 8081."

reset_bad() { rm -rf "${BAD:?}"/*; cp -a "${REPO}/." "${BAD}/"; }

# ---- fresh Arch root --------------------------------------------------------------
log "Creating a fresh Arch root at ${ROOT}"
clean_root
# Owned by root, like a real /: a builder-owned root makes systemd-tmpfiles
# print "unsafe path transition" and fail its hook (noise that could hide a real
# failure; audit K-025).
sudo install -d -o root -g root -m 755 "${ROOT}"
# -K: brand-new keyring in the target, populated from archlinux-keyring only.
# Nothing about kiri is trusted yet. pacstrap copies the host's mirrorlist.
# shellcheck source=lib/arch-only.sh
source "${PROJECT}/scripts/lib/arch-only.sh"
why="$(check_arch_only /etc/pacman.conf)" || die "Builder must use Arch repos only: ${why}"
sudo pacstrap -C /etc/pacman.conf -K "${ROOT}" base >/dev/null
sudo mount --bind "${ROOT}" "${ROOT}"   # arch-chroot expects a mount point
# Unknown keys: never look them up on public keyservers/WKD from the test root.
# Results must not depend on the internet or on what a keyserver happens to hold.
sudo sed -i '/^keyserver/d' "${ROOT}/etc/pacman.d/gnupg/gpg.conf"
printf '%s\n' 'auto-key-locate local' 'no-auto-key-retrieve' | sudo tee -a "${ROOT}/etc/pacman.d/gnupg/gpg.conf" >/dev/null

# The root keeps the pacman.conf its own pacman package installed (stock Arch).
grep -qE '^\[(core|extra)\]' "${ROOT}/etc/pacman.conf" || die "Unexpected pacman.conf in the test root."
sudo cp "${ROOT}/etc/pacman.conf" "${WORK}/pacman.conf.orig"
sudo install -m755 "${PROJECT}/scripts/add-kiri-repo.sh" "${ROOT}/root/add-kiri-repo.sh"

# ---- setup -----------------------------------------------------------------------
log "Setup: a wrong fingerprint is refused before anything changes"
wrong="0000000000000000000000000000000000000000"
if in_root /root/add-kiri-repo.sh --server "${URL}" --fingerprint "${wrong}" >"${WORK}/t.log" 2>&1; then
    fail "wrong fingerprint: add-kiri-repo.sh accepted it"
else
    grep -q 'does not match the fingerprint' "${WORK}/t.log" && sudo cmp -s "${ROOT}/etc/pacman.conf" "${WORK}/pacman.conf.orig" \
        && pass "wrong fingerprint refused (key mismatch), pacman.conf untouched" \
        || fail "wrong fingerprint: refused for another reason, or pacman.conf changed: $(tail -1 "${WORK}/t.log")"
fi

log "Setup: a failure half-way rolls pacman.conf back"
reset_bad
rm -f "${BAD}"/kiri-keyring-*.pkg.tar.zst*      # database fine, keyring package missing
if in_root /root/add-kiri-repo.sh --server "${BADURL}" --fingerprint "${FPR}" >"${WORK}/t.log" 2>&1; then
    fail "rollback: add-kiri-repo.sh succeeded with a missing package"
else
    grep -q 'restored from' "${WORK}/t.log" && sudo cmp -s "${ROOT}/etc/pacman.conf" "${WORK}/pacman.conf.orig" \
        && in_root pacman -Sy >/dev/null 2>&1 \
        && pass "failed setup restored pacman.conf; pacman -Sy still works" \
        || fail "rollback: pacman.conf not restored or pacman -Sy broken: $(tail -2 "${WORK}/t.log" | tr '\n' ' ')"
fi
in_root pacman-key --delete "${FPR}" >/dev/null 2>&1 || true   # start the real setup from zero

log "Setup: the real thing"
check "add-kiri-repo.sh: repo verified, key trusted, [kiri] added, keyring + mirrorlist installed" \
    in_root /root/add-kiri-repo.sh --server "${URL}" --fingerprint "${FPR}"
in_root /root/add-kiri-repo.sh --server "${URL}" --fingerprint "${FPR}" >"${WORK}/t.log" 2>&1 \
    && grep -q 'already set up' "${WORK}/t.log" \
    && pass "running add-kiri-repo.sh again is a harmless no-op" || fail "re-run of add-kiri-repo.sh misbehaved"
last="$(grep -E '^\[[^]]+\]' "${ROOT}/etc/pacman.conf" | tail -1)"
check "[kiri] is the last repo in pacman.conf (found ${last})" test "${last}" == "[kiri]"
check "[kiri] uses /etc/pacman.d/kiri-mirrorlist" \
    bash -c "sed -n '/^\[kiri\]/,\$p' '${ROOT}/etc/pacman.conf' | grep -q '^Include = /etc/pacman.d/kiri-mirrorlist'"
want="$(printf 'Server = %s\n' "${KIRI_REPO_SERVERS[@]}")"
check "installed kiri-mirrorlist lists exactly KIRI_REPO_SERVERS" \
    test "$(grep '^Server = ' "${ROOT}/etc/pacman.d/kiri-mirrorlist")" == "${want}"

# From here on always talk to the repo under test, whatever the mirrorlist says.
point_at() {
    sudo sed -i "/^\[kiri\]/,\$ { s|^Include = /etc/pacman.d/kiri-mirrorlist|Server = $1|; s|^Server = .*|Server = $1| }" "${ROOT}/etc/pacman.conf"
}
point_at "${URL}"

# ---- install ---------------------------------------------------------------------
log "Install"
check "pacman -S ${TESTPKG} installs with signature checks on" in_root pacman -S --noconfirm "${TESTPKG}"
check "${TESTPKG}, kiri-keyring and kiri-mirrorlist are installed" \
    in_root pacman -Q "${TESTPKG}" kiri-keyring kiri-mirrorlist
check "pacman -Syu works with [kiri] enabled" in_root pacman -Syu --noconfirm

# ---- keyring package alone establishes trust ---------------------------------------
log "Keyring: trust must come from the kiri-keyring package (pacman-key --populate kiri)"
in_root pacman-key --delete "${FPR}" >/dev/null 2>&1 || true
if in_root pacman -Syy >"${WORK}/t.log" 2>&1; then
    fail "with the key removed, pacman still accepted the [kiri] database"
else
    grep -qE 'is unknown|unknown public key' "${WORK}/t.log" \
        && pass "with the key removed, the [kiri] database is refused (key unknown)" \
        || fail "with the key removed, refused for an unexpected reason: $(grep -m1 error "${WORK}/t.log")"
fi
kr="$(cd "${REPO}" && ls kiri-keyring-*.pkg.tar.zst | sort -V | tail -1)"
sudo cp "${REPO}/${kr}" "${ROOT}/root/"
# pacman -U still loads every sync DB, and the cached [kiri] DB can't be verified
# without the key, which aborts the transaction. Recovery (and a fresh install)
# starts without a [kiri] DB, so drop it first. Documented in docs/REPO.md.
sudo rm -f "${ROOT}"/var/lib/pacman/sync/kiri.*
in_root pacman -U --noconfirm "/root/${kr}" >"${WORK}/t.log" 2>&1 || true
v="$(key_validity)"
[[ "${v}" == f || "${v}" == u ]] || { echo "   pacman -U output:"; sed 's/^/     /' "${WORK}/t.log" | tail -15; }
check "installing kiri-keyring alone makes the key fully trusted (validity '${v}')" \
    bash -c "[[ '${v}' == f || '${v}' == u ]]"
check "after that, pacman -Syy accepts the [kiri] database again" in_root pacman -Syy

# ---- tamper ------------------------------------------------------------------------
point_at "${BADURL}"
pkgfile="$(cd "${REPO}" && ls "${TESTPKG}"-[0-9]*.pkg.tar.zst | head -1)"
other="$(cd "${REPO}" && ls kiri-mirrorlist-*.pkg.tar.zst | head -1)"
drop_cache() { sudo find "${ROOT}/var/cache/pacman/pkg" -name 'kiri-*' -delete; }
expect_refused() {   # $1 description, $2 required error regex, rest = command in root
    local d="$1" re="$2"; shift 2
    if in_root "$@" >"${WORK}/t.log" 2>&1; then
        fail "${d}: pacman ACCEPTED it"
    elif grep -qiE 'from 127\.0\.0\.1:808[01] : (Failed to connect|Could not connect)|Permission denied|timed out|Terminated' "${WORK}/t.log"; then
        fail "${d}: refused for an unrelated reason: $(grep -m1 -iE 'failed|could not|refused|denied' "${WORK}/t.log")"
    elif grep -qiE "${re}" "${WORK}/t.log"; then
        pass "${d}: refused ($(grep -m1 -iE "${re}" "${WORK}/t.log" | head -c 110))"
    else
        fail "${d}: refused, but not with the expected error: $(grep -m1 -i error "${WORK}/t.log")"
    fi
}

log "Tamper: package served with the signature of another package"
reset_bad; cp "${BAD}/${other}.sig" "${BAD}/${pkgfile}.sig"; drop_cache
expect_refused "wrong package signature" 'signature from .* is invalid' pacman -Syy --noconfirm "${TESTPKG}"

log "Tamper: package content modified (same size, one byte changed)"
reset_bad; drop_cache
size=$(stat -c %s "${BAD}/${pkgfile}")
printf '\xff' | dd of="${BAD}/${pkgfile}" bs=1 seek=$(( size / 2 )) conv=notrunc status=none
expect_refused "modified package" 'signature from .* is invalid|invalid or corrupted package|checksum' \
    pacman -Syy --noconfirm "${TESTPKG}"

log "Tamper: database without signature"
reset_bad; rm -f "${BAD}/kiri.db.sig"
expect_refused "unsigned database" "kiri\.db\.sig.*404|missing required signature" pacman -Syy --noconfirm

log "Tamper: database signed by an unknown key"
reset_bad
evil="$(mktemp -d)"
gpg --homedir "${evil}" --batch --passphrase '' --quick-gen-key "evil <evil@example.invalid>" ed25519 sign 1d 2>/dev/null
EVIL="$(gpg --homedir "${evil}" --batch --with-colons --list-keys | awk -F: '/^fpr:/{print $10; exit}')"
gpg --homedir "${evil}" --batch --yes --detach-sign --no-armor -o "${BAD}/kiri.db.sig" "${BAD}/kiri.db"
rm -rf "${evil}"
expect_refused "database signed by unknown key" "key \"${EVIL}\" is unknown" pacman -Syy --noconfirm

# ---- revocation (last: it disables the key for good in this root) -------------------
log "Revoke: a key listed in kiri-revoked is disabled"
point_at "${URL}"
echo "${FPR}" | sudo tee "${ROOT}/usr/share/pacman/keyrings/kiri-revoked" >/dev/null
: | sudo tee "${ROOT}/usr/share/pacman/keyrings/kiri-trusted" >/dev/null
in_root pacman-key --populate kiri >/dev/null 2>&1 || true
check "revoked key is disabled in the pacman keyring" \
    bash -c "sudo arch-chroot '${ROOT}' gpg --homedir /etc/pacman.d/gnupg --batch --with-colons --list-keys '${FPR}' 2>/dev/null | awk -F: '/^pub:/{print \$12}' | grep -q D"
# Must be refused because of THIS key, not because some key is unknown.
expect_refused "database signed by a revoked key" "(signature from|key) .*(${FPR}|kiriOS TEST).* (is invalid|is disabled|has been revoked|is marginal)|${FPR}.* (disabled|revoked)" pacman -Syy --noconfirm

# ---- summary ---------------------------------------------------------------------
echo; echo "==== [kiri] repo test (${CHANNEL}, key ${FPR}) ===="
printf '%s\n' "${results[@]}"
n_fail=$(printf '%s\n' "${results[@]}" | grep -c '^FAIL' || true)
echo "$(( ${#results[@]} - n_fail ))/${#results[@]} passed."
(( n_fail == 0 ))
