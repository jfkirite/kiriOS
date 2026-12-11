set -e
O=/mnt/c/Users/Jay/Documents/KiriOS/docs/branding/kiri-brand
python3 /mnt/c/Users/Jay/AppData/Local/Temp/claude/s/731496385775/scratchpad/brand/gen.py "$O"
mkdir -p "$O/preview"
cd "$O"
for f in *.svg; do
  n="${f%.svg}"
  for s in 16 48 128 512; do
    case "$n" in wordmark-*|lockup-*) dim="-h $s";; *) dim="-w $s -h $s";; esac
    rsvg-convert $dim -b '#0A0C12' -o "preview/$n-$s.png" "$f"
  done
done
ls preview | wc -l
