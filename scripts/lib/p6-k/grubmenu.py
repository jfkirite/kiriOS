#!/usr/bin/env python3
"""kiriOS test harness only: does a QEMU screendump (PPM) show the GRUB menu?

    grubmenu.py SCREEN.ppm   -> prints "menu" or "other"

The GRUB 2.16 gfxterm menu on the kiriOS test images is black with one
highlighted entry: a light grey bar (about 154,154,154) across almost the
whole width (calibrated on docs/test-results/phase6/logs/k/K3a-uefi/
safety-boot-*.png). Firmware, the kernel and the Plymouth splash never draw
such a bar. Used by scripts/test-update-k.sh K12 to press Down + Enter.
"""
import sys


def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    parts, pos = [], 0
    while len(parts) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b"#":
            while data[pos:pos + 1] != b"\n":
                pos += 1
            continue
        start = pos
        while not data[pos:pos + 1].isspace():
            pos += 1
        parts.append(data[start:pos])
    pos += 1
    if parts[0] != b"P6":
        raise ValueError("not a P6 PPM")
    w, h = int(parts[1]), int(parts[2])
    return w, h, data[pos:pos + w * h * 3]


def is_menu(w, h, px):
    bar_rows = 0
    for y in range(0, h // 3):                 # the highlight starts near the top
        row = px[y * w * 3:(y + 1) * w * 3]
        grey = 0
        for x in range(0, w, 4):
            r, g, b = row[x * 3], row[x * 3 + 1], row[x * 3 + 2]
            if 110 <= r <= 210 and abs(r - g) < 12 and abs(r - b) < 12:
                grey += 1
        if grey * 4 >= w * 0.85:
            bar_rows += 1
    return 8 <= bar_rows <= 40                  # one text line high


def main():
    w, h, px = read_ppm(sys.argv[1])
    print("menu" if is_menu(w, h, px) else "other")


if __name__ == "__main__":
    main()
