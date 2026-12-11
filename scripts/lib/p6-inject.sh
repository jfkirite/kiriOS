#!/usr/bin/env bash
# Run as root by "scripts/test-update-vm.sh prepare". Injects the Phase 6
# test-only pieces into an installed kiriOS disk image (qcow2), offline:
#   - qemu-guest-agent (from Arch's own repositories, by default the Arch
#     Linux Archive of the ISO's date, so nothing else on the image changes)
#   - a second local user "student", NOT in wheel
#   - kiri-test-boot-observer.service (prints KIRI-BOOT-OK to ttyS0)
#   - kiri-test-journal-mirror.service (kiri-update/pacman journal to ttyS0)
#   - /etc/kiri-test-image (marker: this is a test image)
#
#   sudo scripts/lib/p6-inject.sh IMAGE.qcow2
#
# Environment:
#   KIRI_P6_ARCHIVE   Arch repo base URL ($repo/os/$arch is appended), default
#                     https://archive.archlinux.org/repos/2026/12/08
#   KIRI_P6_STUDENT_PW  password for "student" (test value), default "student"
#
# The snapshot/btrfs layout is kept: only @ (with @home and @log mounted where
# fstab puts them) is changed; @snapshots, @cache and @swap are not mounted.
# Sync databases created for the install are removed again, so the image
# stays "installed offline, no sync DBs" like a real Phase 5 install.
set -euo pipefail

