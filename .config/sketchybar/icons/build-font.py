#!/usr/bin/env python3
"""Build with Python + fonttools, using the installed upstream app font."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
source = Path(sys.argv[1]) if len(sys.argv) > 1 else (
    Path.home() / "Library/Fonts/sketchybar-app-font.ttf"
)
font = TTFont(source)
glyph_name = "herdr"
codepoint = 0xE000
assert codepoint not in font.getBestCmap(), "Herdr codepoint already in use"
units = font["head"].unitsPerEm
width = round(units * 1.411)
pen = TTGlyphPen(font.getGlyphSet())
outline = Cu2QuPen(pen, max_err=1, reverse_direction=False)
transform = TransformPen(
    outline, (units / 5120, 0, 0, units / 5120, (width - units) / 2, 0)
)
# The source group uses translate(0 512) scale(.1 -.1). Combined with
# SVG-to-font Y inversion, this is a positive scale of units / 5120.
# SVGPath.draw does not apply ancestor group transforms.
svg = ET.parse(HERE / "herdr.svg")
group = svg.find(".//{http://www.w3.org/2000/svg}g")
assert group.get("transform") == "translate(0 512) scale(.1 -.1)"
for path in group.findall("{http://www.w3.org/2000/svg}path"):
    parse_path(path.attrib["d"], transform)
font["glyf"][glyph_name] = pen.glyph()
font["hmtx"][glyph_name] = (width, round((width - units) / 2))
font.setGlyphOrder(list(font["glyf"].glyphOrder))
for table in font["cmap"].tables:
    if table.isUnicode():
        table.cmap[codepoint] = glyph_name
# Kasm uses plain paths and a non-zero viewBox origin.
kasm = ET.parse(HERE / "kasm.svg").getroot()
x, y, w, h = map(float, kasm.attrib["viewBox"].split())
scale = units / max(w, h)
pen = TTGlyphPen(font.getGlyphSet())
outline = Cu2QuPen(pen, max_err=1, reverse_direction=False)
transform = TransformPen(
    outline,
    (scale, 0, 0, -scale, (width - w * scale) / 2 - x * scale,
     (units - h * scale) / 2 + (y + h) * scale),
)
for path in kasm.findall("{http://www.w3.org/2000/svg}path"):
    parse_path(path.attrib["d"], transform)
assert 0xE001 not in font.getBestCmap(), "Kasm codepoint already in use"
font["glyf"]["kasm"] = pen.glyph()
font["hmtx"]["kasm"] = (width, round((width - w * scale) / 2))
font.setGlyphOrder(list(font["glyf"].glyphOrder))
for table in font["cmap"].tables:
    if table.isUnicode():
        table.cmap[0xE001] = "kasm"

for record in font["name"].names:
    if record.nameID in (1, 3, 4, 6, 16):
        value = "dotfiles-app-font"
        record.string = value.encode(record.getEncoding())
font.save(HERE / "dotfiles-app-font.ttf")
