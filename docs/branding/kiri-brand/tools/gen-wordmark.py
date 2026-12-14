"""kiri brand "Wordmark only" (owner's choice 2026-12-13, replaces "Sail on the line").

No k mark and no wave line: the logo is the word "kiri" (Plus Jakarta Sans 800,
letter-spacing -0.045em, always lowercase) followed by the product word (same font,
weight 700) in the product colour. "kiri" itself is neutral: sand on dark grounds,
night on light and colour grounds. All text is converted to outlines.
The logo is ONE word with no gap (owner 2026-12-13: "for kiri taxi - it's kiritaxi"):
kiritaxi, kiridriver, kiriadmin, kirierrands, kiriOS. The product word joins "kiri" with
the same tight 0.01em join as "OS"; only the colour change separates the two parts.

Writes into the kit folder (argument 1):
  wordmark-<p>-dark.svg        "kiri" sand + product word in the product colour (dark grounds)
  wordmark-<p>-light.svg       "kiri" night + product word in the deep shade (light grounds)
  icon-<p>.svg                 app icon: product-colour tile (rx 22/100), "kiri" in night, 48 px and up
  icon-small-<p>.svg           app icon below 48 px / favicons: same tile, heavier "kiri" filling the width
  wordmark-white.svg           "kiri" all white, tight box (masks, notification icons, themed icons)
  wordmark-kiri-plain-dark.svg "kiri" only, sand (dark grounds)
  wordmark-kiri-plain-light.svg "kiri" only, night (light grounds)
  wordmark-paths.json          the outlined path data (size 100, baseline y=0) for VectorDrawables etc.
Products <p>: kiri, taxi, driver, admin, errands, kirios.
For p = kiri (the passenger app) there is no product word and no colour: it is just black
(owner 2026-12-13: "kiri passenger app should just be black"). Its wordmarks are plain "kiri"
(sand on dark, night on light) and its icon is a night tile with a #262B38 edge, "kiri" in sand.

Run on the builder (fontTools needed), from the repo root:
  python3 docs/branding/kiri-brand/tools/gen-wordmark.py docs/branding/kiri-brand
Previews: bash docs/branding/kiri-brand/tools/preview-wordmark.sh (from the kit folder).
"""
import json
import os
import sys

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen, replayRecording
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

OUT = sys.argv[1]
NIGHT, SAND, WHITE, EDGE = "#0A0C12", "#F6EFE3", "#FFFFFF", "#262B38"
TRACK_KIRI, TRACK_WORD = -0.045, -0.02

# product -> word, colour (dark grounds and tiles), deep shade (light grounds), gap before the word (em), title
P = {
    "kiri":    dict(word="",        col=NIGHT,     deep=NIGHT,     gap=0,    title="kiri"),
    "taxi":    dict(word="taxi",    col="#F5C400", deep="#8A6A00", gap=0.01, title="kiri taxi"),
    "driver":  dict(word="driver",  col="#FF8A3D", deep="#B4510F", gap=0.01, title="kiri driver"),
    "admin":   dict(word="admin",   col="#9AA3B2", deep="#5E6675", gap=0.01, title="kiri admin"),
    "errands": dict(word="errands", col="#6FCF8E", deep="#237A45", gap=0.01, title="kiri errands"),
    "kirios":  dict(word="OS",      col="#F2784B", deep="#B4441E", gap=0.01, title="kiriOS"),
}


def write(name, body):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(body.strip() + "\n")


def svg(vb, inner, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" '
            f'aria-label="{title}"><title>{title}</title>\n{inner}\n</svg>')


