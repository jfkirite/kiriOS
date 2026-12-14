import json, os, sys
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen

OUT = sys.argv[1]
FONTS = os.path.join(OUT, "fonts")
C = dict(night="#0A0C12", deep="#141824", line="#262B38", mute="#9AA3B2",
         sand="#F6EFE3", lagoon="#3CC8C4", deeplagoon="#0A6E70", ocean="#0B3954",
         coral="#F2784B", yellow="#F5C400")
SAILS = {"coral": (C["coral"], "#B9472A"), "yellow": (C["yellow"], "#B38A00"),
         "lagoon": (C["lagoon"], C["deeplagoon"])}

def w(name, body):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(body.strip() + "\n")

def svg(vb, inner, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" '
            f'aria-label="{title}"><title>{title}</title>\n{inner}\n</svg>')

# ---------- marks ----------
def mark_standard(sail, hull=C["sand"], wave=C["lagoon"], wave_op=1):
    return (f'<path d="M39 68 L37 8 C47 31 61 43 86 49 Z" fill="{sail}"/>'
            f'<path d="M37 6 L40.5 76" stroke="{hull}" stroke-width="4" stroke-linecap="round" fill="none"/>'
            f'<path d="M10 73 H90 L81 87 H21 Z" fill="{hull}"/>'
            f'<path d="M8 95 Q20 89 32 95 T56 95 T80 95 T96 94" stroke="{wave}" stroke-width="4" '
            f'stroke-linecap="round" fill="none"' + (f' opacity="{wave_op}"' if wave_op != 1 else '') + '/>')

def mark_small(sail, hull=C["sand"]):
    # no wave, thick mast, shapes enlarged to fill the box; reads at 16 px
    return (f'<path d="M41 67 L37 9 C49 34 66 46 97 52 Z" fill="{sail}"/>'
            f'<path d="M37 5 L39.5 77" stroke="{hull}" stroke-width="8" stroke-linecap="round" fill="none"/>'
            f'<path d="M2 75 H98 L86 96 H14 Z" fill="{hull}"/>')

names = {"coral": "kiriOS", "yellow": "Kiri Taxi", "lagoon": "kiri"}
for k, (s, _) in SAILS.items():
    w(f"mark-standard-{k}.svg", svg("0 0 100 100", mark_standard(s), f"{names[k]} mark"))
    w(f"mark-small-{k}.svg", svg("0 0 100 100", mark_small(s), f"{names[k]} mark (small)"))

# ---------- detailed vaka ----------
def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return tuple(u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d for a, b, c, d in zip(p0, p1, p2, p3))

def sail_path(base, top, sc):
    # same curve as the mark sail: relative to mast top (37,8): (+10,+23) (+24,+35) (+49,+41)
    c1 = (top[0] + 10*sc, top[1] + 23*sc); c2 = (top[0] + 24*sc, top[1] + 35*sc)
    e = (top[0] + 49*sc, top[1] + 41*sc)
    d = f"M{base[0]:.1f} {base[1]:.1f} L{top[0]:.1f} {top[1]:.1f} C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {e[0]:.1f} {e[1]:.1f} Z"
    seams = []
    for t in (0.28, 0.52, 0.76):
        p = bez(top, c1, c2, e, t)
        seams.append(f"M{base[0]:.1f} {base[1]:.1f} L{p[0]:.1f} {p[1]:.1f}")
    return d, seams, e

def wave(y, x0, x1, amp, period, phase=0):
    half = period / 2
    x = x0 - phase
    d = f"M{x:.1f} {y:.1f} Q{x+half/2:.1f} {y-amp:.1f} {x+half:.1f} {y:.1f}"
    x += half
    while x + half <= x1:
        x += half
        d += f" T{x:.1f} {y:.1f}"
    return d

