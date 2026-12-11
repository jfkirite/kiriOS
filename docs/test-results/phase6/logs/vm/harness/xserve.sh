#!/bin/bash
# Extra test sources for the "other VM tests" (separate from the K-test sources,
# so their logs hold only this VM's traffic):
#   mirror2  pacoloco 127.0.0.1:9131  repo d1 -> http://127.0.0.1:9129/repo/d1 (chained)
#   www2     darkhttpd 127.0.0.1:8091 serving ~/kirios-vm/p6x/www (kiri -> repo/test, kiri-x)
#   lan      pacoloco 127.0.0.1:9130  repos archlinux -> 9129 d1, kiri -> 8091/kiri  (the "office cache")
#   rogue    python 127.0.0.1:9130   corrupted bytes of the right size
set -u
X=~/kirios-vm/p6x
T=~/kirios-vm/p6/tools/root/usr/bin
PROJ=/mnt/c/Users/Jay/Documents/KiriOS
mkdir -p $X/www $X/serve
[[ -e $X/www/kiri ]] || ln -sfn $PROJ/repo/test $X/www/kiri
alive() { [[ -f $X/serve/$1.pid ]] && kill -0 "$(cat $X/serve/$1.pid)" 2>/dev/null; }
start_pacoloco() {  # name port yaml-repos
  local n=$1 port=$2 repos=$3
  alive $n && { echo "$n running"; return; }
  mkdir -p $X/$n-cache
  cat > $X/serve/$n.yaml <<Y
cache_dir: $X/$n-cache
address: 127.0.0.1
port: $port
download_timeout: 3600
purge_files_after: 315360000
set_timestamp_to_logs: true
repos:
$repos
Y
  setsid nohup $T/pacoloco -config $X/serve/$n.yaml >> $X/serve/$n.log 2>&1 < /dev/null &
  echo $! > $X/serve/$n.pid; disown
  echo "$n started on $port"
}
stop() { alive $1 && kill "$(cat $X/serve/$1.pid)" && echo "$1 stopped"; rm -f $X/serve/$1.pid; }
case "${1:-status}" in
 start)
  start_pacoloco mirror2 9131 "  d1:
    url: http://127.0.0.1:9129/repo/d1"
  if ! alive www2; then
    $T/darkhttpd $X/www --addr 127.0.0.1 --port 8091 --daemon --pidfile $X/serve/www2.pid --log $X/serve/www2.log --no-server-id >> $X/serve/www2.out 2>&1
    echo "www2 started on 8091"
  fi ;;
 lan-start)
  stop rogue
  start_pacoloco lan 9130 "  archlinux:
    url: http://127.0.0.1:9129/repo/d1
  kiri:
    url: http://127.0.0.1:8091/kiri" ;;
 lan-stop) stop lan ;;
 rogue-start)
  stop lan
  alive rogue && exit 0
  setsid nohup python3 /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/rogue.py >> $X/serve/rogue.log 2>&1 < /dev/null &
  echo $! > $X/serve/rogue.pid; disown; echo "rogue started" ;;
 rogue-stop) stop rogue ;;
 stop) for s in mirror2 www2 lan rogue; do stop $s; done ;;
 status) for s in mirror2 www2 lan rogue; do alive $s && echo "$s: running" || echo "$s: stopped"; done ;;
esac
