#!/usr/bin/env bash
# Check that scripts/build-packages.sh refuses the mistakes it is meant to
# refuse. Works on a scratch copy of the project and its own work dir, so the
# real repo/ is never touched and ~/kirios-work/test-gnupg is only copied.
# The build chroot ~/kirios-work/chroot is SHARED (it gets -Syu'd as in any
# build): don't run this while a build is running. Needs repo/test built first.
#
#   ./scripts/test-build-guards.sh
set -euo pipefail

PROJECT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COPY="${HOME}/kirios-guardtest/project"
GWORK="${HOME}/kirios-guardtest/work"
[[ -f "${PROJECT}/repo/test/kiri.db" ]] || { echo "Build repo/test first." >&2; exit 1; }
[[ -d "${HOME}/kirios-work/chroot/root" ]] || { echo "No build chroot yet: run build-packages.sh --test-key first." >&2; exit 1; }

results=()
pass() { results+=("PASS  $1"); echo "   PASS: $1"; }
fail() { results+=("FAIL  $1"); echo "   FAIL: $1"; }
fresh() {
    sudo rm -rf --one-file-system "${HOME}/kirios-guardtest"; mkdir -p "${COPY}" "${GWORK}"
    rsync -a --exclude out "${PROJECT}/" "${COPY}/"
    cp -a "${HOME}/kirios-work/test-gnupg" "${GWORK}/test-gnupg"     # same test key
    ln -s "${HOME}/kirios-work/chroot" "${GWORK}/chroot"            # reuse the build chroot
}
run() { "${COPY}/scripts/build-packages.sh" --work "${GWORK}" "$@" > "${GWORK}/out.log" 2>&1; }
expect_ok() {    # $1 description, $2 regex that must appear, rest = args
    local d="$1" re="$2"; shift 2
    if run "$@" && grep -qE -- "${re}" "${GWORK}/out.log"; then pass "$d"
    else fail "$d: $(grep -m1 '^!!' "${GWORK}/out.log" || tail -1 "${GWORK}/out.log")"; fi
}
expect_die() {   # $1 description, $2 regex the refusal must match, rest = args
    local d="$1" re="$2"; shift 2
    if run "$@"; then fail "$d: build-packages.sh did NOT refuse"
    elif grep -qE -- "${re}" "${GWORK}/out.log"; then pass "$d ($(grep -m1 '^!!' "${GWORK}/out.log" | head -c 100))"
    else fail "$d: refused for another reason: $(grep -m1 '^!!' "${GWORK}/out.log" || tail -1 "${GWORK}/out.log")"; fi
}
conf_set() { sed -i "$1" "${COPY}/kiri-repo.conf"; }

echo ">> 1. Empty work dir: seeds from the published repo and rebuilds nothing"
fresh
npk=$(find "${COPY}/pkgs" -mindepth 2 -maxdepth 3 -name PKGBUILD | wc -l)
expect_ok "fresh work dir seeds from repo/test, all ${npk} skipped" 'Seeding work repo' --test-key
c=$(grep -c 'already in repo, skipping' "${GWORK}/out.log" || true)
[[ "$c" == "${npk}" ]] && pass "no published version was rebuilt (${c}/${npk} skipped)" || fail "expected ${npk} skips, got $c"

echo ">> 2. --only on a brand-new repo is refused (would publish a DB missing packages)"
fresh; rm -rf "${COPY}/repo"
expect_die "--only with no existing repo" '--only needs an existing repo' --test-key --only kiri-meta

echo ">> 3. Server list changed without a version bump"
fresh; conf_set 's|"http://127.0.0.1:8080"|"http://127.0.0.1:8080/moved"|'
expect_die "changed servers, same kiri-mirrorlist version" 'generated content .* changed' --test-key

echo ">> 4. A different test key than the one the repo was signed with"
fresh; rm -rf "${GWORK}/test-gnupg"
expect_die "repo signed by another key" 'older test key' --test-key

echo ">> 5. Release build with the localhost test server"
fresh
FPR="$(cat "${PROJECT}/repo/test/kiri.fpr")"
conf_set "s|^KIRI_RELEASE_KEY=.*|KIRI_RELEASE_KEY=\"${FPR}\"|; s|^KIRI_SIGNING_SUBKEY=.*|KIRI_SIGNING_SUBKEY=\"${FPR}\"|"
GNUPGHOME="${GWORK}/test-gnupg" expect_die "release build pointing at 127.0.0.1" 'test/local host|must use https'

echo ">> 6. Release build without a pinned signing subkey"
fresh
conf_set "s|^KIRI_RELEASE_KEY=.*|KIRI_RELEASE_KEY=\"${FPR}\"|"
expect_die "release without KIRI_SIGNING_SUBKEY" 'KIRI_SIGNING_SUBKEY'

