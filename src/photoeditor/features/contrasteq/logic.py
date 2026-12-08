"""Contrast Equalizer, darktable's module (src/iop/atrous.c with common/eaw.c and the Catmull-Rom spline of common/curve_tools.c, darktable release-5.6.0, GPL-3), without its denoise presets.

The picture, in CIE Lab, is cut into bands of detail by an edge-avoiding "a trous" wavelet: for each scale (a 5 x 5 filter whose taps are 2^scale pixels apart) every pixel becomes the average of its
neighbours weighted by the filter and by how alike the neighbour is (so an edge is not smeared), and what the average left out is that scale's detail. Each scale's detail is then given back
multiplied by a boost, after a soft threshold that drops the smallest values (noise): the boost, the threshold and the edge sharpness of a scale are read off a curve, in each of five channels
(luma boost, chroma boost, edge sharpness, luma noise threshold, chroma noise threshold), at the point of the curve that is that scale's size. With every curve at its middle the picture comes back
as it went in.

Same as darktable: `weight`, `accumulate` and the decomposition (eaw_decompose_and_synthesize), `get_scales` (which scale is where on the curve, how many scales a picture has), the curves (six
points, Catmull-Rom, kept in [0, 1]), the mix slider, the defaults and the presets (the denoise ones - denoise, denoise & sharpen, denoise chroma - are left out). Different: darktable's Lab comes
from its working RGB; here from the picture's sRGB, through the same D50 Lab, so a colour has the same Lab in both."""
import math

import numpy as np

BANDS = 6
MAX_NUM_SCALES = 8
CHANNELS = ("L", "c", "s", "Lt", "ct")          # luma boost, chroma boost, edge sharpness, luma noise threshold, chroma noise threshold
LABELS = {"L": "luma", "c": "chroma", "s": "edges", "Lt": "luma noise threshold", "ct": "chroma noise threshold"}
LIVE = "contrasteq"            # its name among the modules a preview may leave out while another is dragged


def key_x(ch: str, k: int) -> str:
    return f"ce_x_{ch}_{k}"


def key_y(ch: str, k: int) -> str:
    return f"ce_y_{ch}_{k}"


KEYS = ("ce_mix",) + tuple(key_x(ch, k) for ch in CHANNELS for k in range(BANDS)) + tuple(key_y(ch, k) for ch in CHANNELS for k in range(BANDS))
DEFAULT_Y = {"L": 0.5, "c": 0.5, "s": 0.5, "Lt": 0.0, "ct": 0.0}       # init(): the two threshold curves start at 0, the others at the middle
DEFAULTS = {"ce_mix": 1.0, **{key_x(ch, k): k / (BANDS - 1.0) for ch in CHANNELS for k in range(BANDS)}, **{key_y(ch, k): DEFAULT_Y[ch] for ch in CHANNELS for k in range(BANDS)}}
RANGES = {"ce_mix": (-2.0, 2.0), **{key_x(ch, k): (0.0, 1.0) for ch in CHANNELS for k in range(BANDS)}, **{key_y(ch, k): (0.0, 1.0) for ch in CHANNELS for k in range(BANDS)}}


def curves(values: dict) -> tuple[np.ndarray, np.ndarray]:
    """x and y of the five curves, as (5, 6) arrays, from a values dict."""
    x = np.array([[float(values.get(key_x(ch, k), DEFAULTS[key_x(ch, k)])) for k in range(BANDS)] for ch in CHANNELS], dtype=np.float32)
    y = np.array([[float(values.get(key_y(ch, k), DEFAULTS[key_y(ch, k)])) for k in range(BANDS)] for ch in CHANNELS], dtype=np.float32)
    return x, y


def values_from(x: np.ndarray, y: np.ndarray, mix: float = 1.0) -> dict:
    out = {"ce_mix": float(mix)}
    for i, ch in enumerate(CHANNELS):
        for k in range(BANDS):
            out[key_x(ch, k)] = float(x[i][k])
            out[key_y(ch, k)] = float(y[i][k])
    return out