def num(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


src = os.path.join(OUT, "fonts", "PlusJakartaSans[wght].ttf")
inst = {wt: instancer.instantiateVariableFont(TTFont(src), {"wght": wt}) for wt in (800, 700)}
UPM = inst[800]["head"].unitsPerEm


def contours(gs, gn):
    """The glyph's contours as lists of recorded pen ops (font units, y up)."""
    rp = DecomposingRecordingPen(gs)
    gs[gn].draw(rp)
    out, cur = [], []
    for op in rp.value:
        cur.append(op)
        if op[0] in ("closePath", "endPath"):
            out.append(cur)
            cur = []
    return out


def run(text, wt, x, base, size, track, dot_lift=0.0):
    """Outline `text` at font size `size`, pen at (x, base). Returns d, end x, ink bounds.
    dot_lift (em) raises the dot of each "i" to open the gap above the stem (small icons only)."""
    f = inst[wt]
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]
    sc = size / UPM
    out, bp = [], BoundsPen(gs)
    for n, ch in enumerate(text):
        gn = cmap[ord(ch)]
        sp = SVGPathPen(gs, ntos=num)
        cs = contours(gs, gn)
        top = None
        if ch == "i" and dot_lift and len(cs) == 2:
            ys = [max(pt[1] for op in c for pt in op[1]) for c in cs]
            top = ys.index(max(ys))
        for i, c in enumerate(cs):
            dy = -dot_lift * size if i == top else 0
            for pen in (sp, bp):
                replayRecording(c, TransformPen(pen, (sc, 0, 0, -sc, x, base + dy)))
        out.append(sp.getCommands())
        x += hmtx[gn][0] * sc + (track * size if n < len(text) - 1 else 0)
    return "".join(out), x, bp.bounds


def union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def lockup(key, size=100):
    """Returns [(d, role)], ink bounds, at font size `size`, baseline y=0, pen starting x=0."""
    p = P[key]
    d1, x, b = run("kiri", 800, 0, 0, size, TRACK_KIRI)
    parts = [(d1, "kiri")]
    if p["word"]:
        d2, _, b2 = run(p["word"], 700, x + p["gap"] * size, 0, size, TRACK_WORD)
        parts.append((d2, "word"))
        b = union(b, b2)
    return parts, b


def boxed(b, pad):
    x0, y0, x1, y1 = b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad
    return f"{num(x0)} {num(y0)} {num(x1 - x0)} {num(y1 - y0)}"


# ---------- wordmarks ----------
PAD = 6  # clear space inside the file, at size 100
for key, p in P.items():
    parts, b = lockup(key)
    vb = boxed(b, PAD)
    for ground, main, word in (("dark", SAND, p["col"]), ("light", NIGHT, p["deep"])):
        fills = {"kiri": main, "word": word}
        inner = "".join(f'<path d="{d}" fill="{fills[r]}"/>' for d, r in parts)
        note = "for dark grounds" if ground == "dark" else "for light grounds"
        write(f"wordmark-{key}-{ground}.svg", svg(vb, inner, f"{p['title']} wordmark ({note})"))

parts, b = lockup("kiri")
d_kiri = parts[0][0]
write("wordmark-kiri-plain-dark.svg", svg(boxed(b, PAD), f'<path d="{d_kiri}" fill="{SAND}"/>', "kiri wordmark (for dark grounds)"))
write("wordmark-kiri-plain-light.svg", svg(boxed(b, PAD), f'<path d="{d_kiri}" fill="{NIGHT}"/>', "kiri wordmark (for light grounds)"))
# white: tight box, no padding, so a 24 dp notification icon can fill its width
write("wordmark-white.svg", svg(boxed(b, 0), f'<path d="{d_kiri}" fill="{WHITE}"/>', "kiri wordmark (white)"))


# ---------- icons (viewBox 0 0 100 100) ----------
def centred_kiri(width, stroke=0.0, track=TRACK_KIRI, lift=0.0, dot=0.0):
    """'kiri' scaled so its ink (plus stroke) is `width` wide, centred in the 100 box."""
    _, _, b = run("kiri", 800, 0, 0, 100, track, dot)
    ink_w = b[2] - b[0]
    size = 100 * (width - stroke) / ink_w
    _, _, b = run("kiri", 800, 0, 0, size, track, dot)
    x = 50 - (b[0] + b[2]) / 2
    y = 50 - (b[1] + b[3]) / 2 - lift
    d, _, b = run("kiri", 800, x, y, size, track, dot)
    return d, size, b


