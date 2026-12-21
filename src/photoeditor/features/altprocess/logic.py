"""Alternative Processes: Lith, Cyanotype and Sabattier - ported from NegPy 0.71.1 (negpy/features/{lith,cyanotype,sabattier}/logic.py and negpy_core/src/altprocess.rs, GPL-3.0) - numpy and
OpenCV only, no Qt.

Each process takes the finished black-and-white print and prints it again the way an old process would have. All three read only the picture's brightness: the print density of every pixel
is D0 = -log10(luma of the linear picture), and the result is a new density, and for Lith and Cyanotype a colour, from that.

    Lith       "infectious" development of a paper: a low-gamma highlight branch fixed by exposure alone, then a near-vertical knee where development takes off (the snatch point), then a flat
               Dmax. The colour is the paper's own (a*, b*) path from peach through ochre and olive to neutral, indexed on the output density.
    Cyanotype  Prussian blue from UV light: the density range is the contrast (the sensitizer holds only so much), the midtones compress, the picture goes blue with green highlights, and
               Bleach (washing soda) then Tannin (a brown iron tannate toner) tone it the way a cyanotype printer would.
    Sabattier  a flash of light during development: developed silver leaves little fresh halide, so the scale folds at the re-exposure density and lighter tones reverse past Strength 1;
               bromide from the dense areas leaves a light Mackie line along each edge.

Differences from NegPy, none of them in the maths: it is offered for any picture, not black and white film only (it reads only the brightness, and an auto-detected film type would otherwise make the preview and the export disagree); the picture is EFAS's 8-bit sRGB one (made linear with the sRGB curve, Rec. 709 luma weights instead of NegPy's Adobe RGB ones, the
result brought back with the sRGB curve), Lith and Cyanotype are a lookup over the luma (they are a function of it alone) so a large picture costs one pass, the Mackie line's blur is OpenCV's
Gaussian, and there is a short list of papers (the three of NegPy's that set a Lith path or a Dmax that Lith and Sabattier read). Not modelled, as in NegPy: cyanotype solarisation (a wet-print
artefact that dries away), Lith's diffusion halos, pepper fog and snowballs.
"""
import numpy as np

PROCESSES = ("none", "lith", "cyanotype", "sabattier")
PROCESS_LABELS = {"none": "None", "lith": "Lith", "cyanotype": "Cyanotype", "sabattier": "Sabattier"}
SENSITIZERS = ("classic", "new")
SENSITIZER_LABELS = {"classic": "Classic (Herschel)", "new": "New (Ware)"}
LIVE = "altprocess"            # its name among the modules a preview may leave out

KEYS = ("ap_process", "ap_paper", "ap_lith_exposure", "ap_lith_snatch", "ap_lith_abruptness", "ap_cyano_sensitizer", "ap_cyano_exposure", "ap_cyano_scale", "ap_cyano_bleach", "ap_cyano_tannin",
        "ap_sab_strength", "ap_sab_reexposure", "ap_sab_agitation")
DEFAULTS = {"ap_process": "none", "ap_paper": "default", "ap_lith_exposure": 2.0, "ap_lith_snatch": 0.55, "ap_lith_abruptness": 0.6, "ap_cyano_sensitizer": "classic",
            "ap_cyano_exposure": 0.0, "ap_cyano_scale": 1.4, "ap_cyano_bleach": 0.0, "ap_cyano_tannin": 0.0, "ap_sab_strength": 1.3, "ap_sab_reexposure": 0.45, "ap_sab_agitation": 0.7}
RANGES = {"ap_lith_exposure": (0.0, 5.0), "ap_lith_snatch": (0.0, 1.0), "ap_lith_abruptness": (0.0, 1.0), "ap_cyano_exposure": (-2.0, 4.0), "ap_cyano_scale": (0.8, 2.8),
          "ap_cyano_bleach": (0.0, 0.5), "ap_cyano_tannin": (0.0, 0.5), "ap_sab_strength": (0.0, 2.0), "ap_sab_reexposure": (0.1, 0.9), "ap_sab_agitation": (0.0, 1.0)}
