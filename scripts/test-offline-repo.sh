#!/usr/bin/env bash
# Phase 5: prove that the ISO's offline driver repository installs every
# NVIDIA driver set with NO network, exactly as the installer does it.
#
#   ./scripts/test-offline-repo.sh <kirios.iso> [--keep]
#
# QEMU cannot emulate NVIDIA cards, so this runs the installer's real
# graphics-driver step (kiri-hwdetect-step from the ISO) against a copy of the
# ISO's live system, with fake PCI devices (KIRI_SYSFS) and inside a network
# namespace that has no network at all (unshare -n):
#   1. kiri-cleanup on the copy (fresh pacman keyring, as in a real install)
#   2. GTX 1080          -> nvidia-580xx-dkms + utils; DKMS builds nvidia.ko
#   3. RTX 2060          -> switches to nvidia-open-lts + nvidia-utils
#   4. Intel + GTX 1050  -> back to 580xx, plus nvidia-prime + switcheroo-control
#   5. AMD graphics      -> lact (settings app) + lactd.service enabled
# After each step: the offline config and database are gone from the target,
# no package was copied into its cache, the boot medium is unmounted again,
# and pacman's database is consistent.
#
# Needs: an Arch host with passwordless sudo, squashfs-tools, ~15 GB free in
# the work dir (~/kirios-work). Takes 10-20 minutes (DKMS builds twice).
set -uo pipefail

die() { echo "!! $*" >&2; exit 1; }
ISO="${1:-}"; KEEP=false
[[ "${2:-}" == --keep ]] && KEEP=true
[[ -f "${ISO}" ]] || die "Usage: $0 <kirios.iso> [--keep]"
ISO="$(cd "$(dirname "${ISO}")" && pwd)/$(basename "${ISO}")"
[[ $EUID -ne 0 ]] || die "Run as a normal user with sudo."
command -v unsquashfs >/dev/null || die "unsquashfs missing (squashfs-tools)."

WORK="${HOME}/kirios-work"
ROOT="${WORK}/offline-root"
ISOMNT="${WORK}/offline-iso"
LOG="${WORK}/offline-test.log"
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "PASS  $*"; }
bad() { fail=$((fail+1)); echo "FAIL  $*"; }
check() { local d="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$d"; else bad "$d"; fi; }

cleanup() {
    sudo umount "${ISOMNT}" 2>/dev/null
    ${KEEP} || sudo rm -rf --one-file-system "${ROOT}"
}
trap cleanup EXIT

sudo rm -rf --one-file-system "${ROOT}"; mkdir -p "${ISOMNT}"
sudo mount -o loop,ro "${ISO}" "${ISOMNT}" || die "Cannot mount ${ISO}."
idir=$(ls "${ISOMNT}" | grep -vE '^(EFI|boot|loader|shellx64.efi)$' | head -1)
[[ -f "${ISOMNT}/${idir}/repo/kiri-offline.db" ]] || die "The ISO has no offline repo (${idir}/repo/kiri-offline.db)."
echo ">> Offline repo on the ISO: $(ls "${ISOMNT}/${idir}/repo"/*.pkg.tar.zst | wc -l) packages, $(du -sh "${ISOMNT}/${idir}/repo" | cut -f1)"
echo ">> Unpacking the live system (a few minutes)"
sudo unsquashfs -q -n -d "${ROOT}" "${ISOMNT}/${idir}/x86_64/airootfs.sfs" >/dev/null || die "unsquashfs failed."
sudo cp "${ROOT}/etc/kiri/offline-repo.conf" "${WORK}/offline-repo.conf.orig"
STEP=/usr/lib/kiri-calamares

# run_ns CMD: run CMD as root in a private mount namespace with NO network.
# Inside, the target gets /proc, /sys, /dev and a fresh /run (as Calamares'
# mount module does) and the ISO is mounted at the live path
# /run/archiso/bootmnt, so the step's bind mount works unchanged.
run_ns() {
    sudo unshare --net --mount --propagation private env ROOT="${ROOT}" ISO="${ISO}" \
        KIRI_SYSFS="${KIRI_SYSFS:-}" bash -c '
        set -u
        # sysfs lists the network devices of the namespace that mounted it:
        # mount a fresh one, so the check and the target see THIS namespace.
        mount -t sysfs sysfs /sys
        [ "$(ls /sys/class/net)" = lo ] || { echo "network namespace has interfaces: $(ls /sys/class/net)"; exit 99; }
        mount -t tmpfs tmpfs /run && mkdir -p /run/archiso/bootmnt
        mount -o loop,ro "$ISO" /run/archiso/bootmnt
        mount -t proc proc "$ROOT/proc"; mount --rbind /sys "$ROOT/sys"; mount --rbind /dev "$ROOT/dev"
        mount -t tmpfs tmpfs "$ROOT/run"; mount -t tmpfs tmpfs "$ROOT/tmp"
        bash "$ROOT$1" "$ROOT"
        rc=$?
        # The step must undo its own read-only bind of the boot medium.
        if mountpoint -q "$ROOT/run/archiso/bootmnt"; then echo "TEST: boot medium still mounted in the target"; exit 98; fi
        exit $rc' run_ns "$1"
}

