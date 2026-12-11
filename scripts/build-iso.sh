#!/usr/bin/env bash
# Build a kiriOS ISO. Same command locally (WSL2/VM) and in CI.
#
#   ./scripts/build-iso.sh --stock      Phase 1: unmodified archiso "releng" ISO
#   ./scripts/build-iso.sh              Phase 4+: kiriOS ISO from iso/kiri-desktop/
#
# Options:
#   --repo DIR   kiriOS mode: the signed [kiri] repo to install our packages from
#                (default: <project>/repo/test; release builds: repo/release).
#                Needs kiri.db (+ .sig), kiri.asc and kiri.fpr from build-packages.sh.
#   --work DIR   staging + mkarchiso work dir (default: ~/kirios-work)
#                must be on the Linux filesystem, not a Windows drive
#   --out DIR    where finished ISOs are copied (default: <project>/out)
#   --keep       keep the staging/work dirs after a successful build
#
# Environment:
#   KIRI_ISO_FAST=1   test builds: squashfs with zstd level 19 instead of xz
#                     (much faster to build, somewhat bigger ISO)
#
# The profile is copied to a staging dir on the Linux filesystem and built there
# with mkarchiso. The archiso version must match iso-upstream.conf.
# Run as a normal user with passwordless sudo (scripts/setup-builder.sh).
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE=kiri
WORK="${HOME}/kirios-work"
OUT="${PROJECT}/out"
KEEP=false
REPO="${PROJECT}/repo/test"
# A USB stick sold as "8 GB" holds about 7.4 GiB; 6 GB (decimal, as on the
# packaging) leaves room for Ventoy and file system overhead (CLAUDE.md Phase 5).
SIZE_LIMIT=6000000000

while [[ $# -gt 0 ]]; do
    case "$1" in
        --stock) MODE=stock ;;
        --repo)  REPO="$2"; shift ;;
        --work)  WORK="$2"; shift ;;
        --out)   OUT="$2"; shift ;;
        --keep)  KEEP=true ;;
        -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
# shellcheck source=lib/arch-only.sh
source "${PROJECT}/scripts/lib/arch-only.sh"

# Temporary files outside the work dir, removed however the script ends.
# KIRI_TMP is root-owned (it holds a copy of the pacman keyring), USER_TMP is ours.
KIRI_TMP=""
USER_TMP=""
cleanup() {
    if [[ -n "${KIRI_TMP}" ]]; then
        # pacman-key starts a gpg-agent for the temporary keyring; stop it first.
        sudo gpgconf --homedir "${KIRI_TMP}/gnupg" --kill all >/dev/null 2>&1 || true
        sudo rm -rf --one-file-system "${KIRI_TMP}" || true
    fi
    [[ -z "${USER_TMP}" ]] || rm -rf "${USER_TMP}"
}
trap cleanup EXIT

# ---- preflight -------------------------------------------------------------
[[ $EUID -ne 0 ]] || die "Run as a normal user with sudo, not root."
[[ -f /etc/arch-release ]] || die "Needs an Arch host. See docs/BUILD.md."
command -v mkarchiso >/dev/null || die "mkarchiso missing. Run: sudo ./scripts/setup-builder.sh \$USER"
sudo -n true 2>/dev/null || die "Passwordless sudo needed. Run: sudo ./scripts/setup-builder.sh \$USER"
why="$(check_arch_only /etc/pacman.conf)" || die "Builder must use Arch repos only: ${why}"

conf="${PROJECT}/iso-upstream.conf"
[[ -f "${conf}" ]] || die "Missing ${conf}."
# shellcheck source=/dev/null
source <(tr -d '\r' < "${conf}")
have="$(pacman -Q archiso | awk '{print $2}')"
[[ "${have}" == "${ARCHISO_VERSION:-}" ]] \
    || die "Installed archiso is ${have}, iso-upstream.conf pins ${ARCHISO_VERSION:-none}. Follow the steps in iso-upstream.conf."

mkdir -p "${WORK}" "${OUT}"
WORK="$(cd "${WORK}" && pwd)"
[[ "${WORK}" != *[[:space:]]* ]] || die "Work dir path must not contain spaces: ${WORK}"
case "$(stat -f -c %T "${WORK}")" in
    9p|v9fs|fuseblk|ntfs*|msdos|vfat|exfat|drvfs) die "Work dir ${WORK} is on a Windows drive. Use a Linux path such as ~/kirios-work." ;;
