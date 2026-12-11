source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test size-disk; D=$LOGS/size-disk; mkdir -p $D
N=aged-uefi-Xsize
xboot $N || exit 1
m2=$X/serve/mirror2.log; w2=$X/serve/www2.log
PLAN='python3 -c "import json;p=json.load(open(\"/var/lib/kiri-update/plan.json\"));print(\"K: plan=\",p.get(\"count\"),p.get(\"download_bytes\"),p.get(\"installed_bytes\"))"'
gs $N 600 "mkdir -p /run/xt; prep_mirrors kiri; set_metered no; systemctl start kiri-update-check.service; echo \"K: check=\$(unit_result kiri-update-check.service | cut -c1-250)\"; $PLAN"
D1=$(sed -n 's/^K: plan= [0-9]* \([0-9]*\) .*/\1/p' <<<"$GOUT")
# pre-seed 5 packages into the cache (fetched now, before the measured download)
gs $N 600 "pacman --config /etc/pacman.conf --dbpath \$S -Sup --print-format '%s %l' 2>/dev/null | grep -v '/kiri/' | sort -n | tail -5 > /run/xt/five.txt
cat /run/xt/five.txt
s=0; while read -r sz url; do n=\${url##*/}; curl -s -o /var/cache/pacman/pkg/\$n \"\$url\" && s=\$((s+sz)); done < /run/xt/five.txt
echo \"K: seeded-bytes=\$s\"
systemctl start kiri-update-check.service; echo \"K: check2=\$(unit_result kiri-update-check.service | cut -c1-250)\"; $PLAN
pacman --config /etc/pacman.conf --dbpath \$S -Sup --print-format '%s %l' 2>/dev/null | awk '\$1>0{n=split(\$2,p,\"/\"); print \$1, p[n]}' > /run/xt/want.txt
echo \"K: want-lines=\$(wc -l < /run/xt/want.txt)\"; awk '{print \"W: \" \$0}' /run/xt/want.txt"
SEED=$(sed -n 's/^K: seeded-bytes=//p' <<<"$GOUT"); D2=$(sed -n 's/^K: plan= [0-9]* \([0-9]*\) .*/\1/p' <<<"$GOUT")
sed -n 's/^    | W: //p' $TL | tail -n +1 > /dev/null; grep '^W: ' <<<"$GOUT" | cut -c4- > $D/want.txt
say "download_bytes before seeding D1=$D1, 5 seeded files=$SEED B, after seeding D2=$D2, D1-D2=$(( D1 - D2 ))"
[[ $(( D1 - D2 )) == "$SEED" && $SEED -gt 0 ]] && say "PASS: pre-seeding 5 packages reduced download_bytes by exactly their sizes" || say "FAIL: D1-D2 != seeded bytes"
a=$(stat -c %s $m2); b=$(stat -c %s $w2)
gs $N 3600 'systemctl start kiri-update-download.service; echo "K: dl=$(unit_result kiri-update-download.service | cut -c1-300)"'
tail -c +$((a+1)) $m2 > $D/mirror2-download.log; tail -c +$((b+1)) $w2 > $D/www2-download.log
out=$(python3 $SP/served.py $D/mirror2-download.log $D/www2-download.log $D/want.txt); echo "$out" | sed 's/^/    | /' | tee -a $TL
SB=$(sed -n 's/.*served-bytes=\([0-9]*\).*/\1/p' <<<"$out")
DB=$(sed -n 's/.*"system_bytes": \([0-9]*\).*/\1/p' <<<"$GOUT")
say "plan download_bytes D2=$D2, helper system_bytes=$DB, package bytes served=$SB"
[[ "$SB" == "$D2" ]] && grep -q 'twice=\[\]' <<<"$out" && grep -q "not-served=\[\] not-wanted=\[\]" <<<"$out" && say "PASS: download_bytes equals the package bytes served (each file once)" || say "FAIL: served $SB != planned $D2"
# ---- Disk: free space between the real growth and the rule's requirement -----------
gs $N 600 'python3 - <<"P"
import json, sys
sys.path.insert(0, "/usr/lib/kiri-update")
from kiri_update import plan as pm, disk
p = json.load(open("/var/lib/kiri-update/plan.json"))
need = pm.disk_required(p.get("download_bytes", 0), p.get("installed_bytes", 0), p.get("kernel_in_plan"))
free = disk.free_bytes("/")
fill = free - (need - 2 * 1024**3)
print("K: free=%d need=%d fill=%d" % (free, need, fill))
open("/run/xt/fill", "w").write(str(fill))
P
fallocate -l "$(cat /run/xt/fill)" /home/xt-fill && sync
echo "K: free-after-fill=$(python3 -c "import sys; sys.path.insert(0,\"/usr/lib/kiri-update\"); from kiri_update import disk; print(disk.free_bytes(\"/\"))")"
echo "K: before=$( (snapper --csvout -c root list; pacman -Q; cat /var/log/kiri-update/journal.json 2>/dev/null; ls /boot/grub) | sha256sum | cut -c1-16)"
systemctl start kiri-update-install.service; echo "K: install-rc=$?"; echo "K: install=$(unit_result kiri-update-install.service | cut -c1-300)"
echo "K: after=$( (snapper --csvout -c root list; pacman -Q; cat /var/log/kiri-update/journal.json 2>/dev/null; ls /boot/grub) | sha256sum | cut -c1-16)"'
FREE=$(sed -n 's/^K: free-after-fill=//p' <<<"$GOUT")
grep -q '"code": "disk"' <<<"$GOUT" && [[ $(sed -n 's/^K: before=//p' <<<"$GOUT") == $(sed -n 's/^K: after=//p' <<<"$GOUT") ]] && say "PASS: install refused (code disk) before any change: snapshots, packages, journal, /boot/grub unchanged" || say "FAIL: disk refusal"
gs $N 3600 'rm -f /home/xt-fill; sync; btrfs filesystem sync /; sleep 2
f0=$(python3 -c "import sys; sys.path.insert(0,\"/usr/lib/kiri-update\"); from kiri_update import disk; print(disk.free_bytes(\"/\"))")
systemctl start kiri-update-install.service; echo "K: install2=$(unit_result kiri-update-install.service | cut -c1-200)"; btrfs filesystem sync /
f1=$(python3 -c "import sys; sys.path.insert(0,\"/usr/lib/kiri-update\"); from kiri_update import disk; print(disk.free_bytes(\"/\"))")
echo "K: used-by-install=$((f0 - f1))"'
USED=$(sed -n 's/^K: used-by-install=//p' <<<"$GOUT")
say "space the real install took (pre snapshot kept): $USED B; free space at the refusal: $FREE B"
[[ -n "$USED" && -n "$FREE" && $USED -lt $FREE ]] && grep -q '"code": "ok"' <<<"$GOUT" && say "PASS: the update itself would have fitted (it used $USED B < $FREE B free): the rule refused because the full installed size did not fit" || say "NOTE: real growth $USED vs free $FREE"
xoff $N; xclean $N
verdict
