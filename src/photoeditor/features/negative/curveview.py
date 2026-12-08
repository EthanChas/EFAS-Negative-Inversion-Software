"""The data behind the histogram's Curve view: the conversion's paper curve (the negative's density in, the print's level out) with the negative's own density histogram under it - numpy only,
no Qt. After NegPy's Analysis chart (an H&D / paper curve over the density histogram).

`build` takes what the renderer fed the conversion's table (the scan's codes or, for the density conversions, its density image) and the table itself, and answers on one axis, the
negative's density D: the curve of each colour (the print level 0..255 at that density) and how many pixels lie at each density. D is the density of the light the scan recorded, as the
Print Engine reads it (printengine.density_table): 0 is as much light as the scan can hold, so the film base itself reads above 0 (a plain base is about 0.2 to 0.5, more with an
orange mask) and a dense highlight is about 2.5. A scan's codes are turned back into light with the curve that encoded them (sRGB, BT.709 or none), not read as if they were linear."""
import numpy as np

from . import printengine

D_MAX = 3.0                  # the right edge of the chart, in density (a dense highlight is about 2.5)
POINTS = 256                 # points of each curve
BINS = 128                   # bins of the density histogram
_MAX_SAMPLES = 250_000


def _sample(codes: np.ndarray) -> np.ndarray:
    flat = codes.reshape(-1, codes.shape[-1])
    if flat.shape[0] > _MAX_SAMPLES:
        flat = flat[:: -(-flat.shape[0] // _MAX_SAMPLES)]
    return flat


def build(codes: np.ndarray, lut: np.ndarray, in_density: bool, scale: float, transfer: str = "linear") -> dict | None:
    """`codes`: HxWx3 the table was read with (uint8 or uint16); `lut`: the (3, N) table of print levels 0..255; `in_density`: whether the codes are density * `scale` (else they are the
    scan's own codes, the more light the higher, encoded as `transfer` says: "srgb", "bt709" or "linear"). -> {"density": D at each curve point, "curve": (3, POINTS) print levels, "hist": (4, BINS) counts [R, G, B, mean], "range": (low, high)}
    or None when there is nothing to draw."""
    if codes is None or lut is None or codes.ndim != 3 or codes.shape[2] != 3 or lut.ndim != 2 or lut.shape[0] != 3:
        return None
    n = lut.shape[1]
    d = np.linspace(0.0, D_MAX, POINTS)
    if in_density:
        index = np.clip(np.rint(d * scale), 0, n - 1).astype(np.int64)
    else:
        table = printengine.density_table(codes.dtype, transfer if transfer in printengine.TRANSFER_CURVES else "srgb")      # (the density of every code: it falls as the code rises)
        code_at = np.interp(d, table[::-1].astype(np.float64), np.arange(len(table), dtype=np.float64)[::-1])      # the code that has each density, back through the same curve
        index = np.clip(np.rint(code_at * (n - 1) / (len(table) - 1)), 0, n - 1).astype(np.int64)
    curve = np.stack([np.asarray(lut[c][index], dtype=np.float32) for c in range(3)])
    sample = _sample(codes)
    if in_density:
        dens = sample.astype(np.float32) / np.float32(scale)      # (a density image is always 16-bit)
    else:
        dens = table[sample.astype(np.int64)]
    edges = np.linspace(0.0, D_MAX, BINS + 1)
    hist = np.stack([np.histogram(np.clip(dens[:, c], 0.0, D_MAX), bins=edges)[0] for c in range(3)] + [np.histogram(np.clip(dens.mean(axis=1), 0.0, D_MAX), bins=edges)[0]]).astype(np.float64)
    if hist.max() <= 0:
        return None
    lum = dens.mean(axis=1)
    return {"density": d, "curve": curve, "hist": hist, "range": (float(np.percentile(lum, 0.5)), float(np.percentile(lum, 99.5)))}
