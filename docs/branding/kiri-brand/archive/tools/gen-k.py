"""kiri brand "Sail on the line" (owner adopted 2026-12-13): the round paddle k.

The k is a sailing canoe letter: the round-capped stem is the mast, the upper arm is a
billowing sail, the leg curves down like a paddle, and it sails on a wave line. The line
runs on under the product name and shows status (see README "Sail on the line").

Writes into the kit folder (argument 1):
  k-mark-<product>.svg          master k + its line, 48 px and up, for dark grounds
  k-mark-small-<product>.svg    optical small k + one-bump line, below 48 px
  k-icon-<product>.svg          app icon tile (k + line), 48 px and up
  k-icon-small-<product>.svg    app icon tile with the small k, 16-47 px
  k-lockup-<product>.svg        k + wordmark on one continuous line (text outlined)
Products: kiri, taxi, driver, admin, errands, kirios.

Run on the builder (fontTools needed), from the repo root:
  python3 docs/branding/kiri-brand/tools/gen-k.py docs/branding/kiri-brand
The older vaka files (mark-*, vaka-*, lockup-*, wordmark-*, icon-driver-app) come from
gen.py and are kept for the record only (legacy since 2026-12-13).
"""
import os
import sys

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

OUT = sys.argv[1]
NIGHT, DEEP, LINE, MUTE, SAND = "#0A0C12", "#141824", "#262B38", "#9AA3B2", "#F6EFE3"
LAGOON, CORAL, YELLOW = "#3CC8C4", "#F2784B", "#F5C400"


def write(name, body):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(body.strip() + "\n")


def svg(vb, inner, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" '
            f'aria-label="{title}"><title>{title}</title>\n{inner}\n</svg>')


# ---------- the round paddle k (viewBox 0 0 100 100) ----------
def k_master(sail, stem):
    return (f'<path d="M33 58C36 42 52 32 78 24C74 42 60 54 33 58Z" fill="{sail}" stroke="{sail}" '
            f'stroke-width="3" stroke-linejoin="round"/>'
            f'<path d="M28 12V80" stroke="{stem}" stroke-width="13" stroke-linecap="round" fill="none"/>'
            f'<path d="M36 60Q52 64 64 80" stroke="{stem}" stroke-width="12" stroke-linecap="round" fill="none"/>')


def k_small(sail, stem):
    # optical version for 16-47 px: shorter, thicker strokes, simpler sail
    return (f'<path d="M37 50C40 36 54 26 76 18C72 36 60 46 37 50Z" fill="{sail}" stroke="{sail}" '
            f'stroke-width="4" stroke-linejoin="round"/>'
            f'<path d="M30 18V62" stroke="{stem}" stroke-width="15" stroke-linecap="round" fill="none"/>'
            f'<path d="M36 56Q50 59 62 63" stroke="{stem}" stroke-width="15" stroke-linecap="round" fill="none"/>')


def wave(x0, x1, y, half=20, amp=6):
    """Repeating wave from x0 to x1 (quadratic humps of width `half`)."""
    d = f"M{x0:g} {y:g}Q{x0 + half / 2:g} {y - amp:g} {x0 + half:g} {y:g}"
    x = x0 + half
    while x + half <= x1 + 0.01:
        x += half
        d += f"T{x:g} {y:g}"
    return d


def line(d, colour, width, dashed=False):
    dash = ' stroke-dasharray="7 6"' if dashed else ""
    return (f'<path d="{d}" stroke="{colour}" stroke-width="{width:g}" stroke-linecap="round"'
            f'{dash} fill="none"/>')


MASTER_WAVE = wave(10, 90, 90)          # M10 90Q20 84 30 90T50 90T70 90T90 90
SMALL_WAVE = "M20 86Q50 76 80 86"       # one bump, for small sizes

# product -> sail, stem, line colour, line width factor, dashed, title, ground for icons
P = {
    "kiri":    dict(sail=LAGOON, stem=SAND,  line=LAGOON, lw=1.0, dash=False, title="kiri",         tile=NIGHT),
    "taxi":    dict(sail=YELLOW, stem=SAND,  line=YELLOW, lw=1.0, dash=False, title="kiri taxi",    tile=NIGHT),
    "driver":  dict(sail=NIGHT,  stem=NIGHT, line=NIGHT,  lw=1.0, dash=False, title="kiri driver",  tile=YELLOW),
    "admin":   dict(sail=MUTE,   stem=SAND,  line=SAND,   lw=0.5, dash=False, title="kiri admin",   tile=NIGHT),
    "errands": dict(sail=LAGOON, stem=SAND,  line=LAGOON, lw=1.0, dash=True,  title="kiri errands", tile=NIGHT),
    "kirios":  dict(sail=CORAL,  stem=SAND,  line=CORAL,  lw=1.0, dash=False, title="kiriOS",       tile=NIGHT),
}
# icon tiles: colour-ground icons (driver yellow, admin sand, kiriOS coral) use a night k, as on the board
ICON = {
    "kiri":    dict(tile=NIGHT,  sail=LAGOON, stem=SAND,  line=LAGOON, edge=True),
    "taxi":    dict(tile=NIGHT,  sail=YELLOW, stem=SAND,  line=YELLOW, edge=True),
    "driver":  dict(tile=YELLOW, sail=NIGHT,  stem=NIGHT, line=NIGHT,  edge=False),
    "admin":   dict(tile=SAND,   sail=NIGHT,  stem=NIGHT, line=NIGHT,  edge=False, thin=True),
    "errands": dict(tile=NIGHT,  sail=LAGOON, stem=SAND,  line=LAGOON, edge=True, dash=True),
    "kirios":  dict(tile=CORAL,  sail=NIGHT,  stem=NIGHT, line=NIGHT,  edge=False),
}