echo ">> 7. --force is refused for release"
fresh
expect_die "--force without --test-key" 'only allowed with --test-key' --force

echo ">> 8. A package name that shadows upstream"
fresh
mkdir -p "${COPY}/pkgs/pacman"
sed 's/^pkgname=.*/pkgname=pacman/' "${COPY}/pkgs/kiri-meta/PKGBUILD" > "${COPY}/pkgs/pacman/PKGBUILD"
expect_die "pkgname not starting with kiri-" 'must start with kiri-' --test-key
fresh
mkdir -p "${COPY}/pkgs/aur/pacman"
sed 's/^pkgname=.*/pkgname=pacman/' "${COPY}/pkgs/kiri-meta/PKGBUILD" > "${COPY}/pkgs/aur/pacman/PKGBUILD"
expect_die "pkgs/aur package with an Arch package's name" 'must never shadow upstream' --test-key
fresh
mkdir -p "${COPY}/pkgs/kiri-shadow"
sed 's/^pkgname=.*/pkgname=kiri-other/' "${COPY}/pkgs/kiri-meta/PKGBUILD" > "${COPY}/pkgs/kiri-shadow/PKGBUILD"
expect_die "pkgname different from its folder" 'must equal its folder name' --test-key

echo ">> 8b. A version lower than the published one"
fresh
oldrel=$(sed -n 's/^pkgrel=//p' "${COPY}/pkgs/kiri-meta/PKGBUILD")
sed -i "s/^pkgrel=.*/pkgrel=$(( oldrel - 1 ))/" "${COPY}/pkgs/kiri-meta/PKGBUILD"
expect_die "lower pkgrel than published" 'Versions in \[kiri\] may only go up' --test-key

echo ">> 9. A normal version bump publishes the new version and retires the old one"
fresh
oldrel=$(sed -n 's/^pkgrel=//p' "${COPY}/pkgs/kiri-meta/PKGBUILD"); newrel=$(( oldrel + 1 ))
ls "${COPY}/repo/test"/kiri-meta-*-"${oldrel}"-any.pkg.tar.zst >/dev/null 2>&1 \
    || fail "test setup: published kiri-meta is not pkgrel ${oldrel}"
sed -i "s/^pkgrel=.*/pkgrel=${newrel}/" "${COPY}/pkgs/kiri-meta/PKGBUILD"
expect_ok "pkgrel bump builds and publishes" 'Adding 1 package' --test-key
out="${COPY}/repo/test"
if ls "${out}"/kiri-meta-*-"${newrel}"-any.pkg.tar.zst{,.sig} >/dev/null 2>&1 \
   && ! ls "${out}"/kiri-meta-*-"${oldrel}"-any.pkg.tar.zst* >/dev/null 2>&1 \
   && bsdtar -tf "${out}/kiri.db" | grep -q "^kiri-meta-.*-${newrel}/" \
   && ! bsdtar -tf "${out}/kiri.db" | grep -q "^kiri-meta-.*-${oldrel}/"; then
    pass "new kiri-meta (+ .sig) published and indexed; old version removed from folder and DB"
else
    fail "version bump left the repo inconsistent: $(ls "${out}" | tr '\n' ' ')"
fi

echo ">> 10. Arch-only check (scripts/lib/arch-only.sh) on sample pacman.conf files"
# shellcheck source=lib/arch-only.sh
source "${PROJECT}/scripts/lib/arch-only.sh"
T="${HOME}/kirios-guardtest/conf"; mkdir -p "${T}"
arch_ok()  { if why="$(check_arch_only "$2")"; then pass "$1"; else fail "$1: refused: ${why}"; fi; }
arch_bad() { if why="$(check_arch_only "$2")"; then fail "$1: ACCEPTED"; elif grep -qE -- "$3" <<<"${why}"; then pass "$1 (${why:0:90})"; else fail "$1: wrong reason: ${why}"; fi; }
arch_ok  "builder's /etc/pacman.conf accepted" /etc/pacman.conf
arch_ok  "archiso releng pacman.conf accepted" /usr/share/archiso/configs/releng/pacman.conf
{ cat /etc/pacman.conf; printf '\n[cachyos]\nServer = https://mirror.cachyos.org/repo/$arch/$repo\n'; } > "${T}/extra.conf"
arch_bad "an added [cachyos] repo is refused" "${T}/extra.conf" 'non-Arch repository \[cachyos\]'
printf '[other]\nServer = https://example.org/$repo\n' > "${T}/inc.part"
{ cat /etc/pacman.conf; printf '\nInclude = %s\n' "${T}/inc.part"; } > "${T}/inc.conf"
arch_bad "a repo hidden in an Include file is refused" "${T}/inc.conf" 'non-Arch repository \[other\]'
sed 's/^SigLevel *=.*/SigLevel = Never/' /etc/pacman.conf > "${T}/never.conf"
arch_bad "global SigLevel = Never is refused" "${T}/never.conf" 'global SigLevel'
awk '{print} /^\[core\]$/{print "SigLevel = Optional TrustAll"}' /etc/pacman.conf > "${T}/trustall.conf"
arch_bad "[core] with SigLevel TrustAll is refused" "${T}/trustall.conf" '\[core\] weakens'