esac
STAGE="${WORK}/stage"      # copy of the profile
MKWORK="${WORK}/mkarchiso" # mkarchiso's own work dir (chroot)
# A killed earlier build can leave chroot mounts (proc, sys, dev, run) under
# these dirs. Unmount them first, deepest first, and never let rm cross into
# another filesystem, or it would delete host device nodes.
clean_dir() {
    [[ -d "$1" ]] || return 0
    awk -v p="$1/" 'index($2,p)==1{print $2}' /proc/mounts | sort -r |
        while read -r m; do sudo umount -R -l "$m" || true; done
    sudo rm -rf --one-file-system "$1"
}

# ---- [kiri] repo and its key (kiriOS mode) -----------------------------------
# mkarchiso installs our own packages from the signed [kiri] repo that
# build-packages.sh made. pacman must trust its key, but the builder's own
# keyring is never changed: the key goes into a temporary COPY of it, and the
# staged pacman.conf points GPGDir there.
prepare_kiri_repo() {
    [[ -d "${REPO}" ]] || die "[kiri] repo ${REPO} not found. Build it first: ./scripts/build-packages.sh --test-key"
    REPO="$(cd "${REPO}" && pwd -P)"
    # The path goes into a file:// URL and a sed replacement: keep it plain.
    [[ "${REPO}" =~ ^/[A-Za-z0-9._/+-]+$ ]] \
        || die "[kiri] repo path may only contain letters, digits and . _ / + - (got: ${REPO})"
    local f
    for f in kiri.db kiri.db.sig kiri.asc kiri.fpr; do
        [[ -s "${REPO}/${f}" ]] || die "[kiri] repo ${REPO} has no ${f}. Rebuild it with ./scripts/build-packages.sh."
    done
    # Root (pacman inside mkarchiso) reads the repo in place. Checked 2026-12-08:
    # pacman reads file:// repos on WSL's /mnt/c (v9fs) without copying, also
    # with DownloadUser = alpm, so no copy of the (large) repo is needed.
    sudo test -r "${REPO}/kiri.db" || die "root cannot read ${REPO}/kiri.db."

    KIRI_FPR="$(tr -d '\r\n[:space:]' < "${REPO}/kiri.fpr")"
    [[ "${KIRI_FPR}" =~ ^[0-9A-F]{40}$ ]] || die "${REPO}/kiri.fpr is not a 40-character key fingerprint."
    # kiri.asc is what build-packages.sh exported as trusted: the signing key
    # (kiri.fpr) plus, during a key rotation (docs/SIGNING-KEY.md), the older
    # key that still signs packages already in the repo. kiri.fpr must be one
    # of them; all of them are trusted below, because build-packages.sh has
    # already gated each one (KIRI_EXTRA_TRUSTED_KEYS).
    # A throwaway GnuPG home, so the builder's own ~/.gnupg is never touched.
    USER_TMP="$(mktemp -d)"
    install -d -m700 "${USER_TMP}/gnupg"
    mapfile -t KIRI_TRUSTED < <(gpg --homedir "${USER_TMP}/gnupg" --batch --show-keys --with-colons "${REPO}/kiri.asc" 2>/dev/null \
        | awk -F: '$1=="pub"{want=1; next} $1=="fpr" && want{print $10; want=0}')
    local k found=false
    for k in "${KIRI_TRUSTED[@]}"; do
        [[ "${k}" =~ ^[0-9A-F]{40}$ ]] || die "${REPO}/kiri.asc has an unreadable key fingerprint: ${k}"
        [[ "${k}" != "${KIRI_FPR}" ]] || found=true
    done
    ${found} || die "${REPO}/kiri.asc does not contain the signing key ${KIRI_FPR} (found: ${KIRI_TRUSTED[*]:-none})."
    # The database must be signed by that key: catches a stale kiri.fpr/kiri.asc
    # or a repo that was edited after build-packages.sh signed it.
    gpg --homedir "${USER_TMP}/gnupg" --batch --dearmor < "${REPO}/kiri.asc" > "${USER_TMP}/kiri.gpg"
    gpgv --keyring "${USER_TMP}/kiri.gpg" --status-fd 1 "${REPO}/kiri.db.sig" "${REPO}/kiri.db" \
        > "${USER_TMP}/gpgv.out" 2>/dev/null || true
    awk '$2=="VALIDSIG"{print $NF}' "${USER_TMP}/gpgv.out" | grep -qxF -- "${KIRI_FPR}" \
        || die "${REPO}/kiri.db is not validly signed by ${KIRI_FPR} (kiri.asc). Rebuild the repo."
    echo ">> [kiri] repo ${REPO}: database signed by ${KIRI_FPR}"

    # Temporary pacman keyring: the builder's Arch keyring plus our key, locally
    # signed with that copy's own master key (what pacman-key --populate does
    # for kiri-trusted). 0700 root-only like a real pacman keyring; the parent
    # stays traversable so pacman-conf (as us) can resolve the GPGDir path.
    sudo test -s /etc/pacman.d/gnupg/pubring.gpg || die "Builder's pacman keyring is empty. Run: sudo ./scripts/setup-builder.sh \$USER"
    KIRI_TMP="$(sudo mktemp -d /var/tmp/kiri-iso-build.XXXXXX)"
    sudo chmod 755 "${KIRI_TMP}"
    sudo cp -a /etc/pacman.d/gnupg "${KIRI_TMP}/gnupg"
    sudo chmod 700 "${KIRI_TMP}/gnupg"
    # Sockets of the host's running gpg-agent are not part of the keyring.
    sudo find "${KIRI_TMP}/gnupg" -maxdepth 1 -type s -delete
    sudo pacman-key --gpgdir "${KIRI_TMP}/gnupg" --add "${REPO}/kiri.asc" >/dev/null 2>&1 \
        || die "Could not add kiri.asc to the temporary keyring."
    for k in "${KIRI_TRUSTED[@]}"; do
        sudo pacman-key --gpgdir "${KIRI_TMP}/gnupg" --lsign-key "${k}" >/dev/null 2>&1 \
            || die "Could not locally sign ${k} in the temporary keyring."
    done
    (( ${#KIRI_TRUSTED[@]} == 1 )) || echo ">> kiri.asc holds ${#KIRI_TRUSTED[@]} trusted keys (key rotation): ${KIRI_TRUSTED[*]}"
}

# pacman copies packages from a file:// repo into the builder's shared cache
# (/var/cache/pacman/pkg), and mkarchiso always uses that cache. repo/test and
# repo/release (and a test repo rebuilt with a new throwaway key) contain files
# with the SAME names but different bytes and signatures. A stale copy from an
# earlier build would fail pacman's checksum/signature check and stop the
# build, so remove cached copies that differ from this repo. Only files named
# like a package in this repo are touched; Arch packages are never deleted.
drop_stale_kiri_cache() {
    local cache=/var/cache/pacman/pkg p name n=0
    shopt -s nullglob
    for p in "${REPO}"/*.pkg.tar.*; do
        [[ "${p}" == *.sig ]] && continue
        name="$(basename "${p}")"
        [[ -e "${cache}/${name}" ]] || continue
        if ! sudo cmp -s "${p}" "${cache}/${name}" \
            || { [[ -e "${cache}/${name}.sig" ]] && ! sudo cmp -s "${p}.sig" "${cache}/${name}.sig"; }; then
            sudo rm -f -- "${cache}/${name}" "${cache}/${name}.sig"
            echo ">> Removed stale cached ${name} (differs from ${REPO})"
            n=$(( n + 1 ))
        fi
    done
    shopt -u nullglob
    (( n == 0 )) || echo ">> Removed ${n} stale [kiri] package(s) from ${cache}"
}

# The profile's pacman.conf names our repo as @KIRI_REPO@. In the STAGED copy
# only: point it at the local repo, and use the temporary keyring.
stage_kiri_pacman_conf() {
    local pc="${STAGE}/pacman.conf"
    [[ -f "${pc}" ]] || die "Profile has no pacman.conf."
    grep -q '@KIRI_REPO@' "${pc}" || die "Profile pacman.conf has no @KIRI_REPO@ placeholder for the [kiri] Server."
    # Accept both "Server = @KIRI_REPO@" and "Server = file://@KIRI_REPO@".
    sed -i "s|file://@KIRI_REPO@|@KIRI_REPO@|g; s|@KIRI_REPO@|file://${REPO}|g" "${pc}"
    [[ "$(grep -c '^\[options\]' "${pc}")" == 1 ]] || die "Profile pacman.conf needs exactly one [options] section."
    # Our own GPGDir and CacheDir replace any the profile sets. mkarchiso keeps
    # GPGDir as is and recomputes CacheDir (default cache = the builder's).
    sed -i -E '/^[[:space:]]*(GPGDir|CacheDir)[[:space:]]*=/d' "${pc}"
    sed -i "/^\[options\]/a GPGDir      = ${KIRI_TMP}/gnupg\nCacheDir    = /var/cache/pacman/pkg/" "${pc}"
}

# NTFS (the Windows project folder) cannot hold symlinks, so the profile may
# list them in a file called SYMLINKS, one per line:
#   <link path relative to the profile>  <link target>
# e.g. airootfs/etc/systemd/system/multi-user.target.wants/foo.service  /usr/lib/systemd/system/foo.service
# Blank lines and lines starting with # are ignored. They are re-created in the
# staged copy only; the SYMLINKS file itself is not passed to mkarchiso.
make_stage_symlinks() {
    local list="${STAGE}/SYMLINKS" link target extra n=0
    [[ -f "${list}" ]] || return 0
    while read -r link target extra || [[ -n "${link}" ]]; do
        [[ -z "${link}" || "${link}" == \#* ]] && continue
        [[ -n "${target}" && -z "${extra}" ]] || die "SYMLINKS: need '<link> <target>' (got: ${link} ${target} ${extra})"
        [[ "${link}" != /* && "/${link}/" != */../* ]] || die "SYMLINKS: link must be a path inside the profile (got: ${link})"
        if [[ -d "${STAGE}/${link}" && ! -L "${STAGE}/${link}" ]]; then
            die "SYMLINKS: ${link} is a directory in the profile"
        fi
        mkdir -p "$(dirname "${STAGE}/${link}")"
        ln -sfn -- "${target}" "${STAGE}/${link}"
        n=$(( n + 1 ))
    done < <(tr -d '\r' < "${list}")
    rm -f "${list}"
    echo ">> Re-created ${n} symlinks from the profile's SYMLINKS list"
}

# ---- offline driver repository (Phase 5, kiriOS mode) ------------------------
# Every package the installer's graphics-driver step can choose
# (kiri-hwdetect --package-sets, read from the kiri-hwdetect IN the new live
# system) plus each dependency the live system lacks, at the versions that go
# with the live system. It goes onto the ISO next to the squashfs, as
# <install_dir>/repo (/run/archiso/bootmnt/kirios/repo when booted), so it is
# never copied onto installed disks. airootfs/etc/kiri/offline-repo.conf points
# there. The ISO image is then rebuilt by mkarchiso with the repo included.
make_offline_repo() {
    local air="${MKWORK}/x86_64/airootfs" isofs="${MKWORK}/iso" idir
    idir="$(sed -n 's/^install_dir="\{0,1\}\([A-Za-z0-9_-]*\)"\{0,1\}[[:space:]]*$/\1/p' "${STAGE}/profiledef.sh")"
    [[ -n "${idir}" ]] || die "Offline repo: cannot read install_dir from profiledef.sh."
    sudo test -d "${air}/var/lib/pacman/local" || die "Offline repo: no live system in ${air}."
    sudo test -d "${isofs}/${idir}" || die "Offline repo: no ISO tree ${isofs}/${idir}."
    sudo test -f "${air}/etc/kiri/offline-repo.conf" \
        || die "Offline repo: the profile has no airootfs/etc/kiri/offline-repo.conf."
    # The installer finds the repo through this path; it must match where we put it.
    sudo grep -qE "^Server *= *file:///run/archiso/bootmnt/${idir}/repo/?$" "${air}/etc/kiri/offline-repo.conf" \
        && sudo grep -qE "^CacheDir *= */run/archiso/bootmnt/${idir}/repo/?$" "${air}/etc/kiri/offline-repo.conf" \
        || die "Offline repo: airootfs/etc/kiri/offline-repo.conf must point at /run/archiso/bootmnt/${idir}/repo (install_dir)."

    local sets
    sets="$(sudo bash "${air}/usr/bin/kiri-hwdetect" --package-sets)" \
        || die "Offline repo: the live system's kiri-hwdetect has no --package-sets (rebuild kiri-hwdetect)."
    [[ -n "${sets}" ]] || die "Offline repo: kiri-hwdetect --package-sets printed nothing."

    local t="${KIRI_TMP}/offline" out="${KIRI_TMP}/offline/repo"
    sudo rm -rf "${t}"; sudo install -d "${t}/db" "${t}/db2" "${out}"
    sudo ln -s "${air}/var/lib/pacman/local" "${t}/db/local"
    sudo ln -s "${air}/var/lib/pacman/local" "${t}/db2/local"
    # Same repos, mirrors and keyring as the live system was built from.
    local P=(sudo pacman --config "${STAGE}/pacman.conf" --dbpath "${t}/db" --noconfirm)
    echo ">> Offline driver repo: resolving $(wc -l <<<"${sets}") package sets against the live system"
    "${P[@]}" -Sy >/dev/null || die "Offline repo: could not refresh the package databases."

    local set names n f kernels
    while read -r set; do
        [[ -n "${set}" ]] || continue
        # Everything this set would install on a copy of the live system.
        # shellcheck disable=SC2086
        names="$("${P[@]}" -Sp --needed --print-format '%n %f' ${set})" \
            || die "Offline repo: cannot resolve '${set}' against the live system."
        while read -r n f; do
            [[ -n "${n}" ]] || continue
            # A package that is already installed would be UPGRADED by the
            # driver install: the repos moved on during the build (a partial
            # upgrade on the new PC). Refuse; just rebuild the ISO.
            if "${P[@]}" -Q "${n}" >/dev/null 2>&1; then
                die "Offline repo: '${set}' would upgrade ${n} ($("${P[@]}" -Q "${n}") -> ${f}). The Arch repos changed during the build; run build-iso.sh again."
            fi
            # Reuse the builder's cache (mkarchiso downloaded most of these).
            if [[ -f "/var/cache/pacman/pkg/${f}" && -f "/var/cache/pacman/pkg/${f}.sig" ]]; then
                sudo cp -n "/var/cache/pacman/pkg/${f}" "/var/cache/pacman/pkg/${f}.sig" "${out}/"
            fi
        done <<<"${names}"
        # Fetch the rest; pacman checks every package and signature it uses.
        # shellcheck disable=SC2086
        "${P[@]}" -Sw --needed --cachedir "${out}" ${set} >/dev/null \
            || die "Offline repo: could not download '${set}'."
    done <<<"${sets}"

    shopt -s nullglob
    local pkgs=("${out}"/*.pkg.tar.zst)
    shopt -u nullglob
    (( ${#pkgs[@]} )) || die "Offline repo: no packages collected."
    for f in "${pkgs[@]}"; do
        sudo test -f "${f}.sig" || die "Offline repo: $(basename "${f}") has no .sig file."
    done
    # Kernel modules must be built for the kernel on the ISO (nvidia-open-lts
    # depends on linux-lts without a version).
    kernels="$(sudo ls "${air}/usr/lib/modules")"
    for f in "${out}"/*.pkg.tar.zst; do
        while read -r n; do
            [[ -n "${n}" ]] || continue
            grep -qxF "${n}" <<<"${kernels}" \
                || die "Offline repo: $(basename "${f}") has modules for kernel ${n}, but the live system has: ${kernels//$'\n'/ }. Run build-iso.sh again."
        done < <(sudo bsdtar -tf "${f}" | sed -n 's|^usr/lib/modules/\([^/]*\)/.*|\1|p' | sort -u)
    done

    sudo repo-add -q "${out}/kiri-offline.db.tar.gz" "${pkgs[@]}" >/dev/null \
        || die "Offline repo: repo-add failed."
    # Real files, no symlinks (some USB tools copy ISOs without Rock Ridge).
    for f in kiri-offline.db kiri-offline.files; do
        sudo rm -f "${out}/${f}"; sudo cp "${out}/${f}.tar.gz" "${out}/${f}"
    done
    sudo rm -f "${out}"/*.old

    # Self-test with ONLY the offline repo, exactly as the installer uses it:
    # every set resolves against the live system, and every package it needs
    # passes pacman's checksum and signature checks.
    local conf2="${t}/offline-test.conf"
    sudo tee "${conf2}" >/dev/null <<EOF
[options]
Architecture = auto
GPGDir = ${KIRI_TMP}/gnupg
SigLevel = Required DatabaseOptional
LocalFileSigLevel = Required
[kiri-offline]
Server = file://${out}
EOF
    local Q=(sudo pacman --config "${conf2}" --dbpath "${t}/db2" --noconfirm)
    "${Q[@]}" -Sy >/dev/null || die "Offline repo self-test: cannot read the new repo."
    local want p
    while read -r set; do
        [[ -n "${set}" ]] || continue
        # kiri-hwdetect asks pacman only for the set members that are not
        # installed yet (e.g. linux-lts-headers is already on the live system
        # and so is not in the repo); test exactly that.
        want=()
        for p in ${set}; do
            "${Q[@]}" -Q "${p}" >/dev/null 2>&1 || want+=("${p}")
        done
        (( ${#want[@]} )) || continue
        "${Q[@]}" -Sp --needed "${want[@]}" >/dev/null \
            || die "Offline repo self-test: '${want[*]}' does not resolve from the offline repo alone."
        "${Q[@]}" -Sw --needed --cachedir "${out}" "${want[@]}" >/dev/null \
            || die "Offline repo self-test: package or signature check failed for '${want[*]}'."
    done <<<"${sets}"

    sudo rm -rf "${isofs}/${idir}/repo"
    sudo cp -r "${out}" "${isofs}/${idir}/repo"
    echo ">> Offline driver repo: ${#pkgs[@]} packages, $(sudo du -sh "${out}" | cut -f1), self-test passed"
}

# ---- choose profile ----------------------------------------------------------
case "${MODE}" in
stock)
    SRC=/usr/share/archiso/configs/releng
    DEST="${OUT}/stock"
    echo ">> Building UNMODIFIED archiso releng (archiso ${have})"
    ;;
kiri)
    SRC="${PROJECT}/iso/kiri-desktop"
    DEST="${OUT}/kiri"
    [[ -f "${SRC}/profiledef.sh" ]] || die "No kiriOS profile yet (${SRC}); it arrives in Phase 4. Use --stock."
    prepare_kiri_repo
    ;;
esac

clean_dir "${STAGE}"; clean_dir "${MKWORK}"
mkdir -p "${STAGE}"
cp -a "${SRC}/." "${STAGE}/"
if [[ "${MODE}" == kiri ]]; then
    # Windows editors may add CRs to our own profile files; strip them from text only.
    # airootfs/etc, airootfs/home and airootfs/usr/local hold only text files,
    # many without an extension (passwd, shadow, mirrorlist, *rc, livecd-sound);
    # a CR there would break logins, scripts or Plasma settings, so they are
    # included by path.
    find "${STAGE}" -type f \( -name '*.sh' -o -name '*.conf' -o -name '*.cfg' -o -name 'packages.*' \
        -o -name '*.desktop' -o -name '*.service' -o -name '*.mount' -o -name 'bootstrap_packages' \
        -o -path "${STAGE}/airootfs/etc/*" -o -path "${STAGE}/airootfs/home/*" \
        -o -path "${STAGE}/airootfs/usr/local/*" \) -exec sed -i 's/\r$//' {} +
    make_stage_symlinks
    stage_kiri_pacman_conf
    if [[ "${KIRI_ISO_FAST:-0}" == 1 ]]; then
        # Test builds only: zstd is several times faster to compress than xz.
        # Release ISOs keep the profile's xz.
        pd="${STAGE}/profiledef.sh"
        if grep -q 'KIRI_ISO_FAST' "${pd}"; then
            # The profile picks the compression itself (if/else on KIRI_ISO_FAST);
            # the variable reaches it through sudo below. Nothing to edit.
            :
        else
            # Older one-line profiledef: switch the option in the staged copy only.
            grep -qE '^airootfs_image_tool_options=\(.*\)[[:space:]]*$' "${pd}" \
                || die "KIRI_ISO_FAST: profiledef.sh needs airootfs_image_tool_options=(...) on one line, or its own KIRI_ISO_FAST switch."
            sed -i -E "s/^airootfs_image_tool_options=\(.*\)[[:space:]]*$/airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '19' '-b' '1M')/" "${pd}"
        fi
        echo ">> KIRI_ISO_FAST=1: squashfs uses zstd level 19 (test build, not for release)"
    fi
    drop_stale_kiri_cache
fi

# ---- build -----------------------------------------------------------------
BUILD_OUT="${WORK}/iso-out"
clean_dir "${BUILD_OUT}"; mkdir -p "${BUILD_OUT}"
# Free space is checked only now, after the old build dirs are gone.
free_gb=$(( $(df --output=avail -k "${WORK}" | tail -1) / 1024 / 1024 ))
(( free_gb >= 20 )) || die "Only ${free_gb} GB free in ${WORK}; need about 20 GB."
# The staged pacman.conf is what mkarchiso installs from. Stock: Arch only.
# kiriOS: Arch plus our signed, local [kiri] as the last repo, nothing else.
if [[ "${MODE}" == kiri ]]; then
    why="$(check_iso_build_conf "${STAGE}/pacman.conf")" || die "Profile pacman.conf refused: ${why}"
    mk_conf=(-C "${STAGE}/pacman.conf")
else
    why="$(check_arch_only "${STAGE}/pacman.conf")" || die "Profile must use Arch repos only: ${why}"
    mk_conf=()
fi
# One timestamp for the whole build. mkarchiso sources profiledef.sh as root,
# so KIRI_ISO_FAST must survive sudo too (the builder's sudo rule is
# "NOPASSWD: ALL", which allows --preserve-env; checked 2026-12-08).
export KIRI_ISO_FAST="${KIRI_ISO_FAST:-0}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date +%s)}"
run_mkarchiso() {
    sudo --preserve-env=SOURCE_DATE_EPOCH,KIRI_ISO_FAST \
        mkarchiso -v "${mk_conf[@]}" -w "${MKWORK}" -o "${BUILD_OUT}" "${STAGE}"
}
run_mkarchiso
if [[ "${MODE}" == kiri ]]; then
    make_offline_repo
    # Rebuild only the ISO image, now with the repo in it: mkarchiso skips
    # every step that has a stamp file and redoes the two we delete, with the
    # same boot options, label and timestamp.
    sudo rm -f "${MKWORK}/iso._build_iso_image" "${MKWORK}/build._build_buildmode_iso"
    sudo rm -f "${BUILD_OUT}"/*.iso
    echo ">> Rebuilding the ISO image with the offline driver repo"
    run_mkarchiso
fi

# ---- collect ---------------------------------------------------------------
mkdir -p "${DEST}"
shopt -s nullglob
files=("${BUILD_OUT}"/*.iso)
(( ${#files[@]} )) || die "No ISO produced in ${BUILD_OUT}."
for f in "${files[@]}"; do
    # dd in 4 MB blocks: a plain cp of a multi-GB file onto the Windows drive
    # (WSL drvfs) fails with "Cannot allocate memory" when the page cache is full.
    echo ">> Copying $(basename "$f") to ${DEST}/"
    dd if="$f" of="${DEST}/$(basename "$f")" bs=4M conv=fsync status=none
    cmp -s "$f" "${DEST}/$(basename "$f")" || die "Copy of $(basename "$f") to ${DEST} is not identical."
    ( cd "${DEST}" && sha256sum "$(basename "$f")" > "$(basename "$f").sha256" )
done
sudo chown -R "$(id -u):$(id -g)" "${DEST}"

if ! ${KEEP}; then
    clean_dir "${STAGE}"; clean_dir "${MKWORK}"; clean_dir "${BUILD_OUT}"
fi

echo ">> Done:"
for f in "${files[@]}"; do
    iso="${DEST}/$(basename "$f")"
    bytes="$(stat -c %s "${iso}")"
    printf '   %s  %s (%d bytes)\n' "$(numfmt --to=si --suffix=B "${bytes}")" "${iso}" "${bytes}"
    (( bytes <= SIZE_LIMIT )) \
        || echo "!! WARNING: $(basename "${iso}") is over 6 GB; it may not fit on an 8 GB USB stick. See docs/BUILD.md."
done
echo ">> Test it: ./scripts/test-vm.sh \"${DEST}/<file>.iso\" --uefi   (and --bios)"
