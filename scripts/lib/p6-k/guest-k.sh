#!/bin/bash
# kiriOS TEST IMAGES ONLY. Guest side of scripts/test-update-k.sh (the Phase 6
# power-cut K-tests, docs/PHASE6-DESIGN.md section 12). The host pushes this
# file and kwatch.py to /run/kiri-k/ (tmpfs, never in a snapshot) through
# qemu-guest-agent and runs:   bash /run/kiri-k/guest-k.sh VERB [ARGS]
#
# Results are printed as lines the host greps:
#   PASS: <what>      FAIL: <what>      K: key=value
# A verb exits non-zero if it printed any FAIL line.
#
# Files the tests keep in /home (on @home, never rolled back):
#   /home/kiri-k/before-Q.txt     pacman -Q before the install (D0 versions)
#   /home/kiri-k/sync-before.txt  sha256 of the real sync DBs before the install
#   /home/kiri-k/qkk-before.txt   pacman -Qkk warning/error lines before the update
#   /home/kiri-k-canary.txt       the /home canary (v1 at setup, v2 at the kill point)
set -u
export LC_ALL=C
S=/var/cache/kiri-update/db
J=/var/log/kiri-update/journal.json
REC=/boot/grub/kiri-recovery.cfg
CAN=/home/kiri-k-canary.txt
KD=/home/kiri-k
FAILS=0

pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; FAILS=$((FAILS + 1)); }
kv() { echo "K: $1=$2"; }
ser() { printf '%s\n' "$*" > /dev/ttyS0 2>/dev/null || true; }
jfield() {   # jfield KEY -> value from the journal (empty if none)
    python3 - "$J" "$1" <<'PY' 2>/dev/null
import json, sys
try:
    j = json.load(open(sys.argv[1]))
except Exception:
    sys.exit(0)
v = j.get(sys.argv[2])
print("" if v is None else (json.dumps(v) if isinstance(v, (dict, list)) else v))
PY
}
subvol() { tr ' ' '\n' < /proc/cmdline | sed -n 's/^rootflags=.*subvol=\([^,]*\).*/\1/p' | head -1; }
unit_result() {   # last JSON line the helper printed for UNIT in this boot
    journalctl -b -u "$1" -o cat --no-pager 2>/dev/null | grep '^{"' | tail -1
}
sync_sums() {
    if compgen -G "/var/lib/pacman/sync/*.db*" >/dev/null; then
        (cd /var/lib/pacman/sync && sha256sum -- *.db* 2>/dev/null | sort -k2)
    else
        echo "(no sync DBs)"
    fi
}
nic() { nmcli -t -f DEVICE,TYPE device 2>/dev/null | awk -F: '$2=="ethernet"{print $1; exit}'; }

qu_check() {   # qu_check LABEL [pacman options]: "pacman -Qu" must succeed AND be empty.
    # pacman -Qu exits 1 when nothing is out of date, 0 when it lists packages,
    # and prints "error: ..." (usually exit 1 as well) when the query itself
    # fails, e.g. an option it rejects (kiri-update bug 1). Only "exit 1, no
    # output, no error line" counts as clean.
    local label="$1"; shift
    local out err rc
    out="$(pacman "$@" -Qu 2>/run/kiri-k/qu.err)"; rc=$?
    err="$(cat /run/kiri-k/qu.err 2>/dev/null)"
    [[ -n "${err}" ]] && kv qu-stderr "${label}: $(head -3 <<<"${err}" | tr '\n' ' ' | cut -c1-300)"
    if [[ ${rc} == 1 && -z "${out}" ]] && ! grep -q '^error:' <<<"${err}"; then
        pass "${label} empty (pacman exit 1, nothing listed)"
    elif [[ ${rc} == 0 && -n "${out}" ]]; then
        fail "${label}: pending: $(head -3 <<<"${out}" | tr '\n' ' ')"
    else
        fail "${label}: pacman -Qu failed (exit ${rc}): $(head -2 <<<"${err}${out}" | tr '\n' ' ' | cut -c1-300)"
    fi
}

qkk_problems() {   # sorted warning/error lines of a full "pacman -Qkk"
    # (not the "database file for 'core' does not exist" lines: sync DBs, not packages)
    pacman -Qkk 2>&1 | grep -E '^(warning|error):' | grep -v "^warning: database file for '" | LC_ALL=C sort -u
}

