#!/usr/bin/env bash
# Build the [kiri] overlay repository: every pkgs/*/PKGBUILD in a clean chroot,
# sign each package, and produce a signed, flat repo.
#
#   ./scripts/build-packages.sh --test-key     sign with a throwaway local test key
#   ./scripts/build-packages.sh                sign with the release key (kiri-repo.conf)
#
# Options:
#   --only NAME   build just pkgs/NAME or aur/NAME (repeatable; needs an existing repo)
#   --force       test channel only: rebuild versions that are already in the repo
#   --rotate      the signing key changed on purpose: re-sign every package and
#                 the database with the new key (see docs/SIGNING-KEY.md)
#   --work DIR    work dir on the Linux filesystem (default: ~/kirios-work)
#   --first-release  release channel only: there is no published repo yet and
#                 this run creates it (refused otherwise, so a lost work copy can
#                 never silently start a new, smaller repo)
#
# Output: <project>/repo/<test|release>/ with kiri.db(.sig), kiri.files(.sig),
# *.pkg.tar.zst + .sig, kiri.asc (public keys) and kiri.fpr (signing key), as
# real files (no symlinks) so the folder can be uploaded to any static host.
# That published folder is the source of truth: the work copy is seeded from it.
#
# Rules enforced (CLAUDE.md §2, docs/REPO.md):
#   - names start with kiri- (pkgs/aur/NAME keeps its upstream name) and equal
#     their folder; no epoch; no replaces=; every dependency must exist in the
#     Arch repos; pkgs/aur/ is built with full deps
#   - no name that already exists in the Arch repos; provides/conflicts on an Arch
#     package only if listed in pkgs/upstream-overlap.allow
#   - every remote source is checksum-pinned (VCS sources pinned to #commit=), and
#     plain http/ftp/git:// sources are refused (CLAUDE.md rule 10)
#   - versions only go up; no -debug packages
#   - a version in the repo is never rebuilt or re-signed with different bytes,
#     and its generated content (keys, servers) may not change without a bump
#   - every signature must verify against the published kiri.asc before publishing
#   - release: servers must be https on a real host; the signing subkey must
#     already be in the kiri-keyring that machines have (two-step rotation)
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${HOME}/kirios-work"
CHANNEL=release
FORCE=false
ROTATE=false
FIRST_RELEASE=false
ONLY=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --test-key) CHANNEL=test ;;
        --only) ONLY+=("$2"); shift ;;
        --force) FORCE=true ;;
        --rotate) ROTATE=true ;;
        --first-release) FIRST_RELEASE=true ;;
        --work) WORK="$2"; shift ;;
        -h|--help) sed -n '2,38p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
log() { echo ">> $*"; }
is_fpr() { [[ "$1" =~ ^[0-9A-F]{40}$ ]]; }
# shellcheck source=lib/arch-only.sh
source "${PROJECT}/scripts/lib/arch-only.sh"

[[ $EUID -ne 0 ]] || die "Run as a normal user with sudo, not root."
[[ -f /etc/arch-release ]] || die "Needs an Arch-based host. See docs/BUILD.md."
for c in mkarchroot makechrootpkg arch-nspawn repo-add gpg bsdtar; do
    command -v "$c" >/dev/null || die "$c missing. Run: sudo ./scripts/setup-builder.sh \$USER"
done
[[ "${FORCE}" == false || "${CHANNEL}" == test ]] || die "--force is only allowed with --test-key. For release, bump pkgrel."
[[ "${FIRST_RELEASE}" == false || "${CHANNEL}" == release ]] || die "--first-release is only for the release channel."
why="$(check_arch_only /etc/pacman.conf)" || die "Builder must use Arch repos only: ${why}"