STEPS = {"ap_lith_exposure": 0.1, "ap_cyano_exposure": 0.1, "ap_cyano_scale": 0.05, "ap_sab_strength": 0.05, "ap_sab_reexposure": 0.05, "ap_sab_agitation": 0.05}

# Papers: Dmax (the density of the deepest black) and the lith colour path. NegPy's default paper is Digital: its Dmax and a restrained path "a hint of warmth, not a look"; the two Foma
# papers are the ones NegPy gives a Lith path of their own (Moersch's per-paper tables).
PAPERS = {
    "default": {"label": "Generic (restrained)", "d_max": 2.3, "lith_path": ((4.0, 8.0), (2.0, 8.0), (-1.0, 4.0), (0.0, 0.0))},
    "fomatone": {"label": "Foma Fomatone MG Classic (warm)", "d_max": 2.0, "lith_path": ((14.0, 22.0), (7.0, 26.0), (-8.0, 14.0), (-2.0, 2.0))},
    "fomabrom": {"label": "Foma Fomabrom Variant", "d_max": 2.0, "lith_path": ((6.0, 18.0), (2.0, 18.0), (-9.0, 10.0), (-2.0, 1.0))},
}

LITH = {
    "foot_max": 0.70,           # the ceiling of the exposure-only highlight branch
    "foot_rate": 0.60,          # dD/dD0 at zero (published range 0.2 to 0.5, a lot of exposure squeezed into little density)
    "foot_veil": 0.60,          # the part of the over-exposure the highlights see: lith highlights carry a veil, not bare paper
    "knee_lo": 1.25, "knee_span": 0.70,       # the knee density is d_max * (knee_lo - knee_span * snatch)
    "abrupt_lo": 0.30, "abrupt_span": 0.27,   # the knee width is abrupt_lo - abrupt_span * abruptness
    "path_u": (0.10, 0.35, 0.65, 1.00),       # the density fractions the paper's four (a*, b*) anchors sit at: peach, ochre, olive, neutral
}
CYANOTYPE = {
    "mid_compress": 0.45,       # the weight of the reverse S against a straight line (cyanotype compresses the midtones)
    "bleach_floor": 0.15,       # at full bleach the deepest shadow keeps this fraction of its density
    "tannin_restore": 1.05, "tannin_dmax_gain": 0.15,
    "brown_dir": (9.0, 20.0),   # (a*, b*) of iron tannate at full density
    "path_u": (0.00, 0.15, 0.55, 1.00),       # rag paper, the green highlight stain, mid blue, Prussian blue
}
CYANO_SENSITIZERS = {
    "classic": {"d_max": 0.95, "path": ((0.5, 3.0), (-4.0, 6.0), (-7.0, -17.0), (-6.0, -25.0))},
    "new": {"d_max": 1.40, "path": ((0.3, 2.0), (-2.0, 2.0), (-9.0, -24.0), (-8.0, -34.0))},
}
SABATTIER = {
    "fold_width": 0.08,         # the softness of the fold at the re-exposure density, in D
    "edge_width": 0.10,         # the width of the dense/light boundary the bromide mask is cut at, in D
    "still_reach": 1.0,         # the bromide's reach in a still bath, in per cent of the frame's short side
}

_EPS, _KAPPA = 0.008856, 7.787          # the CIELAB constants NegPy uses
_WHITE = np.array([0.95047, 1.0, 1.08883], np.float64)      # D65
_SRGB_TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
_XYZ_TO_SRGB = np.linalg.inv(_SRGB_TO_XYZ)
_LUMA = np.float32(0.2126), np.float32(0.7152), np.float32(0.0722)
_LUT_SIZE = 8192                         # the lookup over the encoded luma of Lith and Cyanotype