v_setup() {
    mkdir -p "${KD}"
    local dev uuid
    dev="$(nic)"
    if [[ -n "${dev}" ]]; then
        uuid="$(nmcli -t -f UUID,DEVICE connection show --active | awk -F: -v d="${dev}" '$2==d{print $1; exit}')"
        nmcli connection modify "${uuid}" connection.metered no && nmcli device reapply "${dev}"
        sleep 2
        kv nm-metered "$(busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager Metered)"
    else
        kv nic none
    fi
    pacman -Q > "${KD}/before-Q.txt"
    sync_sums > "${KD}/sync-before.txt"
    # Baseline for "pacman -Qkk shows nothing new" after a Repair (D4).
    qkk_problems > "${KD}/qkk-before.txt"
    kv qkk-baseline "$(wc -l < "${KD}/qkk-before.txt") warning/error lines"
    printf 'kiri-k canary v1 %s %s\n' "$(date -u +%FT%TZ)" "${RANDOM}${RANDOM}" > "${CAN}"
    sync -f "${CAN}"
    kv canary "$(sha256sum < "${CAN}" | cut -c1-16)"
    kv versions "$(pacman -Q linux-lts glibc mesa plasma-workspace kiri-update | tr '\n' ' ')"
    kv uname "$(uname -r)"
    kv failed-units "$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
}

v_check() {
    local t0 rc
    t0=$(date +%s)
    systemctl start kiri-update-check.service; rc=$?
    kv check-rc "${rc}"; kv check-secs "$(( $(date +%s) - t0 ))"
    kv check-result "$(unit_result kiri-update-check.service | cut -c1-600)"
    python3 - <<'PY'
import json
p = json.load(open("/var/lib/kiri-update/plan.json"))
print("K: plan=count %s download_bytes %s installed_bytes %s kernel %s restart %s keyrings %s held %s blocked %s" % (
    p.get("count"), p.get("download_bytes"), p.get("installed_bytes"), p.get("kernel_in_plan"),
    p.get("restart_needed"), p.get("keyrings_first"), (p.get("hold") or {}).get("held"), p.get("blocked")))
PY
    [[ ${rc} == 0 ]] && pass "check unit" || fail "check unit exit ${rc}"
}

remaining_bytes() {   # what -Sup against the staging DBs still has to download
    local out
    out="$(pacman --config /etc/pacman.conf --dbpath "${S}" -Sup --print-format '%s' 2>/dev/null)" \
        || { echo "error"; return; }
    awk '{s+=$1} END{print s+0}' <<<"${out}"
}

v_remaining_files() {   # one "F: <size> <file name>" line per file -Sup still has to fetch
    local out rc
    out="$(pacman --config /etc/pacman.conf --dbpath "${S}" -Sup --print-format '%s %l' 2>/run/kiri-k/sup.err)"; rc=$?
    [[ ${rc} == 0 ]] || { fail "pacman -Sup failed (exit ${rc}): $(head -2 /run/kiri-k/sup.err | tr '\n' ' ')"; return; }
    awk '$1 > 0 { n = split($2, p, "/"); print "F: " $1 " " p[n] }' <<<"${out}"
    kv remaining "$(awk '{s+=$1} END{print s+0}' <<<"${out}")"
}

v_throttle() {   # throttle MBIT: police incoming traffic on the NIC (test only, this boot)
    local dev; dev="$(nic)"
    [[ -n "${dev}" ]] || { fail "no NIC to throttle"; return; }
    command -v tc >/dev/null || { fail "tc missing"; return; }
    tc qdisc del dev "${dev}" ingress 2>/dev/null
    tc qdisc add dev "${dev}" handle ffff: ingress &&
    tc filter add dev "${dev}" parent ffff: protocol ip u32 match u32 0 0 \
        police rate "${1}mbit" burst 8m drop flowid :1 \
        && pass "incoming traffic on ${dev} limited to ${1} Mbit/s" || fail "tc failed"
}

v_download() {
    local t0 rc before
    before="$(remaining_bytes)"
    kv download-remaining-before "${before}"
    t0=$(date +%s)
    systemctl start kiri-update-download.service; rc=$?
    kv download-rc "${rc}"; kv download-secs "$(( $(date +%s) - t0 ))"
    kv download-result "$(unit_result kiri-update-download.service | cut -c1-600)"
    kv download-remaining-after "$(remaining_bytes)"
    [[ ${rc} == 0 ]] && pass "download unit" || fail "download unit exit ${rc}"
}

