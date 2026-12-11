import sys, os
from PIL import Image
P = sys.argv[1]
def sheet(out, names, size, zoom):
    ims = [Image.open(os.path.join(P, f"{n}-{size}.png")).convert("RGB") for n in names]
    cell = size * zoom; gap = 16
    W = len(ims) * (cell + gap) + gap + len(ims) * (size + gap)
    S = Image.new("RGB", (W, cell + 2 * gap), (10, 12, 18))
    x = gap
    for im in ims:  # actual size
        S.paste(im, (x, gap + cell // 2 - size // 2)); x += size + gap
    for im in ims:  # zoomed, nearest neighbour
        S.paste(im.resize((cell, cell), Image.NEAREST), (x, gap)); x += cell + gap
    S.save(os.path.join(P, out))
sheet("sheet-small-marks-16px.png", [f"mark-small-{k}" for k in ("coral", "yellow", "lagoon")], 16, 8)
sheet("sheet-standard-marks-48px.png", [f"mark-standard-{k}" for k in ("coral", "yellow", "lagoon")] + ["icon-driver-app"], 48, 3)
print("sheets ok")
