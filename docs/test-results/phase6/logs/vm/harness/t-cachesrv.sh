source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test cache-server-firewall; D=$LOGS/cache-server-firewall; mkdir -p $D
N=aged-uefi-Xcs
NICS="-nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:19129-:9129 -nic user,model=virtio-net-pci,net=10.0.3.0/24,hostfwd=tcp:127.0.0.1:19130-:9129"
KIRI_X_QEMU_EXTRA="$NICS" xboot $N --offline || exit 1
say "two network cards: NIC1 10.0.2.0/24 (host port 19129 -> guest 9129), NIC2 10.0.3.0/24 (host port 19130 -> guest 9129)"
gs $N 900 'sleep 5; nmcli -t -f NAME,UUID,DEVICE,TYPE connection show --active
prep_mirrors kiri; pacman -Sy --noconfirm kiri-cache-server 2>&1 | tail -3; rm -rf /var/lib/pacman/sync
pacman -Q kiri-cache-server pacoloco firewalld; systemctl is-active firewalld; firewall-cmd --get-zones; firewall-cmd --get-active-zones'
probe() {  # LABEL PORT expect(open|closed)
  local code; code=$(curl -s -m 6 -o /dev/null -w '%{http_code}' http://127.0.0.1:$2/repo/archlinux/core/os/x86_64/core.db); local rc=$?
  say "$1: host port $2 -> curl rc=$rc http=$code"
  if [[ $3 == open ]]; then [[ $code =~ ^[2345] ]] && say "PASS: $1: cache answers" || say "FAIL: $1: no answer"
  else [[ $code == 000 ]] && say "PASS: $1: not reachable" || say "FAIL: $1: answered http $code"; fi
}
probe "before 'on', NIC1" 19129 closed
gs $N 600 'dev1=$(ip -br addr | awk "/10[.]0[.]2[.]/{print \$1}"); U1=$(nmcli -t -f UUID,DEVICE connection show --active | awk -F: -v d="$dev1" "\$2==d{print \$1}"); echo "K: office-uuid=$U1"
cat > /etc/polkit-1/rules.d/00-kiri-xt-test.rules <<"R"
// TEST ONLY: stands in for the administrator password of the cache-server switch.
polkit.addRule(function (a, s) { if (a.id == "org.kirios.update.cache-server" && s.user == "testu") return polkit.Result.YES; });
R
sleep 1; ip -br addr | sed "s/^/IP: /"
as_user testu "pkexec /usr/lib/kiri-update/kiri-update-admin cache-server on $U1 </dev/null; echo rc=\$?"
sleep 3; systemctl is-active pacoloco.service
for c in $(nmcli -t -f UUID connection show --active); do echo "ZONE: $(nmcli -g connection.id,connection.interface-name,connection.zone connection show $c | tr "\n" " ")"; done
firewall-cmd --get-active-zones | sed "s/^/AZ: /"
for z in kiri-office kiri; do echo "== zone $z"; firewall-cmd --zone=$z --list-all 2>&1 | sed "s/^/FW: /"; done
firewall-cmd --get-default-zone | sed "s/^/DEFAULT: /"; ss -ltnp | grep 9129'
grep -q '"code": "ok"' <<<"$GOUT" && say "PASS: cache-server on: ok" || say "FAIL: cache-server on: $(grep -E 'rc=|code' <<<"$GOUT" | tr '\n' ' ' | cut -c1-300)"
probe "server on, NIC1 (office connection, kiri-office zone)" 19129 open
probe "server on, NIC2 (other connection, default zone)" 19130 closed
gs $N 300 'dev1=$(ip -br addr | awk "/10[.]0[.]2[.]/{print \$1}"); U1=$(nmcli -t -f UUID,DEVICE connection show --active | awk -F: -v d="$dev1" "\$2==d{print \$1}")
as_user testu "pkexec /usr/lib/kiri-update/kiri-update-admin cache-server off $U1 </dev/null; echo rc=\$?"
sleep 2; systemctl is-active pacoloco.service; systemctl is-enabled pacoloco.service; ls /etc/avahi/services/
nmcli -g connection.zone connection show $U1 | sed "s/^/ZONE-AFTER: /"; firewall-cmd --zone=kiri-office --list-all | sed "s/^/FW: /"
rm -f /etc/polkit-1/rules.d/00-kiri-xt-test.rules'
probe "server off, NIC1" 19129 closed
xoff $N; xclean $N
verdict