v_arm() {   # arm PAUSES WATCH_TRIGGER(or -) FREEZE(yes|no) UNIT
    local pauses="$1" trig="$2" freeze="$3" unit="${4:-kiri-update-install.service}"
    local d="/run/systemd/system/${unit}.d"
    mkdir -p "${d}"
    if [[ -n "${pauses}" && "${pauses}" != - ]]; then
        printf '[Service]\nEnvironment=KIRI_UPDATE_TEST_PAUSE=%s\n' "${pauses}" > "${d}/kiri-k-test.conf"
    else
        rm -f "${d}/kiri-k-test.conf"
    fi
    systemctl daemon-reload
    rm -f /run/kiri-k/watch.ready
    if [[ "${trig}" != - ]]; then
        systemctl reset-failed kiri-k-watch.service 2>/dev/null
        systemd-run --quiet --unit=kiri-k-watch --collect python3 /run/kiri-k/kwatch.py "${trig}" "${freeze}" "${unit}"
        for _ in $(seq 100); do [[ -f /run/kiri-k/watch.ready ]] && break; sleep 0.1; done
        [[ -f /run/kiri-k/watch.ready ]] || fail "watcher did not start"
    fi
    kv pacman-log-offset "$(stat -c %s /var/log/pacman.log)"
    systemctl start --no-block "${unit}"
    kv started "${unit} pauses=${pauses} trigger=${trig} freeze=${freeze}"
}

v_canary2() {
    printf 'kiri-k canary v2 %s %s\n' "$(date -u +%FT%TZ)" "${RANDOM}${RANDOM}" > "${CAN}"
    sync -f "${CAN}"
    kv canary "$(sha256sum < "${CAN}" | cut -c1-16)"
}

v_at_pause() {   # at_pause ACTION...   (run while the helper waits at a pause point)
    local a
    for a in "$@"; do
        case "${a}" in
            canary2) v_canary2 ;;
            rm-journal)
                rm -f "${J}"; sync -f /var/log/kiri-update; kv journal "deleted" ;;
            truncate-grub-btrfs)
                local f=/boot/grub/grub-btrfs.cfg s
                s=$(stat -c %s "${f}")
                truncate -s $((s / 2)) "${f}"; sync -f "${f}"
                kv grub-btrfs "truncated ${s} -> $(stat -c %s "${f}") bytes" ;;
            bkp-grub-btrfs)
                mv /boot/grub/grub-btrfs.cfg /boot/grub/grub-btrfs.cfg.bkp; sync -f /boot/grub
                kv grub-btrfs "renamed to grub-btrfs.cfg.bkp (the 41_snapshots-btrfs scan window)" ;;
            snapper-pre)
                # The window K2a needs: snapper create has finished, the journal
                # write "armed" has not. Same command line as snapper.create_pre.
                local id n
                id="$(jfield id)"
                n=$(snapper -c root create --type pre --print-number --cleanup-algorithm number \
                    --description "Before update" --userdata "important=yes,kiri=update,kiri-id=${id}")
                kv orphan-pre "${n} (kiri-id ${id}); journal phase $(jfield phase)" ;;
            dkms-remove)
                local nk
                nk="$(ls /usr/lib/modules | grep -- '-lts$' | sort -V | tail -1)"
                kv dkms-before "$(dkms status -k "${nk}" 2>&1 | tr '\n' ' ')"
                dkms uninstall "$(dkms status 2>/dev/null | sed -n 's#^\(nvidia[^/]*/[^,:]*\).*#\1#p' | head -1)" -k "${nk}" >/dev/null 2>&1
                kv dkms-after "$(dkms status -k "${nk}" 2>&1 | tr '\n' ' ')" ;;
            continue:*)
                touch "/run/kiri-update/continue-${a#continue:}" ;;
            *) fail "unknown pause action ${a}" ;;
        esac
    done
}

