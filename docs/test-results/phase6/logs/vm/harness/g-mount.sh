# mount the USB stick as testu the way the desktop does (udisks, /run/media/testu/LABEL)
for i in $(seq 30); do dev=$(lsblk -rpno NAME,TRAN,TYPE | awk '$2=="usb"{print $1}' | head -1); [[ -n "$dev" ]] && break; sleep 1; done
part=$(lsblk -rpno NAME,TYPE "$dev" | awk '$2=="part"{print $1}' | head -1); part=${part:-$dev}
echo "K: stick=$dev part=$part rm/hotplug=$(lsblk -dno RM,HOTPLUG "$dev" | tr -s ' ')"
# the new session is "active" only once logind has put it on the front VT: retry (harness race)
for t in 1 2 3 4 5; do
    as_user testu "udisksctl mount --no-user-interaction -b $part"
    findmnt -no TARGET "$part" >/dev/null && break; sleep 3
done
M=$(findmnt -no TARGET "$part"); echo "K: mountpoint=$M fstype=$(findmnt -no FSTYPE "$part")"
echo "$M" > /run/xt/mnt