for key, p in P.items():
    t = p["title"]
    mark = k_master(p["sail"], p["stem"]) + line(MASTER_WAVE, p["line"], 8 * p["lw"], p["dash"])
    write(f"k-mark-{key}.svg", svg("0 0 100 100", mark, f"{t} mark"))
    small = k_small(p["sail"], p["stem"]) + line(SMALL_WAVE, p["line"], 14 * max(p["lw"], 0.7), False)
    write(f"k-mark-small-{key}.svg", svg("0 0 100 100", small, f"{t} mark (small)"))

for key, i in ICON.items():
    t = P[key]["title"]
    edge = f' stroke="{LINE}" stroke-width="2"' if i["edge"] else ""
    tile = f'<rect x="1" y="1" width="98" height="98" rx="22" fill="{i["tile"]}"{edge}/>'
    lw = 5 if i.get("thin") else 9
    body = (tile + '<g transform="translate(15 13) scale(.7)">' + k_master(i["sail"], i["stem"])
            + line(MASTER_WAVE, i["line"], lw, i.get("dash", False)) + "</g>")
    write(f"k-icon-{key}.svg", svg("0 0 100 100", body, f"{t} app icon"))
    slw = 9 if i.get("thin") else 13
    small = (tile + '<g transform="translate(9 9) scale(.78)"><g transform="translate(-4 -3) scale(1.15)">'
             + k_small(i["sail"], i["stem"]) + "</g>"
             + line("M10 90Q30 78 50 90T90 90", i["line"], slw) + "</g>")
    write(f"k-icon-small-{key}.svg", svg("0 0 100 100", small, f"{t} app icon (small)"))

# ---------- lockups: k + wordmark on one continuous line ----------
src = os.path.join(OUT, "fonts", "PlusJakartaSans[wght].ttf")
inst = {wt: instancer.instantiateVariableFont(TTFont(src), {"wght": wt}) for wt in (800, 500)}
UPM = inst[800]["head"].unitsPerEm


def run(text, wt, x, base, size, track):
    f = inst[wt]
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]
    sc = size / UPM
    out, bp = [], BoundsPen(gs)
    for n, ch in enumerate(text):
        gn = cmap[ord(ch)]
        sp = SVGPathPen(gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        gs[gn].draw(TransformPen(sp, (sc, 0, 0, -sc, x, base)))
        gs[gn].draw(TransformPen(bp, (sc, 0, 0, -sc, x, base)))
        out.append(sp.getCommands())
        x += hmtx[gn][0] * sc + (track * size if n < len(text) - 1 else 0)
    return " ".join(out), x, bp.bounds


WORD = {"kiri": "", "taxi": "taxi", "driver": "driver", "admin": "admin", "errands": "errands", "kirios": "OS"}
for key, p in P.items():
    on_yellow = key == "driver"
    word_main = NIGHT if on_yellow else SAND
    word_prod = NIGHT if on_yellow else (CORAL if key == "kirios" else MUTE)
    size, base, x0 = 72, 74, 88
    d1, x, b1 = run("kiri", 800, x0, base, size, -0.045)
    parts = [f'<path d="{d1}" fill="{word_main}"/>']
    right = b1[2]
    if WORD[key]:
        gap = 0.02 if key == "kirios" else 0.2
        d2, _, b2 = run(WORD[key], 500, x + gap * size, base, size, -0.02)
        parts.append(f'<path d="{d2}" fill="{word_prod}"/>')
        right = b2[2]
    width = round(right + 10)
    k = f'<g transform="translate(2 8) scale(.9)">{k_master(p["sail"], p["stem"])}</g>'
    ln = line(wave(6, width - 6, 86, half=19), p["line"], 7 * p["lw"], p["dash"])
    note = " (for yellow grounds)" if on_yellow else ""
    write(f"k-lockup-{key}.svg", svg(f"0 0 {width} 100", k + "".join(parts) + ln, f"{p['title']} lockup{note}"))

print("ok")
