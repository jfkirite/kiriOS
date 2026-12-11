#!/usr/bin/env bash
# Phase 6 power-cut K-tests (docs/PHASE6-DESIGN.md section 12, the K table).
# Runs on the builder as the normal user (like scripts/test-update-vm.sh).
#
#   ./scripts/test-update-k.sh [--fw uefi|bios] TEST...
#   ./scripts/test-update-k.sh list
#
# TEST is one of: K0 K1 K2a K2b K-g K3a K3b K3 K4 K5 K6 K7 K8 K9 K9b K9c K10
# K11 K12, or "K11:SECONDS" for one K11 sample at a fixed delay (K11 picks a
# random delay in [0, T] seconds after "transaction started";
# KIRI_K11_FULL=1 also runs Repair -> finish -> done for that sample).
# K0 is the baseline: a full install with no power cut. It also measures T:
# how long pacman and its hooks ran ("transaction started" to the last
# pacman.log line), saved in OUT/T-FW with the number of VMs that were running.
# K11 only uses a T measured with ONE VM running (a second VM slows the guest,
# so its T is too long and draws land after the update has finished), or
# KIRI_K_T. A random draw whose cut landed after the update finished (journal
# "done") tests no cut: it is not counted and is drawn again (up to
# KIRI_K11_REDRAWS, default 3); a fixed "K11:SECONDS" that lands there is
# recorded as NOT-COUNTED.
#
# Every test uses a FRESH overlay of the aged base (base-aged-FW.qcow2,
# "test-update-vm.sh prepare-aged"), VM name "aged-FW-<TEST>". It drives the
# updater only through its systemd units (kiri-update-check, -download,
# -install, -restore), like the GUI does. The power cut is the harness "kill"
# (kill -9 of QEMU) at the moment the trigger shows on the serial log:
#   - a test pause point (KIRI_UPDATE_TEST_PAUSE through a runtime drop-in;
#     honoured only because the aged images have /etc/kiri/update-test-mode),
#     seen as "KIRI-PAUSE <name>" from the journal mirror, or
#   - a guest watcher (lib/p6-k/kwatch.py) that sees pacman's progress or
#     pacman.log, optionally freezes the unit's cgroup so the cut lands
#     inside that step, writes the /home canary v2 and prints "KIRI-TRIG".
# Then "boot --keep" with NO input (except K12, which picks the normal GRUB
# entry with keys, as the table says), wait-boot (5 min limit), and checks
# through qemu-guest-agent (lib/p6-k/guest-k.sh). "Finish the update" boots
# with --offline (no network card).
#
# Evidence: docs/test-results/phase6/logs/k/ (override with KIRI_K_OUT):
#   <TEST>-<fw>.log          everything the test did and saw
#   <TEST>-<fw>/serial.log*  the serial logs of every boot
#   <TEST>-<fw>/*.png        GRUB screens (safety boots, K12)
#   results.tsv              one line per test: time, test, fw, PASS/FAIL, notes
# Overlays of passed tests are deleted (KIRI_K_KEEP=1 keeps them).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$(cd "${HERE}/.." && pwd)"
VM="${HERE}/test-update-vm.sh"
P6="${KIRI_P6_DIR:-${HOME}/kirios-vm/p6}"
GLIB="${HERE}/lib/p6-k/guest-k.sh"
WLIB="${HERE}/lib/p6-k/kwatch.py"
OUT="${KIRI_K_OUT:-${PROJECT}/docs/test-results/phase6/logs/k}"
RES="${OUT}/results.tsv"
BOOT_LIMIT=300
KT="${KIRI_K_T:-}"          # K11 window (seconds); default from the last single-VM K0 run
SERVE_DIR="${P6}/serve"     # pacoloco.log / darkhttpd.log of "test-update-vm.sh serve"

FW=uefi
TEST=""
TLOG=/dev/null
TDIR=""
KF=0                         # FAIL count of the current test
NOTES=()
NOT_COUNTED=0                # 1: the sample tested nothing (K11 cut after "done")
BOOT_LINE=""
GX_OUT=""

