"""darktable's negadoctor as a conversion method: a port of src/iop/negadoctor.c (darktable release-5.6.0, GPL-3, the same licence as EFAS).

negadoctor turns a scan of a negative into a positive the way a darkroom print does, per colour channel and in light: the transmission of the scan is turned into density with the film base
(Dmin) as the fulcrum, corrected in log space (white balance of the enlarger's light, an offset), printed on paper through an exposure, a black level and a gamma (the paper grade), and the
highlights are rolled off by a soft clip (the paper's gloss). Nothing mixes the channels, so the whole module is one table of three columns, from the scan's density to the print's value.

What is the same as darktable: every formula in `commit_params` and `_process_pixel`, the presets ("color film", "black and white film"), the defaults of `init`, the parameter ranges, and the
order and the formulas of the seven auto-tuners (Dmin, Dmax, offset, WB low, WB high, paper black, print exposure).
What differs: (1) darktable's pickers read the colour of a patch the person points at; here the patches are read off the picture's own extremes (see `picks_from_density`). (2) darktable
converts the scan to its working RGB before the module (the input colour matrix mixes the channels a little): here the module works on the scan's own channels, as the Noritsu look does.
(3) darktable's output is linear and its output profile gives the sRGB curve; here the table gives the sRGB-encoded value (`encode_srgb`)."""
from dataclasses import dataclass, replace

import numpy as np

THRESHOLD = 2.3283064365386963e-10        # -32 EV, negadoctor.c's THRESHOLD: no transmission is read below it
FILM_STOCKS = ("color", "bw")

# the ranges of negadoctor_params_t ($MIN / $MAX in the source)
RANGES = {
    "dmin": (0.00001, 1.5), "wb_high": (0.25, 2.0), "wb_low": (0.25, 2.0), "d_max": (0.1, 6.0), "offset": (-1.0, 1.0), "black": (-0.5, 0.5),
    "gamma": (1.0, 8.0), "soft_clip": (0.0001, 1.0), "exposure": (0.5, 2.0),
}


@dataclass(frozen=True)
class Settings:
    """negadoctor's parameters (dt_iop_negadoctor_params_t). The defaults are those of `init` and the parameters' $DEFAULTs, not of a preset."""

    film: str = "color"                                  # film_stock: colour film, or black and white (a single Dmin; the white balance stays, for a warm or sepia tone)
    dmin: tuple[float, float, float] = (1.0, 0.45, 0.25)    # the film base's colour, as light
    wb_high: tuple[float, float, float] = (1.0, 1.0, 1.0)   # white balance of the enlarger's light (multiplies the density)
    wb_low: tuple[float, float, float] = (1.0, 1.0, 1.0)    # white balance of the base light (multiplies the offset)
    d_max: float = 2.046                                    # the film's maximum density
    offset: float = -0.05                                   # "scan exposure bias"
    black: float = 0.0755                                   # "paper black (density correction)"
    gamma: float = 4.0                                      # "paper grade (gamma)"
    soft_clip: float = 0.75                                 # "paper gloss (specular highlights)"
    exposure: float = 0.9245                                # "print exposure adjustment" (a multiplier; the slider shows it in EV)


PRESETS: dict[str, Settings] = {      # init_presets
    "color film": Settings(film="color", dmin=(1.13, 0.49, 0.27), wb_high=(1.0, 1.0, 1.0), wb_low=(1.0, 1.0, 1.0), d_max=1.6, offset=-0.05, gamma=4.0, soft_clip=0.75, exposure=0.9245, black=0.0755),
    "black and white film": Settings(film="bw", dmin=(1.0, 1.0, 1.0), wb_high=(1.0, 1.0, 1.0), wb_low=(1.0, 1.0, 1.0), d_max=2.2, offset=-0.05, gamma=5.0, soft_clip=0.75, exposure=1.0, black=0.0755),
}


def clamped(s: Settings) -> Settings:
    """The settings held inside the ranges darktable allows."""
    def one(value, key):
        lo, hi = RANGES[key]
        return float(min(max(float(value), lo), hi))
    return Settings(
        film=s.film if s.film in FILM_STOCKS else "color",
        dmin=tuple(one(v, "dmin") for v in s.dmin), wb_high=tuple(one(v, "wb_high") for v in s.wb_high), wb_low=tuple(one(v, "wb_low") for v in s.wb_low),
        d_max=one(s.d_max, "d_max"), offset=one(s.offset, "offset"), black=one(s.black, "black"), gamma=one(s.gamma, "gamma"), soft_clip=one(s.soft_clip, "soft_clip"), exposure=one(s.exposure, "exposure"),
    )


