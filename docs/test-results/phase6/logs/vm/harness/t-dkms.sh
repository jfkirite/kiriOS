source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test dkms-failure; mkdir -p $LOGS/dkms-failure
N=aged-uefi-Xdkms
xboot $N || exit 1
ku_install $N
gs $N 600 'prep_mirrors kiri; set_metered no
# TEST ONLY: a DKMS module whose build always fails (stands in for a driver that does not build for the new kernel)
mkdir -p /usr/src/kiritestfail-1.0
cat > /usr/src/kiritestfail-1.0/dkms.conf <<"C"
PACKAGE_NAME="kiritestfail"
PACKAGE_VERSION="1.0"
BUILT_MODULE_NAME[0]="kiritestfail"
DEST_MODULE_LOCATION[0]="/extra"
MAKE[0]="echo kiri test: this module never builds; false"
AUTOINSTALL="yes"
C
dkms add kiritestfail/1.0 2>&1 | tail -1; dkms status 2>&1
pacman -Q linux-lts; uname -r'
gs $N 3600 'for u in check download install; do systemctl start kiri-update-$u.service; echo "K: $u=$(unit_result kiri-update-$u.service | cut -c1-400)"; done
echo "K: journal=$(python3 -c "import json;j=json.load(open(\"/var/log/kiri-update/journal.json\"));print(j.get(\"phase\"), [r.get(\"code\") for r in j.get(\"reasons\") or []])")"
ls -la /boot/grub/kiri-recovery.cfg; dkms status 2>&1; pacman -Q linux-lts'
grep -q "K: journal=failed-checks \['dkms'\]" <<<"$GOUT" && grep -q 'kiri-recovery.cfg' <<<"$GOUT" && say "PASS: DKMS build failure -> journal failed-checks (dkms), recovery entry kept" || say "FAIL: $(grep 'K: journal' <<<"$GOUT")"
# the window's page for this state
push $N $SP/g-guishot.py /run/xt/guishot.py
gs $N 120 'as_user testu "python3 /run/xt/guishot.py none"'
png_out $LOGS/dkms-failure/gui-failed-checks.png
grep -q 'page-after=page-failed-checks' <<<"$GOUT" && say "PASS: the window shows 'did not finish properly' (page failed-checks): $(sed -n 's/^K: texts=//p' <<<"$GOUT" | cut -c1-160)" || say "FAIL: window page $(grep page-after <<<"$GOUT")"
# Put it back (the window starts kiri-update-restore.service), then restart
gs $N 1800 'systemctl start kiri-update-restore.service; echo "K: restore=$(unit_result kiri-update-restore.service | cut -c1-300)"'
grep -q '"code": "ok"' <<<"$GOUT" && say "PASS: Put it back: restore unit ok" || say "FAIL: restore"
xoff $N
$VM boot $N --keep 2>&1 | sed 's/^/    | /' | tee -a $TL
l=$($VM wait-boot $N 300 2>&1) && say "booted: $l" || say "FAIL: no boot after Put it back"
grep -q 'subvol=@ ' <<<"$l" && grep -q '6.18.63-2-lts' <<<"$l" && say "PASS: old system back: subvol=@, linux 6.18.63-2-lts" || say "FAIL: after Put it back: $l"
gs $N 300 'pacman -Q linux-lts glibc mesa; pacman -Dk 2>&1 | tail -1; echo "K: failed=$(systemctl --failed --no-legend | wc -l)"; ls /boot/grub/kiri-recovery.cfg 2>&1
echo "K: journal=$(python3 -c "import json;j=json.load(open(\"/var/log/kiri-update/journal.json\"));print(j.get(\"phase\"))")"'
grep -q 'linux-lts 6.18.63-2' <<<"$GOUT" && grep -q 'K: failed=0' <<<"$GOUT" && grep -q 'No such file' <<<"$GOUT" && say "PASS: old versions, no failed units, no recovery file" || say "FAIL: state after Put it back"
xoff $N; xclean $N
verdict
