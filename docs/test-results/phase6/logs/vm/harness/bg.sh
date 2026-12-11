#!/bin/bash
# bg.sh LOGNAME CMD... : run CMD detached in the project dir, log to ~/p6logs/LOGNAME.log
mkdir -p ~/p6logs
log=~/p6logs/"$1".log; shift
cd /mnt/c/Users/Jay/Documents/KiriOS
setsid nohup "$@" > "$log" 2>&1 < /dev/null &
disown
sleep 2
echo "started pid $! -> $log"
