# Host side helpers for the Phase 6 "other VM tests" (TEST ONLY). Source it.
set -u
SP=/mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6
PROJ=/mnt/c/Users/Jay/Documents/KiriOS
VM=$SP/vmx.sh
X=~/kirios-vm/p6x
LOGS=$PROJ/docs/test-results/phase6/logs/vm
mkdir -p $LOGS
TL=/dev/null
say() { echo "[$(date +%T)] $*" | tee -a "$TL"; }
start_test() { TNAME=$1; TL=$LOGS/$1.log; : > $TL; say "XT-START $1"; }
xboot() {  # NAME [vm boot opts]
    local n=$1; shift
    $VM boot "$n" "$@" 2>&1 | sed 's/^/    | /' | tee -a $TL
    local l; l="$($VM wait-boot "$n" 300 2>&1)" || { say "FAIL: no boot: $l"; return 1; }
    say "booted: $l"
}
g() {  # NAME TIMEOUT GUESTFILE [VAR=VAL...] : runs g-common.sh + GUESTFILE as root
    local n=$1 to=$2 f=$3; shift 3
    local envs="" a
    for a in "$@"; do envs+="export $(printf '%q' "$a")
"; done
    say "guest: $(basename $f) $*"
    local out rc=0
    out="$($VM exec "$n" --timeout "$to" -- "${envs}$(cat $SP/g-common.sh)
$(cat $f)" 2>&1)" || rc=$?
    printf '%s\n' "$out" | sed 's/^/    | /' | tee -a $TL
    GOUT="$out"
    return $rc
}
gs() {  # NAME TIMEOUT 'shell text' (no $ expansion issues: text comes from this file)
    local n=$1 to=$2; shift 2
    local out rc=0
    out="$($VM exec "$n" --timeout "$to" -- "$(cat $SP/g-common.sh)
$*" 2>&1)" || rc=$?
    printf '%s\n' "$out" | sed 's/^/    | /' | tee -a $TL
    GOUT="$out"; return $rc
}
loglines() { wc -l < "$1" 2>/dev/null || echo 0; }
newlines() { tail -n +"$(( $2 + 1 ))" "$1"; }   # FILE OLDCOUNT
xoff() {  # poweroff + wait
    local n=$1 i
    $VM exec "$n" --timeout 30 -- "systemd-run --quiet --on-active=1 systemctl poweroff" >/dev/null 2>&1 || true
    for i in $(seq 120); do $VM status | grep -q "^$n: running" || { cp -f ~/kirios-vm/p6/run/$n/serial.log* $LOGS/$TNAME/ 2>/dev/null; return 0; }; sleep 1; done
    $VM kill "$n" >/dev/null 2>&1 || true
}
xclean() { mkdir -p $LOGS/$TNAME; cp -f ~/kirios-vm/p6/run/$1/serial.log* $LOGS/$TNAME/ 2>/dev/null; $VM clean "$1" >/dev/null 2>&1 || true; }
verdict() { local f; f=$(grep -cE '^(\[[0-9:]+\] |    \| )FAIL:' $TL); say "XT-RESULT $TNAME: $([[ $f == 0 ]] && echo PASS || echo "FAIL ($f)")"; }
push() {  # NAME LOCALFILE GUESTPATH
    $VM exec "$1" --timeout 60 -- "mkdir -p \$(dirname $3); cat > $3 <<'KIRI_XT_EOF'
$(cat $2)
KIRI_XT_EOF
chmod 755 $3" >/dev/null
}
png_out() {  # FILE : extract PNG64 line from GOUT
    sed -n 's/^PNG64://p' <<<"$GOUT" | base64 -d > "$1" 2>/dev/null && say "screenshot: ${1#$PROJ/}"
}
# KU=<www2 repo dir>: install a newer kiri-update from that fixture repo first (test of a fix
# before the official test-key build). Leaves the VM running.
ku_install() {  # NAME
    [[ -n "${KU:-}" ]] || return 0
    gs "$1" 300 "f=\$(curl -s http://10.0.2.2:8091/$KU/ | grep -o 'kiri-update-2[^\"]*-any.pkg.tar.zst' | head -1); pacman -U --noconfirm http://10.0.2.2:8091/$KU/\$f 2>&1 | tail -2; pacman -Q kiri-update"
}
xboot_ku_offline() {  # NAME : boot online, install KU's kiri-update, power off, boot again offline (same overlay)
    local n=$1
    if [[ -z "${KU:-}" ]]; then xboot "$n" --offline; return; fi
    xboot "$n" || return 1; ku_install "$n"; xoff "$n"
    $VM boot "$n" --keep --offline 2>&1 | sed 's/^/    | /' | tee -a $TL
    local l; l="$($VM wait-boot "$n" 300 2>&1)" || { say "FAIL: no boot: $l"; return 1; }
    say "booted (offline): $l"
}