# ---------------------------------------------------------------------------------------------------------------------------------------------- the module's interface
STRING_KEYS = ("ap_process", "ap_paper", "ap_cyano_sensitizer")


def coerce(key: str, value):
    """`value` as the type the key holds: the three choices are text, the rest are numbers."""
    return str(value) if key in STRING_KEYS else float(value)


def is_neutral(values: dict | None) -> bool:
    """Nothing to do: no process picked."""
    return str((values or {}).get("ap_process", "none")) not in PROCESSES[1:]


def paper(key) -> dict:
    return PAPERS.get(str(key), PAPERS["default"])


def sanitize(values: dict | None) -> dict:
    """`values` with every key present, the choices known and the numbers inside their ranges."""
    out = {**DEFAULTS, **{k: v for k, v in (values or {}).items() if k in DEFAULTS}}
    out["ap_process"] = out["ap_process"] if out["ap_process"] in PROCESSES else "none"
    out["ap_paper"] = out["ap_paper"] if out["ap_paper"] in PAPERS else "default"
    out["ap_cyano_sensitizer"] = out["ap_cyano_sensitizer"] if out["ap_cyano_sensitizer"] in SENSITIZERS else "classic"
    for k, (lo, hi) in RANGES.items():
        try:
            v = float(out[k])
        except (TypeError, ValueError):
            v = DEFAULTS[k]
        out[k] = min(hi, max(lo, v)) if np.isfinite(v) else DEFAULTS[k]
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------- colour
def _srgb_to_linear(v: np.ndarray) -> np.ndarray:
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(v: np.ndarray) -> np.ndarray:
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1.0 / 2.4) - 0.055)


def _lightness(grey: np.ndarray) -> np.ndarray:
    """L* of a linear grey level (D65, Yn = 1): NegPy's float32 CIELAB, with its constants."""
    cube = np.cbrt(grey)
    return 116.0 * np.where(grey > _EPS, cube, _KAPPA * grey + 16.0 / 116.0) - 16.0


