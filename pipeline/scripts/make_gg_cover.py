#!/usr/bin/env python3
"""Pre-composite the Vós sois baliza cover artwork to exact A5.

The artwork (Vos_Sois_Baliza_Germano_Guilherme.png, 736x1055, aspect
0.6976) is slightly TALLER than A5 (0.705). render_booklets.build_cover_image
scales to full WIDTH (1480 px -> 2122 px tall) and bottom-aligns, which
would crop ~22 px (of 2100) off the top of a finished user-supplied
design. So the cover is pre-composited here onto an exact-A5 canvas,
letterboxed with the artwork's own border green (sampled: the outer
edge is a uniform (73, 162, 89); 0.0% near-white, verified 2026-12-13),
and build_cover_image becomes an exact pass-through for it (trim is a
no-op, resize 1480x2100 -> 1480x2100, paste at y=0).
"""
import os
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
SRC = os.path.join(REPO, "pipeline/data/"
                   "Vos_Sois_Baliza_Germano_Guilherme.png")
OUT = os.path.join(REPO, "pipeline/data/vos-sois-baliza_cover.png")
COVER_PX = (1480, 2100)   # must match render_booklets.COVER_PX (254 dpi A5)
GREEN = (73, 162, 89)     # the artwork's border green (edge pixels)


def main():
    art = Image.open(SRC).convert("RGB")
    W, H = art.size
    cw, ch = COVER_PX
    canvas = Image.new("RGB", (cw, ch), GREEN)
    # scale to full HEIGHT (never full width — that would crop)
    s = ch / H
    fw = int(round(W * s))
    fg = art.resize((fw, ch), Image.LANCZOS)
    canvas.paste(fg, ((cw - fw) // 2, 0))
    canvas.save(OUT)
    print(f"wrote {OUT}  ({cw}x{ch}; artwork {fw}x{ch}, "
          f"letterbox {(cw - fw) // 2}px/side)")


if __name__ == "__main__":
    main()