KIRI_EXTRA_TRUSTED_KEYS=(); KIRI_REVOKED_KEYS=(); KIRI_SIGNING_SUBKEY=""
# shellcheck source=/dev/null
source <(tr -d '\r' < "${PROJECT}/kiri-repo.conf")
(( ${#KIRI_REPO_SERVERS[@]} )) || die "KIRI_REPO_SERVERS is empty in kiri-repo.conf."

[[ "${WORK}" != *[[:space:]]* ]] || die "Work dir path must not contain spaces: ${WORK}"
mkdir -p "${WORK}"
WORK="$(cd "${WORK}" && pwd)"
case "$(stat -f -c %T "${WORK}")" in
    9p|v9fs|fuseblk|ntfs*|msdos|vfat|exfat|drvfs) die "Work dir ${WORK} is on a Windows drive; use a Linux path." ;;
esac

# ---- signing keys -------------------------------------------------------------
# KEY    = primary key fingerprint machines pin and trust
# SIGNER = what gpg signs with: the pinned subkey ("FPR!") for release
if [[ "${CHANNEL}" == test ]]; then
    export GNUPGHOME="${WORK}/test-gnupg"
    if [[ ! -d "${GNUPGHOME}" ]]; then
        log "Creating THROWAWAY test signing key in ${GNUPGHOME} (never use for release)"
        mkdir -p -m 700 "${GNUPGHOME}"
        gpg --batch --passphrase '' --quick-gen-key \
            "kiriOS TEST key - not for release <test@kirios.invalid>" ed25519 sign 1y
    fi
    KEY="$(gpg --batch --with-colons --list-secret-keys | awk -F: '/^sec:/{w=1;next} w&&/^fpr:/{print $10; exit}')"
    SIGNER_FPR="${KEY}"
    TRUSTED=("${KEY}"); REVOKED=()
else
    is_fpr "${KIRI_RELEASE_KEY:-}" \
        || die "No release key: set KIRI_RELEASE_KEY in kiri-repo.conf (docs/SIGNING-KEY.md), or use --test-key."
    is_fpr "${KIRI_SIGNING_SUBKEY:-}" || die "Set KIRI_SIGNING_SUBKEY (40 hex) in kiri-repo.conf."
    KEY="${KIRI_RELEASE_KEY}"
    SIGNER_FPR="${KIRI_SIGNING_SUBKEY}"
    TRUSTED=("${KEY}" "${KIRI_EXTRA_TRUSTED_KEYS[@]}"); REVOKED=("${KIRI_REVOKED_KEYS[@]}")
    for s in "${KIRI_REPO_SERVERS[@]}"; do
        [[ "$s" == https://* ]] || die "Release server must use https: ${s}"
        hp="${s#https://}"; hp="${hp%%/*}"; hp="${hp##*@}"
        if [[ "${hp}" == \[* ]]; then host="${hp%%]*}]"; else host="${hp%%:*}"; fi
        host="${host,,}"; host="${host%.}"
        [[ "${host}" == \[* || "${host}" =~ ^[0-9.]+$ ]] \
            && die "Release server must be a DNS name, not an IP address: ${s}"
        [[ "${host}" == *.* ]] || die "Release server needs a full host name: ${s}"
        [[ "${host}" =~ ^localhost$|\.(invalid|test|localhost|example|local|lan|internal|home\.arpa)$ ]] \
            && die "Release server points at a test/local host: ${s}"
    done
fi
for k in "${TRUSTED[@]}" "${REVOKED[@]}"; do
    is_fpr "$k" || die "Not a 40-hex fingerprint: '$k'"
    gpg --batch --list-keys "$k" >/dev/null 2>&1 || die "Public key $k is not in ${GNUPGHOME:-~/.gnupg}."
done
SIGNER="${SIGNER_FPR}!"
echo probe | gpg --batch --local-user "${SIGNER}" --detach-sign >/dev/null 2>&1 \
    || die "Cannot sign with ${SIGNER} (secret key missing, locked or expired)."
log "Channel: ${CHANNEL}   key: ${KEY}   signing with: ${SIGNER_FPR}"

# ---- clean chroot -----------------------------------------------------------
# Same repos as the builder host: Arch only (setup-builder.sh). Generic
# x86-64 packages, like everything Arch ships.
CHROOT="${WORK}/chroot"
if [[ -d "${CHROOT}/root" ]]; then
    # A chroot made earlier with other repos (e.g. the CachyOS phase) keeps their
    # packages even after -Syu: refuse it instead of quietly reusing it.
    # (devtools edits CacheDir in its copy, so compare meaning, not bytes.)
    redo="Recreate it: sudo rm -rf --one-file-system ${CHROOT}"
    why="$(check_arch_only "${CHROOT}/root/etc/pacman.conf")" \
        || die "Build chroot ${CHROOT}/root was made with a different pacman.conf (${why}). ${redo}"
    cmp -s /etc/makepkg.conf "${CHROOT}/root/etc/makepkg.conf" \
        || die "Build chroot ${CHROOT}/root was made with a different makepkg.conf. ${redo}"
    pacman --config /etc/pacman.conf --dbpath "${CHROOT}/root/var/lib/pacman" -Qi 2>/dev/null \
        | grep -qiE '^Packager +: .*cachyos' \
        && die "Build chroot ${CHROOT}/root contains CachyOS-built packages. ${redo}"
fi
# Arch's [multilib] is on (owner decision 2026-12-10): lib32 packages are real
# dependencies. Staged copy only; /etc/pacman.conf on the builder is untouched.
BUILDCONF="${WORK}/pacman-build.conf"
mkdir -p "${WORK}"
stage_multilib_conf /etc/pacman.conf "${BUILDCONF}"
why="$(check_arch_only "${BUILDCONF}")" || die "Staged build pacman.conf refused: ${why}"
if [[ ! -d "${CHROOT}/root" ]]; then
    log "Creating clean build chroot ${CHROOT}/root"
    mkdir -p "${CHROOT}"
    sudo mkarchroot -C "${BUILDCONF}" -M /etc/makepkg.conf "${CHROOT}/root" base-devel
else
    if ! pacman-conf --config "${CHROOT}/root/etc/pacman.conf" --repo-list | grep -qxF multilib; then
        log "Adding Arch's [multilib] to the build chroot"
        printf '\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n' \
            | sudo tee -a "${CHROOT}/root/etc/pacman.conf" >/dev/null
    fi
    log "Updating build chroot"
    sudo arch-nspawn "${CHROOT}/root" pacman -Syu --noconfirm
fi
# No -debug packages in [kiri]: Arch's makepkg.conf enables them, but they would
# double the repo size for users on expensive data. Same flags otherwise.
printf '%s\n' '# kiriOS: never build -debug packages for [kiri] (scripts/build-packages.sh)' \
    'OPTIONS+=(!debug)' | sudo tee "${CHROOT}/root/etc/makepkg.conf.d/zz-kiri-nodebug.conf" >/dev/null
# Package lookups use the chroot's sync databases, refreshed by -Syu just above,
# never the host's (which may be weeks old): a renamed Arch package must be caught.
PACQ=(pacman --config "${BUILDCONF}" --dbpath "${CHROOT}/root/var/lib/pacman")
"${PACQ[@]}" -Sp --print-format %n pacman >/dev/null 2>&1 || die "Cannot query the Arch sync databases in ${CHROOT}/root."
in_arch() { "${PACQ[@]}" -Si "$1" 2>/dev/null | grep -qE '^Repository +: (core|extra|multilib)$'; }

# ---- repo state: the published folder is the source of truth --------------------
STAGE="${WORK}/pkgs-stage"
REPO="${WORK}/repo-${CHANNEL}"
OUT="${PROJECT}/repo/${CHANNEL}"
mkdir -p "${REPO}"
if [[ ! -f "${REPO}/kiri.db.tar.gz" && -f "${OUT}/kiri.db.tar.gz" ]]; then
    log "Seeding work repo from the published repo ${OUT}"
    rsync -rt "${OUT}/" "${REPO}/"
    for n in kiri.db kiri.files; do       # back to repo-add's symlink layout
        rm -f "${REPO}/${n}" "${REPO}/${n}.sig"
        ln -s "${n}.tar.gz" "${REPO}/${n}"
        [[ -f "${REPO}/${n}.tar.gz.sig" ]] && ln -s "${n}.tar.gz.sig" "${REPO}/${n}.sig"
    done
elif [[ -f "${REPO}/kiri.db.tar.gz" && -f "${OUT}/kiri.db.tar.gz" ]] \
     && ! cmp -s "${REPO}/kiri.db.tar.gz" "${OUT}/kiri.db.tar.gz"; then
    die "Work repo ${REPO} and published repo ${OUT} differ. Delete one of them (keep the one that was uploaded)."
fi
if [[ "${CHANNEL}" == release && ! -f "${REPO}/kiri.db.tar.gz" ]] && ! ${FIRST_RELEASE}; then
    die "No release repo here (${OUT} is empty). If [kiri] was published before, copy the published folder into ${OUT} first. If this really is the first release, re-run with --first-release."
fi
if [[ "${CHANNEL}" == release && -f "${REPO}/kiri.db.tar.gz" ]] && ${FIRST_RELEASE}; then
    die "--first-release given, but a release repo already exists."
fi
if (( ${#ONLY[@]} )) && [[ ! -f "${REPO}/kiri.db.tar.gz" ]]; then
    die "--only needs an existing repo; build everything once first."
fi

if [[ -f "${REPO}/kiri.fpr" ]]; then
    old_key="$(cat "${REPO}/kiri.fpr")"
    if [[ "${old_key}" != "${KEY}" && "${CHANNEL}" == test ]]; then
        die "The test repo was signed with an older test key (${old_key}). Throw the test repo away: rm -rf ${REPO} ${OUT}"
    elif [[ "${old_key}" != "${KEY}" ]] && ! ${ROTATE}; then
        die "This repo is signed with ${old_key}, not ${KEY}. If the key change is intended, re-run with --rotate (docs/SIGNING-KEY.md)."
    fi
fi

# DB entries are "<name>-<pkgver>-<pkgrel>/"; files are "<entry>-<arch>.pkg.tar.*".
entry_of() { basename "$1" | sed -E 's/-[^-]+\.pkg\.tar\.[a-z0-9]+$//'; }
indexed=()
[[ -f "${REPO}/kiri.db.tar.gz" ]] && mapfile -t indexed < <(bsdtar -tf "${REPO}/kiri.db.tar.gz" | awk -F/ 'NF>1{print $1}' | sort -u)
is_indexed() { printf '%s\n' "${indexed[@]}" | grep -qxF "$1"; }
name_of() { sed -E 's/-[^-]+-[^-]+$//' <<<"$1"; }     # entry -> pkgname

# Key ids in the kiri-keyring that machines have now (newest indexed version).
prev_keyring="$(printf '%s\n' "${indexed[@]}" | grep '^kiri-keyring-' | sort -V | tail -1 || true)"
if [[ -n "${prev_keyring}" ]]; then
    prev_file="$(find "${REPO}" -maxdepth 1 -name "${prev_keyring}-*.pkg.tar.*" ! -name '*.sig' | head -1)"
    [[ -n "${prev_file}" ]] || die "Repo DB lists ${prev_keyring} but its file is missing from ${REPO}."
    prev_ids="$(bsdtar -xOf "${prev_file}" usr/share/pacman/keyrings/kiri.gpg \
                | gpg --batch --with-colons --show-keys 2>/dev/null | awk -F: '/^fpr:/{print $10}')"
    grep -qxF "${SIGNER_FPR}" <<<"${prev_ids}" \
        || die "Signing key ${SIGNER_FPR} is not in the published ${prev_keyring}, so machines could not verify anything signed with it. Rotate in two steps: first publish kiri-keyring containing the new key (signed with the current key), then switch (docs/SIGNING-KEY.md)."
fi

# ---- choose packages ----------------------------------------------------------
if (( ${#ONLY[@]} )); then
    names=("${ONLY[@]}")
else
    names=()
    for d in "${PROJECT}"/pkgs/*/ "${PROJECT}"/pkgs/aur/*/; do
        [[ -f "$d/PKGBUILD" ]] || continue
        n="${d%/}"; n="${n#"${PROJECT}/pkgs/"}"     # kiri-foo or aur/foo
        names+=("$n")
    done
fi
# Every package name we build here (all pkgnames of every PKGBUILD, including the
# parts of split packages), so depends on each other resolve.
own=()
declare -A own_deps=()   # pkgname -> its run-time depends (names only, space separated)
for d in "${PROJECT}"/pkgs/*/ "${PROJECT}"/pkgs/aur/*/; do
    [[ -f "$d/PKGBUILD" ]] || continue
    si="$(cd "$d" && makepkg --printsrcinfo 2>/dev/null)"
    mapfile -t -O "${#own[@]}" own < <(awk '/^pkgname = /{print $3}' <<<"${si}")
    # The pkgbase depends apply to every pkgname (a part may add its own).
    while read -r pn deps; do
        own_deps["${pn}"]="${deps}"
    done < <(awk '
        /^pkgname = /{ if (who != "") print who, base list; who = $3; list = ""; next }
        /^[[:space:]]*depends = /{ d = $3; sub(/[<>=].*/, "", d)
                                   if (who == "") base = base " " d; else list = list " " d }
        END { if (who != "") print who, base list }' <<<"${si}")
done
unset si
is_own() { printf '%s
' "${own[@]}" | grep -qxF "$1"; }
(( ${#names[@]} )) || die "No packages found in pkgs/."

# Compare freshly generated inputs with what an already-published package holds.
same_generated() {   # $1 = name, $2 = staged dir, $3 = published package file
    case "$1" in
        kiri-mirrorlist)
            bsdtar -xOf "$3" etc/pacman.d/kiri-mirrorlist | cmp -s - "$2/kiri-mirrorlist" ;;
        kiri-keyring)
            local a b
            a="$(bsdtar -xOf "$3" usr/share/pacman/keyrings/kiri.gpg | gpg --batch --with-colons --show-keys 2>/dev/null | awk -F: '/^fpr:/{print $10}' | sort)"
            b="$(gpg --batch --with-colons --show-keys < "$2/kiri.gpg" 2>/dev/null | awk -F: '/^fpr:/{print $10}' | sort)"
            [[ "$a" == "$b" ]] \
              && bsdtar -xOf "$3" usr/share/pacman/keyrings/kiri-trusted | cmp -s - "$2/kiri-trusted" \
              && bsdtar -xOf "$3" usr/share/pacman/keyrings/kiri-revoked | cmp -s - "$2/kiri-revoked" ;;
        *) return 0 ;;
    esac
}

# ---- build ------------------------------------------------------------------
to_add=()    # package files (in REPO) to (re-)add to the database
for n in "${names[@]}"; do
    src="${PROJECT}/pkgs/${n}"
    [[ -f "${src}/PKGBUILD" ]] || die "No PKGBUILD in ${src}."
    dst="${STAGE}/${n}"
    rm -rf "${dst}"; mkdir -p "${dst}"
    cp -a "${src}/." "${dst}/"
    # Windows editors may add CRs: strip them from text build files only, never
    # from images or other binaries.
    find "${dst}" -type f \( -name PKGBUILD -o -name '*.install' -o -name '*.sh' -o -name '*.conf' \
        -o -name '*.hook' -o -name '*.desktop' -o -name '*.service' -o -name '*.timer' -o -name '*.json' \) \
        -exec sed -i 's/\r$//' {} +

    # Package-specific generated inputs.
    case "$n" in
        kiri-keyring)
            gpg --batch --export "${TRUSTED[@]}" "${REVOKED[@]}" > "${dst}/kiri.gpg"
            printf '%s:4:\n' "${TRUSTED[@]}" > "${dst}/kiri-trusted"
            if (( ${#REVOKED[@]} )); then printf '%s\n' "${REVOKED[@]}" > "${dst}/kiri-revoked"; else : > "${dst}/kiri-revoked"; fi
            ;;
        kiri-mirrorlist)
            {
                echo "# kiriOS [kiri] repository mirrorlist"
                echo "# Generated by scripts/build-packages.sh from kiri-repo.conf."
                echo "# [kiri] must stay the LAST repository in /etc/pacman.conf."
                for s in "${KIRI_REPO_SERVERS[@]}"; do echo "Server = ${s}"; done
            } > "${dst}/kiri-mirrorlist"
            ;;
    esac

    # Rule checks, read from the PKGBUILD as makepkg sees it.
    srcinfo="$(cd "${dst}" && makepkg --printsrcinfo)"
    grep -q '^[[:space:]]*epoch = ' <<<"${srcinfo}" && die "${n}: epoch is not allowed in [kiri]."
    # replaces= is obeyed from any repo during -Syu, whatever the repo order.
    grep -qE '^[[:space:]]*replaces = ' <<<"${srcinfo}" && die "${n}: replaces= is not allowed in [kiri]."
    # Checked per package: in a split package each pkgname has its own allowlist
    # entries (pkgbase-level values count for the pkgbase name).
    while read -r who v; do
        v="${v%%[<>=]*}"
        is_own "${v}" && continue
        grep -qxF "${who}:${v}" "${PROJECT}/pkgs/upstream-overlap.allow" 2>/dev/null && continue
        in_arch "${v}" && die "${n}: ${who} provides/conflicts '${v}', an Arch package. Allowed only if listed as '${who}:${v}' in pkgs/upstream-overlap.allow."
    done < <(awk '/^(pkgbase|pkgname) = /{who=$3} /^[[:space:]]*(provides|conflicts) = /{print who, $3}' <<<"${srcinfo}" | sort -u)
    # Remote sources: checksum-pinned, secure transport (CLAUDE.md rule 10).
    for sfx in "" _x86_64; do
        mapfile -t srcs < <(awk -v k="source${sfx}" '$1==k && $2=="="{sub(/^[^=]*= /,""); print}' <<<"${srcinfo}")
        (( ${#srcs[@]} )) || continue
        sums=()
        for algo in b2 sha512 sha256; do
            mapfile -t sums < <(awk -v k="${algo}sums${sfx}" '$1==k && $2=="="{print $3}' <<<"${srcinfo}")
            (( ${#sums[@]} )) && break
        done
        (( ${#sums[@]} == ${#srcs[@]} )) || die "${n}: every source${sfx} needs a b2/sha512/sha256 checksum."
        for i in "${!srcs[@]}"; do
            u="${srcs[$i]#*::}"
            case "${u}" in
                http://*|ftp://*|git://*|*+http://*|*+git://*) die "${n}: insecure source '${u}' (use https)." ;;
                git+*|hg+*|svn+*|bzr+*)
                    [[ "${u}" == *"#commit="* ]] || die "${n}: VCS source '${u}' must be pinned with #commit=<hash>." ;;
                *://*)
                    [[ "${sums[$i]}" != SKIP ]] || die "${n}: source '${u}' has checksum SKIP; pin it." ;;
            esac
        done
    done
    # The folder is named after pkgbase (= pkgname for normal packages; split
    # packages such as nvidia-580xx-utils build several pkgnames from one folder).
    [[ "$(awk '/^pkgbase = /{print $3; exit}' <<<"${srcinfo}")" == "$(basename "${n}")" ]] \
        || die "${n}: pkgbase/pkgname must equal its folder name."
    while read -r pn; do
        [[ "${n}" == aur/* || "$(awk '/^pkgname = /' <<<"${srcinfo}" | wc -l)" == 1 ]] \
            || die "${n}: split packages are only allowed for upstream programs in pkgs/aur/."
        # Pre-built AUR packages keep their AUR name; everything else is kiri-*.
        [[ "${n}" == aur/* || "${pn}" == kiri-* ]] || die "${n}: package name '${pn}' must start with kiri-."
        # Ask only the upstream repos (a builder may have [kiri] enabled itself).
        in_arch "${pn}" && die "${n}: '${pn}' already exists in an upstream repo; [kiri] must never shadow upstream."
        # Never go backwards: machines that have the newer version would keep it
        # forever and the repo would silently disagree with them.
        newv="$(awk '/^[[:space:]]*pkgver = /{v=$3} /^[[:space:]]*pkgrel = /{r=$3} END{print v"-"r}' <<<"${srcinfo}")"
        while read -r e; do
            [[ -n "$e" ]] || continue
            [[ "$(name_of "$e")" == "${pn}" ]] || continue
            oldv="${e#"${pn}"-}"
            (( $(vercmp "${newv}" "${oldv}") >= 0 )) \
                || die "${n}: ${pn} ${newv} is older than the published ${oldv}. Versions in [kiri] may only go up."
        done < <(printf '%s\n' "${indexed[@]}")
    done < <(awk '/^pkgname = /{print $3}' <<<"${srcinfo}")
    # Every runtime dependency must exist today (Arch renames packages over
    # time); a missing one would only show up as a failed install on users' machines.
    while read -r dep; do
        dep="${dep%%[<>=]*}"
        is_own "${dep}" && continue
        "${PACQ[@]}" -Sddp --print-format %n "${dep}" >/dev/null 2>&1 \
            || die "${n}: dependency '${dep}' is not in the Arch repos (renamed or removed?)."
    done < <(awk '/^[[:space:]]*depends = /{print $3}' <<<"${srcinfo}" | sort -u)

    # Drop <pkgbase>-debug from the list: the chroot never builds it (!debug above).
    pkgbase="$(awk '/^pkgbase = /{print $3; exit}' <<<"${srcinfo}")"
    mapfile -t files < <(cd "${dst}" && PKGDEST="${dst}" makepkg --packagelist \
        | grep -v -- "/${pkgbase}-debug-[^/]*$")
    have=true
    for f in "${files[@]}"; do
        is_indexed "$(entry_of "$f")" && [[ -f "${REPO}/$(basename "$f")" ]] || have=false
    done
    if ${have} && ! ${FORCE}; then
        for f in "${files[@]}"; do
            same_generated "$n" "${dst}" "${REPO}/$(basename "$f")" \
                || die "${n}: generated content (keys or servers) changed but $(basename "$f") is already published. Bump pkgver/pkgrel in pkgs/${n}/PKGBUILD."
        done
        log "${n}: $(basename "${files[0]}") already in repo, skipping"
        continue
    fi

    # Data/meta packages (no build()) skip dependency installation: their
    # depends are other kiri-* packages or large upstream sets (Phase 3) that the
    # chroot doesn't need. Anything with a build() gets full dependency handling.
    nodeps=()
    grep -qE '^[[:space:]]*build\(\)' "${dst}/PKGBUILD" || nodeps=(--nodeps)
    # Packages with a build() whose dependencies include our own kiri-*
    # packages (Phase 6: kiri-update needs kiri-keyring and kiri-update-policy):
    # the chroot has Arch repos only, so install the newest already-built file
    # of each from the repo into the working chroot (makechrootpkg -I).
    # Phase 7: their own run-time depends too, recursively (kiri-welcome needs
    # kiri-update, which needs kiri-keyring and kiri-update-policy). makechrootpkg
    # installs all -I files in one pacman -U, so pacman never looks for a kiri-*
    # package in the Arch repos.
    owninst=()
    if (( ${#nodeps[@]} == 0 )); then
        declare -A seen=()
        mapfile -t todo < <(awk '/^[[:space:]]*(depends|makedepends|checkdepends) = /{print $3}' <<<"${srcinfo}" | sort -u)
        while (( ${#todo[@]} )); do
            dep="${todo[0]%%[<>=]*}"; todo=("${todo[@]:1}")
            is_own "${dep}" || continue
            [[ -n "${seen[${dep}]:-}" ]] && continue
            seen["${dep}"]=1
            f="$(find "${REPO}" -maxdepth 1 -type f -regextype posix-extended \
                   -regex ".*/${dep//+/\\+}-[^-/]+-[^-/]+-[^-/]+\.pkg\.tar\.[a-z0-9]+" | sort -V | tail -1)"
            [[ -n "${f}" ]] || die "${n}: needs our package ${dep}, which is not built yet. Build it first (--only ${dep})."
            owninst+=(-I "${f}")
            # shellcheck disable=SC2206  # a space-separated list of names
            todo+=(${own_deps[${dep}]:-})
        done
        unset seen
    fi

    log "Building ${n}"
    # Upstream signing keys (validpgpkeys=) come from the recipe's keys/pgp/*.asc
    # and go into a throwaway keyring used only for this source check, so they
    # never enter the keyring that signs [kiri].
    srcgpg=()
    if compgen -G "${dst}/keys/pgp/*.asc" >/dev/null; then
        tmpg="$(mktemp -d)"; chmod 700 "${tmpg}"
        gpg --homedir "${tmpg}" --batch --quiet --import "${dst}"/keys/pgp/*.asc
        srcgpg=(env GNUPGHOME="${tmpg}")
    fi
    ( cd "${dst}" && PKGDEST="${dst}" "${srcgpg[@]}" makechrootpkg -c -r "${CHROOT}" "${owninst[@]}" -- "${nodeps[@]}" )
    [[ -n "${tmpg:-}" ]] && rm -rf "${tmpg}"; unset tmpg
    for f in "${files[@]}"; do
        [[ -f "$f" ]] || die "${n}: expected $(basename "$f") was not produced."
        gpg --batch --yes --detach-sign --no-armor --local-user "${SIGNER}" "$f"
    done
    # Only now, with every file of this package built and signed, move them in.
    for f in "${files[@]}"; do
        cp -f "$f" "$f.sig" "${REPO}/"
        to_add+=("${REPO}/$(basename "$f")")
    done
done

# Files in the repo folder that the database doesn't list (an earlier run died
# before repo-add). Index one only if it is newer than every indexed or
# just-built version of that package and correctly signed; delete stale ones,
# so a leftover can never roll a package back.
newest_known() {   # $1 pkgname -> newest version among indexed + to_add, or empty
    local best="" e v
    while read -r e; do
        [[ -n "$e" && "$(name_of "$e")" == "$1" ]] || continue
        v="${e#"$1"-}"
        [[ -z "${best}" ]] || (( $(vercmp "$v" "${best}") > 0 )) && best="$v"
    done < <(printf '%s\n' "${indexed[@]}"; for t in "${to_add[@]}"; do entry_of "$t"; done)
    echo "${best}"
}
while IFS= read -r f; do
    e="$(entry_of "$f")"
    is_indexed "$e" && continue
    printf '%s\n' "${to_add[@]}" | grep -qxF "$f" && continue
    pn="$(name_of "$e")"; v="${e#"${pn}"-}"; best="$(newest_known "${pn}")"
    if [[ -n "${best}" ]] && (( $(vercmp "$v" "${best}") <= 0 )); then
        log "Deleting stale leftover $(basename "$f") (${pn} ${best} is newer or equal)"
        rm -f "$f" "$f.sig"; continue
    fi
    [[ "${pn}" == kiri-* || -d "${PROJECT}/pkgs/aur/${pn}" ]] || die "Leftover $(basename "$f") is not a [kiri] package. Remove it from ${REPO}."
    gpg --batch --verify "$f.sig" "$f" >/dev/null 2>&1 || die "Leftover $(basename "$f") has no valid signature. Remove it from ${REPO}."
    log "Indexing leftover $(basename "$f")"
    to_add+=("$f")
done < <(find "${REPO}" -maxdepth 1 -name '*.pkg.tar.*' ! -name '*.sig' | sort)

if ${ROTATE}; then
    log "Re-signing every package with ${SIGNER_FPR} (--rotate)"
    to_add=()
    while IFS= read -r f; do
        gpg --batch --yes --detach-sign --no-armor --local-user "${SIGNER}" "$f"
        to_add+=("$f")
    done < <(find "${REPO}" -maxdepth 1 -name '*.pkg.tar.*' ! -name '*.sig' | sort)
fi

# ---- repo database ------------------------------------------------------------
if (( ${#to_add[@]} )); then
    log "Adding ${#to_add[@]} package(s) to the signed repo database"
    # -p: never let an entry replace a newer one (belt and braces with the checks above).
    repo-add -p --sign --key "${SIGNER}" --remove "${REPO}/kiri.db.tar.gz" "${to_add[@]}"
else
    log "Nothing new to add."
    [[ -f "${REPO}/kiri.db.tar.gz" ]] || die "No repo database yet and nothing built."
fi
echo "${KEY}" > "${REPO}/kiri.fpr"
gpg --batch --armor --export "${TRUSTED[@]}" > "${REPO}/kiri.asc"

# ---- gate: everything must verify against the published kiri.asc alone ----------
log "Verifying every signature against kiri.asc"
vhome="$(mktemp -d)"
trap 'rm -rf "${vhome}"' EXIT
gpg --homedir "${vhome}" --batch --quiet --import "${REPO}/kiri.asc" 2>/dev/null
mapfile -t verify < <(find "${REPO}" -maxdepth 1 -name '*.pkg.tar.*' ! -name '*.sig' | sort)
for f in "${REPO}/kiri.db.tar.gz" "${REPO}/kiri.files.tar.gz" "${verify[@]}"; do
    gpg --homedir "${vhome}" --batch --verify "$f.sig" "$f" >/dev/null 2>&1 \
        || die "Signature check failed for $(basename "$f") against kiri.asc. Not publishing."
done

# Publish a flat copy with real files instead of the kiri.db -> kiri.db.tar.gz symlinks.
log "Copying repo to ${OUT}"
mkdir -p "${OUT}"
rsync -rtL --delete "${REPO}/" "${OUT}/"
ls -l "${OUT}"
log "Done. Key fingerprint: ${KEY}"