def _lab_to_srgb8(lab_l: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """CIELAB (D65) -> 8-bit sRGB, negative linear values cut to 0 and over 1 to 1 (NegPy's lab_to_rgb then clip)."""
    fy = (lab_l + 16.0) / 116.0
    fx, fz = fy + a / 500.0, fy - b / 200.0

    def inverse(f):
        cube = f ** 3
        return np.where(cube > _EPS, cube, (f - 16.0 / 116.0) / _KAPPA)

    xyz = np.stack([inverse(fx) * _WHITE[0], inverse(fy) * _WHITE[1], inverse(fz) * _WHITE[2]], axis=-1)
    linear = np.clip(xyz @ _XYZ_TO_SRGB.T, 0.0, 1.0)
    return (_linear_to_srgb(linear) * 255.0 + 0.5).astype(np.uint8)


def _interp_path(u: np.ndarray, xp, fp) -> np.ndarray:
    return np.interp(u, xp, fp)


# ---------------------------------------------------------------------------------------------------------------------------------------------- the three processes, as functions of density
def lith_curve(d0: np.ndarray, d_max: float, exposure: float, snatch: float, abruptness: float) -> np.ndarray:
    """The Lith print's density at each base density `d0` (NegPy's lith_block)."""
    c = LITH
    over = 0.301 * float(exposure)
    knee = d_max * (c["knee_lo"] - c["knee_span"] * float(snatch))
    width = max(c["abrupt_lo"] - c["abrupt_span"] * float(abruptness), 0.01)
    base_plus = d0 + over
    d_foot = d0 + over * c["foot_veil"]
    d_h = c["foot_max"] * (1.0 - np.exp(-c["foot_rate"] * d_foot / c["foot_max"]))
    g = 1.0 / (1.0 + np.exp(-np.clip((base_plus - knee) / width, -30.0, 30.0)))
    return d_h + (d_max - d_h) * g


def cyanotype_curve(d0: np.ndarray, sensitizer: str, exposure: float, scale: float, bleach: float, tannin: float):
    """(density, density fraction u) of the cyanotype at each base density (NegPy's cyanotype_block)."""
    c = CYANOTYPE
    sc = CYANO_SENSITIZERS.get(sensitizer, CYANO_SENSITIZERS["classic"])
    over, scale = 0.301 * float(exposure), max(float(scale), 0.1)
    t = np.clip((d0 + over) / scale, 0.0, 1.0)
    m = c["mid_compress"]
    v = 2.0 * t - 1.0
    u0 = (1.0 - m) * t + m * 0.5 * (1.0 + v * np.abs(v))
    u_b = u0 * (1.0 - bleach * (1.0 - c["bleach_floor"] * u0))
    u = u_b + tannin * (u0 * c["tannin_restore"] - u_b)
    return sc["d_max"] * (1.0 + tannin * c["tannin_dmax_gain"]) * u, np.clip(u, 0.0, 1.0)


def _luma_lut_input() -> tuple[np.ndarray, np.ndarray]:
    """(the encoded luma levels the lookup is sampled at, the linear luma of each)."""
    enc = np.linspace(0.0, 1.0, _LUT_SIZE)
    return enc, _srgb_to_linear(enc)


def lith_table(values: dict) -> np.ndarray:
    """(_LUT_SIZE, 3) uint8: the Lith print's sRGB colour at each encoded luma."""
    v = sanitize(values)
    p = paper(v["ap_paper"])
    _enc, lin = _luma_lut_input()
    d0 = -np.log10(np.clip(lin, 1e-6, 1.0))
    dens = lith_curve(d0, p["d_max"], v["ap_lith_exposure"], v["ap_lith_snatch"], v["ap_lith_abruptness"])
    frac = np.clip(dens / p["d_max"], 0.0, 1.0)
    xp = LITH["path_u"]
    a = _interp_path(frac, xp, [pt[0] for pt in p["lith_path"]])
    b = _interp_path(frac, xp, [pt[1] for pt in p["lith_path"]])
    return _lab_to_srgb8(_lightness(10.0 ** (-dens)), a, b)


def cyanotype_table(values: dict) -> np.ndarray:
    """(_LUT_SIZE, 3) uint8: the cyanotype's sRGB colour at each encoded luma."""
    v = sanitize(values)
    sc = CYANO_SENSITIZERS[v["ap_cyano_sensitizer"]]
    _enc, lin = _luma_lut_input()
    d0 = -np.log10(np.clip(lin, 1e-6, 1.0))
    dens, u = cyanotype_curve(d0, v["ap_cyano_sensitizer"], v["ap_cyano_exposure"], v["ap_cyano_scale"], v["ap_cyano_bleach"], v["ap_cyano_tannin"])
    xp = CYANOTYPE["path_u"]
    a0 = _interp_path(u, xp, [pt[0] for pt in sc["path"]])
    b0 = _interp_path(u, xp, [pt[1] for pt in sc["path"]])
    tannin = float(v["ap_cyano_tannin"])
    brown = CYANOTYPE["brown_dir"]
    a = a0 + tannin * (brown[0] * u - a0)
    b = b0 + tannin * (brown[1] * u - b0)
    return _lab_to_srgb8(_lightness(10.0 ** (-dens)), a, b)


_LIN8 = None


def _srgb_to_linear8() -> np.ndarray:
    global _LIN8
    if _LIN8 is None:
        _LIN8 = _srgb_to_linear(np.arange(256, dtype=np.float64) / 255.0).astype(np.float32)
    return _LIN8


def _linear_luma(pixels: np.ndarray) -> np.ndarray:
    """The luma (Rec. 709 weights) of the 8-bit sRGB picture's linear light, float32."""
    lin = _srgb_to_linear8()[pixels]                       # (H, W, 3) float32 linear
    return lin[..., 0] * _LUMA[0] + lin[..., 1] * _LUMA[1] + lin[..., 2] * _LUMA[2]


def _encode(v: np.ndarray) -> np.ndarray:
    """The sRGB curve on float32 values, cut to 0..1."""
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * np.float32(12.92), np.float32(1.055) * np.power(v, np.float32(1.0 / 2.4)) - np.float32(0.055)).astype(np.float32)


