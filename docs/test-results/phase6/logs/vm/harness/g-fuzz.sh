# pkexec input fuzzing. A TEST-ONLY polkit rule lets testu run every
# org.kirios.update.* action without a password, so every argument reaches
# kiri-update-admin's own validation (what an authorised admin could type).
cat > /etc/polkit-1/rules.d/00-kiri-xt-test.rules <<'R'
// TEST ONLY (Phase 6 VM test pkexec fuzzing): never on a real system.
polkit.addRule(function (action, subject) {
    if (action.id.indexOf("org.kirios.update.") == 0 && subject.user == "testu") return polkit.Result.YES;
});
R
sleep 2
U=$(conn); mkdir -p /run/xt; chmod 755 /run/xt
pre=$(snapper -c root create -t pre -p -d "xt fuzz pre"); post=$(snapper -c root create -t post --pre-number "$pre" -p -d "xt fuzz post")
echo "K: test snapshots pre=$pre post=$post"
mkdir -p /run/media/testu/STICK/kiriOS-updates /run/media/student/STICK/kiriOS-updates /tmp/xtstick/kiriOS-updates
ln -sfn /tmp/xtstick /run/media/testu/LINK
mkdir -p /run/media/testu/REAL; ln -sfn /tmp/xtstick/kiriOS-updates /run/media/testu/REAL/kiriOS-updates
chown -R testu: /run/media/testu; chown -R student: /run/media/student
fp() { (sha256sum /etc/kiri/update.conf /etc/pacman.d/mirrorlist 2>&1; cat /var/lib/kiri-update/connections.json 2>/dev/null; ls /etc/polkit-1/rules.d /etc/avahi/services; snapper --csvout -c root list --columns number,type; findmnt -no OPTIONS /; pacman -Q kiri-update; systemctl list-units --no-legend 'kiri-update-*' --all | awk '{print $1,$3}'; nmcli -t -f connection.zone connection show "$U"; ls /var/cache/pacman/pkg | wc -l) | sha256sum | cut -c1-16; }
F0=$(fp); echo "K: fingerprint-before=$F0"
NL=$'\n'
run() {   # expected-substring args...
    local want="$1"; shift
    printf '%s\0' "$@" > /run/xt/args; chmod 644 /run/xt/args
    out=$(as_user testu 'mapfile -d "" -t a < /run/xt/args; pkexec /usr/lib/kiri-update/kiri-update-admin "${a[@]}" </dev/null 2>&1; echo "rc=$?"')
    rc=$(sed -n 's/^rc=//p' <<<"$out" | tail -1); js=$(grep '^{' <<<"$out" | tail -1)
    code=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("code"))' "$js" 2>/dev/null)
    local shown; shown=$(printf '%q ' "$@")
    if [[ "$want" == polkit && "$rc" == 127 && -z "$js" ]]; then echo "PASS: refused by polkit (no kiriOS action for this argv[1], pkexec's own action needs the admin password): ${shown}-> rc=127"
    elif [[ "$rc" != 0 && "$code" =~ $want ]]; then echo "PASS: refused: ${shown}-> rc=$rc code=$code $(cut -c1-160 <<<"$js")"
    else echo "FAIL: not refused as expected ($want): ${shown}-> rc=$rc $(tr '\n' ' ' <<<"$out" | cut -c1-300)"; fi
}
# --- usb-import paths
run 'invalid' usb-import /tmp/xtstick/kiriOS-updates
run 'invalid' usb-import /run/media/student/STICK/kiriOS-updates
run 'invalid' usb-import /run/media/testu/LINK/kiriOS-updates
run 'invalid' usb-import /run/media/testu/REAL/kiriOS-updates
run 'invalid' usb-import /run/media/testu/STICK/../STICK/kiriOS-updates
run 'invalid' usb-import /run/media/testu/./STICK/kiriOS-updates
run 'invalid' usb-import /run/media/testu
run 'invalid' usb-import run/media/testu/STICK/kiriOS-updates
run 'invalid|usb' usb-import /run/media/testu/STICK/kiriOS-updates
run 'usage' usb-import
run 'usage' usb-import /run/media/testu/STICK/kiriOS-updates extra
# --- undo
run 'invalid' undo abc
run 'invalid' undo -1
run 'invalid' undo 0
run 'invalid' undo 1e3
run 'invalid' undo " 2"
run 'invalid' undo "2${NL}"
run 'invalid' undo 1234567
run 'refused|invalid|missing|not' undo 99999
run 'refused|invalid|not' undo "$post"
run 'usage' undo
run 'usage' undo 2 3
# --- set / set-protected
run 'invalid' set foo bar
run 'invalid' set news.feed https://evil.example/feed
run 'invalid' set install.nonadmin_can_install true
run 'invalid' set download.parallel 99
run 'invalid' set download.parallel 0
run 'invalid' set download.parallel "3${NL}XferCommand = /bin/sh"
run 'invalid' set install.battery_min_percent 10
run 'invalid' set lan.mode sometimes
run 'invalid' set lan.address "host${NL}XferCommand=/bin/sh -c id"
run 'invalid' set lan.address "h:0"
run 'invalid' set lan.address "1.2.3.4:99999"
run 'invalid' set lan.pinned "x;rm"
run 'invalid' set check.schedule hourly
run 'invalid' set-protected news.feed http://archlinux.org/feeds/news/
run 'invalid' set-protected news.feed "https://a.b/x${NL}y"
run 'invalid' set-protected download.parallel 2
run 'invalid' set-protected install.nonadmin_can_install maybe
# --- lan-cache / cache-server
run 'invalid' lan-cache sometimes
run 'invalid' lan-cache address "host${NL}"
run 'invalid' lan-cache address "h:0"
run 'invalid' lan-cache address "1.2.3.4:99999"
run 'invalid' lan-cache address -oProxy
run 'invalid' lan-cache address "a..b"
run 'usage|invalid' lan-cache address
run 'invalid' cache-server on not-a-uuid
run 'invalid' cache-server maybe "$U"
run 'invalid' cache-server on "$U" free
run 'invalid' cache-server on "$U${NL}"
# --- others
run 'invalid' free-space everything
run 'usage|invalid' free-space
run 'invalid|usage' start-paid foo
run 'invalid|usage' start-install everything
run 'invalid|usage' start-unprotected now
run 'invalid|refused|not-active' set-connection-cost 11111111-2222-3333-4444-555555555555 unlimited
run 'invalid' set-connection-cost "$U" free
run 'usage' rank-mirrors now
run polkit bogus-verb
run polkit ""
F1=$(fp); echo "K: fingerprint-after=$F1"
[[ "$F0" == "$F1" ]] && echo "PASS: nothing changed (config, connections, rules, snapshots, units, zone, cache)" || echo "FAIL: something changed"
rm -f /etc/polkit-1/rules.d/00-kiri-xt-test.rules
