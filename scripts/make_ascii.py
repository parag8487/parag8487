#!/usr/bin/env python3
"""Turn your profile picture into the character art shown in the neofetch card.

Run once locally whenever you change your picture:
    pip install pillow
    python scripts/make_ascii.py path/to/avatar.jpg

Writes assets/portrait.json: a grid of characters plus the colour of the
picture under each one. Brighter areas get denser characters, so the art
reads well on the dark card, and generate.py draws every character in its
own colour, like neofetch does with an image.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

RAMP = " .,:;-=+*cxoO#%@"  # sparse -> dense; must match generate.py
COLS = 86
OUT = Path(__file__).resolve().parent.parent / "assets" / "portrait.json"


def main(src: str) -> None:
    img = Image.open(src).convert("RGB")
    # A glyph is ~1.55x taller than wide, so fewer rows keep the proportions.
    rows = round(COLS * img.height / img.width / 1.55)
    color = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.35)).enhance(1.1)
    color = color.resize((COLS, rows), Image.LANCZOS).load()
    gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    edges = gray.filter(ImageFilter.FIND_EDGES).resize((COLS, rows), Image.LANCZOS).load()
    lum = gray.resize((COLS, rows), Image.LANCZOS).load()

    chars, colors = [], []
    for y in range(rows):
        line, cols = "", []
        for x in range(COLS):
            # Never fully empty (keeps the picture solid), outlines a bit denser.
            d = 0.74 + 0.26 * (lum[x, y] / 255) + 0.2 * (edges[x, y] / 255)
            # Soft vignette: fade towards the card's dark background away from the
            # centre, so the face stands out instead of the busy backdrop.
            r = ((x / COLS - 0.5) ** 2 / 0.20 + (y / rows - 0.45) ** 2 / 0.26) ** 0.5
            v = max(0.0, min(1.0, 1.55 - r))
            if v < 0.08:
                line += " "
                cols.append("000000")
                continue
            d *= 0.75 + 0.25 * v
            line += RAMP[min(len(RAMP) - 1, max(1, int(min(1, d) * len(RAMP))))]
            cols.append("%02x%02x%02x" % tuple(min(255, int(c * 1.12 * (0.3 + 0.7 * v))) for c in color[x, y]))
        chars.append(line)
        colors.append("".join(cols))
    OUT.write_text(json.dumps({"cols": COLS, "rows": rows, "chars": chars, "colors": colors}), encoding="utf-8")
    print(f"wrote {OUT} ({COLS}x{rows})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: make_ascii.py <image>")
    main(sys.argv[1])