v_state() {
    kv subvol "$(subvol)"
    kv rootfs "$(findmnt -no FSTYPE /)"
    kv uname "$(uname -r)"
    kv safe "$(grep -qw kiri.safe=1 /proc/cmdline && echo yes || echo no)"
    kv journal "phase=$(jfield phase) pre=$(jfield pre) id=$(jfield id) pacman_rc=$(jfield pacman_rc) reasons=$(jfield reasons | cut -c1-300)"
    kv boot-json "$(tr -d '\n' < /run/kiri-update/boot.json 2>/dev/null | cut -c1-400)"
    kv boot-unit "$(systemctl show -p Result,ExecMainStatus kiri-update-boot.service | tr '\n' ' ')"
    kv recovery-cfg "$([[ -f ${REC} ]] && echo "present (snapshot $(grep -o '@snapshots/[0-9]*' ${REC} | head -1))" || echo absent)"
    kv db-lck "real=$([[ -e /var/lib/pacman/db.lck ]] && echo yes || echo no) staging=$([[ -e ${S}/db.lck ]] && echo yes || echo no)"
    kv download-dirs "$(find /var/cache/pacman/pkg /var/lib/pacman/sync ${S}/sync -maxdepth 1 -name 'download-*' 2>/dev/null | wc -l)"
    kv sync-bak "$([[ -d /var/lib/kiri-update/sync.bak ]] && echo present || echo absent)"
    kv versions "$(pacman -Q linux-lts glibc mesa plasma-workspace 2>/dev/null | tr '\n' ' ')"
    kv versions-vs-before "$(pacman -Q | diff -q - "${KD}/before-Q.txt" >/dev/null && echo same || echo "differ ($(pacman -Q | diff - "${KD}/before-Q.txt" | grep -c '^<') changed)")"
    kv sync-vs-before "$(sync_sums | diff -q - "${KD}/sync-before.txt" >/dev/null && echo same || echo differ)"
    kv canary "$(sha256sum < "${CAN}" 2>/dev/null | cut -c1-16)"
    kv failed-units "$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
    kv system-state "$(systemctl is-system-running 2>/dev/null)"
    local u
    for u in $(systemctl --failed --no-legend --plain | awk '{print $1}'); do
        echo "--- failed unit ${u}:"; systemctl status --no-pager -n 8 "${u}" 2>&1 | tail -10
    done
    kv remount-fs "$(systemctl is-enabled systemd-remount-fs.service 2>/dev/null)"
    kv busy "$(/usr/lib/kiri-update/kiri-update-busy; echo "rc=$?")"
    if [[ "$(findmnt -no FSTYPE /)" == btrfs ]]; then
        kv snapshots "$(snapper --csvout -c root list --columns number,type,pre-number,description,userdata 2>/dev/null | tail -n +2 | tr '\n' ';' | cut -c1-900)"
    else
        kv snapshots "(overlay root: snapper does not work on /)"
    fi
    echo "--- kiri-update journal lines this boot:"
    journalctl -b -t kiri-update -o short-monotonic --no-pager 2>/dev/null | tail -25
}

v_expect_safe() {   # after a kill during the update: the safety copy booted by itself
    local sv; sv="$(subvol)"
    [[ "${sv}" =~ ^@snapshots/[0-9]+/snapshot$ ]] && pass "safety copy booted (${sv})" || fail "not a snapshot boot (subvol=${sv})"
    local pre; pre="$(jfield pre)"
    if [[ -n "${pre}" && -f "${J}" ]]; then
        [[ "${sv}" == "@snapshots/${pre}/snapshot" ]] && pass "snapshot is journal N=${pre}" || fail "snapshot ${sv} is not journal N=${pre}"
    fi
    grep -qw kiri.safe=1 /proc/cmdline && pass "kiri.safe=1 on the command line" || fail "no kiri.safe=1"
    [[ "$(findmnt -no FSTYPE /)" == overlay ]] && pass "root is overlay" || fail "root is $(findmnt -no FSTYPE /)"
    [[ "$(systemctl is-enabled systemd-remount-fs.service 2>/dev/null)" == masked-runtime ]] \
        && pass "systemd-remount-fs masked-runtime" || fail "systemd-remount-fs is $(systemctl is-enabled systemd-remount-fs.service 2>/dev/null)"
    local f; f="$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
    [[ -z "${f// /}" ]] && pass "no failed units" || fail "failed units: ${f}"
    python3 -c 'import json; print(json.load(open("/run/kiri-update/boot.json"))["mode"])' 2>/dev/null | grep -qx safe \
        && pass "boot.json mode safe" || fail "boot.json mode is not safe"
    [[ "$(pacman -Q | diff - "${KD}/before-Q.txt" | grep -c '^<')" == 0 ]] && pass "safety copy has the old versions" \
        || fail "safety copy versions differ from before"
}

v_expect_normal_aborted() {   # EXPECT_PHASE (aborted|done|...)
    local want="${1:-aborted}" sv; sv="$(subvol)"
    [[ "${sv}" == @ || "${sv}" == /@ ]] && pass "normal @ booted" || fail "subvol=${sv}, expected @"
    local wp="${want}"; [[ "${wp}" == none ]] && wp=""
    [[ "$(jfield phase)" == "${wp}" ]] && pass "journal phase '${wp}'" || fail "journal phase '$(jfield phase)', expected '${wp}'"
    [[ ! -f ${REC} ]] && pass "no kiri-recovery.cfg" || fail "kiri-recovery.cfg present"
    [[ ! -e /var/lib/pacman/db.lck && ! -e ${S}/db.lck ]] && pass "no db.lck" || fail "db.lck left"
    local n; n="$(find /var/cache/pacman/pkg /var/lib/pacman/sync ${S}/sync -maxdepth 1 -name 'download-*' 2>/dev/null | wc -l)"
    [[ ${n} == 0 ]] && pass "no download-* dirs" || fail "${n} download-* dirs"
    pacman -Q | diff -q - "${KD}/before-Q.txt" >/dev/null && pass "versions unchanged" || fail "versions changed"
    sync_sums | diff -q - "${KD}/sync-before.txt" >/dev/null && pass "real sync DBs unchanged" || fail "real sync DBs changed"
    [[ ! -d /var/lib/kiri-update/sync.bak ]] && pass "no sync.bak left" || fail "sync.bak left"
    local orph
    orph="$(snapper --jsonout -c root list 2>/dev/null | python3 -c '
import json,sys
rows=json.load(sys.stdin).get("root",[])
posts={r.get("pre-number") for r in rows if r.get("type")=="post"}
print(" ".join(str(r["number"]) for r in rows if r.get("type")=="pre" and (r.get("userdata") or {}).get("kiri")=="update" and r["number"] not in posts))')"
    [[ -z "${orph}" ]] && pass "no kiri pre snapshot without post" || fail "kiri pre snapshots without post: ${orph}"
    local f; f="$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
    [[ -z "${f// /}" ]] && pass "no failed units" || fail "failed units: ${f}"
}

