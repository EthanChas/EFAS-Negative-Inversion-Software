"""Infrared dust cleaning: a film scanner's infrared channel as a dust and scratch mask. numpy + OpenCV (+ tifffile for the file), no Qt.

Film scanners with an infrared lamp (the Plustek OpticFilm 8200i among them) save a fourth channel beside red, green and blue: the same frame lit by infrared. The dyes of colour film are
clear to infrared, so the picture is not in that channel; dust, hairs and scratches block it, so they show as dark marks on a plain field. Marking the dark and repairing under the mark is what
Digital ICE and iSRD do. This does the marking and leaves the repair to the one the other dust modules use.

What is dark: a mark narrower than a window of about 1.2% of the picture's long side that is darker than its own surroundings by more than the Threshold, where the surroundings are the
morphological closing of the channel (which fills a narrow dark mark and leaves a wide dark area, a film edge or a sprocket hole, exactly as it was). A silver black-and-white film is dark to
infrared where the picture is, so its infrared channel is the picture and not the dust: when the channel follows the picture it is left alone. Our own rules, written for EFAS (no code of
Digital ICE, iSRD or any scanner software was seen or used); the idea of an infrared channel handed over by the scanner is as negaflow's GrainMend IR documentation describes it."""

import os
from dataclasses import dataclass

import numpy as np

DEFAULT_THRESHOLD = 0.15
THRESHOLD_RANGE = (0.04, 0.6)
DEFAULT_GROW = 2
GROW_RANGE = (0, 6)
WORK_LONG = 4000          # the longest side the channel is looked at in, in pixels (a bigger scan is min-pooled down: a speck keeps its depth)
WINDOW = 0.012            # the widest a mark can be and still be dust, as a share of the long side
PICTURE_CORRELATION = 0.5  # the channel follows the picture (silver film) when its fine detail correlates with the picture's by more than this

# scanners recognised by what their software writes into the TIFF (Make, Model, Software, description): id -> (name, words to look for, what is known about it)
PROFILES = {
    "plustek-opticfilm-8200i": ("Plustek OpticFilm 8200i", ("opticfilm", "plustek"),
                                "35 mm film scanner, 7200 dpi optical resolution, 48-bit colour, with an infrared channel (the maker's published specification)"),
}


@dataclass
class IrResult:
    mask: np.ndarray | None            # 1 where the channel says dust, at the size it was looked at (None: nothing, or the channel is the picture)
    picture: bool = False              # True when the channel follows the picture (silver film): it is not used
    marked: float = 0.0                # the share of the frame the mask covers


def clean(raw) -> dict:
    """The settings as stored: {"threshold", "grow"}, each in range; {} for off."""
    if not isinstance(raw, dict):
        return {}
    try:
        threshold = min(max(float(raw.get("threshold", DEFAULT_THRESHOLD)), THRESHOLD_RANGE[0]), THRESHOLD_RANGE[1])
    except (TypeError, ValueError):
        threshold = DEFAULT_THRESHOLD
    try:
        grow = int(min(max(int(round(float(raw.get("grow", DEFAULT_GROW)))), GROW_RANGE[0]), GROW_RANGE[1]))
    except (TypeError, ValueError):
        grow = DEFAULT_GROW
    return {"threshold": round(threshold, 4), "grow": grow}


