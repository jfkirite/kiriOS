# kiriOS TEST ONLY: shared guest helpers for the Phase 6 "other VM tests".
set -u
export LC_ALL=C
S=/var/cache/kiri-update/db
J=/var/log/kiri-update/journal.json
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; }
kv() { echo "K: $1=$2"; }
nic() { nmcli -t -f DEVICE,TYPE device 2>/dev/null | awk -F: '$2=="ethernet"{print $1; exit}'; }
conn() { nmcli -t -f UUID,DEVICE connection show --active | awk -F: -v d="$(nic)" '$2==d{print $1; exit}'; }
prep_mirrors() {   # prep_mirrors KIRI_REPO_DIR
    echo 'Server = http://10.0.2.2:9131/repo/d1/$repo/os/$arch' > /etc/pacman.d/mirrorlist
    echo "Server = http://10.0.2.2:8091/${1:-kiri}" > /etc/pacman.d/kiri-mirrorlist
    kv mirrors "$(cat /etc/pacman.d/mirrorlist /etc/pacman.d/kiri-mirrorlist | tr '\n' ' ')"
}
set_metered() {    # yes|no|unknown
    local u d; u="$(conn)"; d="$(nic)"
    nmcli connection modify "$u" connection.metered "$1" && nmcli device reapply "$d" >/dev/null
    sleep 3
    kv nm-metered "$(busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager Metered)"
}
unit_result() { journalctl -b -u "$1" -o cat --no-pager 2>/dev/null | grep '^{"' | tail -1; }
rxbytes() { cat /sys/class/net/"$(nic)"/statistics/rx_bytes; }
# A local, ACTIVE logind session on seat0 (its VT in front), class user, no
# polkit agent and no pkttyagent (no TTY): what polkit sees for a desktop user
# whose authentication agent is not running.
vt_for() { case "$1" in student) echo $(( $2 + 0 ));; *) echo $(( $2 + 1 ));; esac; }
as_user() {        # as_user USER CMD   (own session on VT 7/8, brought to the front first)
    local u="$1"; shift
    local vt; vt=$(vt_for "$u" 7)
    chvt "$vt" 2>/dev/null; sleep 0.5
    mkdir -p /run/xt; chmod 755 /run/xt; local f; f="$(mktemp /run/xt/cmd.XXXXXX)"
    printf '%s\n' "$*" > "$f"; chmod 644 "$f"
    systemd-run -q --uid="$u" -p PAMName=login -E XDG_SEAT=seat0 -E XDG_VTNR="$vt" -E XDG_SESSION_CLASS=user \
        -E XDG_SESSION_TYPE=tty -E LC_ALL=C --pipe --wait /bin/bash "$f" 2>&1
    rm -f "$f"
}
hold_session() {   # hold_session USER -> PID of a sleeping process in that user's own session (VT 5/6)
    local vt; vt=$(vt_for "$1" 5)
    chvt "$vt" 2>/dev/null; sleep 0.5
    systemctl stop "xt-hold-$1.service" 2>/dev/null
    systemd-run -q --uid="$1" -p PAMName=login -E XDG_SEAT=seat0 -E XDG_VTNR="$vt" -E XDG_SESSION_CLASS=user \
        -E XDG_SESSION_TYPE=tty --unit="xt-hold-$1" /usr/bin/sleep 3600
    sleep 1; systemctl show -p MainPID --value "xt-hold-$1.service"
}
pk() {             # pk USER PID ACTION [unit verb] -> yes | auth | no  (root asks polkit about that process; its VT in front)
    local u="$1" pid="$2" r; shift 2
    chvt "$(vt_for "$u" 5)" 2>/dev/null; sleep 0.3
    if [[ $# -ge 3 ]]; then pkcheck --action-id "$1" --process "$pid" --detail unit "$2" --detail verb "$3" >/dev/null 2>&1; r=$?
    else pkcheck --action-id "$1" --process "$pid" >/dev/null 2>&1; r=$?; fi
    case $r in 0) echo yes;; 2) echo auth;; 1) echo no;; *) echo "err$r";; esac
}
sess_info() { loginctl list-sessions --no-legend | awk '{print $1}' | while read -r s; do echo "session $s: $(loginctl show-session "$s" -p Name -p Seat -p VTNr -p Class -p Active -p Remote | tr '\n' ' ')"; done; }