v_repair() {
    local t0 rc
    t0=$(date +%s)
    systemctl start kiri-update-restore.service; rc=$?
    kv restore-rc "${rc}"; kv restore-secs "$(( $(date +%s) - t0 ))"
    kv restore-result "$(unit_result kiri-update-restore.service | cut -c1-600)"
    kv journal "phase=$(jfield phase) restored_snapshot=$(jfield restored_snapshot)"
    [[ ${rc} == 0 ]] && pass "restore unit" || fail "restore unit exit ${rc}"
}

v_verify_repaired() {   # CANARY_SHA16
    local want="$1" sv; sv="$(subvol)"
    [[ "${sv}" == @ || "${sv}" == /@ ]] && pass "root is @ (${sv})" || fail "subvol=${sv}, expected @"
    [[ "$(findmnt -no FSTYPE /)" == btrfs ]] && pass "root is btrfs" || fail "root is $(findmnt -no FSTYPE /)"
    local dk; dk="$(pacman -Dk 2>&1)"
    [[ $? == 0 ]] && pass "pacman -Dk clean" || fail "pacman -Dk: ${dk:0:300}"
    pacman -Q | diff -q - "${KD}/before-Q.txt" >/dev/null && pass "old versions (= before the update)" \
        || fail "versions differ from before: $(pacman -Q | diff - "${KD}/before-Q.txt" | grep '^<' | head -5 | tr '\n' ' ')"
    local tg; tg="$(jfield targets | python3 -c 'import json,sys; print(" ".join(json.load(sys.stdin)))' 2>/dev/null)"
    if [[ -n "${tg}" ]]; then
        local qkk; qkk="$(pacman -Qkk ${tg} 2>&1)"
        local errs; errs="$(grep -E '^error:|missing file|\(No such file' <<<"${qkk}" | head -5)"
        kv qkk-summary "$(grep -c 'altered files' <<<"${qkk}") packages checked, $(grep -E '[1-9][0-9]* altered files' <<<"${qkk}" | wc -l) with altered files, $(grep -c '^warning:' <<<"${qkk}") warnings"
        [[ -z "${errs}" ]] && pass "pacman -Qkk targets: no errors" || fail "pacman -Qkk errors: ${errs}"
    else
        kv qkk-summary "no targets in the journal (skipped)"
    fi
    local f; f="$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
    [[ -z "${f// /}" ]] && pass "systemctl --failed empty" || fail "failed units: ${f}"
    [[ ! -f ${REC} ]] && pass "no kiri-recovery.cfg" || fail "kiri-recovery.cfg present"
    [[ ! -e /var/lib/pacman/db.lck ]] && pass "no db.lck (real DB)" || fail "db.lck present (real DB)"
    [[ ! -e "${S}/db.lck" ]] && pass "no db.lck (staging DB)" || fail "db.lck present in the staging DB ${S}"
    if [[ -f "${KD}/qkk-before.txt" ]]; then
        local new; new="$(qkk_problems | LC_ALL=C comm -13 "${KD}/qkk-before.txt" -)"
        kv qkk-vs-baseline "$(wc -l < "${KD}/qkk-before.txt") lines before, $(grep -c . <<<"${new}") new"
        [[ -z "${new}" ]] && pass "pacman -Qkk: nothing new compared with before the update" \
            || fail "pacman -Qkk shows new problems: $(head -5 <<<"${new}" | tr '\n' ' ' | cut -c1-400)"
    else
        fail "no pacman -Qkk baseline (${KD}/qkk-before.txt; setup did not run?)"
    fi
    [[ "$(sha256sum < "${CAN}" | cut -c1-16)" == "${want}" ]] && pass "/home canary unchanged (${want})" \
        || fail "/home canary $(sha256sum < "${CAN}" | cut -c1-16), expected ${want}"
    kv journal "phase=$(jfield phase)"
    kv boot-json "$(tr -d '\n' < /run/kiri-update/boot.json 2>/dev/null | cut -c1-300)"
}

