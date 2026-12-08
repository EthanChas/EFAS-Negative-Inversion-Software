"""Trichrome: three black-and-white pictures of one scene, taken (or scanned) through a red, a green and a blue filter, become the red, green and blue channels of one colour
picture. Numpy and OpenCV only, no Qt/UI.

Each frame is first turned into one grey plane (the mean of its channels: a black-and-white frame has three equal ones). The frames never line up perfectly after a filter change,
so the red and blue planes are moved onto the green one (found from the edges of each plane, which look alike in every filter while the tones do not), and the picture is cut
back to the part all three share, so no colour fringe is left at the border.
"""

import os
from dataclasses import dataclass, field

import numpy as np

from ..densitometry import merge

CHANNELS = ("red", "green", "blue")
MAX_SHIFT_FRACTION = 0.04       # a frame that moved more than this share of the picture's long side is not matched (EFAS leaves it where it is and says so)
MIN_RESPONSE = 0.1              # how clean the match has to be (phase-correlation response); filters change the tones, so this is lower than for scans lit the same way
NEGLIGIBLE_SHIFT = 0.1          # pixels: a smaller measured movement is the measuring, not the frame
MAX_GAIN = 4.0                  # balancing never lifts or dims a plane by more than this


class TrichromeError(ValueError):
    """The frames cannot be combined, with the reason."""


@dataclass(frozen=True)
class TrichromeResult:
    rgb16: np.ndarray                                   # height x width x 3, uint16, red / green / blue
    shifts: tuple[tuple[float, float], ...]             # how far each of the red, green and blue planes was moved (pixels; green is the reference)
    trimmed: tuple[int, int, int, int]                  # pixels cut from the left, top, right and bottom to remove the edges the shifts left empty
    gains: tuple[float, float, float]                   # what each plane was multiplied by (1, 1, 1 unless balancing was asked for)
    warnings: tuple[str, ...] = field(default_factory=tuple)


def grey_plane(image: np.ndarray) -> np.ndarray:
    """One frame as a float32 plane, 0..1: a grey picture as it is, a colour one as the mean of its channels."""
    a = np.asarray(image)
    if a.ndim == 3:
        a = a[..., :3].astype(np.float32).mean(axis=2) if a.shape[2] >= 3 else a[..., 0].astype(np.float32)
    else:
        a = a.astype(np.float32)
    top = 65535.0 if image.dtype == np.uint16 else 255.0 if image.dtype == np.uint8 else 1.0
    return np.clip(a / top, 0.0, 1.0).astype(np.float32)


def _edges(plane: np.ndarray) -> np.ndarray:
    """What the three planes have in common whatever the filter: the outlines (gradient size of the lightly blurred plane), each scaled to the same spread."""
    import cv2

    g = cv2.GaussianBlur(plane, (0, 0), 1.5)
    mag = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    return mag / max(float(np.percentile(mag, 99)), 1e-6)