def is_neutral(values: dict | None) -> bool:
    """Whether the module changes nothing: both boost curves flat at the middle (a boost of 1 on every scale) and both threshold curves at 0, whatever the edge curve and the points' places are:
    the details then come back exactly as they went in."""
    if not values:
        return True
    _x, y = _mixed(values)
    return bool(np.allclose(y[0], 0.5, atol=1e-6) and np.allclose(y[1], 0.5, atol=1e-6) and np.allclose(y[3], 0.0, atol=1e-6) and np.allclose(y[4], 0.0, atol=1e-6))


def _mixed(values: dict) -> tuple[np.ndarray, np.ndarray]:
    """commit_params / _apply_mix: each point pushed away from (mix > 1) or toward (mix < 1) its default by the mix, and kept in [0, 1]."""
    x, y = curves(values)
    mix = float(values.get("ce_mix", 1.0))
    dx = np.array([[DEFAULTS[key_x(ch, k)] for k in range(BANDS)] for ch in CHANNELS], dtype=np.float32)
    dy = np.array([[DEFAULTS[key_y(ch, k)] for k in range(BANDS)] for ch in CHANNELS], dtype=np.float32)
    return np.clip(x + (mix - 1.0) * (x - dx), 0.0, 1.0).astype(np.float32), np.clip(y + (mix - 1.0) * (y - dy), 0.0, 1.0).astype(np.float32)


def catmull_rom(x: np.ndarray, y: np.ndarray, t: float) -> float:
    """dt_draw_curve_calc_value for a CATMULL_ROM curve: the tangents of catmull_rom_set, the cubic Hermite of catmull_rom_val, the result kept in [0, 1]. Knots that do not strictly
    increase give 0, as darktable's do (interpolate_set returns nothing)."""
    n = len(x)
    if n <= 1 or any(x[i + 1] <= x[i] for i in range(n - 1)):
        return 0.0
    x = [float(v) for v in x]
    y = [float(v) for v in y]
    m = [0.0] * n
    m[0] = (y[1] - y[0]) / (x[1] - x[0])
    for i in range(1, n - 1):
        m[i] = (y[i + 1] - y[i - 1]) / (x[i + 1] - x[i - 1])
    m[n - 1] = (y[n - 1] - y[n - 2]) / (x[n - 1] - x[n - 2])
    ival = n - 2
    for i in range(n - 2):
        if t < x[i + 1]:
            ival = i
            break
    h = x[ival + 1] - x[ival]
    dx = (t - x[ival]) / h
    dx2, dx3 = dx * dx, dx * dx * dx
    h00 = 2.0 * dx3 - 3.0 * dx2 + 1.0
    h10 = dx3 - 2.0 * dx2 + dx
    h01 = -2.0 * dx3 + 3.0 * dx2
    h11 = dx3 - dx2
    val = h00 * y[ival] + h10 * h * m[ival] + h01 * y[ival + 1] + h11 * h * m[ival + 1]
    return min(max(val, 0.0), 1.0)


def get_scales(values: dict, width: int, height: int, zoom: float = 1.0, full: tuple[int, int] | None = None):
    """get_scales: for each scale, its boost (L, c, c, L), threshold (L, c, c, L) and edge sharpness, and how many scales this picture takes. `zoom` is the full picture's pixels per pixel of this
    one (darktable's 1 / (roi scale / iscale)); `full` is the full picture's (width, height), for the widest filter (a fifth of its long side, at most 513 px)."""
    x, y = _mixed(values)
    scale = 1.0 / max(float(zoom), 1e-6)
    fw, fh = full if full is not None else (int(round(width * zoom)), int(round(height * zoom)))
    supp0 = min(2 * (2 << (MAX_NUM_SCALES - 1)) + 1, max(fh, fw) * 0.2)
    i0 = math.log2((supp0 - 1.0) * 0.5) if supp0 > 1.0 else 1e-6
    thrs = np.zeros((MAX_NUM_SCALES, 4), dtype=np.float32)
    boost = np.zeros((MAX_NUM_SCALES, 4), dtype=np.float32)
    sharp = np.zeros(MAX_NUM_SCALES, dtype=np.float32)
    i = 0
    while i < MAX_NUM_SCALES:
        supp = 2 * (2 << i) + 1
        supp_in = supp * (1.0 / scale)
        i_in = math.log2((supp_in - 1) * 0.5) - 1.0
        t = 1.0 - (i_in + 0.5) / i0
        cL, cc, cs, cLt, cct = (catmull_rom(x[c], y[c], t) for c in range(5))
        boost[i, 3] = boost[i, 0] = 2.0 * cL
        boost[i, 1] = boost[i, 2] = 2.0 * cc
        boost[i] = boost[i] * boost[i]
        w = 2.0 ** (-7.0 * (1.0 - t))
        thrs[i, 0] = thrs[i, 3] = w * 10.0 * cLt
        thrs[i, 1] = thrs[i, 2] = w * 20.0 * cct
        sharp[i] = 0.0025 * cs
        if t < 0.0:
            break
        i += 1
    max_scale_roi = int(math.floor(math.log2(min(width, height)))) - 2
    return thrs, boost, sharp, min(max_scale_roi, i)


