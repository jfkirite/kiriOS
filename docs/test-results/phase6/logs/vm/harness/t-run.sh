# t-run.sh TEST... : run test scripts one after another, log to ~/p6logs/x.log
for t in "$@"; do bash /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/t-$t.sh; done
echo "XT-ALLDONE $*"
