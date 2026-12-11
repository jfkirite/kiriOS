source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test pkexec-fuzz
N=aged-uefi-Xfuzz
xboot $N || exit 1
g $N 900 $SP/g-fuzz.sh
xoff $N; xclean $N
verdict
