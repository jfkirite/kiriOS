# Render previews of the wordmark-only files (run on the builder from the kit folder):
#   bash tools/preview-wordmark.sh
set -e
mkdir -p preview
for f in wordmark-*-dark.svg wordmark-*-light.svg wordmark-white.svg icon-kiri.svg icon-taxi.svg icon-driver.svg icon-admin.svg icon-errands.svg icon-kirios.svg icon-small-*.svg; do
  n="${f%.svg}"
  case "$n" in *-light) bg='#FFFFFF';; *) bg='#0A0C12';; esac
  for s in 16 32 48 128 512; do
    case "$n" in wordmark-*) dim="-h $s";; *) dim="-w $s -h $s";; esac
    rsvg-convert $dim -b "$bg" -o "preview/$n-$s.png" "$f"
  done
done
# contact sheet: icons at 512/128/48/32/16 (actual size, 16 and 32 also zoomed), wordmarks at 48 and 32 px high
python3 - <<'PY'
from PIL import Image
names = ["kiri", "taxi", "driver", "admin", "errands", "kirios"]
def im(n): return Image.open(f"preview/{n}.png").convert("RGB")
rows = []
rows.append([im(f"icon-{n}-128") for n in names])
rows.append([im(f"icon-{n}-48") for n in names] + [im(f"icon-small-{n}-48") for n in names])
rows.append([im(f"icon-small-{n}-32") for n in names] + [im(f"icon-small-{n}-32").resize((64, 64), Image.NEAREST) for n in names])
rows.append([im(f"icon-small-{n}-16") for n in names] + [im(f"icon-small-{n}-16").resize((64, 64), Image.NEAREST) for n in names]
            + [im(f"icon-{n}-16").resize((64, 64), Image.NEAREST) for n in names])
for h in (48, 32, 16):
    rows.append([im(f"wordmark-{n}-dark-{h}") for n in names] + [im(f"wordmark-white-{h}")])
for h in (48, 16):
    rows.append([im(f"wordmark-{n}-light-{h}") for n in names] + [im(f"wordmark-kiri-plain-light-{h}")])
big = [im(f"icon-{n}-512").resize((256, 256), Image.LANCZOS) for n in names]
G = 16
W = max(sum(i.width + G for i in r) for r in rows + [big]) + G
H = sum(max(i.height for i in r) + G for r in rows + [big]) + G
S = Image.new("RGB", (W, H), (40, 44, 56))
y = G
for r in [big] + rows:
    x = G
    for i in r:
        S.paste(i, (x, y)); x += i.width + G
    y += max(i.height for i in r) + G
S.save("preview/sheet-wordmark.png")
print("sheet", S.size)
PY
