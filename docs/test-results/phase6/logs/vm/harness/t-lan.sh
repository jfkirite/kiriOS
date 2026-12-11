source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test lan-cache${KU:+-$KU}; D=$LOGS/lan-cache${KU:+-$KU}; mkdir -p $D
XS=$SP/xserve.sh
N=aged-uefi-Xlan
xboot $N || exit 1
ku_install $N
m2=$X/serve/mirror2.log; ln=$X/serve/lan.log; rg=$X/serve/rogue.log
bash $XS lan-start | tee -a $TL; sleep 2
CONF='sed -i "s/^mode = .*/mode = address/; s/^address =.*/address = 10.0.2.2:9130/" /etc/kiri/update.conf; grep -A3 "^\[lan\]" /etc/kiri/update.conf'
gs $N 600 "prep_mirrors kiri; set_metered no; $CONF
systemctl start kiri-update-check.service; echo \"K: check=\$(unit_result kiri-update-check.service | cut -c1-200)\"
grep -n 'CacheServer\|ParallelDownloads' /run/kiri-update/pacman.conf"
grep -q 'CacheServer = http://10.0.2.2:9130/repo/archlinux' <<<"$GOUT" && say "PASS: G has CacheServer lines for the office cache 10.0.2.2:9130" || say "FAIL: no CacheServer in G"
# ---- stop the office cache in the middle of a download ---------------------------------
a=$(loglines $ln); b=$(loglines $m2)
gs $N 60 'thr() { local dev; dev=$(nic); tc qdisc del dev $dev ingress 2>/dev/null; [[ $1 == off ]] && return; tc qdisc add dev $dev handle ffff: ingress; tc filter add dev $dev parent ffff: protocol ip u32 match u32 0 0 police rate ${1}mbit burst 8m drop flowid :1; }
thr 200; systemctl start --no-block kiri-update-download.service; echo started'
for i in $(seq 600); do n=$(newlines $ln $a | grep -c 'serving cached file\|downloading'); [[ $n -ge 120 ]] && break; sleep 1; done
gs $N 30 'echo "K: active-at-cache-stop=$(systemctl is-active kiri-update-download.service)"'
bash $XS lan-stop | tee -a $TL; say "office cache stopped after it had served $n package files"
gs $N 3600 'for i in $(seq 3600); do systemctl is-active kiri-update-download.service | grep -Eqx "active|activating|deactivating" || break; sleep 1; done
echo "K: dl=$(unit_result kiri-update-download.service | cut -c1-300)"
systemctl status --no-pager kiri-update-download.service 2>&1 | sed -n "1,4p" | sed "s/^/ST: /"; journalctl -b -u kiri-update-download.service -o cat --no-pager | tail -25 | sed "s/^/J: /"
echo "K: remaining=$(pacman --config /etc/pacman.conf --dbpath $S -Sup --print-format "%s" 2>/dev/null | awk "{s+=\$1} END{print s+0}")"'
nl=$(newlines $ln $a | grep -c 'serving cached file\|downloading'); nm=$(newlines $m2 $b | grep -c 'serving cached file\|downloading')
newlines $ln $a > $D/lan-part1.log; newlines $m2 $b > $D/mirror2-part1.log
say "package requests: office cache $nl, mirror $nm"
grep -q '"code": "ok"' <<<"$GOUT" && grep -q 'K: remaining=0' <<<"$GOUT" && [[ $nm -gt 0 && $nl -gt 0 ]] && say "PASS: office cache stopped mid-download: the rest came from the mirror, download complete" || say "FAIL: cache stop: $(grep 'K: dl' <<<"$GOUT")"
# ---- rogue cache: right size, corrupted bytes -------------------------------------------
bash $XS rogue-start | tee -a $TL; sleep 2
a=$(loglines $rg); b=$(loglines $m2)
gs $N 3600 'rm -f /var/cache/pacman/pkg/*.pkg.tar.zst*; echo "K: cache-emptied=$(ls /var/cache/pacman/pkg | wc -l)"
systemctl start kiri-update-check.service; grep -c CacheServer /run/kiri-update/pacman.conf | sed "s/^/K: cacheserver-lines-at-check=/"
systemctl start kiri-update-download.service; echo "K: dl=$(unit_result kiri-update-download.service | cut -c1-400)"
echo "K: remaining=$(pacman --config /etc/pacman.conf --dbpath $S -Sup --print-format "%s" 2>/dev/null | awk "{s+=\$1} END{print s+0}")"
python3 -c "import json; s=json.load(open(\"/var/lib/kiri-update/state.json\")); print(\"K: lan_bad_date=%s\" % s.get(\"lan_bad_date\"))"
journalctl -b -t kiri-update --no-pager -o cat | grep -i "office cache\|damaged\|cache gave" | tail -3
pacman -Qkk >/dev/null 2>&1; true'
newlines $rg $a > $D/rogue.log; newlines $m2 $b > $D/mirror2-rogue.log
nr=$(grep -c 'corrupted=True' $D/rogue.log); nm=$(grep -c 'serving cached file\|downloading' $D/mirror2-rogue.log)
say "rogue cache served $nr corrupted package files; mirror served $nm package files afterwards"
grep -q '"code": "ok"' <<<"$GOUT" && grep -q 'K: remaining=0' <<<"$GOUT" && grep -q "K: lan_bad_date=$(date +%F)\|K: lan_bad_date=20" <<<"$GOUT" && [[ $nr -gt 0 && $nm -gt 0 ]] && say "PASS: rogue cache: damaged files re-fetched from the mirror, download complete, cache marked bad for today" || say "FAIL: rogue cache: $(grep -E 'K: (dl|remaining|lan_bad)' <<<"$GOUT" | tr '\n' ' ' | cut -c1-400)"
a=$(loglines $rg)
gs $N 600 'systemctl start kiri-update-check.service; echo "K: cacheserver-lines=$(grep -c CacheServer /run/kiri-update/pacman.conf)"
push=1; python3 -c "import json; print(\"K: status-lan=%s\" % json.load(open(\"/var/lib/kiri-update/status.json\")).get(\"lan\"))" 2>/dev/null'
[[ $(newlines $rg $a | grep -c .) == 0 ]] && grep -q 'K: cacheserver-lines=0' <<<"$GOUT" && say "PASS: same day: the bad cache is skipped (no CacheServer in G, no requests to it)" || say "FAIL: bad cache used again the same day"
push $N $SP/g-guishot.py /run/xt/guishot.py
gs $N 120 'as_user testu "python3 /run/xt/guishot.py page:lan"'
png_out $D/gui-lan-settings.png
say "lan page texts: $(sed -n 's/^K: texts=//p' <<<"$GOUT" | cut -c1-400)"
bash $XS rogue-stop | tee -a $TL
xoff $N; xclean $N
verdict
