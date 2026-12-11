source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test remedy-unowned${KU:+-$KU}
N=aged-uefi-Xrem
xboot $N || exit 1
ku_install $N
PLAN='python3 - <<"P"
import json
p = json.load(open("/var/lib/kiri-update/plan.json")); h = p.get("hold") or {}
print("K: plan count=%s held=%s reasons=%s remedies=%s blocked=%s conflict_check=%s" % (p.get("count"), h.get("held"), [r.get("code") for r in h.get("reasons", [])], h.get("remedies"), p.get("blocked"), p.get("conflict_check")))
P'
FP='echo "K: fp=$( (pacman -Q | grep -v -- "-keyring "; snapper --csvout -c root list --columns number,type; ls /boot/grub) | sha256sum | cut -c1-16)"'
gs $N 600 "prep_mirrors rem1; set_metered no
pacman --noconfirm -U http://10.0.2.2:8091/rem1/kiri-test-b-1-1-any.pkg.tar.zst 2>&1 | tail -1
# the usual Arch case: a file that NO package owns (left by a script) and that the new version now ships
mkdir -p /usr/share/kiri-test; echo 'made by hand, owned by no package' > /usr/share/kiri-test/conflict.txt
pacman -Qo /usr/share/kiri-test/conflict.txt 2>&1; rm -rf /var/lib/pacman/sync
prep_mirrors rem2-nofix; systemctl start kiri-update-check.service; echo \"K: check=\$(unit_result kiri-update-check.service | cut -c1-250)\"; $PLAN"
say "NOTE: check: $(grep 'K: plan' <<<"$GOUT" | cut -c4-) -- a FILE conflict is not seen by the prepare-only check (libalpm checks files only at commit); design 4.2 accepts that it is found at install with nothing changed"
gs $N 3600 "$FP
systemctl start kiri-update-download.service; echo \"K: dl=\$(unit_result kiri-update-download.service | cut -c1-200)\"
systemctl start kiri-update-install.service; echo \"K: install=\$(unit_result kiri-update-install.service | cut -c1-250)\"
unit_result kiri-update-install.service | python3 -c 'import json,sys; d=json.load(sys.stdin); x=d.get(\"detail\") or {}; print(\"K: inst2 code=%s changed=%s keyrings_updated=%s\" % (d[\"code\"], x.get(\"changed\"), x.get(\"keyrings_updated\")))'
$FP; pacman -Q kiri-test-b; ls /boot/grub/kiri-recovery.cfg 2>&1; echo \"K: journal=\$(python3 -c 'import json;print(json.load(open(\"/var/log/kiri-update/journal.json\")).get(\"phase\"))')\"; pacman -Q archlinux-keyring"
fps=$(grep -c "K: fp=" <<<"$GOUT"); u=$(sed -n 's/.*K: fp=//p' <<<"$GOUT" | sort -u | wc -l)
grep -q 'kiri-test-b 1-1' <<<"$GOUT" && [[ $u == 1 ]] && grep -q 'K: inst2 code=needs-maintainer changed=False' <<<"$GOUT" && grep -q 'K: journal=aborted' <<<"$GOUT" && grep -q 'kiri-recovery.cfg.*No such file' <<<"$GOUT" && say "PASS: install refused ('needs a fix': $(grep -o 'K: install=.*' <<<"$GOUT" | grep -o '"code": "[a-z-]*"')), nothing changed" || say "FAIL: install without remedy: $(grep 'K: install' <<<"$GOUT")"
gs $N 600 "prep_mirrors rem2-fix; systemctl start kiri-update-check.service; echo \"K: check=\$(unit_result kiri-update-check.service | cut -c1-250)\"; $PLAN"
grep -q "held=False" <<<"$GOUT" && grep -q "'op': 'overwrite'" <<<"$GOUT" && grep -q "blocked=None" <<<"$GOUT" && say "PASS: with the overwrite remedy in the signed policy: not held, not blocked, remedy applied in the plan" || say "FAIL: remedy plan: $(grep 'K: plan' <<<"$GOUT")"
gs $N 3600 "systemctl start kiri-update-download.service; echo \"K: dl=\$(unit_result kiri-update-download.service | cut -c1-200)\"
systemctl start kiri-update-install.service; echo \"K: install=\$(unit_result kiri-update-install.service | cut -c1-250)\"
echo \"K: journal=\$(python3 -c 'import json;print(json.load(open(\"/var/log/kiri-update/journal.json\")).get(\"phase\"))')\"
pacman -Q kiri-test-a kiri-test-b; pacman -Qo /usr/share/kiri-test/conflict.txt; grep -a 'overwrite\|kiri-test' /var/log/pacman.log | tail -4
snapper --csvout -c root list --columns number,type,pre-number,description | tail -3"
grep -q 'K: journal=done' <<<"$GOUT" && grep -q 'kiri-test-b 1-2' <<<"$GOUT" && grep -q 'owned by kiri-test-b' <<<"$GOUT" && say "PASS: install with the remedy succeeded inside the snapshot window (journal done, conflict.txt now owned by kiri-test-b 1-2)" || say "FAIL: install with remedy"
xoff $N; xclean $N
verdict