def _table_strip(pixels: np.ndarray, table: np.ndarray) -> np.ndarray:
    """The picture's colour from `table` (indexed by encoded luma, blended linearly between its entries)."""
    pos = _encode(_linear_luma(pixels)) * np.float32(_LUT_SIZE - 1)
    lo = np.minimum(pos.astype(np.int32), _LUT_SIZE - 2)
    frac = (pos - lo)[..., None]
    t = table.astype(np.float32)
    return (t[lo] * (1.0 - frac) + t[lo + 1] * frac + 0.5).astype(np.uint8)


# ---------------------------------------------------------------------------------------------------------------------------------------------- Sabattier
def line_sigma_px(agitation: float, shape: tuple) -> float:
    """The Mackie line's blur sigma in render pixels, a fraction of the short side so the preview and the export draw the same line: the still-bath reach at agitation 0, none at 1."""
    reach = SABATTIER["still_reach"] * min(max(1.0 - float(agitation), 0.0), 1.0)
    return reach * 0.01 * float(min(shape[0], shape[1]))


def _sabattier_strip(pixels: np.ndarray, v: dict, sigma: float) -> np.ndarray:
    import cv2

    c = SABATTIER
    d_max = paper(v["ap_paper"])["d_max"]
    dens = (-np.log10(np.clip(_linear_luma(pixels), 1e-6, 1.0))).astype(np.float32)
    re = np.float32(v["ap_sab_reexposure"] * d_max)
    fold = np.float32(c["fold_width"])
    x = np.clip((re - dens) / fold, -30.0, 30.0)
    rev = np.float32(v["ap_sab_strength"]) * fold * np.log1p(np.exp(x))
    if sigma > 0.0:
        developed = (1.0 / (1.0 + np.exp(-np.clip((dens - re) / np.float32(c["edge_width"]), -30.0, 30.0)))).astype(np.float32)
        rev *= np.float32(1.0) - cv2.GaussianBlur(developed, (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)
    grey = np.power(np.float32(10.0), -np.minimum(dens + rev, np.float32(d_max)))
    g8 = (_encode(grey) * 255.0 + 0.5).astype(np.uint8)
    return np.repeat(g8[..., None], 3, axis=2)


def apply_sabattier(pixels: np.ndarray, values: dict) -> np.ndarray:
    """Sabattier on the picture: the density folds at R = reexposure * d_max and lighter tones reverse past strength 1; bromide from dense areas leaves a light Mackie line along each edge.
    Worked in strips on the thread pool, each with the rows the blur reaches into from its neighbours."""
    from ..lut.strips import run_strips

    v = sanitize(values)
    sigma = line_sigma_px(v["ap_sab_agitation"], pixels.shape)       # (from the whole picture, so every strip draws the same line)
    return run_strips(lambda strip: _sabattier_strip(strip, v, sigma), pixels, overlap=int(np.ceil(4.0 * sigma)) + 2)


# ---------------------------------------------------------------------------------------------------------------------------------------------- what the renderer calls
def apply_altprocess(pixels: np.ndarray, values: dict | None) -> np.ndarray:
    """The picture (uint8 RGB) printed by the process in `values`; unchanged when none is picked."""
    v = sanitize(values)
    if is_neutral(v):
        return pixels
    if v["ap_process"] in ("lith", "cyanotype"):
        from ..lut.strips import run_strips

        table = lith_table(v) if v["ap_process"] == "lith" else cyanotype_table(v)
        return run_strips(lambda strip: _table_strip(strip, table), pixels)
    return apply_sabattier(pixels, v)


APPLY = apply_altprocess