def tile(col, edge=0.0):
    """Rounded tile (rx 22/100). With `edge`, a #262B38 border of that width drawn inside the tile
    (the black passenger tile, so it shows on dark launchers and dark browser tabs)."""
    if not edge:
        return f'<rect x="0" y="0" width="100" height="100" rx="22" fill="{col}"/>'
    h = edge / 2
    return (f'<rect x="{num(h)}" y="{num(h)}" width="{num(100 - edge)}" height="{num(100 - edge)}" '
            f'rx="{num(22 - h)}" fill="{col}" stroke="{EDGE}" stroke-width="{num(edge)}"/>')


def ink(key):
    return SAND if key == "kiri" else NIGHT


EDGE_ICON, EDGE_SMALL = 2.5, 5.0


SMALL_WIDTH, SMALL_TRACK, SMALL_DOT = 88, 0.0, 0.05
icon_info = {}
for key, p in P.items():
    d, size, b = centred_kiri(64)
    edge = EDGE_ICON if key == "kiri" else 0
    write(f"icon-{key}.svg", svg("0 0 100 100", tile(p["col"], edge) + f'<path d="{d}" fill="{ink(key)}"/>',
                                 f"{p['title']} app icon"))
    # 16-47 px: "kiri" fills the width (bigger = heavier strokes in pixels). A thickening stroke was
    # tried and dropped: it closes the gap under the i dots, so "kiri" read as "kirl" at 16-32 px.
    # Letter-spacing opens to SMALL_TRACK so the four letters stay apart at 16 px, and the i dots are
    # raised by SMALL_DOT em so the dot stays apart from the stem at 16 px.
    sw = 0
    ds, ssize, bs = centred_kiri(SMALL_WIDTH, track=SMALL_TRACK, dot=SMALL_DOT)
    write(f"icon-small-{key}.svg", svg(
        "0 0 100 100", tile(p["col"], EDGE_SMALL if key == "kiri" else 0) + f'<path d="{ds}" fill="{ink(key)}"/>',
        f"{p['title']} app icon (small)"))
    icon_info[key] = {"tile": p["col"], "tile_text": ink(key),
                      "tile_edge": ({"colour": EDGE, "icon": EDGE_ICON, "icon_small": EDGE_SMALL} if key == "kiri" else None),
                      "icon": {"font_size": round(size, 2), "ink": [round(v, 2) for v in b]},
                      "icon_small": {"font_size": round(ssize, 2), "stroke": sw, "i_dot_lift_em": SMALL_DOT, "ink": [round(v, 2) for v in bs]}}


# ---------- path data for other tools (Android VectorDrawable, canvas, etc.) ----------
def contrast(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    l1, l2 = sorted((lum(a), lum(b)), reverse=True)
    return round((l1 + 0.05) / (l2 + 0.05), 2)


data = {
    "about": "Outlined wordmark paths, Plus Jakarta Sans (kiri 800 / product word 700), font size 100, "
             "baseline y=0, pen starts x=0, y grows down (SVG and VectorDrawable). Letter-spacing is "
             "already applied: kiri -0.045em, product word -0.02em. viewBox = ink bounds +/- pad.",
    "colours": {"night": NIGHT, "sand": SAND, "edge": EDGE, "white": WHITE},
    "products": {},
}
for key, p in P.items():
    parts, b = lockup(key)
    data["products"][key] = {
        "title": p["title"], "word": p["word"], "colour": p["col"], "light_ground_colour": p["deep"],
        "contrast": {"colour_on_night": contrast(p["col"], NIGHT), "deep_on_white": contrast(p["deep"], WHITE),
                     "tile_text_on_tile": contrast(ink(key), p["col"])},
        "ink_bounds": [round(v, 2) for v in b], "viewBox_pad6": boxed(b, PAD),
        "paths": {r: d for d, r in parts},
        **{k: v for k, v in icon_info[key].items() if k != "text"},
    }
with open(os.path.join(OUT, "wordmark-paths.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(data, f, indent=1)
    f.write("\n")

for key, v in data["products"].items():
    print(key, v["contrast"])
print("ok")