v_finish() {   # "finish the update" with no network: install again
    local t0 rc
    [[ -z "$(nic)" ]] && pass "no network card (offline)" || fail "a network card is present: $(nic)"
    local cachen; cachen="$(ls /var/cache/pacman/pkg | wc -l)"
    kv remaining-before "$(remaining_bytes)"
    [[ "$(remaining_bytes)" == 0 ]] && pass "nothing left to download (0 bytes)" || fail "remaining download $(remaining_bytes) bytes"
    t0=$(date +%s)
    systemctl start kiri-update-install.service; rc=$?
    kv install-rc "${rc}"; kv install-secs "$(( $(date +%s) - t0 ))"
    kv install-result "$(unit_result kiri-update-install.service | cut -c1-700)"
    [[ ${rc} == 0 ]] && pass "install unit (offline)" || fail "install unit exit ${rc}"
    [[ "$(jfield phase)" == done ]] && pass "journal done" || fail "journal phase $(jfield phase)"
    qu_check "pacman --dbpath \$S -Qu" --dbpath "${S}"
    local cnt; cnt="$(python3 -c 'import json; print(json.load(open("/var/lib/kiri-update/plan.json")).get("count"))')"
    [[ "${cnt}" == 0 ]] && pass "pending plan empty (count 0)" || fail "plan count ${cnt}"
    [[ ! -f ${REC} ]] && pass "no kiri-recovery.cfg" || fail "kiri-recovery.cfg present"
    kv cache-files "before=${cachen} after=$(ls /var/cache/pacman/pkg | wc -l) (paccache may remove old versions)"
    kv versions "$(pacman -Q linux-lts glibc mesa plasma-workspace | tr '\n' ' ')"
    kv snapshots "$(snapper --csvout -c root list --columns number,type,pre-number,description 2>/dev/null | tail -n +2 | tr '\n' ';')"
}

v_after_finish_boot() {   # after the reboot that follows a finished update
    local sv; sv="$(subvol)"
    [[ "${sv}" == @ || "${sv}" == /@ ]] && pass "normal @ after the update" || fail "subvol=${sv}"
    local nk; nk="$(pacman -Ql linux-lts | sed -n 's#^linux-lts /usr/lib/modules/\([^/]*\)/vmlinuz$#\1#p')"
    [[ "$(uname -r)" == "${nk}" ]] && pass "running the new kernel ${nk}" || fail "uname $(uname -r), linux-lts is ${nk}"
    modinfo -k "${nk}" -F version nvidia >/dev/null 2>&1 && pass "modinfo -k ${nk} nvidia: $(modinfo -k "${nk}" -F version nvidia)" \
        || fail "no nvidia module for ${nk}"
    local f; f="$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
    [[ -z "${f// /}" ]] && pass "systemctl --failed empty" || fail "failed units: ${f}"
    kv versions "$(pacman -Q linux-lts glibc mesa plasma-workspace | tr '\n' ' ')"
}

v_hwdetect_refuses() {
    local out rc
    # The VM's virtio GPU needs no change, and kiri-hwdetect only consults
    # kiri-update-busy when it would change packages: give it a fake RTX 3070
    # (10de:2484, nvidia-open-lts, not installed) so a change is needed.
    local fs=/run/kiri-k/fake-sysfs/bus/pci/devices/0000:01:00.0
    mkdir -p "${fs}"; echo 0x030000 > "${fs}/class"; echo 0x10de > "${fs}/vendor"; echo 0x2484 > "${fs}/device"
    kv hwdetect-check "$(kiri-hwdetect --sysfs /run/kiri-k/fake-sysfs --packages 2>&1 | tr '\n' ' ')"
    out="$(kiri-hwdetect --sysfs /run/kiri-k/fake-sysfs --install 2>&1)"; rc=$?
    kv hwdetect-after "$(pacman -Q nvidia-open-lts 2>&1)"
    kv hwdetect "rc=${rc} $(tr '\n' ' ' <<<"${out}" | cut -c1-300)"
    local busy; busy="$(/usr/lib/kiri-update/kiri-update-busy)"; local brc=$?
    kv busy "${busy} rc=${brc}"
    [[ ${brc} != 0 ]] && pass "kiri-update-busy says ${busy}" || fail "kiri-update-busy says free"
    if [[ ${rc} != 0 ]] && grep -q 'Nothing was changed' <<<"${out}" && ! pacman -Q nvidia-open-lts >/dev/null 2>&1; then
        pass "kiri-hwdetect --install refused"
    else
        fail "kiri-hwdetect --install did not refuse"
    fi
}