IMG="${1:?usage: p6-inject.sh IMAGE.qcow2}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARCHIVE="${KIRI_P6_ARCHIVE:-https://archive.archlinux.org/repos/2026/12/08}"
STUDENT_PW="${KIRI_P6_STUDENT_PW:-student}"
GUEST="${HERE}/p6-guest"
# shellcheck source=arch-only.sh
source "${HERE}/arch-only.sh"

die() { echo "!! $*" >&2; exit 1; }
[[ ${EUID} -eq 0 ]] || die "run as root"
[[ -f "${IMG}" ]] || die "no image ${IMG}"

modprobe nbd max_part=16
NBD=""
MNT="$(mktemp -d /tmp/kiri-p6-inject.XXXXXX)"

cleanup() {
    set +e
    if mountpoint -q "${MNT}"; then umount -R "${MNT}" || umount -lR "${MNT}"; fi
    rmdir "${MNT}" 2>/dev/null
    [[ -n "${NBD}" ]] && qemu-nbd --disconnect "${NBD}" >/dev/null
}
trap cleanup EXIT

# Pick a free /dev/nbdN under a lock (other test runs may use nbd too).
exec 9>/run/lock/kiri-p6-nbd.lock
flock 9
for d in /sys/block/nbd*; do
    [[ -e "${d}/pid" ]] && continue
    [[ "$(cat "${d}/size")" == 0 ]] || continue
    NBD="/dev/$(basename "${d}")"
    break
done
[[ -n "${NBD}" ]] || die "no free /dev/nbd device"
qemu-nbd --format=qcow2 --cache=none --connect="${NBD}" "${IMG}"
flock -u 9
echo ">> ${IMG} on ${NBD}"

for _ in $(seq 50); do compgen -G "${NBD}p*" >/dev/null && break; sleep 0.2; done
compgen -G "${NBD}p*" >/dev/null || { blockdev --rereadpt "${NBD}"; sleep 1; }
ROOTDEV="$(blkid -o device -t TYPE=btrfs "${NBD}"p* | head -1)"
[[ -n "${ROOTDEV}" ]] || die "no btrfs partition on ${NBD}"
UUID="$(blkid -o value -s UUID "${ROOTDEV}")"
# A btrfs with the same UUID already mounted on the builder (another copy of
# this disk) would make the kernel mix the two up: refuse.
[[ ! -e "/sys/fs/btrfs/${UUID}" ]] || die "a btrfs with UUID ${UUID} is already mounted on this host"

mount -o subvol=@ "${ROOTDEV}" "${MNT}"
[[ "$(findmnt -no SOURCE "${MNT}")" == "${ROOTDEV}"* ]] || die "mounted the wrong device"
mount -o subvol=@home "${ROOTDEV}" "${MNT}/home"
mount -o subvol=@log  "${ROOTDEV}" "${MNT}/var/log"
grep -q '^ID=kirios' "${MNT}/etc/os-release" || die "not a kiriOS root"
[[ ! -e "${MNT}/etc/kiri-test-image" ]] || die "image was already prepared (has /etc/kiri-test-image)"

# 1. qemu-guest-agent, from Arch only, sync DBs in the image (removed below).
W="${MNT}/var/tmp/kiri-p6"
mkdir -p "${W}/pkg"
cat > "${W}/pacman.conf" <<EOF
# Temporary, test image preparation only (scripts/lib/p6-inject.sh)
[options]
Architecture = auto
SigLevel = Required DatabaseOptional
LocalFileSigLevel = Optional
ParallelDownloads = 5
[core]
Server = ${ARCHIVE}/\$repo/os/\$arch
[extra]
Server = ${ARCHIVE}/\$repo/os/\$arch
EOF
reason="$(check_arch_only "${W}/pacman.conf")" || die "${reason}"
had_sync=false; [[ -d "${MNT}/var/lib/pacman/sync" ]] && had_sync=true
echo ">> Installing qemu-guest-agent from ${ARCHIVE} (snap-pac skipped: no snapshot for test tooling)"
arch-chroot "${MNT}" env SNAP_PAC_SKIP=y pacman --config /var/tmp/kiri-p6/pacman.conf \
    --cachedir /var/tmp/kiri-p6/pkg --noconfirm --needed -Sy qemu-guest-agent
${had_sync} || rm -rf "${MNT}/var/lib/pacman/sync"
rm -rf "${W}"
# Arch's unit is started by udev when the virtio port appears; enable it too
# where the unit allows that.
arch-chroot "${MNT}" systemctl enable qemu-guest-agent.service 2>&1 | sed 's/^/   /' || true

# 2. Non-wheel user.
if ! grep -q '^student:' "${MNT}/etc/passwd"; then
    groups=""
    for g in users lp scanner; do grep -q "^${g}:" "${MNT}/etc/group" && groups+="${groups:+,}${g}"; done
    arch-chroot "${MNT}" useradd -m -U -G "${groups}" -s /bin/bash -c "Student (test, not wheel)" student
    printf 'student:%s\n' "${STUDENT_PW}" | arch-chroot "${MNT}" chpasswd
fi
echo ">> student: $(arch-chroot "${MNT}" id student)"

# 3. Serial observer + journal mirror.
install -Dm755 "${GUEST}/kiri-test-boot-observer" "${MNT}/usr/local/lib/kiri-test/kiri-test-boot-observer"
install -Dm644 "${GUEST}/kiri-test-boot-observer.service" "${MNT}/etc/systemd/system/kiri-test-boot-observer.service"
install -Dm644 "${GUEST}/kiri-test-journal-mirror.service" "${MNT}/etc/systemd/system/kiri-test-journal-mirror.service"
arch-chroot "${MNT}" systemctl enable kiri-test-boot-observer.service kiri-test-journal-mirror.service

# 4. Marker.
{
    echo "kiriOS Phase 6 TEST IMAGE - not for real use"
    echo "prepared=$(date -u +%Y-%m-%dT%H:%M:%SZ) by scripts/test-update-vm.sh"
    echo "qemu-guest-agent=$(arch-chroot "${MNT}" pacman -Q qemu-guest-agent 2>/dev/null | cut -d' ' -f2) from ${ARCHIVE}"
    echo "users: testu (wheel), student (not wheel)"
} > "${MNT}/etc/kiri-test-image"

sync
echo ">> Injected: $(tr '\n' ';' < "${MNT}/etc/kiri-test-image")"
