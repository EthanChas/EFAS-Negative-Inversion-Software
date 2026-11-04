"""One density range for a whole roll, for the Noritsu look - numpy only, no Qt.

The Noritsu look stretches each picture between its own Dmin and Dmax, read off that picture. A snow frame and a night frame of the same roll are then each stretched to fill the
same output, so equal film and exposure do not come out alike. The film base is already read once for a roll (rollbase.py); this does the same for the range: each frame's Dmin
and Dmax are measured as usual, and the roll's range is their per-channel median. With "Use the roll's density range" on, every frame is stretched between those, so a frame that
is denser or thinner than the rest stays denser or thinner. After negaflow's roll-calibrated range (its Chroma Engine documentation), which uses the median of three or more frames."""

from dataclasses import dataclass

import numpy as np

MIN_FRAMES = 3
MIN_SPAN = 0.05        # a frame whose Dmax is less than this above its Dmin has no picture in it to measure


@dataclass(frozen=True)
class RollRange:
    dmin: tuple[float, float, float]
    dmax: tuple[float, float, float]
    frames: int            # how many frames the range was read from
    checked: int           # how many frames were looked at
    spread: float          # how far the frames' Dmax were from the roll's, at the most (density units): a roll of very different exposures has a wide one


def estimate(readings: list[tuple], checked: int | None = None) -> RollRange | None:
    """The roll's range from frames' (dmin, dmax) readings (each a triple per colour), or None when fewer than MIN_FRAMES have a usable one."""
    usable = []
    for dmin, dmax in readings:
        lo, hi = np.asarray(dmin, dtype=np.float64), np.asarray(dmax, dtype=np.float64)
        if lo.shape == (3,) and hi.shape == (3,) and np.all(np.isfinite(lo)) and np.all(np.isfinite(hi)) and np.all(hi - lo >= MIN_SPAN):
            usable.append((lo, hi))
    if len(usable) < MIN_FRAMES:
        return None
    lows = np.array([u[0] for u in usable])
    highs = np.array([u[1] for u in usable])
    dmin, dmax = np.median(lows, axis=0), np.median(highs, axis=0)
    spread = float(np.abs(highs - dmax).max())
    return RollRange(tuple(float(v) for v in dmin), tuple(float(v) for v in dmax), len(usable), int(checked if checked is not None else len(readings)), spread)


def clean(dmin, dmax) -> tuple[tuple, tuple] | None:
    """A stored range as two triples of floats, or None when it is not one (a damaged row never reaches the conversion)."""
    try:
        lo = tuple(float(v) for v in dmin)
        hi = tuple(float(v) for v in dmax)
    except (TypeError, ValueError):
        return None
    if len(lo) != 3 or len(hi) != 3 or not all(np.isfinite(lo + hi)) or any(h - l < MIN_SPAN for l, h in zip(lo, hi)):
        return None
    return lo, hi