def _trim(shifts: list[tuple[float, float]], shape: tuple[int, int]) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) pixels to cut after shift_image moved each plane by (-dx, -dy): what was at x lands at x - dx, so a positive dx leaves the right edge empty."""
    h, w = shape
    left = max([0] + [int(np.ceil(-dx)) + 1 for dx, _ in shifts if dx < -0.001])
    right = max([0] + [int(np.ceil(dx)) + 1 for dx, _ in shifts if dx > 0.001])
    top = max([0] + [int(np.ceil(-dy)) + 1 for _, dy in shifts if dy < -0.001])
    bottom = max([0] + [int(np.ceil(dy)) + 1 for _, dy in shifts if dy > 0.001])
    if left + right >= w // 2 or top + bottom >= h // 2:
        return 0, 0, 0, 0
    return left, top, right, bottom


def combine(red: np.ndarray, green: np.ndarray, blue: np.ndarray, align: bool = True, balance: bool = False) -> TrichromeResult:
    """The three frames (any mix of grey / colour, 8 or 16 bit, all the same size) -> one 16-bit colour picture."""
    planes = [grey_plane(f) for f in (red, green, blue)]
    shape = planes[0].shape
    if any(p.shape != shape for p in planes):
        sizes = ", ".join(f"{name} {p.shape[1]} x {p.shape[0]}" for name, p in zip(CHANNELS, planes))
        raise TrichromeError(f"The three frames are not the same size ({sizes}). Give each the same crop and turn, or none.")
    warnings: list[str] = []
    shifts: list[tuple[float, float]] = [(0.0, 0.0)] * 3
    if align:
        limit = MAX_SHIFT_FRACTION * max(shape)
        ref = _edges(planes[1])
        shifts = []
        for i, plane in enumerate(planes):
            if i == 1:
                shifts.append((0.0, 0.0))
                continue
            dx, dy, response = merge.estimate_shift(ref, _edges(plane))
            if response < MIN_RESPONSE or max(abs(dx), abs(dy)) > limit:
                warnings.append(f"The {CHANNELS[i]} frame could not be matched to the green one (it may differ too much, or have moved too far), so it was left where it is.")
                shifts.append((0.0, 0.0))
            elif max(abs(dx), abs(dy)) < NEGLIGIBLE_SHIFT:
                shifts.append((0.0, 0.0))                  # already in line: nothing is moved, so nothing is trimmed
            else:
                planes[i] = merge.shift_image(plane, dx, dy)
                shifts.append((dx, dy))
    left, top, right, bottom = _trim(shifts, shape)
    if left or top or right or bottom:
        h, w = shape
        planes = [p[top:h - bottom, left:w - right] for p in planes]
    gains = (1.0, 1.0, 1.0)
    if balance:
        med = np.array([max(float(np.median(p)), 1e-4) for p in planes])
        g = np.clip(med.mean() / med, 1.0 / MAX_GAIN, MAX_GAIN)
        g = g / g.max()                                  # nothing is lifted, so nothing clips
        planes = [p * float(k) for p, k in zip(planes, g)]
        gains = (float(g[0]), float(g[1]), float(g[2]))
    for name, p in zip(CHANNELS, planes):
        if float((p >= 0.995).mean()) > 0.01:
            warnings.append(f"{name.capitalize()}: more than 1% of the frame is pure white, so its highlights are clipped.")
    rgb = np.stack(planes, axis=-1)
    return TrichromeResult(np.round(np.clip(rgb, 0.0, 1.0) * 65535.0).astype(np.uint16), tuple(shifts), (left, top, right, bottom), gains, tuple(warnings))


def suggested_output(first_path: str) -> str:
    stem = os.path.splitext(os.path.basename(first_path))[0]
    return os.path.join(os.path.dirname(first_path), f"{stem}_trichrome.tif")


def write_tiff(rgb16: np.ndarray, path: str) -> None:
    """A 16-bit TIFF (encoded in memory, so folders with accented letters work on Windows too)."""
    import cv2

    ok, data = cv2.imencode(".tif", cv2.cvtColor(rgb16, cv2.COLOR_RGB2BGR))
    if not ok:
        raise TrichromeError("The picture could not be encoded as a TIFF.")
    tmp = path + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data.tobytes())
    os.replace(tmp, path)


def summarise(result: TrichromeResult) -> str:
    h, w = result.rgb16.shape[:2]
    lines = [f"Combined the three frames into one {w} x {h} 16-bit colour picture."]
    moved = [(n, v) for n, v in zip(CHANNELS, result.shifts) if max(abs(v[0]), abs(v[1])) > 0.05]
    if moved:
        lines.append("Alignment: " + ", ".join(f"{n} moved {v[0]:+.1f}, {v[1]:+.1f} px" for n, v in moved) + ".")
    if any(result.trimmed):
        lines.append("Edges trimmed so no colour fringe is left: " + ", ".join(f"{n} {v}" for n, v in zip(("left", "top", "right", "bottom"), result.trimmed) if v) + " px.")
    if any(abs(g - 1.0) > 1e-3 for g in result.gains):
        lines.append("Channels balanced: " + ", ".join(f"{n} x{g:.2f}" for n, g in zip(CHANNELS, result.gains)) + ".")
    lines.extend(result.warnings)
    return "\n".join(lines)
