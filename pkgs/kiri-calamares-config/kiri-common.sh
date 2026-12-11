# shellcheck shell=bash
# kiri-common.sh: helpers shared by the kiriOS installer steps in
# /usr/lib/kiri-calamares/ (package kiri-calamares-config).
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# How the steps run: Calamares' shellprocess module starts each step on the
# LIVE system (dontChroot: true) with the target's mount point as the first
# argument. The steps read and write files under that mount point directly,
# and run programs that must act on the installed system with in_target
# (chroot). They run from the live system on purpose: packages@kiri_removelive
# removes this package from the target halfway through the install, so a
# chrooted step after that point would no longer find its own script.
#
# Every step logs what it does as "kiri-<step>: ..." lines. Calamares copies
# them into its log (verbose: true), which preservefiles saves to
# /var/log/Calamares.log on the installed system.
#
# KIRI_CALAMARES_TEST=1 (tests only): in_target prints the command instead of
# running it, so a step can be tried against a scratch directory without root.

KIRI_STEP=${KIRI_STEP:-kiri}

log()  { printf '%s: %s\n' "$KIRI_STEP" "$*"; }
warn() { printf '%s: WARNING: %s\n' "$KIRI_STEP" "$*"; }
die()  { printf '%s: ERROR: %s\n' "$KIRI_STEP" "$*"; exit 1; }

# kiri_root DIR: check and remember the target root (the first argument of
# every step). Refuse "/" so a wrong call can never change the live system.
kiri_root() {
    ROOT=${1:-}
    [ -n "$ROOT" ] || die "no target root given (usage: $0 TARGET-ROOT)"
    [ -d "$ROOT" ] || die "target root '$ROOT' is not a directory"
    ROOT=$(cd "$ROOT" && pwd -P) || die "cannot resolve target root"
    [ "$ROOT" != / ] || die "refusing to work on / (the live system)"
    export ROOT
}

# in_target CMD...: run CMD inside the installed system. Calamares' mount
# module has already mounted /proc, /sys, /dev and /run there.
in_target() {
    if [ "${KIRI_CALAMARES_TEST:-0}" = 1 ]; then
        printf '%s: [test] in target: %s\n' "$KIRI_STEP" "$*"
        return "${KIRI_TEST_RC:-0}"
    fi
    chroot "$ROOT" "$@"
}

# remove PATH...: delete target paths (relative to the target root) if they
# exist, and say so. A path that is already gone is fine (steps must be
# safe to run twice, and the ISO profile may have dropped a releng file).
remove() {
    local p
    for p in "$@"; do
        if [ -e "$ROOT$p" ] || [ -L "$ROOT$p" ]; then
            if rm -rf -- "$ROOT$p"; then
                log "removed $p"
            else
                warn "could not remove $p"
            fi
        fi
    done
}