die() { echo "!! $*" >&2; exit 1; }
say() { echo "[$(date +%T)] $*" | tee -a "${TLOG}" >&2; }
note() { NOTES+=("$*"); say "NOTE: $*"; }
kfail() { KF=$((KF + 1)); say "FAIL: $*"; }
rundir() { echo "${P6}/run/$1"; }
vms_running() {   # number of harness VMs with a live QEMU
    local f n=0
    for f in "${P6}"/run/*/qemu.pid; do
        [[ -f "${f}" ]] && kill -0 "$(cat "${f}")" 2>/dev/null && n=$((n + 1))
    done
    echo "${n}"
}

running() {
    local f; f="$(rundir "$1")/qemu.pid"
    [[ -f "${f}" ]] && kill -0 "$(cat "${f}")" 2>/dev/null
}

gx() {   # gx NAME TIMEOUT VERB ARGS...  -> runs guest-k.sh VERB in the guest
    local name="$1" to="$2"; shift 2
    local args; args="$(printf '%q ' "$@")"
    local payload rc=0
    payload="mkdir -p /run/kiri-k
cat > /run/kiri-k/guest-k.sh <<'KIRI_K_EOF_G'
$(cat "${GLIB}")
KIRI_K_EOF_G
cat > /run/kiri-k/kwatch.py <<'KIRI_K_EOF_W'
$(cat "${WLIB}")
KIRI_K_EOF_W
bash /run/kiri-k/guest-k.sh ${args}"
    say "guest: $*"
    GX_OUT="$("${VM}" exec "${name}" --timeout "${to}" -- "${payload}" 2>&1)" || rc=$?
    printf '%s\n' "${GX_OUT}" | sed 's/^/    | /' | tee -a "${TLOG}" >&2
    local nf; nf="$(grep -c '^FAIL:' <<<"${GX_OUT}" || true)"
    KF=$((KF + nf))
    if [[ ${rc} == 255 ]]; then kfail "guest agent: exec $1 did not complete"; fi
    return ${rc}
}

gkv() { sed -n "s/^K: $1=//p" <<<"${GX_OUT}" | tail -1; }   # value from the last gx

boot() {   # boot NAME [harness boot options]
    local out
    out="$("${VM}" boot "$@" 2>&1)" || { printf '%s\n' "${out}" | tee -a "${TLOG}" >&2; die "boot $1 failed"; }
    printf '%s\n' "${out}" | sed 's/^/    | /' | tee -a "${TLOG}" >&2
}

wait_boot() {   # wait_boot NAME EXPECT(@|snapshot|any) -> BOOT_LINE; records time
    local name="$1" want="$2" t0=${SECONDS} sv
    if ! BOOT_LINE="$("${VM}" wait-boot "${name}" "${BOOT_LIMIT}" 2>>"${TLOG}")"; then
        kfail "no KIRI-BOOT-OK within ${BOOT_LIMIT}s with no input"
        BOOT_LINE=""
        return 1
    fi
    say "booted: ${BOOT_LINE} ($((SECONDS - t0))s after start)"
    sv="$(sed -n 's/.*subvol=\([^ ]*\).*/\1/p' <<<"${BOOT_LINE}")"
    case "${want}" in
        @) [[ "${sv}" == @ || "${sv}" == /@ ]] || kfail "expected subvol=@, got ${sv}" ;;
        snapshot) [[ "${sv}" =~ ^/?@snapshots/[0-9]+/snapshot$ ]] || kfail "expected the safety copy, got subvol=${sv}" ;;
    esac
    return 0
}

grub_shots() {   # grub_shots NAME SECONDS TAG: screendumps every second (evidence)
    local name="$1" secs="$2" tag="$3" i
    for i in $(seq 1 "${secs}"); do
        sleep 1
        running "${name}" || return 0
        "${VM}" mon "${name}" "screendump /tmp/kiri-k-${name}-${i}.ppm" >/dev/null 2>&1 || true
    done
    python3 - "${TDIR}" "${tag}" "${name}" "${secs}" <<'PY' || true
import os, struct, sys, zlib
out, tag, name, secs = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
def ppm_to_png(src, dst):
    with open(src, "rb") as f:
        data = f.read()
    parts, pos = [], 0
    while len(parts) < 4:
        while data[pos:pos+1].isspace(): pos += 1
        if data[pos:pos+1] == b"#":
            while data[pos:pos+1] != b"\n": pos += 1
            continue
        start = pos
        while not data[pos:pos+1].isspace(): pos += 1
        parts.append(data[start:pos])
    pos += 1
    w, h = int(parts[1]), int(parts[2])
    px = data[pos:pos + w * h * 3]
    raw = b"".join(b"\0" + px[y*w*3:(y+1)*w*3] for y in range(h))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(dst, "wb") as f:
        f.write(png)
for i in range(1, secs + 1):
    src = "/tmp/kiri-k-%s-%d.ppm" % (name, i)
    if os.path.exists(src):
        ppm_to_png(src, os.path.join(out, "%s-%02ds.png" % (tag, i)))
        os.unlink(src)
PY
}

poweroff() {   # clean poweroff from inside, wait for QEMU to exit
    local name="$1" i
    gx "${name}" 60 poweroff || true
    for i in $(seq 240); do running "${name}" || return 0; sleep 0.5; done
    kfail "${name} did not power off in 120s; killing it"
    "${VM}" kill "${name}" >>"${TLOG}" 2>&1 || true
}

wait_serial() {   # wait_serial NAME REGEX TIMEOUT -> prints the matching line
    local name="$1" rx="$2" to="$3" t0=${SECONDS} line
    local f; f="$(rundir "${name}")/serial.log"
    while true; do
        line="$(tr -d '\r' < "${f}" | grep -aEo -m1 "${rx}.*" || true)"
        if [[ -n "${line}" ]]; then echo "${line}"; return 0; fi
        running "${name}" || { echo "(QEMU exited)"; return 1; }
        (( SECONDS - t0 < to )) || { echo "(timeout ${to}s)"; return 1; }
        sleep 0.1
    done
}

