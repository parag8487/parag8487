#!/usr/bin/env python3
"""One-time: shrink JetBrains Mono to the characters the cards use.

    pip install fonttools brotli
    python scripts/subset_fonts.py <folder with JetBrainsMono*-Regular/-Bold .ttf>

Writes assets/fonts/jbm-400.woff2 and jbm-700.woff2 (a few KB each), which
generate.py embeds in every card so they render identically on every OS.
JetBrains Mono is licensed under the SIL Open Font License 1.1.
"""
import json
import sys
from pathlib import Path

from fontTools import subset

OUT = Path(__file__).resolve().parent.parent / "assets" / "fonts"
PORTRAIT_RAMP = " .,:;-=+*cxoO#%@"  # must match generate.py / make_ascii.py
TEXT = "".join(chr(c) for c in range(0x20, 0x7F)) + "›◆§·•●○✓✔↗→←↑★☆─│█▍▌▐░▒▓…—–’“”"


def main(src: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    folder = Path(src)
    for weight, style in ((400, "Regular"), (700, "Bold")):
        ttf = next(folder.glob(f"JetBrainsMono*-{style}.ttf"))
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = []
        opts.hinting = False
        opts.desubroutinize = True
        font = subset.load_font(str(ttf), opts)
        sub = subset.Subsetter(opts)
        sub.populate(text=TEXT)
        sub.subset(font)
        dest = OUT / f"jbm-{weight}.woff2"
        subset.save_font(font, str(dest), opts)
        print(f"{ttf.name} -> {dest.name} ({dest.stat().st_size // 1024} KB)")
        if weight == 400:
            export_glyphs(ttf)


def export_glyphs(ttf: Path) -> None:
    """Portrait characters as vector outlines, so the cartoon renders as shapes
    (pure white everywhere) instead of text (colour-fringed on Windows)."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.ttLib import TTFont

    font = TTFont(str(ttf))
    cmap, gs = font.getBestCmap(), font.getGlyphSet()
    glyphs = {}
    for ch in PORTRAIT_RAMP.strip():
        pen = SVGPathPen(gs, ntos=lambda v: f"{v:.0f}")
        gs[cmap[ord(ch)]].draw(pen)
        glyphs[ch] = pen.getCommands()
    data = {"unitsPerEm": font["head"].unitsPerEm, "glyphs": glyphs}
    (OUT / "glyphs.json").write_text(json.dumps(data), encoding="utf-8")
    print(f"exported {len(glyphs)} portrait glyph outlines -> glyphs.json")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: subset_fonts.py <font folder>")
    main(sys.argv[1])
