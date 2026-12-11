#!/bin/bash
# kiri-branding: write the kiriOS /etc/os-release (PLAN §4, kiri-branding).
#
# Installed as /usr/share/libalpm/scripts/kiri-branding. Run by
# zz-kiri-branding.hook (with --hook) after filesystem or kiri-branding is
# installed or upgraded, and by post_install in kiri-branding.install. Phase 4 also runs it on the target
# after an offline (unpackfs) install, where no pacman transaction happens.
#
# /usr/lib/os-release belongs to core/filesystem and is never touched.
# /etc/os-release is normally a symlink to it (systemd tmpfiles "L" line).
# We replace that symlink with a complete regular file (temp file + mv -f, so
# we never write through the symlink into /usr/lib/os-release).
# systemd-tmpfiles' "L" (without "+") does not replace an existing file.
#
# KIRI_BRANDING_ROOT: optional root directory, for tests only (default: /).

set -eu

root="${KIRI_BRANDING_ROOT:-}"
etc="${root}/etc"
target="${etc}/os-release"

# Nothing to do on a half-made root without /etc.
[ -d "${etc}" ] || exit 0

# HOME_URL, SUPPORT_URL, BUG_REPORT_URL and DOCUMENTATION_URL are left out on
# purpose until the project has public hosting (PLAN open item).
content='# kiriOS. Based on Arch Linux.
# Written by /usr/share/libalpm/scripts/kiri-branding (package kiri-branding).
# Local edits are replaced when filesystem or kiri-branding is updated.
NAME="kiriOS"
PRETTY_NAME="kiriOS"
ID=kirios
ID_LIKE=arch
BUILD_ID=rolling
ANSI_COLOR="38;2;18;164;166"
LOGO=kirios'

# Already correct (and a regular file): leave it alone, so snapshots and
# etckeeper do not see a pointless change.
if [ -f "${target}" ] && [ ! -L "${target}" ] \
        && [ "$(cat "${target}")" = "${content}" ]; then
    exit 0
fi

# Was there already an older kiriOS os-release (a regular file we wrote)?
replacing_ours=0
if [ -f "${target}" ] && [ ! -L "${target}" ] \
        && grep -qx 'ID=kirios' "${target}" 2>/dev/null; then
    replacing_ours=1
fi

tmp="$(mktemp "${etc}/.os-release.kiri.XXXXXX")"
trap 'rm -f "${tmp}"' EXIT
printf '%s\n' "${content}" > "${tmp}"
chmod 0644 "${tmp}"
mv -f "${tmp}" "${target}"
trap - EXIT

# mkinitcpio copies /etc/os-release into every initramfs (etc/os-release,
# etc/initrd-release) and into a UKI's .osrel. If a kiri-branding upgrade
# changed the text, rebuild the images once so they match. Only from the alpm
# hook ("--hook"): it runs after 90-mkinitcpio-install, when kernel images and
# modules are in place. A first install (Arch symlink -> our file) does not
# rebuild: pacstrap/Calamares build the initramfs in the same install, after
# post_install has already written the file.
if [ "${1:-}" = "--hook" ] && [ "${replacing_ours}" = 1 ]; then
    if [ -n "${root}" ]; then
        echo "kiri-branding: would rebuild initramfs (test root, skipped)"
    elif command -v mkinitcpio >/dev/null 2>&1 \
            && compgen -G '/etc/mkinitcpio.d/*.preset' >/dev/null; then
        echo "kiri-branding: system name changed, rebuilding initramfs..."
        mkinitcpio -P \
            || echo "kiri-branding: mkinitcpio -P failed (only the name shown while booting is affected)" >&2
    fi
fi
exit 0