v_unmetered() {
    local dev uuid
    dev="$(nic)"; [[ -n "${dev}" ]] || { kv nic none; return; }
    uuid="$(nmcli -t -f UUID,DEVICE connection show --active | awk -F: -v d="${dev}" '$2==d{print $1; exit}')"
    nmcli connection modify "${uuid}" connection.metered no && nmcli device reapply "${dev}"
    sleep 2
    kv nm-metered "$(busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager Metered)"
}

txn_secs() {   # txn_secs OFFSET END -> "UNIT_SECS PACMAN_SECS"
    # UNIT_SECS: first "[ALPM] transaction started" after OFFSET to END (epoch, the
    # install unit's end; includes finish's checks). PACMAN_SECS: the same start
    # to the last pacman.log line of that run (the last post-transaction hook),
    # i.e. how long pacman and its hooks ran: the window K11 must cut inside.
    python3 -c '
import datetime, re, sys
off, end = int(sys.argv[1]), int(sys.argv[2])
def ts(ln):
    m = re.match(r"\[([^\]]+)\]", ln)
    return datetime.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S%z").timestamp() if m else None
f = open("/var/log/pacman.log", errors="replace"); f.seek(off)
start = last = None
for ln in f:
    if start is None:
        if "[ALPM] transaction started" in ln:
            start = last = ts(ln)
        continue
    t = ts(ln)
    if t is not None and ("[ALPM]" in ln or "[ALPM-SCRIPTLET]" in ln):
        last = t
if start is not None:
    print(int(end - start), int(last - start))
' "$1" "$2"
}

v_install() {   # a normal install (network allowed); measures T for K11
    local t0 t1 rc off
    off="$(stat -c %s /var/log/pacman.log)"
    t0=$(date +%s)
    systemctl start kiri-update-install.service; rc=$?
    t1=$(date +%s)
    kv install-rc "${rc}"; kv install-secs "$(( t1 - t0 ))"
    kv install-result "$(unit_result kiri-update-install.service | cut -c1-700)"
    local ts; ts="$(txn_secs "${off}" "${t1}")"
    kv txn-secs "${ts% *}"
    kv pacman-secs "${ts#* }"
    [[ ${rc} == 0 ]] && pass "install unit" || fail "install unit exit ${rc}"
    [[ "$(jfield phase)" == done ]] && pass "journal done" || fail "journal phase $(jfield phase)"
    qu_check "pacman --dbpath \$S -Qu" --dbpath "${S}"
    [[ ! -f ${REC} ]] && pass "no kiri-recovery.cfg" || fail "kiri-recovery.cfg present"
    kv versions "$(pacman -Q linux-lts glibc mesa plasma-workspace | tr '\n' ' ')"
    kv snapshots "$(snapper --csvout -c root list --columns number,type,pre-number,description 2>/dev/null | tail -n +2 | tr '\n' ';')"
}

v_grub_check() {
    local f
    for f in /boot/grub/grub.cfg /boot/grub/grub-btrfs.cfg /boot/grub/grub-btrfs.cfg.bkp; do
        [[ -e "${f}" ]] || { kv "$(basename "${f}")" absent; continue; }
        if grub-script-check "${f}" >/dev/null 2>&1; then kv "$(basename "${f}")" "parses ($(stat -c %s "${f}") bytes)"
        else kv "$(basename "${f}")" "does NOT parse ($(stat -c %s "${f}") bytes)"; fi
    done
    grub-script-check /boot/grub/grub.cfg && pass "grub.cfg parses" || fail "grub.cfg does not parse"
    kv grub-btrfs-guard "$(grep -n 'grub-btrfs.cfg' /boot/grub/grub.cfg | head -3 | tr '\n' ' ')"
}

post_of() {   # post snapshot numbers whose pre is $1
    snapper --jsonout -c root list 2>/dev/null | python3 -c '
import json, sys
pre = int(sys.argv[1])
print(" ".join(str(r["number"]) for r in json.load(sys.stdin).get("root", [])
               if r.get("type") == "post" and r.get("pre-number") == pre))' "$1"
}

