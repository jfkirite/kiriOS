source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test stopdbg
N=aged-uefi-Xsdbg
xboot $N || exit 1
THR='thr() { local dev; dev=$(nic); tc qdisc del dev $dev ingress 2>/dev/null; [[ $1 == off ]] && return; tc qdisc add dev $dev handle ffff: ingress; tc filter add dev $dev parent ffff: protocol ip u32 match u32 0 0 police rate ${1}mbit burst 8m drop flowid :1; }
rem() { pacman --config /etc/pacman.conf --dbpath $S -Sup --print-format "%s" 2>/dev/null | awk "{s+=\$1} END{print s+0}"; }'
gs $N 1800 "$THR
prep_mirrors kiri; set_metered no; systemctl start kiri-update-check.service; systemctl start kiri-update-download.service; echo \"K: dl1=\$(unit_result kiri-update-download.service | cut -c1-200)\"
rm -f /var/cache/pacman/pkg/linux-firmware-*.pkg.tar.zst; echo \"K: remaining=\$(rem)\"
thr 20; systemctl start --no-block kiri-update-download.service; sleep 15
systemctl status --no-pager kiri-update-download.service | head -12
journalctl -b -u kiri-update-download.service -o cat --no-pager | tail -15
u=\$(conn); echo \"K: conn=\$u\"; nmcli -t -f GENERAL.METERED device show \$(nic)
nmcli connection modify \$u connection.metered yes; nmcli device reapply \$(nic); echo reapply-rc=\$?
sleep 1; systemctl is-active kiri-update-download.service; nmcli -t -f GENERAL.METERED device show \$(nic)
busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager Metered
sleep 12; systemctl is-active kiri-update-download.service; journalctl -b -u kiri-update-download.service -o cat --no-pager | tail -6; thr off"
xoff $N; xclean $N
verdict
