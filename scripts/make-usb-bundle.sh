#!/usr/bin/env bash
# Make a USB update bundle of kiriOS's own packages for PCs that are already
# installed (owner 2026-12-14: old installs get the new look from a USB bundle,
# updated in place, nothing wiped; new installs get a new ISO).
#
#   ./scripts/make-usb-bundle.sh --out DIR [--repo repo/release] [--test-key] [PKGNAME...]
#
# Installed kiriOS PCs have no [kiri] repo (PLAN decision 2026-12-10): kiriOS's
# own packages change only with a newer ISO or with this bundle. This script
# builds nothing and downloads nothing. It copies already-built, signed
# kiri-* packages from a local repo folder (made by build-packages.sh) into
# DIR/kirios-update-YYYYMMDD/ together with:
#   install-kiri-update.sh  run on the installed PC: sudo bash install-kiri-update.sh
#   README.txt              plain-English steps for the person at the PC
#   SHA256SUMS              checked by the install script before anything else
#   kiri.asc                the repo's public key (for reference only: the
#                           install script trusts only the keys of the PC's own
#                           kiri-keyring package, never a key from the stick)
#
# PKGNAME...  the packages to include (default: every kiri-* package in the repo
#             except the live-ISO-only ones, kiri-calamares-config and
#             kiri-live-overrides). The newest version of each is taken; its
#             .sig must be next to it.
# --repo      the local repo folder (default repo/release). repo/test is signed
#             with the throwaway test key: such a bundle only installs on a test
#             PC that trusts that key, so --test-key must be given as well.
# --out       where to write the bundle (for example the mounted USB stick).
#
# Checks here: every package has a .sig, and when gpg is available every
# signature is checked against the repo's kiri.asc. The install script checks
# again on the PC (see there). Exit 0 = bundle written.
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="repo/release"
OUT=""
TEST_KEY=false
NAMES=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --repo) REPO="$2"; shift ;;
        --out) OUT="$2"; shift ;;
        --test-key) TEST_KEY=true ;;
        -h|--help) sed -n '2,31p' "$0"; exit 0 ;;
        -*) echo "Unknown option: $1" >&2; exit 1 ;;
        *) NAMES+=("$1") ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
