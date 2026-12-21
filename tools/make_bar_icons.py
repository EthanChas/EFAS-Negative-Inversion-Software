"""Make the PNG files for the buttons under the picture (Reset, Peaking, Zones, HQ, Before & After, Grain focuser loupe, the mask buttons): python tools/make_bar_icons.py

The program never draws these: it loads the .png files this script writes into the symbols folder (see desktop/view/panel_icons.py, `file_icon`). This is only the
author's tool, like tools/export_symbols.py; run it again after changing a glyph, then look at the PNGs. Each icon is written twice: `bar-<name>.png` with a dark glyph (for light
themes) and `bar-<name>-light.png` with a light glyph (for dark themes), 48 x 48 pixels on a 24-unit grid with 2-unit strokes, the same style as the Lucide icons.
Needs Pillow."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "symbols"
SIZE = 48                    # pixels of the finished file
SUPER = 8                    # drawn this many times larger, then reduced, for smooth edges
UNIT = SIZE * SUPER / 24     # pixels of the big canvas per unit of the 24 grid
STROKE = 2.0
FONT = Path("C:/Windows/Fonts/arialbd.ttf")


def u(v: float) -> float:
    return v * UNIT


def line(d: ImageDraw.ImageDraw, points: list, colour: tuple) -> None:
    """A polyline with round ends and joints, `STROKE` units thick."""
    pts = [(u(x), u(y)) for x, y in points]
    w = round(u(STROKE))
    d.line(pts, fill=colour, width=w, joint="curve")
    r = w / 2
    for x, y in pts:
        d.ellipse((x - r, y - r, x + r, y + r), fill=colour)


def glyph_reset(d, c):
    for a, b, k in (((3, 8), (3, 3), (8, 3)), ((16, 3), (21, 3), (21, 8)), ((21, 16), (21, 21), (16, 21)), ((8, 21), (3, 21), (3, 16))):
        line(d, [a, b, k], c)
    d.rectangle((u(9), u(9), u(15), u(15)), fill=c)


def glyph_peaking(d, c):
    line(d, [(2, 20), (8, 5), (13, 14), (16.5, 9), (22, 20), (2, 20)], c)
    d.ellipse((u(15), u(14), u(19), u(18)), fill=c)                # the part marked as sharp


def glyph_zones(d, c):
    d.rectangle((u(2), u(5), u(8.5), u(19)), fill=c)                                  # a black zone,
    d.rectangle((u(8.5), u(5), u(15.5), u(19)), fill=c[:3] + (110,))                  # a middle grey,
    d.rounded_rectangle((u(2), u(5), u(22), u(19)), radius=u(2), outline=c, width=round(u(STROKE)))      # and a light one, in a frame


def glyph_hq(d, c):
    d.rounded_rectangle((u(2), u(5), u(22), u(19)), radius=u(3), outline=c, width=round(u(STROKE)))
    font = ImageFont.truetype(str(FONT), round(u(9.5)))
    d.text((u(12), u(12.3)), "HQ", font=font, fill=c, anchor="mm")


def glyph_split(d, c):
    d.rectangle((u(4), u(5), u(12), u(19)), fill=c[:3] + (95,))      # the "before" half, shaded
    d.rounded_rectangle((u(3), u(4), u(21), u(20)), radius=u(2), outline=c, width=round(u(STROKE)))
    line(d, [(12, 4), (12, 20)], c)
    d.ellipse((u(9.6), u(9.6), u(14.4), u(14.4)), fill=c)             # the divider's handle


def glyph_loupe(d, c):
    r = round(u(STROKE))
    d.ellipse((u(3), u(3), u(16), u(16)), outline=c, width=r)         # the glass,
    line(d, [(14.2, 14.2), (21, 21)], c)                                # its handle,
    line(d, [(6.4, 9.5), (6.4, 8.6), (7.4, 6.8), (9.2, 6.2)], c)       # and a glint on the lens


def thick(d, p1, p2, width_units: float, colour: tuple) -> None:
    """A straight bar with round ends, `width_units` thick."""
    (x1, y1), (x2, y2) = (u(p1[0]), u(p1[1])), (u(p2[0]), u(p2[1]))
    w = u(width_units)
    d.line([(x1, y1), (x2, y2)], fill=colour, width=round(w))
    r = w / 2
    for x, y in ((x1, y1), (x2, y2)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=colour)


def glyph_mask_brush(d, c):
    """A paintbrush on a diagonal: a slim handle, a wide ferrule, and a full head of bristles that tapers to a point at the lower left."""
    import math

    ox, oy = 21.4, 2.6                                   # the end of the handle
    dx, dy = -1 / math.sqrt(2), 1 / math.sqrt(2)         # along the brush, toward the tip
    nx, ny = 1 / math.sqrt(2), 1 / math.sqrt(2)          # across it

    def at(t, w=0.0):
        return (ox + dx * t + nx * w, oy + dy * t + ny * w)

    thick(d, at(0), at(10.5), 2.4, c)                    # the handle
    d.polygon([(u(x), u(y)) for x, y in (at(11.5, -2.7), at(15.0, -2.7), at(15.0, 2.7), at(11.5, 2.7))], fill=c)       # the ferrule
    profile = [(15.8, 2.9), (18.0, 3.6), (20.5, 3.4), (22.8, 2.2), (24.6, 0.9), (25.8, 0.0)]                      # half-widths of the head along its length
    outline = [at(t, w) for t, w in profile] + [at(t, -w) for t, w in reversed(profile)]
    d.polygon([(u(x), u(y)) for x, y in outline], fill=c)
    gap = tuple(c[:3]) + (0,)
    d.line([(u(x), u(y)) for x, y in (at(15.4, -3.0), at(15.4, 3.0))], fill=gap, width=round(u(0.7)))                # a thin gap between ferrule and bristles


def glyph_mask_gradient(d, c):
    """A swatch that fades smoothly from solid on the left to nothing on the right, in a frame, with an arrow showing the direction."""
    left, top, right, bottom = u(2.5), u(4.5), u(21.5), u(19.5)
    ramp = Image.new("RGBA", (round(right - left), round(bottom - top)), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ramp)
    width = ramp.size[0]
    for x in range(width):
        rd.line([(x, 0), (x, ramp.size[1])], fill=c[:3] + (round(255 * (1 - x / (width - 1)) ** 1.0),))
    d._image.alpha_composite(ramp, (round(left), round(top)))
    d.rounded_rectangle((left, top, right, bottom), radius=u(2), outline=c, width=round(u(STROKE)))


def glyph_hist_mini(d, c):
    """A picture frame with a small histogram in its top right corner: the histogram panel turned into the mini histogram."""
    r = round(u(STROKE))
    d.rounded_rectangle((u(2.5), u(4), u(21.5), u(20)), radius=u(2.5), outline=c, width=r)
    d.rounded_rectangle((u(11.5), u(6.5), u(19.5), u(12.5)), radius=u(1.2), fill=c[:3] + (70,))      # the little graph's panel
    for i, top in enumerate((10.6, 8.4, 9.6, 7.4)):                                                   # four bars of it
        x = 12.6 + i * 1.8
        d.rectangle((u(x), u(top), u(x + 1.1), u(12.0)), fill=c)
    d.line([(u(4.6), u(17.4)), (u(8.4), u(14.2)), (u(11.0), u(16.2)), (u(14.2), u(13.8))], fill=c, width=round(u(1.4)), joint="curve")     # a hint of the picture below


def glyph_mask_show(d, c):
    """The picture with a mask on it: a framed picture, a solid shape where the mask lets the module act and a faint halo for its feathered edge (the button in a module's header that shows the mask)."""
    r = round(u(STROKE))
    d.ellipse((u(6.0), u(5.6), u(18.8), u(18.4)), fill=c[:3] + (55,))                      # the feathered edge
    d.ellipse((u(8.6), u(8.2), u(16.2), u(15.8)), fill=c)                                   # the mask itself
    d.rounded_rectangle((u(2.5), u(4), u(21.5), u(20)), radius=u(2.5), outline=c, width=r)    # the picture's frame


ICONS = {"reset": glyph_reset, "peaking": glyph_peaking, "zones": glyph_zones, "hq": glyph_hq, "split": glyph_split, "loupe": glyph_loupe, "mask-brush": glyph_mask_brush, "mask-gradient": glyph_mask_gradient, "hist-mini": glyph_hist_mini, "mask-show": glyph_mask_show}
COLOURS = {"": (38, 38, 38, 255), "-light": (236, 236, 236, 255)}


def make(name: str, suffix: str) -> Image.Image:
    big = Image.new("RGBA", (SIZE * SUPER, SIZE * SUPER), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    drawer = ICONS[name]
    drawer(d, COLOURS[suffix])
    return big.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> None:
    for name in ICONS:
        for suffix in COLOURS:
            path = OUT / f"{name if name.startswith(('mask-', 'hist-')) else 'bar-' + name}{suffix}.png"
            make(name, suffix).save(path)
            print("wrote", path.name)


if __name__ == "__main__":
    sys.exit(main())