_FILTER = np.array([1.0, 4.0, 6.0, 4.0, 1.0], dtype=np.float32)
_FILTER = np.outer(_FILTER, _FILTER) / np.float32(256.0)


def _decompose_and_synthesize(buf: np.ndarray, out: np.ndarray, scale: int, sharpen: float, thr: np.ndarray, boost: np.ndarray, rows: int = 192) -> np.ndarray:
    """eaw_decompose_and_synthesize: `buf` (h, w, 3) float32 Lab is averaged at this scale with the edge-avoiding weights; the average is returned (the next scale's input), and what it left out,
    thresholded and boosted, is added to `out` in place."""
    h, w = buf.shape[:2]
    mult = 1 << scale
    pad = 2 * mult
    padded = np.pad(buf, ((pad, pad), (pad, pad), (0, 0)), mode="edge")          # a pixel past the edge is the nearest one, as darktable clamps
    coarse = np.empty_like(buf)
    for r0 in range(0, h, rows):
        r1 = min(h, r0 + rows)
        centre = buf[r0:r1]
        L, A, B = centre[..., 0], centre[..., 1], centre[..., 2]
        sum_l = np.zeros_like(L)
        sum_a = np.zeros_like(L)
        sum_b = np.zeros_like(L)
        wgt_l = np.zeros_like(L)
        wgt_c = np.zeros_like(L)
        for jj in range(5):
            for ii in range(5):
                f = _FILTER[jj, ii]
                nb = padded[r0 + jj * mult: r1 + jj * mult, ii * mult: ii * mult + w]
                dl = L - nb[..., 0]
                da = A - nb[..., 1]
                db = B - nb[..., 2]
                wl = f * np.exp(-sharpen * (dl * dl))                               # vsharpen = (-0.5 s, -s, -s): exp(-s dL^2) for luma, exp(-s (da^2 + db^2)) for the chroma pair
                wc = f * np.exp(-sharpen * (da * da + db * db))
                wgt_l += wl
                wgt_c += wc
                sum_l += wl * nb[..., 0]
                sum_a += wc * nb[..., 1]
                sum_b += wc * nb[..., 2]
        cl, ca, cb = sum_l / wgt_l, sum_a / wgt_c, sum_b / wgt_c
        coarse[r0:r1, :, 0], coarse[r0:r1, :, 1], coarse[r0:r1, :, 2] = cl, ca, cb
        for c, (cur, avg) in enumerate(((L, cl), (A, ca), (B, cb))):
            detail = cur - avg
            t = thr[c]
            amount = np.minimum(detail + t, 0.0) + np.maximum(detail - t, 0.0)       # the soft threshold: what is within +-t of 0 is dropped, the rest is shortened by t
            out[r0:r1, :, c] += boost[c] * amount
    return coarse