[[ -n "${OUT}" ]] || die "Give --out DIR (for example the mounted USB stick)."
[[ "${REPO}" = /* ]] || REPO="${PROJECT}/${REPO}"
[[ -d "${REPO}" ]] || die "No repo folder ${REPO}. Build first: ./scripts/build-packages.sh"
[[ -f "${REPO}/kiri.asc" ]] || die "No kiri.asc in ${REPO} (not a kiri repo folder?)"
if [[ "$(basename "${REPO}")" == test ]] && ! ${TEST_KEY}; then
    die "${REPO} is signed with the throwaway test key; add --test-key (test PCs only, never give it to users)."
fi
[[ -d "${OUT}" ]] || die "Output folder ${OUT} does not exist."

# Package names in the repo (file name = name-pkgver-pkgrel-arch.pkg.tar.zst).
repo_names() {
    local f
    for f in "${REPO}"/kiri-*.pkg.tar.zst; do
        [[ -e "$f" ]] || continue
        f="$(basename "$f")"
        sed -E 's/-[^-]+-[^-]+-(any|x86_64)\.pkg\.tar\.zst$//' <<<"$f"
    done | sort -u
}
if (( ${#NAMES[@]} == 0 )); then
    mapfile -t NAMES < <(repo_names | grep -vxE 'kiri-calamares-config|kiri-live-overrides')
fi
(( ${#NAMES[@]} )) || die "No kiri-* packages in ${REPO}."

# Newest file of one package (vercmp when pacman is here, else sort -V).
newest() {
    local name="$1" f best="" bv="" v
    for f in "${REPO}/${name}"-*.pkg.tar.zst; do
        [[ -e "$f" ]] || continue
        v="$(basename "$f")"
        [[ "$v" =~ ^${name}-([^-]+-[^-]+)-(any|x86_64)\.pkg\.tar\.zst$ ]] || continue   # not kiri-update-policy for kiri-update
        v="${BASH_REMATCH[1]}"
        if [[ -z "${best}" ]]; then best="$f"; bv="$v"; continue; fi
        if command -v vercmp >/dev/null 2>&1; then
            (( $(vercmp "$v" "$bv") > 0 )) && { best="$f"; bv="$v"; }
        elif [[ "$(printf '%s\n%s\n' "$bv" "$v" | sort -V | tail -n1)" == "$v" ]]; then
            best="$f"; bv="$v"
        fi
    done
    [[ -n "${best}" ]] && echo "${best}"
}

DEST="${OUT}/kirios-update-$(date +%Y%m%d)"
[[ ! -e "${DEST}" ]] || die "${DEST} already exists; remove it or pick another --out."

GNUPGTMP=""
if command -v gpg >/dev/null 2>&1; then
    GNUPGTMP="$(mktemp -d)"
    trap 'rm -rf "${GNUPGTMP}"' EXIT
    gpg --homedir "${GNUPGTMP}" --batch --quiet --import "${REPO}/kiri.asc" 2>/dev/null \
        || die "Could not read ${REPO}/kiri.asc"
else
    echo "Note: gpg not found here; signatures are checked only on the PC by install-kiri-update.sh."
fi

FILES=()
for n in "${NAMES[@]}"; do
    f="$(newest "$n")" || true
    [[ -n "$f" ]] || die "No package ${n} in ${REPO}."
    [[ -f "$f.sig" ]] || die "No signature for $(basename "$f") (unsigned packages are never bundled)."
    if [[ -n "${GNUPGTMP}" ]]; then
        gpg --homedir "${GNUPGTMP}" --batch --quiet --verify "$f.sig" "$f" 2>/dev/null \
            || die "Bad signature: $(basename "$f")"
    fi
    FILES+=("$f")
done

mkdir -p "${DEST}"
for f in "${FILES[@]}"; do
    cp -- "$f" "$f.sig" "${DEST}/"
    echo "   $(basename "$f")"
done
cp -- "${REPO}/kiri.asc" "${DEST}/kiri.asc"

# ---- the install script (runs on the installed PC) ------------------------------------
cat > "${DEST}/install-kiri-update.sh" <<'INSTALL'
#!/usr/bin/env bash
# Install the kiriOS packages from this USB bundle on an installed kiriOS PC.
# Run from the bundle folder:  sudo bash install-kiri-update.sh [--yes]
#
# What it does, in order (it stops at the first problem; nothing is wiped):
#  1. checks every file against SHA256SUMS (a damaged copy is refused);
#  2. checks every package signature against the keys of this PC's own
#     kiri-keyring package (/usr/share/pacman/keyrings/kiri-trusted), never a
#     key from the stick;
#  3. keeps only packages that are installed here and newer than what is
#     installed (no new packages, never a downgrade);
#  4. makes a safety copy first (snapper, when it is set up);
#  5. installs them with pacman -U, with LocalFileSigLevel = Required, so pacman
#     itself refuses any package without a valid, trusted signature.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
YES=false
[[ "${1:-}" == --yes ]] && YES=true
say() { echo ">> $*"; }
die() { echo "!! $*" >&2; exit 1; }

[[ ${EUID} -eq 0 ]] || die "Run it as root: sudo bash install-kiri-update.sh"
command -v pacman >/dev/null || die "pacman not found: this is not a kiriOS (Arch) PC."
[[ ! -e /var/lib/pacman/db.lck ]] || die "pacman is busy (another update is running). Try again later."

say "1/5 Checking the files"
sha256sum --quiet -c SHA256SUMS || die "Some files are damaged. Copy the bundle again."

say "2/5 Checking the signatures"
TRUSTED=/usr/share/pacman/keyrings/kiri-trusted
[[ -r ${TRUSTED} ]] || die "kiri-keyring is not installed on this PC, so the packages cannot be checked."
mapfile -t FPRS < <(cut -d: -f1 "${TRUSTED}" | grep -E '^[0-9A-F]{40}$')
(( ${#FPRS[@]} )) || die "No trusted kiri key in ${TRUSTED}."
PKGS=(*.pkg.tar.zst)
[[ -e ${PKGS[0]} ]] || die "No packages in this folder."
for p in "${PKGS[@]}"; do
    [[ -f "$p.sig" ]] || die "No signature for $p."
    st="$(gpg --homedir /etc/pacman.d/gnupg --batch --status-fd 1 --verify "$p.sig" "$p" 2>/dev/null || true)"
    primary="$(awk '$2 == "VALIDSIG" { print $NF }' <<<"$st" | head -n1)"
    ok=false
    for f in "${FPRS[@]}"; do [[ "$primary" == "$f" ]] && ok=true; done
    $ok || die "$p is not signed by a trusted kiri key. Nothing was installed."
done

say "3/5 Choosing what to update"
KEYRING=() REST=()
for p in "${PKGS[@]}"; do
    name="$(pacman -Qp "$p" | cut -d' ' -f1)"
    new="$(pacman -Qp "$p" | cut -d' ' -f2)"
    if ! old="$(pacman -Q "$name" 2>/dev/null | cut -d' ' -f2)"; then
        echo "   skip ${name}: not installed on this PC"; continue
    fi
    if (( $(vercmp "$new" "$old") <= 0 )); then
        echo "   skip ${name}: ${old} is installed (bundle has ${new})"; continue
    fi
    echo "   ${name}: ${old} -> ${new}"
    if [[ "$name" == kiri-keyring ]]; then KEYRING+=("$p"); else REST+=("$p"); fi
done
(( ${#KEYRING[@]} + ${#REST[@]} )) || { say "Nothing to update: this PC is already up to date."; exit 0; }

say "4/5 Safety copy"
if command -v snapper >/dev/null && snapper -c root list >/dev/null 2>&1; then
    snapper -c root create --type single --cleanup-algorithm number \
        --description "before the kiriOS USB update" && echo "   safety copy made"
else
    echo "   no safety copy (snapper is not set up on this PC)"
fi

say "5/5 Installing"
conf="$(mktemp)"
trap 'rm -f "${conf}"' EXIT
if grep -qE '^[#[:space:]]*LocalFileSigLevel' /etc/pacman.conf; then
    sed -E 's/^[#[:space:]]*LocalFileSigLevel.*/LocalFileSigLevel = Required/' /etc/pacman.conf > "${conf}"
else
    sed -E 's/^\[options\][[:space:]]*$/[options]\nLocalFileSigLevel = Required/' /etc/pacman.conf > "${conf}"
fi
grep -qx 'LocalFileSigLevel = Required' "${conf}" || die "Could not prepare the pacman settings."
ask=(); $YES && ask=(--noconfirm)
# The keyring first, so later packages can be checked with its keys.
if (( ${#KEYRING[@]} )); then pacman --config "${conf}" -U "${ask[@]}" "${KEYRING[@]}"; fi
if (( ${#REST[@]} )); then pacman --config "${conf}" -U "${ask[@]}" "${REST[@]}"; fi
say "Done. Restart the computer to see everything new."
INSTALL

cat > "${DEST}/README.txt" <<'README'
kiriOS update from a USB stick
==============================

This folder updates kiriOS's own parts (the look, the Welcome and Updates
windows, and other kiriOS packages) on a computer that already has kiriOS.
Your files and apps stay as they are; nothing is wiped.

1. First do the normal updates: open Updates and install everything it offers
   (the new kiriOS parts may need the newest Arch Linux packages).
2. Plug in this USB stick and open this folder in Dolphin.
3. Right-click in the folder > Open Terminal Here, type:

       sudo bash install-kiri-update.sh

   and type your password. It checks every file and its signature, makes a
   safety copy, then shows what it will update. Press Enter to say yes.
4. Restart the computer.

If it says a file is damaged or not signed, stop and ask the person who gave
you the stick for a new copy. Nothing is changed when a check fails.

If your desktop picture changed to the plain kiriOS one after the update, the
sunset picture you used has a new name: choose "kiriOS Sunset" again
(right-click the desktop > Desktop and Wallpaper).
README

( cd "${DEST}" && sha256sum -- *.pkg.tar.zst *.sig install-kiri-update.sh README.txt kiri.asc > SHA256SUMS )
chmod +x "${DEST}/install-kiri-update.sh" 2>/dev/null || true
echo
echo "Bundle written: ${DEST} (${#FILES[@]} packages)."
${TEST_KEY} && echo "TEST KEY: only for test PCs that trust the test key. Never give it to users."
exit 0