cut_power() {   # cut_power NAME REGEX TIMEOUT: wait for the trigger, then kill -9
    local name="$1" rx="$2" to="$3" line
    if ! line="$(wait_serial "${name}" "${rx}" "${to}")"; then
        kfail "trigger '${rx}' not seen: ${line}"
        say "last serial lines:"; tail -15 "$(rundir "${name}")/serial.log" | tr -d '\r' | sed 's/^/    | /' | tee -a "${TLOG}" >&2
        return 1
    fi
    "${VM}" kill "${name}" 2>&1 | tee -a "${TLOG}" >&2
    say "POWER CUT at: ${line}"
    LAST_TRIGGER="${line}"
    CANARY="$(sed -n 's/.*canary=\([0-9a-f]*\).*/\1/p' <<<"${line}")"
    return 0
}

# ---- building blocks -------------------------------------------------------------

fresh_downloaded() {   # fresh overlay, boot, unmetered, canary, check, download
    local name="$1"
    boot "${name}"
    wait_boot "${name}" @ || return 1
    gx "${name}" 1200 setup || return 1      # includes the pacman -Qkk baseline
    CANARY="$(gkv canary)"
    gx "${name}" 900 check || return 1
    gx "${name}" 3600 download || return 1
}

pause_cut() {   # pause_cut NAME PAUSES POINT [ACTIONS...]: kill at a pause point
    local name="$1" pauses="$2" point="$3"; shift 3
    gx "${name}" 60 arm "${pauses}" - no || return 1
    local line
    if ! line="$(wait_serial "${name}" "KIRI-PAUSE ${point}" 1800)"; then
        kfail "pause ${point} not reached: ${line}"; return 1
    fi
    say "at pause: ${line}"
    gx "${name}" 120 at-pause "$@" canary2 || true
    CANARY="$(gkv canary)"
    "${VM}" kill "${name}" 2>&1 | tee -a "${TLOG}" >&2
    say "POWER CUT at pause ${point}"
}

watch_cut() {   # watch_cut NAME TRIGGER FREEZE: kill when the guest watcher fires
    local name="$1" trig="$2" freeze="$3"
    gx "${name}" 60 arm - "${trig}" "${freeze}" || return 1
    cut_power "${name}" "KIRI-TRIG.*KIRI-END" 3600
}

reboot_safe() {   # boot again with no input; the safety copy must come up
    local name="$1"
    boot "${name}" --keep
    grub_shots "${name}" 12 "safety-boot-$(date +%H%M%S)" &
    local shots=$!
    wait_boot "${name}" snapshot || { wait "${shots}" || true; return 1; }
    wait "${shots}" || true
    gx "${name}" 120 state || true
    gx "${name}" 120 expect-safe || true
}

repair_and_verify() {   # Repair on the running (safety or normal) system, reboot, verify
    local name="$1"
    gx "${name}" 1800 repair || { kfail "repair failed"; return 1; }
    poweroff "${name}"
    boot "${name}" --keep
    wait_boot "${name}" @ || return 1
    gx "${name}" 120 state || true
    gx "${name}" 1800 verify-repaired "${CANARY}" || true
}

finish_offline() {   # "finish the update" with no network card, then boot the result
    local name="$1"
    poweroff "${name}"
    boot "${name}" --keep --offline
    wait_boot "${name}" @ || return 1
    gx "${name}" 7200 finish || true
    poweroff "${name}"
    boot "${name}" --keep --offline
    wait_boot "${name}" @ || return 1
    gx "${name}" 300 after-finish-boot || true
}

safety_flow() {   # the "as K3a / as K3" columns: safety boot, Repair, finish offline
    local name="$1"
    reboot_safe "${name}" || return 1
    repair_and_verify "${name}" || return 1
    finish_offline "${name}"
}

normal_aborted() {   # first boot is the normal @ and nothing was changed
    local name="$1" want="${2:-aborted}"
    boot "${name}" --keep
    wait_boot "${name}" @ || return 1
    gx "${name}" 120 state || true
    gx "${name}" 300 expect-normal "${want}" || true
}

# ---- the tests -------------------------------------------------------------------

t_K0() {   # baseline: no power cut
    local n="$1"
    fresh_downloaded "${n}" || return 1
    # Sample the number of harness VMs every 5 s for the whole install (not only
    # before and after), so a VM that starts and stops in between is noticed.
    local vmsf="${TDIR}/vms-during-K0" sampler vms
    vms_running > "${vmsf}"
    ( while :; do vms_running >> "${vmsf}"; sleep 5; done ) &
    sampler=$!
    gx "${n}" 7200 install || true
    kill "${sampler}" 2>/dev/null || true
    wait "${sampler}" 2>/dev/null || true
    vms_running >> "${vmsf}"
    vms="$(sort -n "${vmsf}" | tail -1)"
    local t tp; t="$(gkv txn-secs)"; tp="$(gkv pacman-secs)"
    if [[ -n "${tp}" ]]; then
        # "PACMAN_SECS UNIT_SECS vms=N": K11 draws in [0, PACMAN_SECS] (single-VM only)
        echo "${tp} ${t} vms=${vms}" > "${OUT}/T-${FW}"
        note "T: pacman + hooks ${tp}s, transaction started -> install unit end ${t}s, ${vms} VM(s) running"
        (( vms == 1 )) || note "T was measured with ${vms} VMs running: K11 will not use it (run K0 alone)"
    fi
    poweroff "${n}"
    boot "${n}" --keep
    wait_boot "${n}" @ || return 1
    gx "${n}" 300 after-finish-boot || true
}

