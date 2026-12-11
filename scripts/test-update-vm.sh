#!/usr/bin/env bash
# Phase 6 QEMU harness (docs/PHASE6-DESIGN.md section 12, "Setup"). Runs on the
# builder as a normal user with passwordless sudo (sudo is used for prepare only).
#
#   ./scripts/test-update-vm.sh prepare [uefi|bios|all] [--force]
#       Copy the installed Phase 5 disks ~/kirios-vm/disk-{uefi,bios}.qcow2
#       (never changed) to ~/kirios-vm/p6/base-{uefi,bios}.qcow2 and inject the
#       test-only pieces offline (scripts/lib/p6-inject.sh): qemu-guest-agent,
#       a non-wheel user "student", the KIRI-BOOT-OK serial observer and the
#       journal mirror. Bases are made read-only afterwards.
#   ./scripts/test-update-vm.sh serve start|stop|status
#       Update sources for the guests (design section 12, setup 3), on the
#       builder's loopback (the guest reaches it as 10.0.2.2):
#       pacoloco :9129, repo "d1" = Arch Linux Archive D1 (what guests update
#       to), repo "d0" = Archive D0 (used by prepare-aged); darkhttpd :8090
#       serving the test [kiri] repo (repo/test) at /kiri. Binaries are taken
#       from Arch's own darkhttpd/pacoloco packages, extracted into
#       ~/kirios-vm/p6/tools (nothing is installed on the builder).
#   ./scripts/test-update-vm.sh prepare-aged [uefi|bios|all] [--force]
#       Copy base-FW.qcow2 to base-aged-FW.qcow2 and age it
#       (scripts/lib/p6-age.sh): full downgrade to Archive D0, kiri-update,
#       kiri-update-policy, kiri-hwdetect, nvidia-580xx-dkms from the test
#       [kiri], /etc/kiri/update-test-mode, guest mirrors -> pacoloco d1 and
#       darkhttpd, no sync DBs, a fresh snapper base snapshot, new grub.cfg.
#       Starts "serve" if needed.
#   ./scripts/test-update-vm.sh prepare-aged [uefi|bios|all] --update-kiri
#       Only re-install kiri-update, kiri-update-policy and kiri-hwdetect from
#       the test [kiri] into the existing aged base (after a K-test fix).
#       Deletes the overlays made from that base.
#   ./scripts/test-update-vm.sh boot NAME [--base uefi|bios|aged-uefi|aged-bios]
#                                         [--offline] [--keep] [--mem MB] [--cpus N] [--tablet]
#       Start a VM in the background on a FRESH qcow2 overlay (cache=none) of a
#       base. The base defaults to NAME's prefix (aged-uefi-*, aged-bios-*,
#       uefi-*, bios-*). --keep reuses
#       NAME's existing overlay and UEFI vars (boot again after a kill).
#       --offline: no network card (-nic none); otherwise user-mode network
#       (the builder is 10.0.2.2 from the guest).
#       --tablet: add a USB tablet (absolute pointer) and a QMP socket
#       run/NAME/qmp.sock, so a test can click in the guest desktop with
#       input-send-event (absolute 0..32767; GUI tests).
#   ./scripts/test-update-vm.sh wait-boot NAME SECONDS
#       Wait for "KIRI-BOOT-OK ..." on NAME's serial log and print that line.
#   ./scripts/test-update-vm.sh exec NAME [--timeout S] [--] CMD...
#       Run CMD (with /bin/sh -c, as root) in the guest through
#       qemu-guest-agent; prints stdout, stderr and "[exit N]"; exits with N.
#   ./scripts/test-update-vm.sh kill NAME
#       kill -9 the QEMU process (a power cut).
#   ./scripts/test-update-vm.sh mon NAME 'MONITOR COMMAND'
#       Send one command to NAME's QEMU monitor (e.g. 'screendump /tmp/a.ppm').
#   ./scripts/test-update-vm.sh status
#       List VMs and whether they run.
#   ./scripts/test-update-vm.sh clean NAME
#       Delete NAME's run directory (must not be running).
#
# Files: ~/kirios-vm/p6/ (override with KIRI_P6_DIR)
#   base-uefi.qcow2, base-uefi.vars.fd, base-bios.qcow2      read-only bases
#   base-aged-uefi.qcow2, base-aged-uefi.vars.fd, base-aged-bios.qcow2  (prepare-aged)
#   tools/ (extracted darkhttpd, pacoloco), serve/ (configs, logs, pids),
#   pacoloco-cache/, www/kiri -> <project>/repo/test
# Environment: KIRI_P6_D0 (default 2026/11/14), KIRI_P6_D1 (default 2026/12/08),
#   KIRI_P6_KIRI_PORT (default 8090). Changing D0/D1 needs "serve stop/start".
#   run/NAME/{overlay.qcow2,vars.fd,serial.log,qga.sock,mon.sock,qemu.pid,qemu.log}
# A --keep boot moves the previous serial.log to serial.log.1, .2, ...
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VMDIR="${KIRI_VM_DIR:-${HOME}/kirios-vm}"
P6="${KIRI_P6_DIR:-${VMDIR}/p6}"
OVMF_CODE=/usr/share/edk2/x64/OVMF_CODE.4m.fd
PROJECT="$(cd "${HERE}/.." && pwd)"
D0="${KIRI_P6_D0:-2026/11/14}"
D1="${KIRI_P6_D1:-2026/12/08}"
KIRI_PORT="${KIRI_P6_KIRI_PORT:-8090}"
PACOLOCO_PORT=9129
ARCHIVE=https://archive.archlinux.org/repos

