# Render previews of the k files (run on the builder from the kit folder): bash tools/preview-k.sh
set -e
mkdir -p preview
for f in k-*.svg; do
  n="${f%.svg}"
  bg='#0A0C12'; case "$n" in *-driver) case "$n" in k-icon*) ;; *) bg='#F5C400';; esac;; esac
  for s in 16 32 48 128 512; do
    case "$n" in k-lockup-*) dim="-h $s";; *) dim="-w $s -h $s";; esac
    rsvg-convert $dim -b "$bg" -o "preview/$n-$s.png" "$f"
  done
done
# contact sheet: every icon and small mark at actual size, plus 4x zoom of 16 px
python3 - <<'PY'
from PIL import Image
import glob, os
names = ["kiri","taxi","driver","admin","errands","kirios"]
rows = [("k-icon-%s-128", 128), ("k-icon-small-%s-32", 32), ("k-icon-small-%s-16", 16), ("k-mark-small-%s-16", 16)]
W = 16 + 6 * (128 + 16) + 6 * (64 + 16)
H = 16 + sum(r[1] + 16 for r in rows) + 64 + 16 + 6 * (64 + 16)
S = Image.new("RGB", (W, H), (10, 12, 18))
y = 16
for pat, sz in rows:
    x = 16
    for n in names:
        im = Image.open(f"preview/{pat % n}.png").convert("RGB"); S.paste(im, (x, y)); x += 128 + 16
    for n in (names if sz <= 32 else []):
        im = Image.open(f"preview/{pat % n}.png").convert("RGB")
        if sz <= 32:
            im = im.resize((sz * 4 if sz == 16 else sz * 2,) * 2, Image.NEAREST)
        S.paste(im, (x, y)); x += 64 + 16
    y += max(sz, 64) + 16
for n in names:
    im = Image.open(f"preview/k-lockup-{n}-48.png").convert("RGB"); S.paste(im, (16, y)); y += 64 + 16
S.save("preview/sheet-k-family.png")
print("sheet", S.size)
PY
