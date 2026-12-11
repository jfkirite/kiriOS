source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test remdbg
N=aged-uefi-Xrdbg
xboot $N || exit 1
gs $N 3600 "prep_mirrors rem1; set_metered no
pacman --noconfirm -U http://10.0.2.2:8091/rem1/kiri-test-a-1-1-any.pkg.tar.zst http://10.0.2.2:8091/rem1/kiri-test-b-1-1-any.pkg.tar.zst 2>&1 | tail -1
prep_mirrors rem2-nofix; for u in check download install; do systemctl start kiri-update-\$u.service; done
journalctl -b -u kiri-update-install.service -o cat --no-pager | grep -v '^{' | tail -40
echo ==== pacman.log tail; tail -25 /var/log/pacman.log
echo ==== journal; cat /var/log/kiri-update/journal.json
echo ==== result; unit_result kiri-update-install.service | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[\"detail\"][\"output\"][-1200:])'
echo ==== compare; python3 - <<'P'
import json,sys; sys.path.insert(0,'/usr/lib/kiri-update')
from kiri_update import pacmanparse, install
j=json.load(open('/var/log/kiri-update/journal.json'))
print('pre', j.get('pre'), 'offset', j.get('pacman_log_offset'))
lt=pacmanparse.pacman_log_since('/var/log/pacman.log', int(j.get('pacman_log_offset',0)))
print('started', pacmanparse.transaction_started(lt)); print(lt[-800:])
a=pacmanparse.local_packages('/var/lib/pacman/local')
b=pacmanparse.local_packages('/.snapshots/%s/snapshot/var/lib/pacman/local' % j['pre'])
print('equal', a==b, 'n', len(a), len(b) if b else b)
if b: print('diff', {k:(a.get(k),b.get(k)) for k in set(a)|set(b) if a.get(k)!=b.get(k)})
P"
xoff $N; xclean $N