# ---------------------------------------------------------------- the file
def _is_tiff(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in (".tif", ".tiff")


def has_infrared(path: str) -> bool:
    """Whether the file is an RGB TIFF with a fourth sample (what a scanner's infrared channel is saved as). Reads the header only."""
    if not _is_tiff(path):
        return False
    try:
        import tifffile

        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            return int(page.samplesperpixel) >= 4 and page.photometric == tifffile.PHOTOMETRIC.RGB and int(page.bitspersample) in (8, 16)
    except Exception:
        return False


def load_infrared(path: str) -> np.ndarray | None:
    """The fourth sample of an RGB TIFF as a 2-D array (uint8 or uint16), or None when the file has none."""
    if not has_infrared(path):
        return None
    try:
        import tifffile

        data = tifffile.imread(path, key=0)
    except Exception:
        return None
    if data.ndim != 3 or data.shape[2] < 4 or data.dtype not in (np.uint8, np.uint16):
        return None
    return np.ascontiguousarray(data[..., 3])


def scanner_of(path: str) -> str:
    """The id of a known scanner the file was made by (from the maker, model, software and description tags the scanner's software writes), or "" when none is recognised."""
    if not _is_tiff(path):
        return ""
    try:
        import tifffile

        with tifffile.TiffFile(path) as tif:
            tags = tif.pages[0].tags
            words = " ".join(str(tags[name].value).lower() for name in ("Make", "Model", "Software", "ImageDescription") if name in tags)
    except Exception:
        return ""
    for ident, (_name, markers, _note) in PROFILES.items():
        if any(m in words for m in markers):
            return ident
    return ""


def scanner_name(ident: str) -> str:
    return PROFILES[ident][0] if ident in PROFILES else ""


# ---------------------------------------------------------------- the mask
def _to_unit(ir: np.ndarray) -> np.ndarray:
    return ir.astype(np.float32) * np.float32(1.0 / (65535.0 if ir.dtype == np.uint16 else 255.0))


def _pool(plane: np.ndarray, k: int) -> np.ndarray:
    import cv2

    if k <= 1:
        return plane
    return np.ascontiguousarray(cv2.erode(plane, np.ones((k, k), np.uint8))[::k, ::k])


def _picture_follows(ir_small: np.ndarray, grey_small: np.ndarray) -> bool:
    """Whether the channel carries the picture's broad structure (a silver film is dark to infrared where the picture is). Dust is dark in the colour channels too, so fine detail would
    match for the wrong reason; the comparison is made on a band of scales that dust (a few pixels) and the lamp's slow fall-off both fall outside."""
    import cv2

    side = min(ir_small.shape)
    s1 = max(2.0, side / 150.0)
    s2 = max(s1 * 3.0, side / 40.0)
    a = cv2.GaussianBlur(ir_small, (0, 0), s1) - cv2.GaussianBlur(ir_small, (0, 0), s2)
    b = cv2.GaussianBlur(grey_small, (0, 0), s1) - cv2.GaussianBlur(grey_small, (0, 0), s2)
    if float(a.std()) < 1e-4 or float(b.std()) < 1e-4:
        return False
    return abs(float(np.corrcoef(a.ravel(), b.ravel())[0, 1])) > PICTURE_CORRELATION


def analyse(ir: np.ndarray, grey: np.ndarray | None = None, threshold: float = DEFAULT_THRESHOLD, grow: int = DEFAULT_GROW) -> tuple[IrResult, int]:
    """Find the dust in an infrared channel. `grey` is the picture's luminance (any size, any type) for telling a silver film's picture from dust. -> (result, k) where k is how many scan pixels
    one pixel of the mask is (the channel is looked at in at most WORK_LONG pixels)."""
    import cv2

    h, w = ir.shape[:2]
    k = max(1, int(np.ceil(max(h, w) / WORK_LONG)))
    f = _pool(_to_unit(ir), k)
    f = cv2.GaussianBlur(f, (0, 0), 0.8)
    if grey is not None:
        g = grey.astype(np.float32)
        g = cv2.resize(g / max(1.0, float(g.max())), (f.shape[1], f.shape[0]), interpolation=cv2.INTER_AREA)
        if _picture_follows(f, g):
            return IrResult(None, True), k
    size = int(max(5, round(WINDOW * max(f.shape)))) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    base = cv2.morphologyEx(f, cv2.MORPH_CLOSE, kernel)
    dark = (base - f) > np.maximum(base, 1e-3) * np.float32(threshold)
    mask = dark.astype(np.uint8)
    if grow > 0 and mask.any():
        reach = max(1, int(np.ceil(grow / k)))
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1,) * 2))
    if not mask.any():
        return IrResult(None, False, 0.0), k
    return IrResult(mask, False, float(mask.mean())), k


def grey_of(rgb: np.ndarray) -> np.ndarray:
    """The picture's luminance, taken at every k-th pixel so it is no bigger than the channel is looked at in."""
    k = max(1, int(np.ceil(max(rgb.shape[:2]) / WORK_LONG)))
    sub = rgb[::k, ::k, :3].astype(np.float32)
    return sub[..., 0] * 0.2126 + sub[..., 1] * 0.7152 + sub[..., 2] * 0.0722


def mask_for_source(mask: np.ndarray | None, shape: tuple[int, int]) -> np.ndarray | None:
    """The mask at the size of the scan it is repaired in."""
    if mask is None:
        return None
    if mask.shape == tuple(shape):
        return mask
    import cv2

    return cv2.resize(mask, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
