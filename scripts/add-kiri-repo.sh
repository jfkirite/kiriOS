#!/usr/bin/env bash
# Add the kiriOS [kiri] overlay repository to an existing Arch Linux system.
# Run as root on the target machine:
#
#   sudo ./add-kiri-repo.sh --server URL --fingerprint FPR
#
#   --server URL         base URL of the repo (where kiri.db and kiri.asc live)
#   --fingerprint FPR    the 40-hex-digit fingerprint of the kiriOS signing key,
#                        taken from the kiriOS website/docs, NOT from the server
#
# What it does (the usual way to add a signed third-party pacman repo):
#   1. downloads the public key, refuses it unless its fingerprint is exactly
#      FPR, and checks that the repo database really is signed by it, all
#      BEFORE touching the system
#   2. trusts the key, appends [kiri] as the LAST repo in /etc/pacman.conf
#      (backup kept) with SigLevel = Required for packages and database
#   3. installs kiri-keyring + kiri-mirrorlist, then points [kiri] at
#      /etc/pacman.d/kiri-mirrorlist so later server changes arrive as updates
# If anything fails after step 1, pacman.conf is restored, so Arch updates
# keep working. Safe to run again.
set -euo pipefail

SERVER=""
FPR=""
CONF=/etc/pacman.conf

while [[ $# -gt 0 ]]; do
    case "$1" in
        --server) SERVER="${2%/}"; shift ;;
        --fingerprint) FPR="${2^^}"; FPR="${FPR// /}"; shift ;;
        --conf) CONF="$2"; shift ;;   # for tests
        -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
log() { echo ">> $*"; }

[[ $EUID -eq 0 ]] || die "Run as root (sudo)."
[[ "${SERVER}" =~ ^(https?|file)://[^[:space:]]+$ ]] || die "--server must be a http(s):// or file:// URL without spaces."
[[ "${FPR}" =~ ^[0-9A-F]{40}$ ]] || die "--fingerprint must be the full 40-character key fingerprint."
[[ -f "${CONF}" ]] || die "${CONF} not found."
BACKUP="${CONF}.kiri-backup"

# Already set up? Finished is fine; half-finished (an earlier run was cut off
# before this version of the script restored things) is undone and redone.
if grep -q '^\[kiri\]' "${CONF}"; then
    if pacman -Q kiri-keyring kiri-mirrorlist >/dev/null 2>&1 \
       && sed -n '/^\[kiri\]/,$p' "${CONF}" | grep -q '^Include = /etc/pacman.d/kiri-mirrorlist'; then
        log "[kiri] is already set up in ${CONF}. Nothing to do."
        exit 0
    fi
    [[ -f "${BACKUP}" ]] || die "[kiri] is half set up in ${CONF} and there is no ${BACKUP}. Remove the [kiri] section by hand, then run again."
    log "Found a half-finished [kiri] setup; restoring ${BACKUP} and starting again"
    cp -a "${BACKUP}" "${CONF}"
fi

tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT
fetch() { curl -fsSL --retry 3 --connect-timeout 20 -o "${tmp}/$1" "${SERVER}/$1"; }

# ---- 1. check everything before changing anything ------------------------------
log "Downloading the kiriOS public key"
fetch kiri.asc || die "Could not download ${SERVER}/kiri.asc. Check the address and the connection."
got="$(gpg --homedir "${tmp}" --batch --with-colons --import-options show-only --import "${tmp}/kiri.asc" 2>/dev/null \
       | awk -F: '/^pub:/{want=1; next} want && /^fpr:/{print $10; want=0}')"   # primary keys only
grep -qxF "${FPR}" <<<"${got}" \
    || die "The key on the server does not match the fingerprint you gave (server has: ${got:-nothing}). Not trusting it."

log "Checking the repository database is signed by that key"
fetch kiri.db && fetch kiri.db.sig || die "Could not download kiri.db / kiri.db.sig from ${SERVER}."
gpg --homedir "${tmp}" --batch --quiet --import "${tmp}/kiri.asc" 2>/dev/null
gpg --homedir "${tmp}" --batch --status-fd 1 --verify "${tmp}/kiri.db.sig" "${tmp}/kiri.db" 2>/dev/null \
    | grep -q "^\[GNUPG:\] VALIDSIG .* ${FPR}\$" \
    || die "kiri.db on ${SERVER} is not validly signed by ${FPR}. Not changing anything."

# ---- 2. trust the key, add [kiri] -------------------------------------------------
pacman-key --add "${tmp}/kiri.asc" >/dev/null
pacman-key --lsign-key "${FPR}" >/dev/null

cp -a "${CONF}" "${BACKUP}"
# From here on, any failure puts the original pacman.conf back.
trap 'rc=$?; if (( rc )); then cp -a "${BACKUP}" "${CONF}"; echo "!! Failed; ${CONF} restored from ${BACKUP}." >&2; fi; rm -rf "${tmp}"' EXIT

write_conf() {   # atomic replace: a power cut leaves either the old or the new file
    cat > "${CONF}.kiri-new"
    chmod --reference="${CONF}" "${CONF}.kiri-new"
    mv -f "${CONF}.kiri-new" "${CONF}"
}

log "Adding [kiri] as the last repository in ${CONF} (backup: ${BACKUP})"
{ cat "${BACKUP}"; cat <<EOF

# kiriOS overlay repository. Keep it LAST: pacman uses the first repo that has
# a package, so [kiri] can never replace an Arch package.
[kiri]
SigLevel = Required
Server = ${SERVER}
EOF
} | write_conf

# ---- 3. keyring + mirrorlist -----------------------------------------------------
log "Installing kiri-keyring and kiri-mirrorlist"
pacman -Sy --noconfirm --needed kiri-keyring kiri-mirrorlist

ml=/etc/pacman.d/kiri-mirrorlist
if grep -qxF "Server = ${SERVER}" "${ml}"; then
    awk -v srv="Server = ${SERVER}" '
        /^\[/ { inkiri = ($0 == "[kiri]") }
        inkiri && $0 == srv { print "Include = /etc/pacman.d/kiri-mirrorlist"; next }
        { print }' "${CONF}" | write_conf
else
    echo "!! ${ml} does not list ${SERVER}; keeping the explicit Server line for [kiri]." >&2
fi

last="$(grep -E '^\[[^]]+\]' "${CONF}" | tail -1)"
[[ "${last}" == "[kiri]" ]] || die "Expected [kiri] to be the last repo in ${CONF}, found ${last}."
pacman -Sy >/dev/null || die "pacman -Sy fails with the new configuration."
log "Done. [kiri] is enabled. Install kiriOS with: pacman -Syu kiri-meta"
