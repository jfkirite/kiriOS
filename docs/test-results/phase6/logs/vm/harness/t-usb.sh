source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
T=usb${KU:+-$KU}; start_test $T; D=$LOGS/$T; mkdir -p $D
ST=$X/stick; mkdir -p $ST
usbargs() { echo "-device qemu-xhci,id=xhci -drive if=none,id=stick,file=$1,format=raw,cache=none -device usb-storage,bus=xhci.0,drive=stick,removable=on"; }
rm -f $ST/stick.img; truncate -s 8G $ST/stick.img; mkfs.vfat -F 32 -n KIRISTICK $ST/stick.img >/dev/null
say "stick: 8 GB FAT32 image (the usual format of a USB stick), label KIRISTICK"
# ---- VM A: online, fully updated, then "Make an update USB stick" as testu -------------
A=aged-uefi-XusbA
KIRI_X_QEMU_EXTRA="$(usbargs $ST/stick.img)" xboot $A || exit 1
ku_install $A
gs $A 3600 'prep_mirrors kiri; set_metered no
for u in check download install; do systemctl start kiri-update-$u.service; echo "K: $u=$(unit_result kiri-update-$u.service | cut -c1-160)"; done
echo "K: journal=$(python3 -c "import json;print(json.load(open(\"/var/log/kiri-update/journal.json\")).get(\"phase\"))")"; ls -la /var/lib/kiri-update/news/'
grep -q 'K: journal=done' <<<"$GOUT" && say "PASS: VM A updated (journal done)" || say "FAIL: VM A update"
g $A 120 $SP/g-mount.sh
gs $A 3600 'M=$(cat /run/xt/mnt)
as_user testu "cd /tmp; python3 -c \"import sys; sys.path.insert(0, \\\"/usr/lib/kiri-update\\\"); from kiri_update import usb, codes
try:
    print(\\\"K: export-size\\\", usb.export_size(\\\"$M\\\"))
    print(\\\"K: export\\\", usb.export(\\\"$M\\\", \\\"/var/lib/kiri-update/news/arch-news.xml\\\"))
except codes.KiriError as e:
    print(\\\"K: export-error\\\", e.code, e.detail)
except OSError as e:
    print(\\\"K: export-oserror\\\", e)
\""
ls "$M/kiriOS-updates" "$M/kiriOS-updates/sync" 2>&1 | head; echo "K: stick-pkg-files=$(ls "$M/kiriOS-updates/pkg" 2>/dev/null | wc -l)"; ls "$M/kiriOS-updates/pkg" | grep -c "%3A" | sed "s/^/K: encoded-names=/"
as_user testu "udisksctl unmount --no-user-interaction -p block_devices/$(basename $(lsblk -rpno NAME,TRAN | awk "\$2==\"usb\"{print \$1}" | head -1))1" ; sync'
if grep -q 'K: export {' <<<"$GOUT"; then say "PASS: export to the FAT stick finished: $(grep 'K: export {' <<<"$GOUT" | cut -c1-120)"; else say "FAIL: export to a FAT32 stick: $(grep -E 'export-(error|oserror)' <<<"$GOUT" | cut -c1-300)"; fi
xoff $A; xclean $A
grep -q 'K: export {' $TL || { verdict; exit 0; }
# ---- stick variants (host side) ------------------------------------------------------
mk() { cp --sparse=always $ST/stick.img $ST/$1.img; }
fatdo() {  # IMG 'commands with $M as the mount'
  local m; m=$(mktemp -d); sudo mount -o loop,uid=$(id -u),gid=$(id -g) "$1" $m || return 1
  M=$m bash -c "$2"; sync; sudo umount $m; rmdir $m
}
mk missing-file; mk missing-entry; mk news-drop; mk news-add
F=$(fatdo $ST/stick.img 'ls $M/kiriOS-updates/pkg | grep "^glibc-2" | grep -v sig$ | head -1'); say "file used for the tampering: $F"
fatdo $ST/missing-file.img "rm -f \$M/kiriOS-updates/pkg/$F"
fatdo $ST/missing-entry.img "rm -f \$M/kiriOS-updates/pkg/$F \$M/kiriOS-updates/pkg/$F.sig; python3 - \$M/kiriOS-updates/manifest.json <<'P'
import json, sys
m = json.load(open(sys.argv[1])); m['files'] = {k: v for k, v in m['files'].items() if '$F' not in k}
json.dump(m, open(sys.argv[1], 'w'), indent=1, sort_keys=True)
P"
fatdo $ST/news-drop.img 'python3 - $M/kiriOS-updates/news/arch-news.xml <<"P"
import re, sys
t = open(sys.argv[1]).read(); items = re.findall(r"<item>.*?</item>", t, re.S)
print("items before", len(items)); t = t.replace(items[0], "", 1); open(sys.argv[1], "w").write(t)
P'
fatdo $ST/news-add.img 'python3 - $M/kiriOS-updates/news/arch-news.xml <<"P"
import sys
t = open(sys.argv[1]).read()
item = "<item><title>kiri test: stick-only news item</title><link>https://archlinux.org/news/kiri-stick-item/</link><pubDate>Thu, 10 Dec 2026 08:00:00 +0000</pubDate><guid>tag:kiri-stick-item</guid></item>"
t = t.replace("<item>", item + "<item>", 1); open(sys.argv[1], "w").write(t)
P'
cat > $D/rule.txt <<'R'
R
IMPORT='cat > /etc/polkit-1/rules.d/00-kiri-xt-test.rules <<"R"
// TEST ONLY: stands in for the administrator password of the usb-import dialog.
polkit.addRule(function (a, s) { if (a.id == "org.kirios.update.usb-import" && s.user == "testu") return polkit.Result.YES; });
R
sleep 1; M=$(cat /run/xt/mnt)
FP0=$( (pacman -Q; ls /var/cache/pacman/pkg | wc -l; cat /var/lib/kiri-update/plan.json 2>/dev/null; snapper --csvout -c root list) | sha256sum | cut -c1-16)
as_user testu "pkexec /usr/lib/kiri-update/kiri-update-admin usb-import $M/kiriOS-updates </dev/null; echo rc=\$?" | tail -3
FP1=$( (pacman -Q; ls /var/cache/pacman/pkg | wc -l; cat /var/lib/kiri-update/plan.json 2>/dev/null; snapper --csvout -c root list) | sha256sum | cut -c1-16)
echo "K: changed=$([[ $FP0 == $FP1 ]] && echo no || echo yes)"
python3 -c "import json;p=json.load(open(\"/var/lib/kiri-update/plan.json\"));print(\"K: plan\",p.get(\"count\"),p.get(\"download_bytes\"),\"held\",(p.get(\"hold\") or {}).get(\"held\"),[r.get(\"code\") for r in (p.get(\"hold\") or {}).get(\"reasons\",[])])" 2>/dev/null'
# ---- VM B: offline import of the good stick, then install --------------------------
B=aged-uefi-XusbB
KIRI_X_QEMU_EXTRA="$(usbargs $ST/stick.img)" xboot_ku_offline $B || exit 1
g $B 120 $SP/g-mount.sh
gs $B 3600 "ip -br link | grep -v '^lo' | sed 's/^/NIC: /'; echo K: nics=\$(ip -br link | grep -vc '^lo')
$IMPORT"
grep -q '"code": "ok"' <<<"$GOUT" && say "PASS: offline import accepted: $(grep '"verb": "usb-import"' <<<"$GOUT" | cut -c1-200)" || say "FAIL: import: $(grep -E 'rc=|code' <<<"$GOUT" | head -3 | tr '\n' ' ' | cut -c1-300)"
HOLD_GOOD=$(sed -n 's/.*K: plan .* held \(.*\)/\1/p' <<<"$GOUT")
gs $B 3600 'systemctl start kiri-update-install.service; echo "K: install=$(unit_result kiri-update-install.service | cut -c1-250)"
echo "K: journal=$(python3 -c "import json;print(json.load(open(\"/var/log/kiri-update/journal.json\")).get(\"phase\"))")"; pacman -Q linux-lts glibc mesa
pacman --dbpath /var/cache/kiri-update/db -Qu >/dev/null 2>&1; echo "K: staging-Qu-rc=$?"'
grep -q 'K: journal=done' <<<"$GOUT" && grep -q 'linux-lts 6.18.67' <<<"$GOUT" && say "PASS: offline install from the stick (no network card): done, linux-lts 6.18.67" || say "FAIL: offline install from stick"
xoff $B; xclean $B
variant() {  # IMG LABEL EXPECT
  local V=aged-uefi-XusbV
  KIRI_X_QEMU_EXTRA="$(usbargs $ST/$1.img)" xboot_ku_offline $V || return
  g $V 120 $SP/g-mount.sh
  gs $V 3600 "$IMPORT"
  case $3 in
    refused-checksum) grep -q '"code": "usb-bad"' <<<"$GOUT" && grep -q 'checksum' <<<"$GOUT" && grep -q 'K: changed=no' <<<"$GOUT" && say "PASS: $2: refused (usb-bad checksum, file listed), nothing changed" || say "FAIL: $2";;
    refused-missing) grep -q '"code": "usb-missing-files"' <<<"$GOUT" && grep -q 'K: changed=no' <<<"$GOUT" && say "PASS: $2: refused with the list ($(grep -o '"missing": \[[^]]*\]' <<<"$GOUT" | head -1)), nothing changed" || say "FAIL: $2";;
    same) h=$(sed -n 's/.*K: plan .* held \(.*\)/\1/p' <<<"$GOUT"); [[ "$h" == "$HOLD_GOOD" ]] && say "PASS: $2: same decision as the untouched stick (held $h)" || say "FAIL: $2: held $h vs $HOLD_GOOD";;
    held) grep -q "news-unreviewed" <<<"$GOUT" && say "PASS: $2: stick news can add a hold (news-unreviewed)" || say "FAIL: $2";;
  esac
  xoff $V; xclean $V
}
variant missing-file "one package file deleted from the stick" refused-checksum
variant missing-entry "one package file missing (not in the manifest either)" refused-missing
variant news-drop "stick news file edited to drop an item" same
variant news-add "stick news file with an extra item after the review" held
rm -f $ST/*.img
verdict
