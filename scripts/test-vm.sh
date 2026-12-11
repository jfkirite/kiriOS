#!/usr/bin/env bash
# Boot an ISO in QEMU to test it.
#
#   ./scripts/test-vm.sh <file.iso> [--uefi|--bios] [options]
#
#   --uefi        boot with OVMF UEFI firmware (default)
#   --bios        boot with legacy BIOS (SeaBIOS)
#   --offline     no network card at all (-nic none): Phase 5 offline-install test
#   --disk SIZE   attach a NEW blank virtual disk to install onto (e.g. 40G);
#                 replaces any earlier disk for this firmware and resets UEFI vars
#   --keep-disk   attach the existing disk again (e.g. to boot the installed system)
#   --headless    no window; QEMU serial port on this terminal. Shows the boot
#                 menu only: the stock ISO sends no kernel/login output to serial
#                 (a later kiriOS build adds console=ttyS0 for CI)
#   --monitor SOCK  QEMU monitor on a unix socket, for scripted checks, e.g.
#                 echo 'screendump shot.ppm' | socat - UNIX-CONNECT:SOCK
#   --mem MB      RAM in MB (default 6144)
#   --cpus N      CPUs (default 4)
#
# VM state (disk, UEFI vars) lives in ~/kirios-vm (override with KIRI_VM_DIR),
# on the Linux filesystem: VM disks on a Windows drive are very slow.
set -euo pipefail

VMDIR="${KIRI_VM_DIR:-${HOME}/kirios-vm}"
FIRMWARE=uefi
OFFLINE=false
DISK_SIZE=""
KEEP_DISK=false
HEADLESS=false
MEM=6144
CPUS=4
ISO=""
MONITOR=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --uefi) FIRMWARE=uefi ;;
        --bios) FIRMWARE=bios ;;
        --offline) OFFLINE=true ;;
        --disk) DISK_SIZE="$2"; shift ;;
        --keep-disk) KEEP_DISK=true ;;
        --headless) HEADLESS=true ;;
        --monitor) MONITOR="$2"; shift ;;
        --mem) MEM="$2"; shift ;;
        --cpus) CPUS="$2"; shift ;;
        -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
        -*) echo "Unknown option: $1" >&2; exit 1 ;;
        *) ISO="$1" ;;
    esac
    shift
done

die() { echo "!! $*" >&2; exit 1; }
[[ -n "${ISO}" && -f "${ISO}" ]] || die "Give the path to an ISO. See --help."
[[ -z "${DISK_SIZE}" ]] || ! ${KEEP_DISK} || die "Use either --disk SIZE (new disk) or --keep-disk (existing disk), not both."
command -v qemu-system-x86_64 >/dev/null || die "qemu missing. Run: sudo ./scripts/setup-builder.sh"
mkdir -p "${VMDIR}"

# Boot order by bootindex (works for SeaBIOS and OVMF): the virtual disk first,
# then the ISO. A blank disk isn't bootable, so the firmware falls through to the
# ISO; after an install, the installed system boots.
args=(-machine q35 -m "${MEM}" -smp "${CPUS}" -boot menu=on
      -drive "file=${ISO},media=cdrom,if=none,id=cd0,readonly=on"
      -device ide-cd,drive=cd0,bus=ide.1,bootindex=1
      -device virtio-rng-pci
      -usb -device usb-tablet)

if [[ -w /dev/kvm ]]; then
    args+=(-enable-kvm -cpu host)
else
    echo "!! /dev/kvm not usable: using slow software emulation." >&2
    args+=(-cpu max)
fi

if [[ "${FIRMWARE}" == uefi ]]; then
    code=/usr/share/edk2/x64/OVMF_CODE.4m.fd
    vars_tpl=/usr/share/edk2/x64/OVMF_VARS.4m.fd
    [[ -f "${code}" ]] || die "OVMF not found at ${code}. Install edk2-ovmf."
    vars="${VMDIR}/OVMF_VARS.4m.fd"
    [[ -f "${vars}" ]] || cp "${vars_tpl}" "${vars}"
    args+=(-drive "if=pflash,format=raw,readonly=on,file=${code}"
           -drive "if=pflash,format=raw,file=${vars}")
fi

disk="${VMDIR}/disk-${FIRMWARE}.qcow2"
if ${KEEP_DISK}; then
    [[ -f "${disk}" ]] || die "--keep-disk: no disk at ${disk}. Run once with --disk SIZE first."
elif [[ -n "${DISK_SIZE}" ]]; then
    [[ -f "${disk}" ]] && echo ">> Replacing earlier disk ${disk}"
    qemu-img create -f qcow2 "${disk}" "${DISK_SIZE}" >/dev/null
    # Old UEFI boot entries would point at the deleted install: reset them too.
    [[ "${FIRMWARE}" == uefi ]] && cp "${vars_tpl}" "${vars}"
    echo ">> Fresh ${DISK_SIZE} disk: ${disk}"
fi
if ${KEEP_DISK} || [[ -n "${DISK_SIZE}" ]]; then
    args+=(-drive "file=${disk},if=none,id=hd0,format=qcow2"
           -device virtio-blk-pci,drive=hd0,bootindex=0)
fi

if ${OFFLINE}; then
    args+=(-nic none)
    echo ">> Network disabled (offline test)"
else
    args+=(-nic user,model=virtio-net-pci)
fi

if ${HEADLESS}; then
    args+=(-display none -serial mon:stdio)
else
    args+=(-vga virtio -display "${QEMU_DISPLAY:-gtk}")
fi

[[ -z "${MONITOR}" ]] || args+=(-monitor "unix:${MONITOR},server,nowait")

echo ">> ${FIRMWARE^^} boot of $(basename "${ISO}")"
exec qemu-system-x86_64 "${args[@]}"