def vaka(k):
    s, dark = SAILS[k]
    sand, sand2, sand3 = C["sand"], "#D9CFBE", "#BDB2A0"
    g = f"sail-{k}"
    main_d, main_seams, main_clew = sail_path((72, 116), (66, 14), 1.7)
    rear_d, rear_seams, rear_clew = sail_path((35, 120), (31, 50), 1.18)
    o = []
    o.append(f'<defs><linearGradient id="{g}" x1="0" y1="0" x2="1" y2="1">'
             f'<stop offset="0.15" stop-color="{s}"/><stop offset="1" stop-color="{dark}"/></linearGradient>'
             f'<linearGradient id="{g}-r" x1="0" y1="0" x2="1" y2="1">'
             f'<stop offset="0" stop-color="{s}"/><stop offset="1" stop-color="{dark}"/></linearGradient></defs>')
    # rigging (behind sails)
    rig = f'stroke="{sand}" stroke-width="0.9" stroke-linecap="round" fill="none" opacity="0.55"'
    o.append(f'<path d="M66 14 L186 136 M66 14 L16 134 M31 50 L13 134 M{main_clew[0]:.1f} {main_clew[1]:.1f} L168 134 M{rear_clew[0]:.1f} {rear_clew[1]:.1f} L64 120" {rig}/>')
    # rear sail + mast
    o.append(f'<path d="{rear_d}" fill="url(#{g}-r)" opacity="0.9"/>')
    o.append(f'<path d="{" ".join(rear_seams)}" stroke="{dark}" stroke-width="0.8" opacity="0.55" fill="none"/>')
    o.append(f'<path d="M30.5 48 L35.5 124" stroke="{sand2}" stroke-width="2.6" stroke-linecap="round"/>')
    # back hull (second hull, behind)
    o.append(f'<path d="M24 125 H178 L171 138 H31 Z" fill="{sand3}"/>')
    # platform + deck house
    o.append(f'<path d="M30 119 H168 V125 H30 Z" fill="{sand2}"/>')
    o.append(f'<path d="M122 108 H146 V119 H122 Z" fill="{sand2}"/>'
             f'<path d="M118 109.5 L134 97 L150 109.5 Z" fill="{sand}"/>'
             f'<path d="M131 112 H137 V119 H131 Z" fill="{C["night"]}" opacity="0.55"/>')
    # main sail + mast
    o.append(f'<path d="{main_d}" fill="url(#{g})"/>')
    o.append(f'<path d="{" ".join(main_seams)}" stroke="{dark}" stroke-width="0.9" opacity="0.6" fill="none"/>')
    o.append(f'<path d="M65.5 11 L72.5 122" stroke="{sand}" stroke-width="3.4" stroke-linecap="round"/>')
    # front hull (sand trapezoid from the mark, with a lashing stripe)
    o.append(f'<path d="M10 134 H190 L173 157 H27 Z" fill="{sand}"/>')
    o.append(f'<path d="M20 141 H180" stroke="{sand3}" stroke-width="1.2" opacity="0.8"/>')
    # three-line layered sea
    o.append(f'<path d="{wave(167, 6, 194, 5, 30, 0)}" stroke="{C["lagoon"]}" stroke-width="3.4" stroke-linecap="round" fill="none"/>')
    o.append(f'<path d="{wave(178, 14, 186, 4.5, 30, 10)}" stroke="{C["deeplagoon"]}" stroke-width="3.2" stroke-linecap="round" fill="none"/>')
    o.append(f'<path d="{wave(189, 24, 176, 4, 30, 3)}" stroke="#1B6A93" stroke-width="3" stroke-linecap="round" fill="none"/>')
    return "\n".join(o)

for k in SAILS:
    w(f"vaka-detailed-{k}.svg", svg("0 0 200 200", vaka(k), f"{names[k]} vaka"))

# ---------- driver app icon ----------
inner = (f'<rect width="100" height="100" rx="22" fill="{C["yellow"]}"/>'
         f'<g transform="translate(14 12) scale(0.72)">'
         + mark_standard(C["night"], hull=C["night"], wave=C["night"], wave_op=0.55) + '</g>')
w("icon-driver-app.svg", svg("0 0 100 100", inner, "Kiri Driver app icon"))

# ---------- wordmarks ----------
src = os.path.join(FONTS, "PlusJakartaSans[wght].ttf")
inst = {}
for wt in (800, 500):
    f = TTFont(src); inst[wt] = instancer.instantiateVariableFont(f, {"wght": wt})
UPM = inst[800]["head"].unitsPerEm

def run(text, wt, x, base, size, track=-0.045):
    f = inst[wt]; gs = f.getGlyphSet(); cmap = f.getBestCmap(); hmtx = f["hmtx"]
    sc = size / UPM; d = []; bp = BoundsPen(gs); 
    for i, ch in enumerate(text):
        gn = cmap[ord(ch)]
        sp = SVGPathPen(gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        gs[gn].draw(TransformPen(sp, (sc, 0, 0, -sc, x, base)))
        gs[gn].draw(TransformPen(bp, (sc, 0, 0, -sc, x, base)))
        d.append(sp.getCommands())
        x += hmtx[gn][0] * sc + (track * size if i < len(text) - 1 else 0)
    return " ".join(d), x, bp.bounds

def wordmark(prod, gap, x0=0, base=0, size=100):
    d1, x, b1 = run("kiri", 800, x0, base, size)
    d2, x2, b2 = run(prod, 500, x + gap * size, base, size, track=-0.02)
    return d1, d2, (min(b1[0], b2[0]), min(b1[1], b2[1]), max(b1[2], b2[2]), max(b1[3], b2[3]))

WM = {"kirios": ("OS", 0.04, "kiriOS"), "kiritaxi": ("taxi", 0.22, "Kiri Taxi"),
      "kiridriver": ("driver", 0.22, "Kiri Driver")}
info = {}
for key, (prod, gap, title) in WM.items():
    d1, d2, b = wordmark(prod, gap)
    pad = 4
    vb = f"{b[0]-pad:.1f} {b[1]-pad:.1f} {b[2]-b[0]+2*pad:.1f} {b[3]-b[1]+2*pad:.1f}"
    inner = f'<path d="{d1}" fill="{C["sand"]}"/>\n<path d="{d2}" fill="{C["mute"]}"/>'
    w(f"wordmark-{key}.svg", svg(vb, inner, title))
    info[key] = (d1, d2, b)

# ---------- lockups: mark (0..100) + wordmark, baseline on hull bottom ----------
for key, k in (("kirios", "coral"), ("kiritaxi", "yellow")):
    prod, gap, title = WM[key]
    size = 84  # 'k' ascender ~ 67 units, hull bottom at 87
    d1, d2, b = wordmark(prod, gap, x0=110, base=87, size=size)
    inner = (mark_standard(SAILS[k][0]) + f'\n<path d="{d1}" fill="{C["sand"]}"/>\n<path d="{d2}" fill="{C["mute"]}"/>')
    w(f"lockup-{key}.svg", svg(f"0 0 {b[2]+6:.1f} 100", inner, title))

print("ok")
