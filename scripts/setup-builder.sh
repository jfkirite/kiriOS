#!/usr/bin/env bash
# Prepare an Arch Linux environment (WSL2 distro, VM or archlinux container)
# to build kiriOS ISOs and packages. Run as root, once. Arch repos only:
# kiriOS never uses CachyOS packages or repos (docs/CACHYOS-POLICY.md).
#
#   sudo ./scripts/setup-builder.sh [build-user]
#
# build-user (default: builder) is created if missing and given passwordless
# sudo: the build scripts run as a normal user and call sudo for mkarchiso,
# makechrootpkg and the test roots.
set -euo pipefail

BUILD_USER="${1:-builder}"

[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ -f /etc/arch-release ]] || { echo "This must run on Arch Linux." >&2; exit 1; }
# shellcheck source=lib/arch-only.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/arch-only.sh"
if ! why="$(check_arch_only /etc/pacman.conf)"; then
    echo "!! The builder must use Arch repos only: ${why}" >&2
    exit 1
fi

echo ">> Initialising pacman keyring"
pacman-key --init
pacman-key --populate archlinux

echo ">> Installing build and test tools"
# Build: archiso and friends; git/rsync/sudo for our scripts.
# Test: qemu + OVMF + socat for scripts/test-vm.sh and smoke-vm.sh.
# devtools: makechrootpkg for scripts/build-packages.sh.
pacman -Syu --noconfirm --needed \
    base-devel git rsync sudo python \
    archiso mkinitcpio-archiso squashfs-tools grub \
    qemu-desktop edk2-ovmf socat \
    devtools

if ! id "${BUILD_USER}" &>/dev/null; then
    echo ">> Creating build user ${BUILD_USER}"
    useradd -m -G wheel "${BUILD_USER}"
fi
# env_keep SOURCE_DATE_EPOCH: build-iso.sh pins one build timestamp, kept through sudo.
printf '%s ALL=(ALL) NOPASSWD: ALL\nDefaults env_keep += "SOURCE_DATE_EPOCH"\n' "${BUILD_USER}" \
    > "/etc/sudoers.d/10-kiri-${BUILD_USER}"
chmod 0440 "/etc/sudoers.d/10-kiri-${BUILD_USER}"

# KVM makes test VMs usable; without it QEMU falls back to slow emulation.
if [[ -e /dev/kvm ]]; then
    getent group kvm >/dev/null && usermod -aG kvm "${BUILD_USER}"
    echo ">> /dev/kvm present: test VMs will use KVM"
else
    echo "!! /dev/kvm missing: test VMs will be very slow. On WSL2, enable"
    echo "   virtualization (VT-x) in the PC firmware and nested virtualization."
fi

echo ">> Done. As ${BUILD_USER}, from the project folder, run"
echo "   ./scripts/build-iso.sh --stock"
