source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test security; mkdir -p $LOGS/security
N=aged-uefi-Xsec
xboot $N || exit 1
gs $N 60 'prep_mirrors kiri; sess_info'
m2=$X/serve/mirror2.log; w2=$X/serve/www2.log
STATE='echo "K: fingerprint=$( (sha256sum /etc/kiri/update.conf /var/lib/kiri-update/connections.json /etc/pacman.d/mirrorlist 2>&1; ls /etc/polkit-1/rules.d/ /etc/avahi/services/ 2>&1; snapper --csvout -c root list --columns number,type 2>&1; pacman -Q linux-lts kiri-update; findmnt -no OPTIONS /; systemctl is-enabled pacoloco.service 2>&1; nmcli -t -f connection.zone connection show "$(conn)") | sha256sum | cut -c1-16)"'
SU='bus() { local u=$1 unit=$2; shift 2; as_user $u "busctl $* call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager StartUnit ss $unit replace; echo rc=\$?"; }
waitunit() { local i; for i in $(seq 600); do s=$(systemctl show -p ActiveState --value $1); [[ $s == activating || $s == active ]] || break; sleep 1; done; }'
# ---- Part 1: metered, bypassing the GUI --------------------------------------
# A plan exists first (a check on an unlimited connection), so download gets as far as the metered rule.
gs $N 600 'set_metered no; systemctl start kiri-update-check.service; echo "K: first-check=$(unit_result kiri-update-check.service | cut -c1-200)"'
gs $N 60 "set_metered yes; $STATE"
F0=$(sed -n 's/^K: fingerprint=//p' <<<"$GOUT")
a=$(loglines $m2); b=$(loglines $w2)
gs $N 900 "$SU
for u in testu student; do for unit in kiri-update-download.service kiri-update-check.service; do
  echo \"== \$u StartUnit \$unit (metered connection)\"; bus \$u \$unit; sleep 1; waitunit \$unit
  echo \"K: \$u-\$unit-result=\$(unit_result \$unit)\"
done; done"
n1=$(grep -c '"code": "metered"' <<<"$GOUT")
[[ $n1 == 4 ]] && say "PASS: 4 StartUnit calls (testu, student x check, download) accepted by polkit and refused by the helper: code metered" || say "FAIL: expected 4 helper 'metered' results, got $n1"
gs $N 900 "$SU
echo '== student StartUnit kiri-update-download@metered.service (busctl default)'; bus student kiri-update-download@metered.service
echo '== student, --allow-interactive-authorization=yes, no agent'; bus student kiri-update-download@metered.service --allow-interactive-authorization=yes
echo '== student StartUnit kiri-update-check@metered.service'; bus student kiri-update-check@metered.service --allow-interactive-authorization=yes
sleep 2; for u in kiri-update-download@metered.service kiri-update-check@metered.service; do echo \"K: \$u ran=\$(journalctl -b -u \$u -o cat --no-pager | grep -c '^{')\"; done
p=\$(hold_session student); echo \"K: polkit student download@metered start=\$(pk student \$p org.freedesktop.systemd1.manage-units kiri-update-download@metered.service start)\""
c=$(grep -c 'rc=1' <<<"$GOUT"); r=$(grep -c 'ran=0' <<<"$GOUT")
[[ $c == 3 && $r == 2 ]] && grep -q 'start=auth' <<<"$GOUT" && say "PASS: student starting @metered units: refused (interactive authentication required, no agent), polkit says auth; units never ran" || say "FAIL: @metered as student: refusals=$c notrun=$r"
na=$(newlines $m2 $a | grep -c .); nb=$(newlines $w2 $b | grep -c .)
[[ $na == 0 && $nb == 0 ]] && say "PASS: metered bypass: 0 requests in pacoloco/darkhttpd logs" || say "FAIL: metered bypass: $na+$nb requests"
# ---- Part 2: security boundary, student (not wheel), no polkit agent ------------
gs $N 900 "$SU
U=\$(conn)
for unit in kiri-update-install.service kiri-update-apps.service kiri-update-install@unprotected.service kiri-update-apps@metered.service; do
  echo \"== student StartUnit \$unit\"; bus student \$unit --allow-interactive-authorization=yes
done
sleep 2
for unit in kiri-update-install.service kiri-update-apps.service kiri-update-install@unprotected.service kiri-update-apps@metered.service; do echo \"K: \$unit ran=\$(journalctl -b -u \$unit -o cat --no-pager | grep -c '^{')\"; done
A=/usr/lib/kiri-update/kiri-update-admin
while read -r args; do
  echo \"== student pkexec kiri-update-admin \$args\"
  as_user student \"pkexec \$A \$args </dev/null; echo pkexec-rc=\\\$?\"
