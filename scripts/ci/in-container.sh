#!/usr/bin/env bash
# kiriOS CI: runs inside a privileged archlinux:latest container (Phase 8).
# The GitHub workflows start it; it can also be run by hand in the same container.
#
#   scripts/ci/in-container.sh packages   build changed/all packages, signed with the release subkey
#   scripts/ci/in-container.sh iso        build the ISO from the [kiri] release repo + smoke-boot it
#   scripts/ci/in-container.sh sync       diff archiso releng (pinned vs latest) for the sync PR
#   scripts/ci/in-container.sh upstream   check the upstream programs we build for new versions
#
# Inputs (env): KIRI_SIGNING_KEY_B64 (base64 armored signing SUBKEY only, from a GitHub
# secret; never the primary key), KIRI_SIGNING_PASSPHRASE, ONLY (space-separated pkgs/ names).
# Arch repos only (CLAUDE.md §2 rule 7). Output goes to /src/out-ci.
set -euo pipefail
SRC=/src
OUTDIR="${SRC}/out-ci"
mkdir -p "${OUTDIR}"
cd "${SRC}"

prepare() {
    pacman -Syu --noconfirm --needed git sudo >/dev/null
    ./scripts/setup-builder.sh builder
    chown -R builder: "${SRC}"
}
as_builder() { sudo -u builder -H env "$@"; }

import_key() {
    [[ -n "${KIRI_SIGNING_KEY_B64:-}" ]] || { echo "No signing key secret: refusing to build a release." >&2; exit 1; }
    as_builder bash -c 'umask 077; mkdir -p ~/.gnupg; echo "allow-loopback-pinentry" > ~/.gnupg/gpg-agent.conf
        echo "pinentry-mode loopback" > ~/.gnupg/gpg.conf
        [[ -n "${P:-}" ]] && echo "passphrase-file $HOME/.gnupg/pp" >> ~/.gnupg/gpg.conf && printf %s "$P" > ~/.gnupg/pp
        base64 -d <<<"$K" | gpg --batch --import' K="${KIRI_SIGNING_KEY_B64}" P="${KIRI_SIGNING_PASSPHRASE:-}"
}

case "${1:-}" in
packages)
    prepare; import_key
    # The current repo (downloaded from the release by the workflow into repo-in/)
    # is the base: build-packages.sh adds to it and only builds what changed.
    first=()
    if compgen -G "${SRC}/repo-in/kiri.db.tar.gz" >/dev/null; then
        as_builder mkdir -p /home/builder/kirios-work/repo-release
        cp -a "${SRC}"/repo-in/. /home/builder/kirios-work/repo-release/
        chown -R builder: /home/builder/kirios-work
    else
        first=(--first-release)
    fi
    only=(); for p in ${ONLY:-}; do only+=(--only "$p"); done
    as_builder ./scripts/build-packages.sh "${first[@]}" "${only[@]}"
    # GitHub release assets can't be symlinks: publish real files under the db names.
    cp -L repo/release/* "${OUTDIR}/"
    ;;
iso)
    prepare
    pacman -S --noconfirm --needed qemu-base edk2-ovmf imagemagick >/dev/null
    as_builder ./scripts/build-iso.sh --repo "${SRC}/repo-in"
    iso=$(ls out/kiri/*.iso | tail -1)
    ( cd out/kiri && sha256sum "$(basename "$iso")" > "$(basename "$iso").sha256" )
    # Smoke test: boot headless (software emulation, so slow) and screenshot.
    mkdir -p "${OUTDIR}/shots"; chown builder: "${OUTDIR}/shots"
    as_builder ./scripts/smoke-vm.sh "$iso" --uefi --shots "${OUTDIR}/shots" --at "240 420"
    # The live desktop (wallpaper, panel) has thousands of colours; a black screen,
    # a text console or an error has a handful.
    shot=$(ls "${OUTDIR}"/shots/*-420s.png)
    colours=$(magick identify -format %k "$shot")
    echo "Live desktop check: ${colours} colours in $(basename "$shot")"
    (( colours > 2000 )) || { echo "Smoke test FAILED: no live desktop after 420 s" >&2; exit 1; }
    cp out/kiri/*.iso out/kiri/*.sha256 "${OUTDIR}/"
    ;;
sync)
    pacman -Syu --noconfirm --needed archiso git >/dev/null
    ./scripts/sync-upstream.sh --apply > "${OUTDIR}/sync-report.md"
    ;;
upstream)
    pacman -Syu --noconfirm --needed git curl >/dev/null
    ./scripts/check-upstream.sh > "${OUTDIR}/upstream-report.md"
    ;;
*) echo "usage: $0 packages|iso|sync|upstream" >&2; exit 2 ;;
esac