t_K1() {   # download at 30 %
    local n="$1"
    boot "${n}"; wait_boot "${n}" @ || return 1
    gx "${n}" 1200 setup || return 1
    gx "${n}" 900 check || return 1
    local total; total="$(sed -n 's/.*download_bytes \([0-9]*\).*/\1/p' <<<"$(gkv plan)")"
    # The pacoloco cache serves ~250 MB/s: limit the guest to 80 Mbit/s so the
    # cut really lands at about 30 % (a slow island link).
    gx "${n}" 30 throttle 80 || return 1
    gx "${n}" 60 arm - dlpct:30 no kiri-update-download.service || return 1
    cut_power "${n}" "KIRI-TRIG.*KIRI-END" 3600 || return 1
    normal_aborted "${n}" none
    gx "${n}" 120 unmetered || true
    gx "${n}" 60 remaining || true
    local rem; rem="$(gkv remaining)"
    note "plan download ${total} B; still to fetch after the cut ${rem} B"
    [[ -n "${rem}" && -n "${total}" && ${rem} -lt ${total} && ${rem} -gt 0 ]] \
        || kfail "remaining (${rem}) is not between 0 and the plan size (${total})"
    # What was on disk at the cut must survive, less at most one batch (~64 MB,
    # pacman keeps a batch in download-XXXXXX until it ends) plus the biggest
    # single package (a batch holds at least one) [K1 bug, 2026-12-09].
    local atcut; atcut="$(sed -n 's/.*download \([0-9]*\)\/[0-9]* bytes.*/\1/p' <<<"${LAST_TRIGGER}")"
    if [[ -n "${atcut}" && -n "${rem}" && -n "${total}" ]]; then
        local kept=$(( total - rem )) slack=$(( 64*1024*1024 + 300*1024*1024 ))
        note "on disk at the cut ${atcut} B; kept after the reboot ${kept} B"
        (( kept + slack >= atcut )) || kfail "only ${kept} B of the ${atcut} B downloaded before the cut survived"
    fi
    # What the SERVERS handed out during the second download (D5): the file list
    # -Sup still needs, then the new lines of the pacoloco and darkhttpd logs.
    gx "${n}" 120 remaining-files || true
    grep '^F: ' <<<"${GX_OUT}" | cut -c4- > "${TDIR}/remaining-files.txt"
    local pofs dofs others
    pofs="$(stat -c %s "${SERVE_DIR}/pacoloco.log")"; dofs="$(stat -c %s "${SERVE_DIR}/darkhttpd.log")"
    others=$(( $(vms_running) - 1 ))
    gx "${n}" 3600 download || true
    local got; got="$(sed -n 's/.*"system_bytes": \([0-9]*\).*/\1/p' <<<"$(gkv download-result)")"
    note "second download fetched ${got} B (expected exactly the remaining ${rem} B)"
    [[ "${got}" == "${rem}" ]] || kfail "second download fetched ${got} B, not the remaining ${rem} B"
    k1_served_check "${pofs}" "${dofs}" "${rem}" "${others}"
    gx "${n}" 7200 install || true
    poweroff "${n}"
    boot "${n}" --keep; wait_boot "${n}" @ || return 1
    gx "${n}" 300 after-finish-boot || true
}