echo ">> 10b. ISO build-time check (check_iso_build_conf): Arch repos plus one final, signed, local [kiri]"
iso_ok()  { if why="$(check_iso_build_conf "$2")"; then pass "$1"; else fail "$1: refused: ${why}"; fi; }
iso_bad() { if why="$(check_iso_build_conf "$2")"; then fail "$1: ACCEPTED"; elif grep -qE -- "$3" <<<"${why}"; then pass "$1 (${why:0:90})"; else fail "$1: wrong reason: ${why}"; fi; }
REL=/usr/share/archiso/configs/releng/pacman.conf
KIRI_SECTION='\n[kiri]\nSigLevel = Required DatabaseRequired\nServer = file:///home/builder/kiri-repo\n'
# shellcheck disable=SC2059  # the section text is our own printf format
{ cat "${REL}"; printf "${KIRI_SECTION}"; } > "${T}/iso-good.conf"
iso_ok  "releng pacman.conf + final file:// [kiri] accepted" "${T}/iso-good.conf"
arch_bad "check_arch_only still refuses [kiri] (builder/chroot)" "${T}/iso-good.conf" 'non-Arch repository \[kiri\]'
# shellcheck disable=SC2059
awk -v k="$(printf "${KIRI_SECTION}")" '/^\[core\]$/{print k; print ""} {print}' "${REL}" > "${T}/iso-notlast.conf"
iso_bad "[kiri] not the last repo is refused" "${T}/iso-notlast.conf" 'must be the last repository'
sed 's/^SigLevel = Required DatabaseRequired$/SigLevel = Optional TrustAll/' "${T}/iso-good.conf" > "${T}/iso-opt.conf"
iso_bad "[kiri] with SigLevel Optional is refused" "${T}/iso-opt.conf" 'must require package and database signatures'
sed 's|^Server = file:///home/builder/kiri-repo$|Server = http://127.0.0.1:8080/x86_64|' "${T}/iso-good.conf" > "${T}/iso-http.conf"
iso_bad "[kiri] with an http server is refused" "${T}/iso-http.conf" 'local file:// path'
# shellcheck disable=SC2059
{ cat "${REL}"; printf '\n[cachyos]\nServer = https://mirror.cachyos.org/repo/$arch/$repo\n'; printf "${KIRI_SECTION}"; } > "${T}/iso-third.conf"
iso_bad "a third repo besides Arch and [kiri] is refused" "${T}/iso-third.conf" 'non-Arch repository \[cachyos\]'
iso_bad "a conf without [kiri] is refused" "${REL}" 'no \[kiri\] repository'
# The real kiriOS profile, with @KIRI_REPO@ filled in exactly as build-iso.sh's
# stage_kiri_pacman_conf does, must pass (catches a profile edit that would
# only fail at the start of a long ISO build).
sed 's|file://@KIRI_REPO@|@KIRI_REPO@|g; s|@KIRI_REPO@|file:///home/builder/kiri-repo|g' \
    "${PROJECT}/iso/kiri-desktop/pacman.conf" | tr -d '\r' > "${T}/iso-profile.conf"
iso_ok  "iso/kiri-desktop/pacman.conf (placeholder filled in) accepted" "${T}/iso-profile.conf"

echo ">> 11. Build chroot made with a different pacman.conf"
fresh; rm "${GWORK}/chroot"; mkdir -p "${GWORK}/chroot/root/etc"
echo '# not the host file' > "${GWORK}/chroot/root/etc/pacman.conf"
expect_die "chroot with another pacman.conf is not reused" 'made with a different pacman.conf' --test-key
sudo rm -rf --one-file-system "${GWORK}/chroot"