def commit(s: Settings) -> dict:
    """commit_params: the numbers `process` uses, worked out once."""
    wb_high = np.asarray(s.wb_high, dtype=np.float64)
    wb_low = np.asarray(s.wb_low, dtype=np.float64)
    dmin = np.asarray(s.dmin, dtype=np.float64)
    return {
        "wb_high": wb_high / s.d_max,                                  # premultiplied by 1 / Dmax, to spare a division a pixel
        "offset": wb_high * s.offset * wb_low,
        "dmin": np.repeat(dmin[0], 3) if s.film == "bw" else dmin,     # a single Dmin for black and white film
        "black": -s.exposure * (1.0 + s.black),                        # the arithmetic trick that writes the print as a multiply-add
        "soft_clip": float(s.soft_clip), "soft_clip_comp": 1.0 - float(s.soft_clip), "exposure": float(s.exposure), "gamma": float(s.gamma),
    }


def process(light: np.ndarray, s: Settings) -> np.ndarray:
    """_process_pixel for any array whose last axis is (red, green, blue): `light` is the scan's linear transmission; the result is the print's linear value, in [0, 1)."""
    d = commit(s)
    x = np.maximum(np.asarray(light, dtype=np.float64), THRESHOLD)
    log_density = -np.log10(d["dmin"] / x)                              # = -log10(Dmin / max(pix, THRESHOLD))
    corrected = d["wb_high"] * log_density + d["offset"]
    print_linear = np.maximum(-(d["exposure"] * np.power(10.0, corrected) + d["black"]), 0.0)    # ((1 - 10^corrected + black) * exposure), always >= 0
    print_gamma = np.power(print_linear, d["gamma"])
    clip, comp = d["soft_clip"], d["soft_clip_comp"]
    e_to_gamma = np.exp(-(print_gamma - clip) / comp)
    return np.where(print_gamma > clip, clip + (1.0 - e_to_gamma) * comp, print_gamma)       # the highlights' roll-off (OpenEXR's)


def encode_srgb(linear: np.ndarray) -> np.ndarray:
    """The sRGB curve, which darktable's output profile puts on the module's linear result."""
    v = np.clip(linear, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1.0 / 2.4) - 0.055)


def build_lut(s: Settings, density_scale: float) -> np.ndarray:
    """(3, 65536) display values, 0-255 (float), indexed by density code (density = code / density_scale, as the conversions' tables are): the scan's transmission is 10^-density."""
    density = np.arange(65536, dtype=np.float64) / float(density_scale)
    light = np.power(10.0, -density)
    out = process(np.repeat(light[:, None], 3, axis=1), clamped(s))
    return (encode_srgb(out) * 255.0).T.astype(np.float32).copy()


# ---------------------------------------------------------------------------------------------------------------------------------------------- the auto-tuners
def _v_min(v) -> float:
    return float(min(v[0], v[1], v[2]))


def _v_max(v) -> float:
    return float(max(v[0], v[1], v[2]))


def _safe(v) -> np.ndarray:
    return np.maximum(np.asarray(v, dtype=np.float64)[:3], THRESHOLD)


def auto_dmin(s: Settings, picked) -> Settings:
    """apply_auto_Dmin: the film base is the colour picked on the film's edge."""
    return replace(s, dmin=tuple(float(v) for v in np.asarray(picked, dtype=np.float64)[:3]))


def auto_dmax(s: Settings, picked_min) -> Settings:
    """apply_auto_Dmax: from Dmin, the range of density of the film; the largest of the three for safety (big values unclip whites)."""
    rgb = np.log10(np.asarray(s.dmin, dtype=np.float64) / _safe(picked_min))
    return replace(s, d_max=_v_max(rgb))


def auto_offset(s: Settings, picked_max) -> Settings:
    """apply_auto_offset: from Dmax, the offset that rescales the density range to [0, 1]; the smallest for safety (negative values unclip blacks)."""
    rgb = np.log10(np.asarray(s.dmin, dtype=np.float64) / _safe(picked_max)) / s.d_max
    return replace(s, offset=_v_min(rgb))