done <<EOL
undo 2
set download.parallel 1
set-protected install.nonadmin_can_install true
lan-cache off
lan-cache address 10.0.2.2:9130
cache-server on \$U unlimited
rank-mirrors
usb-import /run/media/student/STICK/kiriOS-updates
free-space aggressive
start-install system
start-install apps
start-unprotected
start-paid download
EOL
echo '== student pkexec set-connection-cost (allowed by design: active connection only)'
as_user student \"pkexec \$A set-connection-cost \$U metered </dev/null; echo pkexec-rc=\\\$?\"
cat /var/lib/kiri-update/connections.json 2>&1 | head -3
as_user student \"pkexec \$A set-connection-cost 11111111-2222-3333-4444-555555555555 unlimited </dev/null; echo pkexec-rc=\\\$?\"
$STATE"
nr=$(grep -c 'ran=0' <<<"$GOUT"); nb=$(grep -c 'pkexec-rc=127' <<<"$GOUT")
[[ $nr == 4 ]] && say "PASS: student: install, apps, install@unprotected, apps@metered refused by polkit, never ran" || say "FAIL: student units: only $nr of 4 did not run"
[[ $nb == 13 ]] && say "PASS: student: all 13 pkexec admin verbs refused (pkexec exit 127: not authorised, no agent)" || say "FAIL: student pkexec: $nb of 13 refused"
F1=$(sed -n 's/^K: fingerprint=//p' <<<"$GOUT" | tail -1)
# connections.json changed by the allowed set-connection-cost: compare without it next time
gs $N 120 "$SU
p=\$(hold_session student); q=\$(hold_session testu)
for a in undo set set-protected lan-cache cache-server rank-mirrors usb-import free-space start-install start-unprotected start-paid set-connection-cost; do
  echo \"K: polkit \$a student=\$(pk student \$p org.kirios.update.\$a) testu=\$(pk testu \$q org.kirios.update.\$a)\"; done
for unit in kiri-update-check.service kiri-update-download.service kiri-update-check@metered.service kiri-update-download@metered.service kiri-update-install.service kiri-update-apps.service kiri-update-install@unprotected.service kiri-update-restore.service; do
  echo \"K: polkit start \$unit student=\$(pk student \$p org.freedesktop.systemd1.manage-units \$unit start) testu=\$(pk testu \$q org.freedesktop.systemd1.manage-units \$unit start)\"; done
A=/usr/lib/kiri-update/kiri-update-admin
for args in 'undo 2' 'cache-server off 11111111-2222-3333-4444-555555555555' 'lan-cache off' 'set download.parallel 1' 'free-space downloads'; do
  echo \"== testu (wheel) pkexec \$args, no agent\"; as_user testu \"pkexec \$A \$args </dev/null; echo pkexec-rc=\\\$?\"; done"
for a in undo cache-server lan-cache set free-space; do
  grep -q "K: polkit $a student=auth testu=auth" <<<"$GOUT" && say "PASS: wheel testu: $a needs the admin password (auth), no silent yes" || say "FAIL: $a: $(grep "K: polkit $a " <<<"$GOUT")"
done
[[ $(grep -c 'pkexec-rc=127' <<<"$GOUT") == 5 ]] && say "PASS: wheel testu pkexec undo/cache-server/lan-cache/set/free-space without an agent: refused" || say "FAIL: wheel pkexec without agent not all refused"
# ---- Part 3: restore after a successful update -> refused, nothing changed ------
gs $N 3600 'set_metered no; systemctl start kiri-update-check.service; echo "K: check=$(unit_result kiri-update-check.service | cut -c1-200)"
systemctl start kiri-update-download.service; echo "K: dl=$(unit_result kiri-update-download.service | cut -c1-200)"
systemctl start kiri-update-install.service; echo "K: install=$(unit_result kiri-update-install.service | cut -c1-300)"
echo "K: journal=$(python3 -c "import json;print(json.load(open(\"/var/log/kiri-update/journal.json\")).get(\"phase\"))")"'
grep -q 'K: journal=done' <<<"$GOUT" && say "PASS: update finished (journal done)" || say "FAIL: the update did not finish"
gs $N 600 "$SU
$STATE
echo '== student StartUnit kiri-update-restore.service after a finished update'; bus student kiri-update-restore.service; sleep 2; waitunit kiri-update-restore.service
echo \"K: restore-result=\$(unit_result kiri-update-restore.service)\"
echo '== testu too'; bus testu kiri-update-restore.service; sleep 2; waitunit kiri-update-restore.service
echo \"K: restore-result2=\$(unit_result kiri-update-restore.service)\"
$STATE
echo \"K: journal=\$(python3 -c 'import json;print(json.load(open(\"/var/log/kiri-update/journal.json\")).get(\"phase\"))')\"
ls /boot/grub/kiri-recovery.cfg 2>&1; pacman -Q linux-lts"
fp=$(sed -n 's/^K: fingerprint=//p' <<<"$GOUT" | sort -u | wc -l)
[[ $(grep -c '"code": "restore-refused"' <<<"$GOUT") == 2 && $fp == 1 ]] && say "PASS: restore after a finished update: refused for student and testu, fingerprint unchanged" || say "FAIL: restore after update: $(grep restore-result <<<"$GOUT" | cut -c1-200) fingerprints=$fp"
xoff $N; xclean $N
verdict