echo ">> 12. Package metadata that could override Arch packages"
newpkg() {   # $1 folder (under pkgs/), then PKGBUILD lines
    local d="${COPY}/pkgs/$1" n; n="$(basename "$1")"; shift
    mkdir -p "$d"
    printf '%s\n' "pkgname=${n}" 'pkgver=1' 'pkgrel=1' "pkgdesc='guard test'" "arch=('any')" "license=('MIT')" "$@" 'package() { :; }' > "$d/PKGBUILD"
}
fresh; newpkg kiri-repl "replaces=('nano')"
expect_die "replaces= is refused" 'replaces= is not allowed' --test-key
fresh; newpkg kiri-prov "provides=('nano')"
expect_die "provides= of an Arch package is refused" "provides/conflicts 'nano'" --test-key
fresh; newpkg kiri-prov "conflicts=('nano')"
echo 'kiri-prov:nano' >> "${COPY}/pkgs/upstream-overlap.allow"
expect_ok "conflicts= on an allowlisted Arch package is accepted" 'Building kiri-prov' --test-key

echo ">> 13. Sources of programs we build must be pinned and secure"
Z="$(printf '0%.0s' {1..64})"
fresh; newpkg aur/kiri-src1 "source=('http://example.org/a.tar.gz')" "sha256sums=('${Z}')"
expect_die "plain http source is refused" 'insecure source' --test-key
fresh; newpkg aur/kiri-src2 "source=('https://example.org/a.tar.gz')" "sha256sums=('SKIP')"
expect_die "remote source with checksum SKIP is refused" 'checksum SKIP' --test-key
fresh; newpkg aur/kiri-src3 "source=('git+https://example.org/a.git#tag=v1')" "sha256sums=('SKIP')"
expect_die "git source without #commit= is refused" 'must be pinned with #commit=' --test-key
fresh; newpkg aur/kiri-src4 "source=('https://example.org/a.tar.gz' 'https://example.org/b.tar.gz')" "sha256sums=('${Z}')"
expect_die "a source without a checksum is refused" 'needs a b2/sha512/sha256 checksum' --test-key

echo ">> 14. Leftover package files from a run that died before repo-add"
fresh
run --test-key || true                     # seed the work repo
W="${GWORK}/repo-test"; cur="$(cd "$W" && ls kiri-meta-[0-9]*.pkg.tar.zst | head -1)"
curentry="${cur%-any.pkg.tar.zst}"
cp "$W/$cur" "$W/kiri-meta-2026.12.08-1-any.pkg.tar.zst"; cp "$W/$cur.sig" "$W/kiri-meta-2026.12.08-1-any.pkg.tar.zst.sig"
expect_ok "an older leftover is deleted, not indexed" 'Deleting stale leftover kiri-meta-2026.12.08-1' --test-key
if bsdtar -tf "$W/kiri.db.tar.gz" | grep -q "^${curentry}/" && [[ -f "$W/$cur" && ! -e "$W/kiri-meta-2026.12.08-1-any.pkg.tar.zst" ]]; then
    pass "after it, the DB still lists ${curentry} and its file is kept"
else fail "older leftover changed the repo: $(bsdtar -tf "$W/kiri.db.tar.gz" | grep kiri-meta | head -2 | tr '\n' ' ')"; fi
cp "$W/$cur" "$W/kiri-meta-2026.12.08-99-any.pkg.tar.zst"
cp "$W/$(cd "$W" && ls kiri-update-[0-9]*.pkg.tar.zst.sig | head -1)" "$W/kiri-meta-2026.12.08-99-any.pkg.tar.zst.sig"
expect_die "a newer leftover with a wrong signature is refused" 'has no valid signature' --test-key

echo ">> 15. Release channel safety"
fresh
conf_set "s|^KIRI_RELEASE_KEY=.*|KIRI_RELEASE_KEY=\"${FPR}\"|; s|^KIRI_SIGNING_SUBKEY=.*|KIRI_SIGNING_SUBKEY=\"${FPR}\"|"
conf_set 's|^    "[^"]*"$|    "https://kiri.mirror.example.org/x86_64"|'
GNUPGHOME="${GWORK}/test-gnupg" expect_die "release with no repo and no --first-release" 'first release, re-run with --first-release'
conf_set 's|^    "[^"]*"$|    "https://[::1]:8443/x86_64"|'
GNUPGHOME="${GWORK}/test-gnupg" expect_die "release server given as an IPv6 address" 'not an IP address'
conf_set 's|^    "[^"]*"$|    "https://nas.local/kiri"|'
GNUPGHOME="${GWORK}/test-gnupg" expect_die "release server on a .local name" 'test/local host'

sudo rm -rf --one-file-system "${HOME}/kirios-guardtest"
echo; echo "==== build-packages.sh guard tests ===="
printf '%s\n' "${results[@]}"
n_fail=$(printf '%s\n' "${results[@]}" | grep -c '^FAIL' || true)
echo "$(( ${#results[@]} - n_fail ))/${#results[@]} passed."
(( n_fail == 0 ))