k1_served_check() {   # POFS DOFS REMAINING OTHER_VMS: server logs vs what was still missing
    local pofs="$1" dofs="$2" rem="$3" others="$4" out rc=0
    tail -c +"$((pofs + 1))" "${SERVE_DIR}/pacoloco.log" > "${TDIR}/pacoloco-2nd-download.log"
    tail -c +"$((dofs + 1))" "${SERVE_DIR}/darkhttpd.log" > "${TDIR}/darkhttpd-2nd-download.log"
    out="$(python3 - "${TDIR}" "${P6}" <<'KIRI_K_PY'
import os, re, sys, urllib.parse
tdir, p6 = sys.argv[1], sys.argv[2]
want = {}
for ln in open(os.path.join(tdir, "remaining-files.txt")):
    size, name = ln.split(None, 1)
    want[urllib.parse.unquote(name.strip())] = int(size)
served = {}                     # package file name -> times served
def add(name):
    name = urllib.parse.unquote(name)
    if name.endswith(".pkg.tar.zst"):           # not .sig, not databases
        served[name] = served.get(name, 0) + 1
# pacoloco: a cache hit logs "serving cached file for <repo>/<path>-><file>",
# a miss logs only "downloading <upstream url>".
for ln in open(os.path.join(tdir, "pacoloco-2nd-download.log"), errors="replace"):
    m = re.search(r"serving cached file for \S+?/([^/\s]+)->", ln) or re.search(r"downloading (\S+)$", ln.strip())
    if m:
        add(m.group(1).rsplit("/", 1)[-1])
for ln in open(os.path.join(tdir, "darkhttpd-2nd-download.log"), errors="replace"):
    m = re.search(r'"GET /kiri/([^ "?]+) HTTP/[0-9.]+" (200|206) ', ln)
    if m:
        add(m.group(1))
def size_of(name):
    for p in (os.path.join(p6, "pacoloco-cache", "pkgs", "d1", name), os.path.join(p6, "www", "kiri", name)):
        if os.path.exists(p):
            return os.path.getsize(p)
    return want.get(name, 0)
extra = sorted(set(served) - set(want))
missing = sorted(set(want) - set(served))
twice = sorted(n for n, c in served.items() if c > 1)
print("K1S: files_wanted=%d files_served=%d bytes_wanted=%d bytes_served=%d" % (
    len(want), len(served), sum(want.values()), sum(size_of(n) for n in served)))
print("K1S: not_needed=%s" % " ".join(extra[:10]))
print("K1S: not_served=%s" % " ".join(missing[:10]))
print("K1S: served_twice=%s" % " ".join(twice[:10]))
KIRI_K_PY
)" || rc=$?
    printf '%s\n' "${out}" | sed 's/^/    | /' | tee -a "${TLOG}" >&2
    (( rc == 0 )) || { kfail "server-log check did not run (exit ${rc})"; return; }
    local s bw bs ne ns tw
    s="$(grep '^K1S: files_wanted=' <<<"${out}")"
    bw="$(sed -n 's/.*bytes_wanted=\([0-9]*\).*/\1/p' <<<"${s}")"
    bs="$(sed -n 's/.*bytes_served=\([0-9]*\).*/\1/p' <<<"${s}")"
    ne="$(sed -n 's/^K1S: not_needed=//p' <<<"${out}")"
    ns="$(sed -n 's/^K1S: not_served=//p' <<<"${out}")"
    tw="$(sed -n 's/^K1S: served_twice=//p' <<<"${out}")"
    note "servers handed out ${bs} B of package files in the second download; -Sup still needed ${bw} B (plan remaining ${rem} B)"
    # A resumed .part is requested again with a Range header: it shows in the logs
    # once, and its full size is counted on both sides.
    local bad=()
    [[ "${bw}" == "${rem}" ]] || bad+=("-Sup file list (${bw} B) does not add up to the remaining ${rem} B")
    [[ -z "${ne}" ]] || bad+=("served files that were already kept after the cut: ${ne}")
    [[ -z "${ns}" ]] || bad+=("files never requested from the servers: ${ns}")
    [[ -z "${tw}" ]] || bad+=("files served more than once: ${tw}")
    [[ "${bs}" == "${bw}" ]] || bad+=("served ${bs} B, needed ${bw} B")
    local b
    if (( others > 0 )) && (( ${#bad[@]} )); then
        # The server logs don't say which VM asked: another VM downloading at the
        # same time makes this check meaningless.
        for b in "${bad[@]}"; do note "server-log check not usable (${others} other VM(s) running): ${b}"; done
    else
        for b in "${bad[@]}"; do kfail "server logs: ${b}"; done
        (( ${#bad[@]} )) || say "PASS: the servers handed out exactly the missing files (${bs} B), none twice"
    fi
}

t_K2a() {   # journal "snapshotting": (a) snapper create finished, journal not yet armed; (b) before create
    local n="$1"
    fresh_downloaded "${n}" || return 1
    say "== K2a: snapper create done (orphan pre), journal still 'snapshotting'"
    pause_cut "${n}" snapshotting snapshotting snapper-pre || return 1
    normal_aborted "${n}" aborted
    say "== K2a variant: cut at 'snapshotting' before snapper create"
    pause_cut "${n}" snapshotting snapshotting || return 1
    normal_aborted "${n}" aborted
    finish_offline "${n}"
}

t_K2b() {   # journal "armed", staged DBs copied, before the recovery file
    local n="$1"
    fresh_downloaded "${n}" || return 1
    pause_cut "${n}" armed-dbs armed-dbs || return 1
    normal_aborted "${n}" aborted
    finish_offline "${n}"
}

t_K-g() {   # inside 41_snapshots-btrfs: truncated grub-btrfs.cfg; variant: only .bkp exists
    local n="$1"
    fresh_downloaded "${n}" || return 1
    say "== K-g: grub-btrfs.cfg cut half-way"
    pause_cut "${n}" grub-btrfs grub-btrfs truncate-grub-btrfs || return 1
    normal_aborted "${n}" aborted
    gx "${n}" 60 grub-check || true
    say "== K-g variant: cut while grub-btrfs.cfg is renamed to .bkp"
    pause_cut "${n}" grub-btrfs grub-btrfs bkp-grub-btrfs || return 1
    normal_aborted "${n}" aborted
    gx "${n}" 60 grub-check || true
    finish_offline "${n}"
}

t_K3a() { local n="$1"; fresh_downloaded "${n}" || return 1
    pause_cut "${n}" recovery-written recovery-written || return 1; safety_flow "${n}"; }
t_K3b() { local n="$1"; fresh_downloaded "${n}" || return 1
    pause_cut "${n}" recovery-written recovery-written rm-journal || return 1; safety_flow "${n}"; }
t_K3() { local n="$1"; fresh_downloaded "${n}" || return 1
    pause_cut "${n}" installing installing || return 1; safety_flow "${n}"; }
t_K4() { local n="$1"; fresh_downloaded "${n}" || return 1
    watch_cut "${n}" n:5 yes || return 1; safety_flow "${n}"; }
t_K5() { local n="$1"; fresh_downloaded "${n}" || return 1
    watch_cut "${n}" pct:80 yes || return 1; safety_flow "${n}"; }
t_K6() { local n="$1"; fresh_downloaded "${n}" || return 1
    watch_cut "${n}" pkg:linux-lts yes || return 1; safety_flow "${n}"; }
t_K7() { local n="$1"; fresh_downloaded "${n}" || return 1
    watch_cut "${n}" "log:running '[0-9]+-dkms-install" yes || return 1; safety_flow "${n}"; }
t_K8() { local n="$1"; fresh_downloaded "${n}" || return 1
    watch_cut "${n}" "log:running '90-mkinitcpio-install.hook'" yes || return 1; safety_flow "${n}"; }
t_K9() { local n="$1"; fresh_downloaded "${n}" || return 1
    pause_cut "${n}" after-pacman after-pacman || return 1; safety_flow "${n}"; }

t_K9b() {   # in finish's dkms autoinstall (the module is removed at after-pacman so finish must build it)
    local n="$1"
    fresh_downloaded "${n}" || return 1
    gx "${n}" 60 arm after-pacman,finish-dkms - no || return 1
    local line
    line="$(wait_serial "${n}" "KIRI-PAUSE after-pacman" 3600)" || { kfail "after-pacman not reached: ${line}"; return 1; }
    say "at pause: ${line}"
    gx "${n}" 300 at-pause dkms-remove continue:after-pacman || true
    line="$(wait_serial "${n}" "KIRI-PAUSE finish-dkms" 1800)" || { kfail "finish-dkms not reached: ${line}"; return 1; }
    say "at pause: ${line}"
    gx "${n}" 60 at-pause canary2 || true
    CANARY="$(gkv canary)"
    "${VM}" kill "${n}" 2>&1 | tee -a "${TLOG}" >&2
    say "POWER CUT at pause finish-dkms"
    safety_flow "${n}"
}

t_K9c() {   # finish between journal checks-passed and the post snapshot
    local n="$1"
    fresh_downloaded "${n}" || return 1
    pause_cut "${n}" checks-passed checks-passed || return 1
    boot "${n}" --keep
    wait_boot "${n}" @ || return 1
    gx "${n}" 120 state || true
    gx "${n}" 300 expect-pass-completed "${CANARY}" || true
    gx "${n}" 300 after-finish-boot || true
}

t_K10() {   # restore cut before and after the exch
    local n="$1"
    fresh_downloaded "${n}" || return 1
    watch_cut "${n}" pct:50 yes || return 1
    reboot_safe "${n}" || return 1
    say "== K10: cut in the restore, before exch"
    gx "${n}" 60 arm restore-before-exch - no kiri-update-restore.service || return 1
    local line
    line="$(wait_serial "${n}" "KIRI-PAUSE restore-before-exch" 1800)" || { kfail "restore-before-exch not reached: ${line}"; return 1; }
    "${VM}" kill "${n}" 2>&1 | tee -a "${TLOG}" >&2
    say "POWER CUT at pause restore-before-exch"
    reboot_safe "${n}" || return 1
    say "== K10: cut in the restore, after exch"
    gx "${n}" 60 arm restore-after-exch - no kiri-update-restore.service || return 1
    line="$(wait_serial "${n}" "KIRI-PAUSE restore-after-exch" 1800)" || { kfail "restore-after-exch not reached: ${line}"; return 1; }
    "${VM}" kill "${n}" 2>&1 | tee -a "${TLOG}" >&2
    say "POWER CUT at pause restore-after-exch"
    boot "${n}" --keep
    wait_boot "${n}" @ || return 1
    gx "${n}" 120 state || true
    gx "${n}" 1800 verify-repaired "${CANARY}" || true
    gx "${n}" 60 expect-restored || true
    finish_offline "${n}"
}

k11_window() {   # -> seconds: K11 draws in [0, this]; only a single-VM T, or KIRI_K_T
    if [[ -n "${KT}" ]]; then echo "${KT}"; return; fi
    local f="${OUT}/T-${FW}" line tp vms
    [[ -f "${f}" ]] || f="${OUT}/T-uefi"
    [[ -f "${f}" ]] || die "K11 needs T: run K0 alone first (one VM), or set KIRI_K_T"
    line="$(head -1 "${f}")"
    tp="$(awk '{print $1}' <<<"${line}")"
    vms="$(sed -n 's/.*vms=\([0-9]*\).*/\1/p' <<<"${line}")"
    [[ "${vms}" == 1 ]] || die "${f} (${line}) was not measured by a K0 with exactly one VM running (pacman + hooks only); rerun K0 alone, or set KIRI_K_T"
    [[ "${tp}" =~ ^[0-9]+$ && ${tp} -gt 2 ]] || die "bad T in ${f}: ${line}"
    echo $(( tp - 2 ))      # 2 s margin: pacman.log time stamps have 1 s resolution
}

t_K11() {   # random cut 0..T after "transaction started" (T = pacman + hooks, single VM)
    local n="$1" d="${2:-}" fixed=0 try tries="${KIRI_K11_REDRAWS:-3}" t=""
    if [[ -n "${d}" ]]; then
        fixed=1; tries=1
    else
        # k11_window refuses with die, which only leaves the $(...) subshell: check here.
        t="$(k11_window)" || { kfail "K11: no usable T (run K0 alone first, or set KIRI_K_T)"; return 1; }
        [[ "${t}" =~ ^[0-9]+([.][0-9]+)?$ ]] || { kfail "K11: bad T '${t}'"; return 1; }
    fi
    for (( try = 1; try <= tries; try++ )); do
        if (( ! fixed )); then
            d="$(python3 -c "import random; print(round(random.uniform(0, ${t}), 1))")"
            note "K11 draw ${try}: delay ${d}s after transaction started (window 0-${t}s)"
        else
            note "K11 delay ${d}s after transaction started (fixed)"
        fi
        if (( try > 1 )); then
            if running "${n}"; then "${VM}" kill "${n}" >>"${TLOG}" 2>&1 || true; fi
            "${VM}" clean "${n}" >>"${TLOG}" 2>&1 || true
        fi
        fresh_downloaded "${n}" || return 1
        watch_cut "${n}" "delay:${d}" no || return 1
        boot "${n}" --keep
        wait_boot "${n}" any || return 1
        gx "${n}" 120 state || true
        local sv; sv="$(gkv subvol)"; local ph; ph="$(gkv journal)"
        note "first boot: subvol=${sv}; journal ${ph%% id=*}"
        if [[ "${sv}" =~ @snapshots ]]; then
            gx "${n}" 120 expect-safe || true
            if [[ "${KIRI_K11_FULL:-0}" == 1 ]]; then
                repair_and_verify "${n}" || return 1
                finish_offline "${n}"
            fi
            return 0
        fi
        if [[ "${ph}" == phase=done* ]]; then
            # The cut came after the update had finished: it tested no cut (D6).
            gx "${n}" 300 after-finish-boot || true
            if (( fixed )); then
                NOT_COUNTED=1
                note "NOT COUNTED: the cut at ${d}s came after the update had finished"
                return 0
            fi
            note "NOT COUNTED: draw ${try} (${d}s) landed after the update had finished; drawing again"
            poweroff "${n}"
            continue
        fi
        # Normal @ and not done: the boot service completed the pass, or the cut
        # came before pacman changed anything; the boot checks decide.
        gx "${n}" 300 after-finish-boot || true
        return 0
    done
    kfail "K11: ${tries} draws in a row landed after the update had finished; T is too long"
    return 1
}

t_K12() {   # pick the NORMAL entry by hand after a cut
    # Part 1, cut during pacman (40 %): Arch's 60-mkinitcpio-remove.hook deletes
    # /boot/vmlinuz-linux-lts at the START of every transaction that upgrades the
    # kernel, so the normal entry cannot boot at all: GRUB says "file
    # /@/boot/vmlinuz-linux-lts not found", "Press any key", and returns to the
    # menu, where the safety entry is still the default. Expected: after that,
    # the safety copy still boots, and Repair works.
    local n="$1"
    fresh_downloaded "${n}" || return 1
    watch_cut "${n}" pct:40 yes || return 1
    boot "${n}" --keep
    pick_normal_entry "${n}"
    case $? in
        2) note "normal entry refused by GRUB (no kernel on @ during the transaction); back to the menu"
           "${VM}" mon "${n}" "sendkey ret" >/dev/null; sleep 2     # "Press any key"
           wait_serial "${n}" "Press any key.*executed automatically in|executed automatically in.*" 5 >/dev/null || true
           "${VM}" mon "${n}" "sendkey ret" >/dev/null               # default = safety
           wait_boot "${n}" snapshot || return 1
           gx "${n}" 120 expect-safe || true ;;
        0) kfail "the normal entry booted although the kernel was being upgraded"; return 1 ;;
        *) return 1 ;;
    esac
    repair_and_verify "${n}" || return 1
    finish_offline "${n}"
    # Part 2, cut after journal "installing" but before pacman (kernel intact):
    # the normal entry boots and the system knows the update is unfinished.
    say "== K12 part 2: cut before pacman, pick the normal entry"
    local n2="${n}-b"
    fresh_downloaded "${n2}" || return 1
    pause_cut "${n2}" installing installing
    boot "${n2}" --keep
    pick_normal_entry "${n2}"; local rc=$?
    [[ ${rc} == 0 ]] || { kfail "normal entry did not boot (${rc})"; return 1; }
    wait_boot "${n2}" @ || return 1
    gx "${n2}" 120 state || true
    gx "${n2}" 120 expect-unfinished-normal || true
    gx "${n2}" 300 hwdetect-refuses || true
    say "== K12: Put it back (restore unit on the normal system)"
    repair_and_verify "${n2}" || return 1
    finish_offline "${n2}"
}

pick_normal_entry() {   # GRUB menu up (serial console) -> Down + Enter. 0 booting, 2 GRUB error
    # (The first version watched screendumps and pressed keys ~1 s after power-on.)
    local n="$1" line f
    f="$(rundir "${n}")/serial.log"
    if ! line="$(wait_serial "${n}" "executed automatically in" 60)"; then
        kfail "GRUB menu not seen on the serial console: ${line}"; return 1
    fi
    say "GRUB menu up; pressing Down, Enter (the normal kiriOS entry)"
    sleep 1
    "${VM}" mon "${n}" "sendkey down" >/dev/null
    sleep 1
    "${VM}" mon "${n}" "screendump /tmp/kiri-k-${n}-menu.ppm" >/dev/null 2>&1 &&
        mv -f "/tmp/kiri-k-${n}-menu.ppm" "${TDIR}/k12-menu-selected-${n##*-}.ppm" 2>/dev/null
    "${VM}" mon "${n}" "sendkey ret" >/dev/null
    if line="$(wait_serial "${n}" "Press any key to continue|KIRI-BOOT-OK" 120)"; then
        if [[ "${line}" == Press* ]]; then
            say "GRUB: $(tr -d '\r' < "${f}" | grep -aoE 'error: [^[]*' | head -3 | tr '\n' ' ')"
            return 2
        fi
        return 0
    fi
    kfail "neither a GRUB error nor a boot after Enter: ${line}"; return 1
}

# ---- runner ------------------------------------------------------------------------

ALL=(K0 K1 K2a K2b K-g K3a K3b K3 K4 K5 K6 K7 K8 K9 K9b K9c K10 K11 K12)

run_test() {
    local spec="$1" t="${1%%:*}" arg=""
    [[ "${spec}" == *:* ]] && arg="${spec#*:}"
    declare -F "t_${t}" >/dev/null || die "unknown test ${t}"
    TEST="${t}"
    local tag="${t}-${FW}"; [[ -n "${arg}" ]] && tag="${t}-${FW}-${arg}"
    [[ "${t}" == K11 && -z "${arg}" ]] && tag="${t}-${FW}-$(date +%H%M%S)"
    local name="aged-${FW}-${t}"; [[ "${t}" == K11 ]] && name="aged-${FW}-K11-${KIRI_K_SLOT:-0}"
    TLOG="${OUT}/${tag}.log"; TDIR="${OUT}/${tag}"
    mkdir -p "${TDIR}"; : > "${TLOG}"
    KF=0; NOTES=(); CANARY=""; LAST_TRIGGER=""; NOT_COUNTED=0
    running "${name}" && die "${name} is running"
    say "==== ${t} on ${FW^^} (VM ${name}) ===="
    local t0=${SECONDS} rc=0
    "t_${t}" "${name}" ${arg:+"${arg}"} || rc=$?
    running "${name}" && { poweroff "${name}" || true; }
    cp -f "$(rundir "${name}")"/serial.log* "${TDIR}/" 2>/dev/null || true
    if [[ -d "$(rundir "${name}-b")" ]]; then   # K12 part 2
        running "${name}-b" && { poweroff "${name}-b" || true; }
        mkdir -p "${TDIR}/part2"
        cp -f "$(rundir "${name}-b")"/serial.log* "${TDIR}/part2/" 2>/dev/null || true
    fi
    local outcome=PASS
    (( rc == 0 && KF == 0 )) || outcome=FAIL
    if [[ "${outcome}" == PASS && ${NOT_COUNTED} == 1 ]]; then outcome=NOT-COUNTED; fi
    say "==== ${t} ${FW^^}: ${outcome} (${KF} failed checks, rc ${rc}, $(( (SECONDS - t0) / 60 )) min) ===="
    local notes; notes="$(IFS='; '; echo "${NOTES[*]:-}")"
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(date +%FT%T)" "${tag}" "${FW}" "${outcome}" "${KF}" "${notes}" >> "${RES}"
    if [[ "${outcome}" != FAIL && "${KIRI_K_KEEP:-0}" != 1 ]]; then
        "${VM}" clean "${name}" >>"${TLOG}" 2>&1 || true
        if [[ -d "$(rundir "${name}-b")" ]]; then "${VM}" clean "${name}-b" >>"${TLOG}" 2>&1 || true; fi
    fi
}

mkdir -p "${OUT}"
[[ -f "${RES}" ]] || printf 'time\ttest\tfw\toutcome\tfailed_checks\tnotes\n' > "${RES}"
tests=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --fw) FW="$2"; shift ;;
        list) printf '%s\n' "${ALL[@]}"; exit 0 ;;
        -h|--help) sed -n '2,40p' "$0"; exit 0 ;;
        *) tests+=("$1") ;;
    esac
    shift
done
[[ "${FW}" == uefi || "${FW}" == bios ]] || die "--fw uefi|bios"
[[ ${#tests[@]} -gt 0 ]] || die "give tests (see list)"
"${VM}" serve status >/dev/null || "${VM}" serve start
for t in "${tests[@]}"; do run_test "${t}"; done