def auto_wb_low(s: Settings, picked) -> Settings:
    """apply_auto_WB_low: multipliers of the offset that make the black monochrome."""
    rgb_min = np.log10(np.asarray(s.dmin, dtype=np.float64) / _safe(picked)) / s.d_max
    low = _v_min(rgb_min) / np.where(np.abs(rgb_min) < 1e-12, 1e-12, rgb_min)          # (darktable divides by it as it is; a zero is not met on a real picture)
    return replace(s, wb_low=tuple(float(v) for v in low))


def auto_wb_high(s: Settings, picked) -> Settings:
    """apply_auto_WB_high: multipliers of 1 / Dmax that make the white monochrome."""
    wb_low = np.asarray(s.wb_low, dtype=np.float64)
    rgb = np.abs(-1.0 / (s.offset * wb_low - np.log10(np.asarray(s.dmin, dtype=np.float64) / _safe(picked)) / s.d_max))
    return replace(s, wb_high=tuple(float(v) for v in rgb / _v_min(rgb)))


def auto_black(s: Settings, picked_max) -> Settings:
    """apply_auto_black: the paper black that makes the print's values run from 0 up (remapped between -3.32 EV and infinity for safety, because the gamma comes later)."""
    rgb = -np.log10(np.asarray(s.dmin, dtype=np.float64) / _safe(picked_max))
    rgb = rgb * np.asarray(s.wb_high, dtype=np.float64) / s.d_max
    rgb = rgb + np.asarray(s.wb_low, dtype=np.float64) * s.offset * np.asarray(s.wb_high, dtype=np.float64)
    rgb = 0.1 - (1.0 - np.power(10.0, rgb))
    return replace(s, black=_v_max(rgb))


def auto_exposure(s: Settings, picked_min) -> Settings:
    """apply_auto_exposure: the print exposure that makes the printed values run from 0 to 1 (remapped to [0, 0.96] for safety)."""
    rgb = -np.log10(np.asarray(s.dmin, dtype=np.float64) / _safe(picked_min))
    rgb = rgb * np.asarray(s.wb_high, dtype=np.float64) / s.d_max
    rgb = rgb + np.asarray(s.wb_low, dtype=np.float64) * s.offset
    rgb = 0.96 / (1.0 - np.power(10.0, rgb) + s.black)
    return replace(s, exposure=_v_min(rgb))


def picks_from_density(density: np.ndarray, density_scale: float, base_light=None, sample: int = 600_000) -> dict:
    """What darktable's pickers would read, taken off the picture itself instead of patches the person points at. `density` is the analysis region as density codes (h, w, 3).
    All in the scan's linear transmission: `dmin` the film base (the colour given, else the clearest 0.3 % of the picture), `min` and `max` each channel's 0.2 and 99.8 percentile (the densest
    and the thinnest readings), `shadow` the mean of the thinnest 1.5 % of the picture (where the print is blackest: what the WB low picker is aimed at), `highlight` the mean of the densest
    1.5 % (what the WB high picker is aimed at)."""
    flat = density.reshape(-1, 3)
    if flat.shape[0] > sample:
        flat = flat[:: int(np.ceil(flat.shape[0] / sample))]
    light = np.power(10.0, -(flat.astype(np.float64) / float(density_scale)))
    brightness = light.sum(axis=1)
    order = np.argsort(brightness)
    n = len(order)
    top = max(1, int(round(n * 0.015)))
    clear = max(1, int(round(n * 0.003)))
    return {
        "dmin": np.asarray(base_light, dtype=np.float64)[:3] if base_light is not None else light[order[-clear:]].mean(axis=0),
        "min": np.percentile(light, 0.2, axis=0), "max": np.percentile(light, 99.8, axis=0),
        "shadow": light[order[-top:]].mean(axis=0), "highlight": light[order[:top]].mean(axis=0),
    }


def auto_settings(s: Settings, picks: dict) -> Settings:
    """The seven auto-tuners in the order darktable's documentation gives (each reads what the ones before it set)."""
    mono = s.film == "bw"

    def grey(v):
        v = np.asarray(v, dtype=np.float64)[:3]
        return np.repeat(v.mean(), 3) if mono else v
    out = auto_dmin(s, grey(picks["dmin"]))
    out = auto_dmax(out, grey(picks["min"]))
    out = auto_offset(out, grey(picks["max"]))
    out = auto_wb_low(out, grey(picks["shadow"]))
    out = auto_wb_high(out, grey(picks["highlight"]))
    out = auto_black(out, grey(picks["max"]))
    out = auto_exposure(out, grey(picks["min"]))
    return clamped(out)