def equalize_lab(lab: np.ndarray, values: dict, zoom: float = 1.0, full: tuple[int, int] | None = None, use_gpu: bool = True) -> np.ndarray:
    """process_wavelets on a (h, w, 3) float32 Lab picture (L 0..100): the details of every scale boosted and thresholded, and the residue added back. The graphics card does the scales when there
    is one that can take the picture (features/gpu/contrasteq.py); the processor does it otherwise, and always when `use_gpu` is False."""
    h, w = lab.shape[:2]
    thrs, boost, sharp, max_scale = get_scales(values, w, h, zoom, full)
    if max_scale < 1 or w < 2 * (1 << (max_scale - 1)) or h < 2 * (1 << (max_scale - 1)):
        return lab.copy()                      # (an extremely small picture: darktable copies it)
    buf = np.ascontiguousarray(lab, dtype=np.float32)
    if use_gpu:
        from ..gpu import contrasteq as gpu_contrasteq

        on_card = gpu_contrasteq.run(buf, thrs, boost, sharp, max_scale)
        if on_card is not None:
            return on_card
    out = np.zeros_like(buf)
    for scale in range(max_scale):
        buf = _decompose_and_synthesize(buf, out, scale, float(sharp[scale]), thrs[scale], boost[scale])
    out += buf                                  # the final residue
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------- colour
_WHITE_D50 = np.array([0.9642, 1.0, 0.8249], dtype=np.float32)
_SRGB_TO_XYZ_D50 = np.array([[0.4360747, 0.3850649, 0.1430804], [0.2225045, 0.7168786, 0.0606169], [0.0139322, 0.0971045, 0.7141733]], dtype=np.float32)
_XYZ_D50_TO_SRGB = np.linalg.inv(_SRGB_TO_XYZ_D50.astype(np.float64)).astype(np.float32)
_EPS, _KAPPA = 216.0 / 24389.0, 24389.0 / 27.0


def rgb_to_lab(linear: np.ndarray) -> np.ndarray:
    """Linear sRGB (h, w, 3) float32 to CIE Lab with a D50 white."""
    xyz = linear @ _SRGB_TO_XYZ_D50.T / _WHITE_D50
    f = np.where(xyz > _EPS, np.cbrt(xyz), (_KAPPA * xyz + 16.0) / 116.0).astype(np.float32)
    return np.stack([116.0 * f[..., 1] - 16.0, 500.0 * (f[..., 0] - f[..., 1]), 200.0 * (f[..., 1] - f[..., 2])], axis=-1).astype(np.float32)


def lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    fy = (lab[..., 0] + 16.0) / 116.0
    fx = fy + lab[..., 1] / 500.0
    fz = fy - lab[..., 2] / 200.0
    xr = np.where(fx ** 3 > _EPS, fx ** 3, (116.0 * fx - 16.0) / _KAPPA)
    yr = np.where(lab[..., 0] > _KAPPA * _EPS, fy ** 3, lab[..., 0] / _KAPPA)
    zr = np.where(fz ** 3 > _EPS, fz ** 3, (116.0 * fz - 16.0) / _KAPPA)
    xyz = np.stack([xr, yr, zr], axis=-1).astype(np.float32) * _WHITE_D50
    return (xyz @ _XYZ_D50_TO_SRGB.T).astype(np.float32)


def apply_contrast_equalizer(pixels: np.ndarray, values: dict | None, zoom: float = 1.0, full: tuple[int, int] | None = None, use_gpu: bool = True) -> np.ndarray:
    """The picture (uint8 RGB) put through the module. `zoom` is the full picture's pixels per pixel of this one (1 for the full picture, more for the editing preview)."""
    if is_neutral(values):
        return pixels
    from ..diffuse import logic as _dif                      # the sRGB tables of the other whole-picture module

    linear = _dif._to_linear(pixels)
    if use_gpu:                      # the card does the colour conversions as well as the scales when it can take the picture
        h, w = linear.shape[:2]
        thrs, boost, sharp, max_scale = get_scales(values or {}, w, h, zoom, full)
        if max_scale >= 1 and w >= 2 * (1 << (max_scale - 1)) and h >= 2 * (1 << (max_scale - 1)):
            from ..gpu import contrasteq as gpu_contrasteq

            on_card = gpu_contrasteq.run(np.ascontiguousarray(linear, dtype=np.float32), thrs, boost, sharp, max_scale, linear=True)
            if on_card is not None:
                return _dif._from_linear(on_card)
    out = lab_to_rgb(equalize_lab(rgb_to_lab(linear), values or {}, zoom, full, use_gpu))
    return _dif._from_linear(out)


APPLY = apply_contrast_equalizer                      # what the renderer calls (desktop/render.py)
