source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test metered; mkdir -p $LOGS/metered
N=aged-uefi-Xmet
xboot $N || exit 1
push $N $SP/g-guishot.py /run/xt/guishot.py
gs $N 60 'prep_mirrors kiri; chmod 755 /run/xt'
m2=$X/serve/mirror2.log; w2=$X/serve/www2.log
window() {  # LABEL GUESTCMD zero|some
  local a b
  a=$(loglines $m2); b=$(loglines $w2)
  gs $N 900 "r0=\$(rxbytes); $2
sleep 5; echo \"K: guest-rx-delta=\$(( \$(rxbytes) - r0 )) bytes\""
  local na nb; na=$(newlines $m2 $a | grep -c . ); nb=$(newlines $w2 $b | grep -c .)
  say "$1: new pacoloco(mirror2) log lines=$na, darkhttpd(www2) log lines=$nb"
  newlines $m2 $a | head -4 | sed 's/^/    m2| /' | tee -a $TL; newlines $w2 $b | head -4 | sed 's/^/    w2| /' | tee -a $TL
  if [[ $3 == zero ]]; then
    [[ $na == 0 && $nb == 0 ]] && say "PASS: $1: 0 requests to the update sources" || say "FAIL: $1: $na+$nb requests"
  else
    [[ $na -gt 0 ]] && say "PASS: $1: a check happened ($na mirror requests)" || say "FAIL: $1: no requests"
  fi
}
AUTO='systemctl start kiri-update-autocheck.service
echo "K: autocheck=$(systemctl show -p Result -p ExecMainStatus -p ConditionResult kiri-update-autocheck.service | tr "\n" " ")"
journalctl -b -u kiri-update-autocheck.service -o cat --no-pager | tail -3
echo "K: last_check=$(python3 -c "import json;print(json.load(open(\"/var/lib/kiri-update/state.json\")).get(\"last_check\"))" 2>&1)"'
PLAIN='systemctl start kiri-update-check.service; echo "K: check-rc=$?"; echo "K: check-result=$(unit_result kiri-update-check.service)"
systemctl start kiri-update-download.service; echo "K: download-rc=$?"; echo "K: download-result=$(unit_result kiri-update-download.service)"'
GUI='as_user testu "python3 /run/xt/guishot.py check"'
for M in yes unknown; do
  gs $N 60 "set_metered $M; echo \"K: cost=\$(python3 -c 'import sys; sys.path.insert(0,\"/usr/lib/kiri-update\"); from kiri_update import net; print(net.snapshot())')\""
  window "metered=$M: timer's service (kiri-update-autocheck)" "$AUTO" zero
  grep -q 'ConditionResult=no' <<<"$GOUT" && say "PASS: metered=$M: autocheck ExecCondition skipped the check" || say "FAIL: metered=$M: autocheck not skipped"
  window "metered=$M: plain check + download units" "$PLAIN" zero
  grep -q '"code": "metered"' <<<"$GOUT" && say "PASS: metered=$M: helper exit code metered" || say "FAIL: metered=$M: helper did not refuse with metered"
  window "metered=$M: Updates window, Check for updates pressed (as testu)" "$GUI" zero
  png_out $LOGS/metered/gui-metered-$M.png
  pg=$(sed -n "s/^K: page-after=page-//p" <<<"$GOUT")
  case "$M:$pg" in yes:metered-check|unknown:ask-connection|unknown:metered-check) say "PASS: metered=$M: window shows page '$pg' (the metered box), nothing started";;
    *) say "FAIL: metered=$M: window page '$pg'";; esac
done
gs $N 60 'set_metered no; rm -f /var/lib/kiri-update/state.json.xt; ls -la /var/lib/kiri-update/'
window "metered=no: timer's service (kiri-update-autocheck)" "$AUTO" some
grep -q 'ConditionResult=yes' <<<"$GOUT" && grep -q 'Result=success' <<<"$GOUT" && say "PASS: metered=no: autocheck ran and succeeded" || say "FAIL: metered=no: autocheck did not run"
gs $N 60 'python3 -c "import json;p=json.load(open(\"/var/lib/kiri-update/plan.json\"));print(\"K: plan count\",p.get(\"count\"),\"download_bytes\",p.get(\"download_bytes\"))"'
DL='systemctl start kiri-update-download.service; echo "K: download-result=$(unit_result kiri-update-download.service)"'
gs $N 60 'set_metered yes'
window "metered=yes with a plan: plain download unit" "$DL" zero
grep -q '"verb": "download"' <<<"$GOUT" && grep -q '"code": "metered"' <<<"$GOUT" && say "PASS: download with a plan on a metered connection: helper exit metered" || say "FAIL: download not refused with metered"
xoff $N; xclean $N
verdict
