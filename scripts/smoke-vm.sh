#!/usr/bin/env bash
# Boot an ISO without a window and save screenshots at set times, then stop the VM.
# Used to check a build reaches the live desktop without anyone watching.
#
#   ./scripts/smoke-vm.sh <file.iso> [--uefi|--bios] [--shots DIR] [--at "30 90 180"]
#
# Screenshots are PNGs named <firmware>-<seconds>s.png in DIR
# (default ~/kirios-vm/shots). Other options are passed on to test-vm.sh.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHOTS="${HOME}/kirios-vm/shots"
AT="30 90 180"
FIRMWARE=uefi
pass=()
ISO=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --uefi) FIRMWARE=uefi ;;
        --bios) FIRMWARE=bios ;;
        --shots) SHOTS="$2"; shift ;;
        --at) AT="$2"; shift ;;
        -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
        -*) pass+=("$1"); [[ "${2:-}" != -* && -n "${2:-}" && "$1" =~ ^--(disk|mem|cpus)$ ]] && { pass+=("$2"); shift; } ;;
        *) ISO="$1" ;;
    esac
    shift
done

[[ -f "${ISO}" ]] || { echo "Give the path to an ISO." >&2; exit 1; }
command -v socat >/dev/null || { echo "socat missing: sudo pacman -S socat" >&2; exit 1; }
mkdir -p "${SHOTS}"
SOCK="$(mktemp -u /tmp/kiri-mon.XXXXXX)"

QEMU_DISPLAY=none "${HERE}/test-vm.sh" "${ISO}" "--${FIRMWARE}" --monitor "${SOCK}" "${pass[@]}" \
    > "${SHOTS}/${FIRMWARE}-qemu.log" 2>&1 &
qpid=$!
trap 'kill ${qpid} 2>/dev/null || true; rm -f "${SOCK}"' EXIT

mon() { echo "$1" | socat - "UNIX-CONNECT:${SOCK}" >/dev/null; }

start=${SECONDS}
for t in ${AT}; do
    while (( SECONDS - start < t )); do
        kill -0 ${qpid} 2>/dev/null || { echo "!! QEMU exited early; see ${SHOTS}/${FIRMWARE}-qemu.log" >&2; exit 1; }
        sleep 2
    done
    f="${SHOTS}/${FIRMWARE}-${t}s.png"
    mon "screendump ${f} -f png"
    echo ">> ${f}"
done
mon "quit" || true
wait ${qpid} 2>/dev/null || true
