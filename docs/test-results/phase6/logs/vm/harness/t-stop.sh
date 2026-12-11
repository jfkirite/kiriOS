source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test download-stop${KU:+-$KU}; D=$LOGS/download-stop${KU:+-$KU}; mkdir -p $D
N=aged-uefi-Xstop
xboot $N || exit 1
ku_install $N
THR='thr() { local dev; dev=$(nic); tc qdisc del dev $dev ingress 2>/dev/null; [[ $1 == off ]] && return; tc qdisc add dev $dev handle ffff: ingress; tc filter add dev $dev parent ffff: protocol ip u32 match u32 0 0 police rate ${1}mbit burst 8m drop flowid :1; }
rem() { pacman --config /etc/pacman.conf --dbpath $S -Sup --print-format "%s" 2>/dev/null | awk "{s+=\$1} END{print s+0}"; }
parts() { find /var/cache/pacman/pkg -name "*.part" -printf "%s %p\n"; }'
gs $N 600 "prep_mirrors kiri; set_metered no; systemctl start kiri-update-check.service; echo \"K: check=\$(unit_result kiri-update-check.service | cut -c1-200)\"; echo \"K: KillSignal=\$(systemctl show -p KillSignal -p KillMode --value kiri-update-download.service | tr '\n' ' ')\""
gs $N 300 "$THR
thr 40; echo \"K: remaining-before=\$(rem)\"
systemctl start --no-block kiri-update-download.service; sleep 40
ps -eo pid,ppid,user,cmd | grep -E '[p]acman' | sed 's/^/P: /'
t0=\$(date +%s.%N); systemctl stop kiri-update-download.service; t1=\$(date +%s.%N)
echo \"K: stop-secs=\$(python3 -c \"print(round(\$t1-\$t0,1))\")\"
sleep 1; echo \"K: pacman-left=\$(pgrep -c pacman)\"
echo \"K: result=\$(unit_result kiri-update-download.service | cut -c1-300)\"
journalctl -b -u kiri-update-download.service -o cat --no-pager | grep -iE 'interrupt|signal|stopp' | tail -5 | sed 's/^/J: /'
ls -la \$S/db.lck /var/lib/pacman/db.lck 2>&1 | sed 's/^/L: /'
echo \"K: download-dirs=\$(find /var/cache/pacman/pkg -maxdepth 1 -name 'download-*' | wc -l)\"
parts | sed 's/^/PART: /'
echo \"K: part-bytes=\$(parts | awk '{s+=\$1} END{print s+0}')\"
echo \"K: part-files-root=\$(find /var/cache/pacman/pkg -maxdepth 1 -name '*.part' | wc -l)\"
echo \"K: remaining-after-stop0=\$(rem)\"
# direct evidence of the resume: pacman -Sw --debug for the package of the largest .part
f=\$(parts | sort -n | tail -1 | awk '{print \$2}'); f=\${f##*/}; f=\${f%.part}
rn=\$(pacman --config /run/kiri-update/pacman.conf --dbpath \$S -Sup --print-format '%r/%n %f' 2>/dev/null | awk -v f=\"\$f\" '\$2==f{print \$1}')
echo \"K: resume-probe=\$f \$rn\"
[[ -n \$rn ]] && pacman --config /run/kiri-update/pacman.conf --dbpath \$S --gpgdir \$S/gnupg --logfile /dev/null -Sw --noconfirm --nodeps --nodeps --debug \$rn 2>&1 | grep -iE 'continu|resum|range|response code' | head -5 | sed 's/^/R: /'
echo \"K: part-bytes2=\$(parts | awk '{s+=\$1} END{print s+0}')\"
echo \"K: remaining-after-stop=\$(rem)\""
grep -q 'R: .*\(continuation\|206\)' <<<"$GOUT" && say "PASS: pacman resumes a kept .part with an HTTP Range request: $(grep -m1 '^R: .*continuation' <<<"$GOUT" | cut -c4-160)" || say "FAIL: no resume seen for $(grep 'K: resume-probe' <<<"$GOUT")"
grep -q 'No such file' <<<"$GOUT" && ! grep -q '^    | L: -' <<<"$GOUT" && say "PASS: no db.lck left (staging and real)" || say "FAIL: lock files: $(grep 'L: ' <<<"$GOUT")"
[[ $(sed -n 's/^    | K: pacman-left=//p' $TL | tail -1) == 0 ]] && say "PASS: pacman (parent and alpm download child) gone after Stop" || say "FAIL: pacman processes left"
grep -q '"code": "stopped"' <<<"$GOUT" && say "PASS: helper result 'stopped'" || say "FAIL: helper result not stopped"
PB=$(sed -n 's/^K: part-bytes2=//p' <<<"$GOUT"); PF=$(sed -n 's/^K: part-files-root=//p' <<<"$GOUT"); RA=$(sed -n 's/^K: remaining-after-stop=//p' <<<"$GOUT")
[[ $PF -ge 1 && $(sed -n 's/^K: download-dirs=//p' <<<"$GOUT") == 0 ]] && say "PASS: $PF .part file(s) ($PB B) in the cachedir root, no download-* dir" || say "FAIL: .part files root=$PF"
# resume: only the missing bytes
gs $N 3600 "$THR
thr off; r0=\$(rxbytes)
systemctl start kiri-update-download.service; echo \"K: dl2=\$(unit_result kiri-update-download.service | cut -c1-300)\"
echo \"K: rx-delta=\$(( \$(rxbytes) - r0 ))\"; echo \"K: remaining-end=\$(rem)\"; echo \"K: parts-end=\$(parts | wc -l)\""
RX=$(sed -n 's/^K: rx-delta=//p' <<<"$GOUT")
say "after Stop: still to fetch by -Sup (counts whole files) $RA B, of which $PB B already in .part files; resumed download received $RX B on the NIC (incl. TCP/HTTP overhead)"
[[ -n "$RX" && $RX -le $(( (RA - PB) * 105 / 100 )) && $RX -ge $(( RA - PB - 1024*1024 )) ]] && say "PASS: resume fetched only the missing bytes (Range): $RX B on the NIC = ($RA - $PB) + $(( (RX - RA + PB) * 1000 / (RA - PB) ))‰ (Ethernet/IP/TCP/HTTP framing)" || say "FAIL: resume received $RX, expected about $((RA-PB))"
grep -q 'remaining-end=0' <<<"$GOUT" && say "PASS: download complete after resume" || say "FAIL: download not complete"
# ---- connection becomes metered during a download -> stopped within 10 s ----------
gs $N 600 "$THR
rm -f /var/cache/pacman/pkg/linux-firmware-*.pkg.tar.zst; echo \"K: remaining=\$(rem)\"
thr 20; systemctl start --no-block kiri-update-download.service; sleep 15
t0=\$(date +%s.%N); u=\$(conn); nmcli connection modify \$u connection.metered yes; nmcli device reapply \$(nic) >/dev/null
for i in \$(seq 300); do systemctl is-active kiri-update-download.service | grep -qx 'active\|activating\|deactivating' || break; sleep 0.1; done
t1=\$(date +%s.%N); echo \"K: stopped-after=\$(python3 -c \"print(round(\$t1-\$t0,1))\")\"
echo \"K: result=\$(unit_result kiri-update-download.service | cut -c1-300)\"
journalctl -b -u kiri-update-download.service -o cat --no-pager | tail -10 | sed \"s/^/J: /\"
ls \$S/db.lck 2>&1 | sed 's/^/L: /'; thr off"
SA=$(sed -n 's/^K: stopped-after=//p' <<<"$GOUT")
python3 -c "import sys; sys.exit(0 if float('$SA') <= 10 else 1)" && grep -q 'paused-connection-changed\|"code": "metered"' <<<"$GOUT" && grep -q 'No such file' <<<"$GOUT" && say "PASS: connection turned metered: download stopped after ${SA}s, no \$S/db.lck" || say "FAIL: connection change: stopped after $SA s"
xoff $N; xclean $N
verdict
