"""darktable's own presets for the Contrast Equalizer (init_presets in src/iop/atrous.c), less the three that are about denoising (denoise, denoise & sharpen, denoise chroma): coarse, sharpen,
bloom, clarity, and the nine deblur ones. Each is computed from the same formulas the source uses (the loops over the six points of each curve)."""
import math

import numpy as np

from . import logic as C

BANDS = C.BANDS
_X = [k / (BANDS - 1.0) for k in range(BANDS)]
PRESETS: dict[str, dict] = {}


def _make(name: str, L, c, s, Lt, ct) -> None:
    """Each argument is the list of six y values of that curve; the x values are always k / 5."""
    x = np.array([_X] * 5, dtype=np.float32)
    y = np.array([L, c, s, Lt, ct], dtype=np.float32)
    PRESETS[name] = C.values_from(x, y, 1.0)


_make("coarse",
      [max(0.5, 0.75 - 0.5 * k / (BANDS - 1.0)) for k in range(BANDS)], [max(0.5, 0.55 - 0.5 * k / (BANDS - 1.0)) for k in range(BANDS)],
      [min(0.5, 0.2 + 0.35 * k / (BANDS - 1.0)) for k in range(BANDS)], [0.0] * BANDS, [0.0] * BANDS)
_make("sharpen", [0.5 + 0.25 * k / float(BANDS) for k in range(BANDS)], [0.5] * BANDS, [0.5] * BANDS, [0.0] * BANDS, [0.0] * BANDS)
_bloom = [min(0.5, 0.3 + 0.35 * k / (BANDS - 1.0)) for k in range(BANDS)]
_bloom[0] = 0.5
_make("bloom", _bloom, [0.5] * BANDS, [0.0] * BANDS, [0.0] * BANDS, [0.0] * BANDS)
_make("clarity", [0.6] * BANDS, [0.55] * BANDS, [0.0] * BANDS, [0.0] * BANDS, [0.0] * BANDS)


def _gauss(x: float, sigma: float) -> float:
    """GAUSS(x, sigma) of the source."""
    return math.exp(-(1.0 - x) * (1.0 - x) / (sigma * sigma)) / (2.0 * sigma * math.pow(math.pi, 0.5))


_SIGMA = 3.0 / (BANDS - 1)
# (name, which of fine / medium / coarse are summed, the divisor of the boost, the divisor of the noise threshold)
for _name, _parts, _boost_div, _noise_div in (
    ("deblur | large blur | strength 3", ("fine", "medium", "coarse"), 16.0, 128.0), ("deblur | medium blur | strength 3", ("fine", "medium"), 16.0, 128.0), ("deblur | fine blur | strength 3", ("fine",), 16.0, 128.0),
    ("deblur | large blur | strength 2", ("fine", "medium", "coarse"), 24.0, 192.0), ("deblur | medium blur | strength 2", ("fine", "medium"), 24.0, 192.0), ("deblur | fine blur | strength 2", ("fine",), 24.0, 192.0),
    ("deblur | large blur | strength 1", ("fine", "medium", "coarse"), 32.0, 128.0), ("deblur | medium blur | strength 1", ("fine", "medium"), 32.0, 128.0), ("deblur | fine blur | strength 1", ("fine",), 32.0, 128.0),
):
    _coeff, _noise = [], []
    for _k in range(BANDS):
        _x = _k / float(BANDS - 1)
        _total = sum({"fine": _gauss(_x, 0.5 * _SIGMA), "medium": _gauss(_x, _SIGMA), "coarse": _gauss(_x, 2 * _SIGMA)}[p] for p in _parts)
        _coeff.append(0.5 + _total / _boost_div)
        _noise.append(_total / _noise_div)
    _make(_name, _coeff, [0.5] * BANDS, _coeff, _noise, _noise)

NAMES = tuple(PRESETS)