v_expect_pass_completed() {   # K9c: the boot service completed the pass
    local want="$1" sv pre post p; sv="$(subvol)"
    [[ "${sv}" == @ || "${sv}" == /@ ]] && pass "normal @ booted" || fail "subvol=${sv}"
    [[ "$(jfield phase)" == done ]] && pass "journal done (completed at boot)" || fail "journal phase $(jfield phase)"
    [[ ! -f ${REC} ]] && pass "no kiri-recovery.cfg" || fail "kiri-recovery.cfg present"
    [[ ! -d /var/lib/kiri-update/sync.bak ]] && pass "no sync.bak" || fail "sync.bak left"
    pre="$(jfield pre)"; post="$(post_of "${pre}")"
    [[ -n "${post}" ]] && pass "post snapshot ${post} for pre ${pre}" || fail "no post snapshot for pre ${pre}"
    for p in ${post}; do
        [[ ! -e "/.snapshots/${p}/snapshot/boot/grub/kiri-recovery.cfg" ]] && pass "post snapshot ${p} has no kiri-recovery.cfg" \
            || fail "post snapshot ${p} contains kiri-recovery.cfg"
    done
    [[ "$(sha256sum < "${CAN}" | cut -c1-16)" == "${want}" ]] && pass "/home canary unchanged" || fail "/home canary changed"
    qu_check "pacman -Qu (real sync DBs)"
    kv plan "count=$(python3 -c 'import json; print(json.load(open("/var/lib/kiri-update/plan.json")).get("count"))') stale=$([[ -f /var/lib/kiri-update/plan.stale ]] && echo yes || echo no)"
    local f; f="$(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
    [[ -z "${f// /}" ]] && pass "no failed units" || fail "failed units: ${f}"
}

v_expect_restored() {   # K10 after the cut after exch: the restore finished at boot
    [[ "$(jfield phase)" == restored ]] && pass "journal restored" || fail "journal phase $(jfield phase)"
    local T=/run/kiri-k/top dev
    mkdir -p "${T}"
    dev="$(findmnt -no SOURCE --target /.snapshots | sed 's/\[.*//')"
    mount -o subvolid=5 "${dev}" "${T}" || { fail "cannot mount the top level"; return; }
    kv top-level "$(ls "${T}" | tr '\n' ' ')"
    [[ ! -e "${T}/@kiri-new" ]] && pass "no @kiri-new left" || fail "@kiri-new left"
    if ls -d "${T}"/@kiri-old-* >/dev/null 2>&1; then pass "old root kept as $(cd "${T}" && ls -d @kiri-old-* | tr '\n' ' ')"
    else fail "no @kiri-old-*"; fi
    kv default-subvol "$(btrfs subvolume get-default "${T}")"
    umount "${T}"
}

boot_mode() { python3 -c 'import json; print(json.load(open("/run/kiri-update/boot.json"))["mode"])' 2>/dev/null; }

v_expect_unfinished_normal() {   # K12
    local sv; sv="$(subvol)"
    [[ "${sv}" == @ || "${sv}" == /@ ]] && pass "normal @ booted (picked by hand)" || fail "subvol=${sv}"
    [[ "$(boot_mode)" == unfinished-normal ]] && pass "boot.json mode unfinished-normal" || fail "boot.json mode $(boot_mode)"
    [[ -f ${REC} ]] && pass "kiri-recovery.cfg still present" || fail "kiri-recovery.cfg was removed"
    [[ "$(jfield phase)" =~ ^(installing|installed|failed-checks)$ ]] && pass "journal $(jfield phase)" || fail "journal phase $(jfield phase)"
}

v_poweroff() { systemd-run --quiet --on-active=1 --unit=kiri-k-poweroff systemctl poweroff; echo "poweroff in 1s"; }

verb="${1:-}"; shift || true
case "${verb}" in
    setup) v_setup ;;
    check) v_check ;;
    download) v_download ;;
    arm) v_arm "$@" ;;
    at-pause) v_at_pause "$@" ;;
    canary2) v_canary2 ;;
    state) v_state ;;
    expect-safe) v_expect_safe ;;
    expect-normal) v_expect_normal_aborted "$@" ;;
    repair) v_repair ;;
    verify-repaired) v_verify_repaired "$@" ;;
    finish) v_finish ;;
    after-finish-boot) v_after_finish_boot ;;
    hwdetect-refuses) v_hwdetect_refuses ;;
    poweroff) v_poweroff ;;
    remaining) kv remaining "$(remaining_bytes)" ;;
    remaining-files) v_remaining_files ;;
    unmetered) v_unmetered ;;
    throttle) v_throttle "$@" ;;
    install) v_install ;;
    grub-check) v_grub_check ;;
    expect-pass-completed) v_expect_pass_completed "$@" ;;
    expect-restored) v_expect_restored ;;
    expect-unfinished-normal) v_expect_unfinished_normal ;;
    *) echo "guest-k.sh: unknown verb ${verb}"; exit 2 ;;
esac
[[ ${FAILS} == 0 ]]