die() { echo "!! $*" >&2; exit 1; }
# shellcheck source=lib/arch-only.sh
source "${HERE}/lib/arch-only.sh"
usage() { sed -n '2,62p' "$0"; }

rundir() {
    local name="$1"
    [[ "${name}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "bad VM name '${name}'"
    echo "${P6}/run/${name}"
}

qemu_pid() {   # prints the PID if NAME's QEMU is running
    local d pid
    d="$(rundir "$1")"
    [[ -f "${d}/qemu.pid" ]] || return 1
    pid="$(cat "${d}/qemu.pid")"
    [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null || return 1
    grep -qa qemu "/proc/${pid}/cmdline" 2>/dev/null || return 1
    echo "${pid}"
}

cmd_prepare() {
    local which=all force=false fw
    while [[ $# -gt 0 ]]; do
        case "$1" in
            uefi|bios|all) which="$1" ;;
            --force) force=true ;;
            *) die "prepare: unknown argument $1" ;;
        esac
        shift
    done
    mkdir -p "${P6}"
    local fws=(uefi bios); [[ "${which}" == all ]] || fws=("${which}")
    for fw in "${fws[@]}"; do
        local src="${VMDIR}/disk-${fw}.qcow2" base="${P6}/base-${fw}.qcow2"
        [[ -f "${src}" ]] || die "no installed Phase 5 disk ${src}"
        if pgrep -f -- "${src}" >/dev/null; then die "${src} is in use by a running process"; fi
        local r
        for r in "${P6}"/run/*/; do
            [[ -d "${r}" && "$(cat "${r}/base" 2>/dev/null)" == "${fw}" ]] || continue
            if qemu_pid "$(basename "${r}")" >/dev/null; then
                die "VM $(basename "${r}") runs on ${base}; kill it first"
            fi
        done
        if [[ -f "${base}" ]] && ! ${force}; then
            die "${base} exists (overlays depend on it). Use --force to rebuild it."
        fi
        echo ">> [${fw}] copying ${src} -> ${base} (the original is not changed)"
        rm -f "${base}.tmp"
        cp --reflink=auto --sparse=always "${src}" "${base}.tmp"
        sudo "${HERE}/lib/p6-inject.sh" "${base}.tmp"
        qemu-img check -q "${base}.tmp" || die "qemu-img check failed on ${base}.tmp"
        chmod a-w "${base}.tmp"
        rm -f "${base}"
        mv "${base}.tmp" "${base}"
        if [[ "${fw}" == uefi ]]; then
            # The NVRAM the installer wrote its boot entry into (the ESP also
            # has the fallback EFI/boot/bootx64.efi).
            [[ -f "${VMDIR}/OVMF_VARS.4m.fd" ]] || die "no ${VMDIR}/OVMF_VARS.4m.fd"
            rm -f "${P6}/base-uefi.vars.fd"
            cp "${VMDIR}/OVMF_VARS.4m.fd" "${P6}/base-uefi.vars.fd"
            chmod a-w "${P6}/base-uefi.vars.fd"
        fi
        echo ">> [${fw}] base ready: ${base}"
    done
}

cmd_boot() {
    local name="${1:?boot NAME}"; shift
    local base="" offline=false keep=false mem=4096 cpus=4 tablet=false
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --base) base="$2"; shift ;;
            --offline) offline=true ;;
            --keep) keep=true ;;
            --mem) mem="$2"; shift ;;
            --cpus) cpus="$2"; shift ;;
            --tablet) tablet=true ;;
            *) die "boot: unknown option $1" ;;
        esac
        shift
    done
    if [[ -z "${base}" ]]; then
        case "${name}" in aged-uefi*) base=aged-uefi ;; aged-bios*) base=aged-bios ;;
            uefi*) base=uefi ;; bios*) base=bios ;;
            *) die "boot: NAME does not start with uefi/bios/aged-uefi/aged-bios; give --base" ;; esac
    fi
    case "${base}" in uefi|bios|aged-uefi|aged-bios) ;; *) die "--base must be uefi, bios, aged-uefi or aged-bios" ;; esac
    local fw="${base##*-}"
    local d; d="$(rundir "${name}")"
    local img="${P6}/base-${base}.qcow2"
    [[ -f "${img}" ]] || die "no base ${img}; run: $0 prepare ${base}"
    if qemu_pid "${name}" >/dev/null; then die "${name} is already running (pid $(qemu_pid "${name}"))"; fi

    mkdir -p "${d}"
    if ${keep}; then
        [[ -f "${d}/overlay.qcow2" ]] || die "--keep: ${name} has no overlay yet"
        [[ "$(cat "${d}/base" 2>/dev/null)" == "${base}" ]] || die "--keep: ${name} was made from base $(cat "${d}/base" 2>/dev/null)"
        if [[ -f "${d}/serial.log" ]]; then
            local n=1; while [[ -e "${d}/serial.log.${n}" ]]; do n=$((n + 1)); done
            mv "${d}/serial.log" "${d}/serial.log.${n}"
        fi
    else
        rm -f "${d}"/overlay.qcow2 "${d}"/vars.fd "${d}"/serial.log* "${d}"/qemu.log
        qemu-img create -q -f qcow2 -F qcow2 -b "${img}" "${d}/overlay.qcow2"
        echo "${base}" > "${d}/base"
        if [[ "${fw}" == uefi ]]; then
            cp "${P6}/base-${base}.vars.fd" "${d}/vars.fd"
            chmod u+w "${d}/vars.fd"
        fi
    fi
    rm -f "${d}/qga.sock" "${d}/mon.sock" "${d}/qmp.sock" "${d}/qemu.pid"
    : > "${d}/serial.log"

    local args=(-name "kiri-p6-${name}" -machine q35 -m "${mem}" -smp "${cpus}"
        -drive "file=${d}/overlay.qcow2,if=none,id=hd0,format=qcow2,cache=none"
        -device virtio-blk-pci,drive=hd0,bootindex=0
        -device virtio-rng-pci
        -vga virtio -display none
        -serial "file:${d}/serial.log"
        -chardev "socket,id=qga0,path=${d}/qga.sock,server=on,wait=off"
        -device virtio-serial-pci
        -device virtserialport,chardev=qga0,name=org.qemu.guest_agent.0
        -monitor "unix:${d}/mon.sock,server=on,wait=off"
        -pidfile "${d}/qemu.pid" -daemonize)
    if [[ -w /dev/kvm ]]; then args+=(-enable-kvm -cpu host)
    else echo "!! /dev/kvm not usable: slow software emulation" >&2; args+=(-cpu max); fi
    if [[ "${fw}" == uefi ]]; then
        [[ -f "${OVMF_CODE}" ]] || die "OVMF missing (${OVMF_CODE}); install edk2-ovmf"
        args+=(-drive "if=pflash,format=raw,readonly=on,file=${OVMF_CODE}"
               -drive "if=pflash,format=raw,file=${d}/vars.fd")
    fi
    if ${tablet}; then
        # HMP mouse_move only sends relative moves; a tablet needs absolute
        # ones (QMP input-send-event), so a QMP socket comes with it.
        args+=(-device qemu-xhci,id=xhci -device usb-tablet,bus=xhci.0
               -qmp "unix:${d}/qmp.sock,server=on,wait=off")
    fi
    if ${offline}; then args+=(-nic none); else args+=(-nic user,model=virtio-net-pci); fi

    qemu-system-x86_64 "${args[@]}" >"${d}/qemu.log" 2>&1 || { cat "${d}/qemu.log" >&2; die "QEMU failed to start"; }
    echo ">> ${name}: started ${base^^} VM, pid $(cat "${d}/qemu.pid"), $(${offline} && echo 'no network' || echo 'user-mode network'), $(${keep} && echo 'kept overlay' || echo 'fresh overlay')"
    echo "   serial log: ${d}/serial.log"
}

cmd_wait_boot() {
    local name="${1:?wait-boot NAME SECONDS}" secs="${2:?wait-boot NAME SECONDS}"
    local d line start=${SECONDS}; d="$(rundir "${name}")"
    [[ -f "${d}/serial.log" ]] || die "${name} was never booted"
    while true; do
        line="$(tr -d '\r' < "${d}/serial.log" | grep -ao -m1 'KIRI-BOOT-OK .*' || true)"
        if [[ -n "${line}" ]]; then
            echo "${line}"
            echo ">> ${name}: booted after $((SECONDS - start))s of waiting" >&2
            return 0
        fi
        qemu_pid "${name}" >/dev/null || die "${name}: QEMU is not running (no KIRI-BOOT-OK)"
        (( SECONDS - start < secs )) || die "${name}: no KIRI-BOOT-OK within ${secs}s"
        sleep 1
    done
}

cmd_exec() {
    local name="${1:?exec NAME CMD...}"; shift
    local d; d="$(rundir "${name}")"
    qemu_pid "${name}" >/dev/null || die "${name} is not running"
    python3 "${HERE}/lib/qga.py" "${d}/qga.sock" exec "$@"
}

cmd_kill() {
    local name="${1:?kill NAME}" pid d; d="$(rundir "${name}")"
    pid="$(qemu_pid "${name}")" || die "${name} is not running"
    kill -9 "${pid}"
    for _ in $(seq 50); do kill -0 "${pid}" 2>/dev/null || break; sleep 0.1; done
    kill -0 "${pid}" 2>/dev/null && die "pid ${pid} did not exit"
    rm -f "${d}/qemu.pid" "${d}/qga.sock" "${d}/mon.sock"
    echo ">> ${name}: QEMU pid ${pid} killed (-9)"
}

cmd_mon() {
    local name="${1:?mon NAME CMD}" d; d="$(rundir "${name}")"; shift
    qemu_pid "${name}" >/dev/null || die "${name} is not running"
    command -v socat >/dev/null || die "socat missing"
    printf '%s\n' "$*" | socat - "UNIX-CONNECT:${d}/mon.sock" | tr -d '\r' | grep -v '^QEMU .*monitor\|^(qemu)' || true
}

cmd_status() {
    local d name pid
    for b in "${P6}"/base-*.qcow2; do [[ -e "${b}" ]] && echo "base: ${b} ($(du -h "${b}" | cut -f1))"; done
    for d in "${P6}"/run/*/; do
        [[ -d "${d}" ]] || continue
        name="$(basename "${d}")"
        if pid="$(qemu_pid "${name}")"; then echo "${name}: running, pid ${pid}, base $(cat "${d}/base")"
        else echo "${name}: stopped, base $(cat "${d}/base" 2>/dev/null)"; fi
    done
}

cmd_clean() {
    local name="${1:?clean NAME}" d; d="$(rundir "${name}")"
    qemu_pid "${name}" >/dev/null && die "${name} is running; kill it first"
    rm -rf "${d}"
    echo ">> ${name}: removed ${d}"
}

# ---- update sources for the guests (serve) ------------------------------------
TOOLS="${P6}/tools"
SERVE="${P6}/serve"

fetch_tools() {   # Arch's own darkhttpd + pacoloco, extracted; nothing installed
    [[ -x "${TOOLS}/root/usr/bin/darkhttpd" && -x "${TOOLS}/root/usr/bin/pacoloco" ]] && return 0
    echo ">> fetching darkhttpd and pacoloco from the Arch Linux Archive ${D1} (signatures checked)"
    mkdir -p "${TOOLS}/pkg" "${TOOLS}/db" "${TOOLS}/root"
    cat > "${TOOLS}/pacman.conf" <<EOF
[options]
Architecture = auto
SigLevel = Required DatabaseOptional
[core]
Server = ${ARCHIVE}/${D1}/\$repo/os/\$arch
[extra]
Server = ${ARCHIVE}/${D1}/\$repo/os/\$arch
EOF
    local why; why="$(check_arch_only "${TOOLS}/pacman.conf")" || die "${why}"
    # Separate dbpath and cachedir: the builder's own pacman state is not touched.
    sudo pacman --config "${TOOLS}/pacman.conf" --dbpath "${TOOLS}/db" --cachedir "${TOOLS}/pkg" \
        --logfile /dev/null --noconfirm -Syddw darkhttpd pacoloco
    local f; for f in "${TOOLS}"/pkg/{darkhttpd,pacoloco}-*.pkg.tar.zst; do bsdtar -xf "${f}" -C "${TOOLS}/root"; done
    sudo chown -R "$(id -u):$(id -g)" "${TOOLS}"
}

pid_alive() { [[ -f "$1" ]] && kill -0 "$(cat "$1")" 2>/dev/null; }

serve_status() {
    local ok=0
    if pid_alive "${SERVE}/pacoloco.pid"; then echo "pacoloco: running, pid $(cat "${SERVE}/pacoloco.pid"), 127.0.0.1:${PACOLOCO_PORT} (d0=$(cat "${SERVE}/d0" 2>/dev/null), d1=$(cat "${SERVE}/d1" 2>/dev/null))"
    else echo "pacoloco: stopped"; ok=1; fi
    if pid_alive "${SERVE}/darkhttpd.pid"; then echo "darkhttpd: running, pid $(cat "${SERVE}/darkhttpd.pid"), 127.0.0.1:${KIRI_PORT}/kiri -> $(readlink "${P6}/www/kiri")"
    else echo "darkhttpd: stopped"; ok=1; fi
    return ${ok}
}

serve_start() {
    fetch_tools
    mkdir -p "${SERVE}" "${P6}/pacoloco-cache" "${P6}/www"
    [[ -f "${PROJECT}/repo/test/kiri.db" ]] || die "no test [kiri] repo; run scripts/build-packages.sh --test-key"
    ln -sfn "${PROJECT}/repo/test" "${P6}/www/kiri"
    if pid_alive "${SERVE}/pacoloco.pid"; then
        [[ "$(cat "${SERVE}/d0" 2>/dev/null)" == "${D0}" && "$(cat "${SERVE}/d1" 2>/dev/null)" == "${D1}" ]] \
            || die "pacoloco runs with other dates ($(cat "${SERVE}/d0")/$(cat "${SERVE}/d1")); run: $0 serve stop"
    else
        # Archive files keep their old upstream mtimes, so purging by age must
        # be off in practice (10 years).
        cat > "${SERVE}/pacoloco.yaml" <<EOF
# kiriOS Phase 6 test harness (scripts/test-update-vm.sh serve). Test only.
cache_dir: ${P6}/pacoloco-cache
address: 127.0.0.1
port: ${PACOLOCO_PORT}
download_timeout: 3600
purge_files_after: 315360000
set_timestamp_to_logs: true
repos:
  d1:
    url: ${ARCHIVE}/${D1}
  d0:
    url: ${ARCHIVE}/${D0}
EOF
        setsid nohup "${TOOLS}/root/usr/bin/pacoloco" -config "${SERVE}/pacoloco.yaml" \
            >>"${SERVE}/pacoloco.log" 2>&1 < /dev/null &
        echo $! > "${SERVE}/pacoloco.pid"
        echo "${D0}" > "${SERVE}/d0"; echo "${D1}" > "${SERVE}/d1"
    fi
    if ! pid_alive "${SERVE}/darkhttpd.pid"; then
        rm -f "${SERVE}/darkhttpd.pid"
        "${TOOLS}/root/usr/bin/darkhttpd" "${P6}/www" --addr 127.0.0.1 --port "${KIRI_PORT}" \
            --daemon --pidfile "${SERVE}/darkhttpd.pid" --log "${SERVE}/darkhttpd.log" --no-server-id \
            >>"${SERVE}/darkhttpd.out" 2>&1
    fi
    local i up=false
    for i in $(seq 30); do
        if curl -sfo /dev/null "http://127.0.0.1:${PACOLOCO_PORT}/repo/d1/core/os/x86_64/core.db" \
            && curl -sfo /dev/null "http://127.0.0.1:${KIRI_PORT}/kiri/kiri.db"; then up=true; break; fi
        sleep 1
    done
    ${up} || { tail -5 "${SERVE}/pacoloco.log" "${SERVE}/darkhttpd.out" >&2; die "sources do not answer"; }
    serve_status
}

serve_stop() {
    local s
    for s in pacoloco darkhttpd; do
        if pid_alive "${SERVE}/${s}.pid"; then kill "$(cat "${SERVE}/${s}.pid")"; echo ">> ${s} stopped"; fi
        rm -f "${SERVE}/${s}.pid"
    done
}

cmd_serve() {
    case "${1:-status}" in
        start) serve_start ;;
        stop) serve_stop ;;
        status) serve_status ;;
        *) die "serve start|stop|status" ;;
    esac
}

