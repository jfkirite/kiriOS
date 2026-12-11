# queue2.sh "WAITPATTERN" TESTS...
pat="$1"; shift
until grep -q "XT-ALLDONE $pat" ~/p6logs/x.log 2>/dev/null; do sleep 10; done
mv ~/p6logs/x.log ~/p6logs/x-$(date +%H%M%S).log
bash /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/t-run.sh "$@" > ~/p6logs/x.log 2>&1