# fake VENDOR:DEVICE...: fake PCI display devices at /var/tmp/fakesys in the target.
fake() {
    sudo rm -rf "${ROOT}/var/tmp/fakesys"
    local i=0 vd p
    for vd in "$@"; do
        p="${ROOT}/var/tmp/fakesys/bus/pci/devices/0000:0${i}:00.0"; sudo mkdir -p "$p"
        echo 0x030000 | sudo tee "$p/class" >/dev/null
        echo "0x${vd%%:*}" | sudo tee "$p/vendor" >/dev/null
        echo "0x${vd##*:}" | sudo tee "$p/device" >/dev/null
        i=$((i+1))
    done
}
q() { sudo chroot "${ROOT}" pacman -Q "$@"; }
after_step() {   # common checks after every driver step
    check "$1: offline-repo.conf removed from the target" sudo test ! -e "${ROOT}/etc/kiri/offline-repo.conf"
    check "$1: kiri-offline database removed from the target" sudo test ! -e "${ROOT}/var/lib/pacman/sync/kiri-offline.db"
    check "$1: nothing copied into the target's package cache" \
        bash -c "! sudo find '${ROOT}/var/cache/pacman/pkg' -type f | grep -q ."
    check "$1: pacman database consistent (pacman -Dk)" sudo chroot "${ROOT}" pacman -Dk
    sudo install -Dm644 "${WORK}/offline-repo.conf.orig" "${ROOT}/etc/kiri/offline-repo.conf"   # for the next step
}
driver_step() {  # NAME TAG: run the installer's driver step, offline
    echo ">> $1"
    local steplog="${WORK}/offline-test-$2.log" rc
    run_ns "${STEP}/kiri-hwdetect-step" >"${steplog}" 2>&1
    rc=$?
    cat "${steplog}" >>"${LOG}"
    tail -4 "${steplog}" | sed 's/^/   | /'
    if (( rc == 0 )); then ok "$2: step exit 0"; else bad "$2: step exit ${rc} (see ${steplog})"; fi
    # The step turns a pacman failure into a warning and exit 0: read its own log.
    check "$2: step log says the driver was set up" grep -q "graphics driver set up" "${steplog}"
    # One known line is ignored: mkinitcpio's autodetect hook cannot find the
    # root filesystem because this test's target is a plain folder, not a
    # mounted disk (in a real install it is, and Calamares runs initcpio later).
    check "$2: step log has no warning or error" \
        bash -c "! grep -E 'WARNING|ERROR|TEST:' '${steplog}' | grep -vq 'ERROR: failed to detect root filesystem'"
}

: >"${LOG}"
sudo test -f "${ROOT}${STEP}/kiri-hwdetect-step" || die "The ISO's live system has no ${STEP}/kiri-hwdetect-step."
echo ">> kiri-cleanup on the copy (fresh keyring, online pacman.conf)"
if run_ns "${STEP}/kiri-cleanup" >>"${LOG}" 2>&1; then ok "kiri-cleanup ran offline"; else bad "kiri-cleanup (see ${LOG})"; fi
# The live system's package cache is empty; it must stay so (packages are read in place).
sudo find "${ROOT}/var/cache/pacman/pkg" -type f -delete 2>/dev/null

export KIRI_SYSFS=/var/tmp/fakesys
fake 10de:1b80
driver_step "GTX 1080 -> 580xx (DKMS build, no network)" 580xx
check "580xx: nvidia-580xx-dkms + utils installed" q nvidia-580xx-dkms nvidia-580xx-utils
check "580xx: 32-bit driver installed (Steam)" q lib32-nvidia-580xx-utils
check "580xx: nvidia.ko built for the ISO kernel" \
    bash -c "sudo find '${ROOT}/usr/lib/modules' -path '*/updates/dkms/nvidia.ko*' | grep -q ."
after_step 580xx

fake 10de:1e89
driver_step "RTX 2060 -> nvidia-open-lts" open
check "open: nvidia-open-lts + nvidia-utils installed" q nvidia-open-lts nvidia-utils
check "open: 32-bit driver installed (Steam)" q lib32-nvidia-utils
check "open: 32-bit 580xx driver removed" bash -c "! sudo chroot '${ROOT}' pacman -Q lib32-nvidia-580xx-utils"
check "open: 580xx driver removed" bash -c "! sudo chroot '${ROOT}' pacman -Q nvidia-580xx-dkms"
check "open: nvidia-settings (settings app) installed" q nvidia-settings
after_step open

fake 8086:3e92 10de:1c8d
driver_step "Intel + GTX 1050 laptop -> 580xx + PRIME" hybrid
check "hybrid: 580xx + nvidia-prime + switcheroo-control installed" q nvidia-580xx-utils nvidia-prime switcheroo-control
check "hybrid: nvidia-open-lts removed" bash -c "! sudo chroot '${ROOT}' pacman -Q nvidia-open-lts"
check "hybrid: nvidia-settings removed (no 580xx match)" bash -c "! sudo chroot '${ROOT}' pacman -Q nvidia-settings"
check "hybrid: switcheroo-control.service enabled" \
    sudo test -L "${ROOT}/etc/systemd/system/graphical.target.wants/switcheroo-control.service" -o \
              -L "${ROOT}/etc/systemd/system/multi-user.target.wants/switcheroo-control.service"
after_step hybrid

fake 1002:73bf
driver_step "AMD graphics -> LACT settings app" amd
check "amd: lact installed" q lact
check "amd: lactd.service enabled" \
    sudo test -L "${ROOT}/etc/systemd/system/multi-user.target.wants/lactd.service"
after_step amd
# No network: run_ns stops with exit 99 when its namespace has any interface
# besides lo, and every step above ran inside it.

echo
echo "Full log: ${LOG}"
echo "${pass}/$((pass+fail)) passed."
(( fail == 0 ))
