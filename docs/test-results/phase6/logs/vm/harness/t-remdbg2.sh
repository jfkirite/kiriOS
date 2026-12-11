source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test remdbg2
N=aged-uefi-Xrdbg2
KU=kiri12
xboot $N || exit 1
ku_install $N
OUT='unit_result kiri-update-install.service | python3 -c "import json,sys; d=json.load(sys.stdin); print(d[\"code\"]); print((d.get(\"detail\") or {}).get(\"output\",\"\")[-900:])"'
gs $N 3600 "prep_mirrors rem1; set_metered no
pacman --noconfirm -U http://10.0.2.2:8091/rem1/kiri-test-a-1-1-any.pkg.tar.zst http://10.0.2.2:8091/rem1/kiri-test-b-1-1-any.pkg.tar.zst 2>&1 | tail -1
prep_mirrors rem2-nofix; for u in check download install; do systemctl start kiri-update-\$u.service; done; $OUT
prep_mirrors rem2-fix; for u in check download install; do systemctl start kiri-update-\$u.service; done; $OUT
journalctl -b -t kiri-update -o cat --no-pager | tail -30"
xoff $N; xclean $N
