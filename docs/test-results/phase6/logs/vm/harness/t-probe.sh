source /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/p6/xlib.sh
start_test probe
xboot aged-uefi-Xprobe
g aged-uefi-Xprobe 300 $SP/g-probe.sh
xoff aged-uefi-Xprobe; xclean aged-uefi-Xprobe
say "XT-DONE probe"
