"""What a module's (?) says, as data: a short top that anyone can read in a few seconds, and an advanced part that is folded away until it is asked for.

    Name
    Short description     one or two sentences
    When it is used       a few real situations
    Why it is used        what it does better than the other ways, with a real example

    Advanced              titled blocks of text (controls, how it works, the maths) and, where a picture helps, a graph named in `graph`

The window that shows it is desktop/view/module_help_dialog.py; the numbers of a graph are worked out here, so they can be tested. A module without an entry keeps its single block of help text.
"""
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Block:
    """A titled piece of the advanced part. `text` is plain text with blank lines between paragraphs; a line that starts with "- " is a bullet; a line that starts with four spaces is set in a
    fixed-width font (an equation). `graph` names a picture drawn after the text ("" for none)."""
    title: str
    text: str
    graph: str = ""


@dataclass(frozen=True)
class ModuleHelp:
    name: str
    summary: str
    when: tuple[str, ...]          # each is one real situation
    why: tuple[str, ...]
    advanced: tuple[Block, ...] = field(default_factory=tuple)


# ------------------------------------------------------------------ the numbers of the wavelet graph (Retouch)

def hat_response(freq: np.ndarray, lev: int) -> np.ndarray:
    """The response of one pass of Retouch's decomposition at `freq` (cycles per pixel): the hat [1 2 1] / 4 with its taps 2**lev pixels apart is 1/2 + 1/2 cos(w 2**lev) = cos^2(w 2**lev / 2),
    with w = 2 pi freq."""
    w = 2.0 * np.pi * np.asarray(freq, np.float64)
    return np.cos(w * (1 << lev) / 2.0) ** 2


def wavelet_bands(freq, scales: int) -> list[np.ndarray]:
    """How much of each part of the decomposition a pattern of each spatial frequency lands in: the detail layers 1..scales, then the residual. Layer k is c(k-1) - c(k) where c(k) is the product
    of the first k passes' responses (c(0) = 1), so the layers and the residual always add up to 1 at every frequency: nothing is lost, the picture is only split."""
    coarse = np.ones_like(np.asarray(freq, np.float64))
    out = []
    for lev in range(scales):
        nxt = coarse * hat_response(freq, lev)
        out.append(coarse - nxt)
        coarse = nxt
    out.append(coarse)
    return out


# ------------------------------------------------------------------ the entries

RETOUCH = ModuleHelp(
    name="Retouch",
    summary="Paints out spots, scratches and blemishes with shapes you draw on the picture: copy good pixels over a bad spot, blend them in, blur it, or fill it.",
    when=(
        "A dust speck or hair on a scan that the automatic dust removal left alone or got wrong.",
        "A pimple, a stray hair or a scar in a portrait.",
        "A bin, a sign or a person in the background of a street photo that you want gone.",
        "A scratch across a sky, or a fold line across a family print.",
    ),
    why=(
        "You decide what goes. Dust & Scratches finds small marks by its own rules; Retouch only touches what you draw round.",
        "Heal keeps the surroundings' colour: a speck on a blue sky is covered with sky, not with a patch that is a shade too light. Clone copies as it is, which is right for a repeating brick wall.",
        "Skin: with the scales you can smooth a blemish's colour and keep the pores. Smoothing the whole spot blurs the texture and looks plastic.",
    ),
    advanced=(
        Block("The four tools", (
            "Pick what a shape will do, then draw it (brush, path, ellipse or circle; Ctrl+click keeps drawing):\n\n"
            "- Clone: copies the picture from the shape's source, the dashed copy you drag to where it should copy from, over the shape.\n"
            "- Heal: the same copy, then the colours of the source are fitted to the colours round the shape.\n"
            "- Blur: blurs what is inside the shape (Gaussian, or bilateral, which smooths but keeps edges).\n"
            "- Fill: paints the shape with a colour; Erase paints only the Brightness value, so black at 0.\n\n"
            "Shift+click before placing sets the source of the next shapes (kept the same distance from each); Ctrl+Shift+click one source for all (while drawing a path, Shift+click is a sharp corner: use "
            "Alt+click and Ctrl+Alt+click for the source). Ctrl+click an algorithm to change the picked shape (clone and heal swap, blur and fill swap). The eye shows the shapes of this scale to move "
            "and reshape (scroll: size, Shift+scroll: feather, Ctrl+scroll: opacity).")),
        Block("Wavelet scales", (
            "The bar splits the picture into scales so a blemish's texture and its colour can be dealt with apart (frequency separation). Box 0 is the picture as it is, 1 to N are layers of detail "
            "from fine to coarse, and the lighter box after them is the residual: the broad colour and light that is left. A shape acts on the scale you are on when you draw it.\n\n"
            "A real case: a red spot on a cheek. Heal it on the residual and the redness goes while the pores, which live on scales 1 and 2, stay. To remove a hair on a sky, work on scale 1 or 2, where "
            "thin lines live, and leave the residual (the blue) alone.\n\n"
            "Drag the bottom arrow to set how many scales there are; drag the top arrow to merge the scales from there on into one layer. The line along the top of a box says the scale is visible at "
            "this size of picture; the orange line along the bottom says it has shapes. Scales are counted in the pixels of the picture being made, so the small editing preview shows a wider area "
            "per scale than the export: check at 100%."),
            graph="wavelet_bands"),
        Block("How the picture is split", (
            "darktable's a trous (with holes) wavelet. Pass k blurs with the hat [1 2 1] / 4 in each direction, its three taps 2^k pixels apart (edges mirrored), and keeps what the blur took out:\n\n"
            "    c(0) = picture        c(k+1) = hat(2^k) applied to c(k)\n"
            "    detail(k+1) = c(k) - c(k+1)        residual = c(N)\n"
            "    picture = detail(1) + ... + detail(N) + residual\n\n"
            "Nothing is thrown away: with no shape, adding the layers gives the picture back exactly. A shape changes the layer it belongs to, and the sum is the result. The work is done in linear light, "
            "not on the sRGB numbers, so a blur or a blend mixes light the way light mixes. The most scales a picture takes is limited by its short side (it must hold 2^N pixels); the module allows 15.")),
        Block("Heal", (
            "From GIMP and darktable (after Georgiev's healing brush). What is copied is the source's detail, not its pixels. With D the destination and S the source, the correction x is the smooth "
            "solution of the Laplace equation inside the shape, with the pixels just outside it as the fixed edge:\n\n"
            "    laplacian(x) = 0 inside the mask        x = D - S on the edge\n"
            "    result = S + x\n\n"
            "It is solved by Gauss-Seidel with successive over-relaxation, red and black pixels of a checkerboard in turn, for up to 2000 iterations. The result takes the colour and brightness "
            "of the ring round the shape and keeps the source's texture, so there is no visible patch edge.")),
        Block("Blending, blur and fill", (
            "A shape's mask is its outline with the feather you set, times its opacity. Every tool blends the same way:\n\n"
            "    out = dest * (1 - f) + patch * f        f = mask * opacity\n\n"
            "Clone and heal move by whole pixels. Blur uses a radius in scan pixels, scaled to the picture being made; bilateral works on lightness in Lab so edges inside the shape survive. A photo "
            "takes up to 300 shapes.")),
    ),
)

HELP: dict[str, ModuleHelp] = {"Retouch": RETOUCH}


def for_title(title: str) -> ModuleHelp | None:
    """The structured help of the module with this title, or None when it only has a block of text."""
    return HELP.get(title)