cmd_prepare_aged() {
    local which=all force=false fw update_kiri=false
    while [[ $# -gt 0 ]]; do
        case "$1" in
            uefi|bios|all) which="$1" ;;
            --force) force=true ;;
            --update-kiri) update_kiri=true ;;
            *) die "prepare-aged: unknown argument $1" ;;
        esac
        shift
    done
    serve_start
    local fws=(uefi bios); [[ "${which}" == all ]] || fws=("${which}")
    if ${update_kiri}; then
        # Re-run only the kiri install step on the existing aged base (a
        # kiri-update fix found by the K-tests). Overlays made from the old
        # base become invalid; they are deleted.
        for fw in "${fws[@]}"; do
            local base="${P6}/base-aged-${fw}.qcow2" r cache rc=0
            [[ -f "${base}" ]] || die "no ${base}"
            for r in "${P6}"/run/*/; do
                [[ -d "${r}" && "$(cat "${r}/base" 2>/dev/null)" == "aged-${fw}" ]] || continue
                qemu_pid "$(basename "${r}")" >/dev/null && die "VM $(basename "${r}") runs on ${base}; kill it first"
                echo ">> removing overlay $(basename "${r}") (its base changes)"
                rm -rf "${r}"
            done
            chmod u+w "${base}"
            cache="$(mktemp -d "${P6}/age-pkgcache.XXXXXX")"; chmod 755 "${cache}"
            sudo KIRI_P6_ONLY_KIRI=1 KIRI_P6_D0="${D0}" KIRI_P6_D1="${D1}" KIRI_P6_KIRI_PORT="${KIRI_PORT}" \
                KIRI_P6_CACHE="${cache}" "${HERE}/lib/p6-age.sh" "${base}" "${PROJECT}/repo/test" 2>&1 \
                | tee -a "${P6}/prepare-aged-${fw}.log" || rc=$?
            sudo rm -rf "${cache}"
            qemu-img check -q "${base}" || die "qemu-img check failed on ${base}"
            chmod a-w "${base}"
            (( rc == 0 )) || die "p6-age.sh --update-kiri failed (exit ${rc})"
            echo ">> [aged-${fw}] kiri packages updated in ${base}"
        done
        return 0
    fi
    for fw in "${fws[@]}"; do
        local src="${P6}/base-${fw}.qcow2" base="${P6}/base-aged-${fw}.qcow2" r
        [[ -f "${src}" ]] || die "no ${src}; run: $0 prepare ${fw}"
        for r in "${P6}"/run/*/; do
            [[ -d "${r}" ]] || continue
            case "$(cat "${r}/base" 2>/dev/null)" in "${fw}"|"aged-${fw}") ;; *) continue ;; esac
            if qemu_pid "$(basename "${r}")" >/dev/null; then
                die "VM $(basename "${r}") runs on a ${fw} base (same btrfs UUID); kill it first"
            fi
        done
        if [[ -f "${base}" ]] && ! ${force}; then
            die "${base} exists (overlays depend on it). Use --force to rebuild it."
        fi
        echo ">> [aged-${fw}] copying ${src} -> ${base} (the source base is not changed)"
        rm -f "${base}.tmp"
        cp --reflink=auto --sparse=always "${src}" "${base}.tmp"
        chmod u+w "${base}.tmp"
        local cache rc=0; cache="$(mktemp -d "${P6}/age-pkgcache.XXXXXX")"
        chmod 755 "${cache}"   # pacman's DownloadUser (alpm) writes there inside the chroot
        sudo KIRI_P6_D0="${D0}" KIRI_P6_D1="${D1}" KIRI_P6_KIRI_PORT="${KIRI_PORT}" KIRI_P6_CACHE="${cache}" \
            "${HERE}/lib/p6-age.sh" "${base}.tmp" "${PROJECT}/repo/test" 2>&1 \
            | tee "${P6}/prepare-aged-${fw}.log" || rc=$?
        sudo rm -rf "${cache}"
        (( rc == 0 )) || die "p6-age.sh failed (exit ${rc}); log: ${P6}/prepare-aged-${fw}.log"
        qemu-img check -q "${base}.tmp" || die "qemu-img check failed on ${base}.tmp"
        chmod a-w "${base}.tmp"
        rm -f "${base}"
        mv "${base}.tmp" "${base}"
        if [[ "${fw}" == uefi ]]; then
            rm -f "${P6}/base-aged-uefi.vars.fd"
            cp "${P6}/base-uefi.vars.fd" "${P6}/base-aged-uefi.vars.fd"
            chmod a-w "${P6}/base-aged-uefi.vars.fd"
        fi
        echo ">> [aged-${fw}] base ready: ${base} (log ${P6}/prepare-aged-${fw}.log)"
    done
}

[[ $# -gt 0 ]] || { usage; exit 1; }
verb="$1"; shift
case "${verb}" in
    prepare) cmd_prepare "$@" ;;
    prepare-aged) cmd_prepare_aged "$@" ;;
    serve) cmd_serve "$@" ;;
    boot) cmd_boot "$@" ;;
    wait-boot) cmd_wait_boot "$@" ;;
    exec) cmd_exec "$@" ;;
    kill) cmd_kill "$@" ;;
    mon) cmd_mon "$@" ;;
    status) cmd_status ;;
    clean) cmd_clean "$@" ;;
    -h|--help|help) usage ;;
    *) die "unknown command ${verb}; see --help" ;;
esac
