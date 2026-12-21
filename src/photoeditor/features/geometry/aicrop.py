"""Finding the picture inside a scan with a small neural network (AutoCropNet, a U-Net exported to ONNX) - numpy + OpenCV + onnxruntime, no Qt/UI imports.

The network was trained on crops Ethan made by hand in EFAS (the film frame plus a thin edge of the border), with the pictures turned, tilted, zoomed, lit and coloured differently, and with
frames pasted on made-up backdrops (tools/autocrop_train). It looks at the whole picture squashed to a small square and says, for every point, how likely it is to be inside the frame. The
frame is then the smallest rotated rectangle round the likely points, found in the picture's real proportions so the angle is true. Model: assets/models/autocropnet.onnx.

`detect_ai_frame` gives the same answer as the other two auto crops (`FrameDetection`: a rectangle, the tilt, how much of the picture it covers), so the controller uses it the same way: find the
tilt, straighten, find the frame again in the upright picture."""
import math
import threading
from pathlib import Path
from typing import Optional

import numpy as np

from .autocrop import AUTO_STRAIGHTEN_MAX, FrameDetection

MODEL_FILE = Path(__file__).resolve().parents[2] / "assets" / "models" / "autocropnet.onnx"
THRESHOLD = 0.5
_MIN_AREA = 0.10
_SPROCKET_DEPTH = 0.25       # how far in from each side of the rectangle the sprocket search looks (fraction of the rectangle's size across that side)
_SPROCKET_SCORE = 0.55       # a line whose brightness repeats like a row of holes scores above this (0..1)
_SPROCKET_MAX_THICKNESS = 0.14   # a row of holes is at most this thick (fraction of the rectangle's size across that side); anything thicker is picture
_SPROCKET_MIN_CONTRAST = 10.0    # the holes stand out: the line's brightness varies by at least this much (0..255)
_SPROCKET_MARGIN = 2         # pixels left between the edge of the holes and the new side
_SPROCKET_START = 0.13       # the holes begin within this fraction of the rectangle's size from its side (repeating picture detail, bricks, bamboo, a fence, begins further in)
_SPROCKET_MIN_LINES = 3      # a row of holes is at least this many lines thick ...
_SPROCKET_DENSITY = 0.75     # ... and at least this share of the lines between its first and last are hole lines
_SPROCKET_MEAN_SCORE = 0.58  # ... and the lines repeat clearly on average, not just above the line threshold
_SPROCKET_MIN_KURTOSIS = 3.5  # ... and have the sharp light / dark steps of holes (kurtosis of the brightness along the line; a repeating picture pattern like bricks or slats is smoother, 2.3 to 3.1)

_session = None
_lock = threading.Lock()


def available() -> bool:
    """True when the model file is there and onnxruntime can be imported."""
    if not MODEL_FILE.is_file():
        return False
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def _get_session():
    global _session
    with _lock:
        if _session is None:
            import onnxruntime as ort

            _session = ort.InferenceSession(str(MODEL_FILE), providers=["CPUExecutionProvider"])
        return _session


def order_quad(q: np.ndarray) -> np.ndarray:
    """Four points ordered top-left, top-right, bottom-right, bottom-left, whatever order they came in."""
    q = np.asarray(q, np.float64)
    c = q.mean(0)
    q = q[np.argsort(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))]
    return np.roll(q, -int(np.argmin(q.sum(1))), axis=0)


def frame_probability(rgb: np.ndarray) -> np.ndarray:
    """(S, S) probability that each point of the squashed picture is inside the frame."""
    import cv2

    sess = _get_session()
    size = int(sess.get_inputs()[0].shape[-1])
    small = cv2.resize(rgb, (size, size), interpolation=cv2.INTER_AREA)
    x = (small.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
    logits = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    return 1.0 / (1.0 + np.exp(-logits))


def quad_from_probability(prob: np.ndarray, hw: tuple[int, int], threshold: float = THRESHOLD) -> Optional[np.ndarray]:
    """The frame as four points (fractions of the picture's width and height), or None when nothing frame-like is there."""
    import cv2

    h, w = hw
    s = prob.shape[0]
    up = cv2.resize(prob.astype(np.float32), (s * 4, s * 4), interpolation=cv2.INTER_CUBIC)      # sub-pixel corners
    n, labels, stats, _ = cv2.connectedComponentsWithStats((up > threshold).astype(np.uint8), 8)
    if n <= 1:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    ys, xs = np.nonzero(labels == best)
    if len(xs) < 30 * 16:
        return None
    pts = np.stack([(xs + 0.5) / (s * 4) * w, (ys + 0.5) / (s * 4) * h], 1).astype(np.float32)
    box = cv2.boxPoints(cv2.minAreaRect(cv2.convexHull(pts)))
    return order_quad(box / np.array([w, h]))


def tilt_deg(quad: np.ndarray, hw: tuple[int, int]) -> float:
    """How far the frame is turned from level, -45..45 degrees, from its longest edge in real pixels (the same convention as detect_frame)."""
    h, w = hw
    p = np.asarray(quad) * [w, h]
    edges = [p[(i + 1) % 4] - p[i] for i in range(4)]
    e = max(edges, key=lambda v: math.hypot(*v))
    return (math.degrees(math.atan2(e[1], e[0])) + 45.0) % 90.0 - 45.0


def _repeat_scores(gray: np.ndarray, lo: int, hi: int, lines) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each line of `gray` (a row index), how strongly the brightness between columns lo..hi repeats (normalised autocorrelation peak at lags of 5% to 30% of the length), how much it varies,
    and the kurtosis of the brightness along it (holes make sharp steps: high)."""
    import cv2

    n = hi - lo
    lag_lo, lag_hi = max(4, int(0.05 * n)), max(6, int(0.30 * n))
    window = max(3, n // 8) | 1
    scores, contrast, kurt = [], [], []
    for y in lines:
        raw = gray[y, lo:hi].astype(np.float32)
        raw = raw - np.median(raw)
        kurt.append(float(((raw / (raw.std() + 1e-6)) ** 4).mean()))
        p = gray[y, lo:hi].astype(np.float32)
        p = p - cv2.blur(p.reshape(1, -1), (window, 1)).ravel()
        spec = np.fft.rfft(p, 2 * n)
        ac = np.fft.irfft(spec * np.conj(spec))[:n]
        scores.append(float(ac[lag_lo:lag_hi].max() / (ac[0] + 1e-6)))
        contrast.append(float(p.std()))
    return np.array(scores), np.array(contrast), np.array(kurt)


def _inner_edge_of_holes(gray: np.ndarray, lo: int, hi: int, edge: int, step: int, size: int) -> Optional[int]:
    """How many lines in from `edge` (going `step` = +1 or -1 along the rows of `gray`) the row of sprocket holes ends, or None when there is none inside the search depth. `size` = the rectangle's size across this side."""
    depth = int(_SPROCKET_DEPTH * size)
    limit = gray.shape[0]
    lines = [edge + step * i for i in range(depth) if 0 <= edge + step * i < limit]
    if len(lines) < 6 or hi - lo < 40:
        return None
    score, contrast, kurt = _repeat_scores(gray, lo, hi, lines)
    holes = (score > _SPROCKET_SCORE) & (contrast > _SPROCKET_MIN_CONTRAST)
    # runs of hole lines, a gap of up to two lines is bridged; the innermost run (nearest the picture) that is thin enough is the row of holes
    runs, start, gap = [], None, 0
    for i, flag in enumerate(holes):
        if flag:
            if start is None:
                start = i
            last, gap = i, 0
        elif start is not None:
            gap += 1
            if gap > 2:
                runs.append((start, last))
                start = None
    if start is not None:
        runs.append((start, last))
    ok = []
    for a, b in runs:
        n = b - a + 1
        count = int(holes[a:b + 1].sum())
        if (_SPROCKET_MIN_LINES <= n <= max(_SPROCKET_MIN_LINES, int(_SPROCKET_MAX_THICKNESS * size)) and a <= _SPROCKET_START * size
                and count / n >= _SPROCKET_DENSITY and float(score[a:b + 1][holes[a:b + 1]].mean()) >= _SPROCKET_MEAN_SCORE
                and float(kurt[a:b + 1][holes[a:b + 1]].mean()) >= _SPROCKET_MIN_KURTOSIS):
            ok.append((a, b))
    return ok[-1][1] + 1 if ok else None


def trim_sprockets(rgb: np.ndarray, rect: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Pull each side of an upright frame rectangle in past a row of sprocket holes (or the notches of a plate-film holder) that it takes in. The holes are found by their repeating pattern along
    the side, so no picture detail is cut unless it repeats like holes. A side with no holes is left alone, and a trim that would take away more than a third of the rectangle is ignored."""
    import cv2

    h, w = rgb.shape[:2]
    x1, y1, x2, y2 = rect
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray_t = np.ascontiguousarray(gray.T)
    nx1, ny1, nx2, ny2 = x1, y1, x2, y2
    k = _inner_edge_of_holes(gray, x1, x2, y1, +1, y2 - y1)         # top
    if k is not None:
        ny1 = y1 + k + _SPROCKET_MARGIN
    k = _inner_edge_of_holes(gray, x1, x2, y2 - 1, -1, y2 - y1)     # bottom
    if k is not None:
        ny2 = y2 - k - _SPROCKET_MARGIN
    k = _inner_edge_of_holes(gray_t, y1, y2, x1, +1, x2 - x1)       # left
    if k is not None:
        nx1 = x1 + k + _SPROCKET_MARGIN
    k = _inner_edge_of_holes(gray_t, y1, y2, x2 - 1, -1, x2 - x1)   # right
    if k is not None:
        nx2 = x2 - k - _SPROCKET_MARGIN
    if (nx2 - nx1) < 0.67 * (x2 - x1) or (ny2 - ny1) < 0.67 * (y2 - y1):
        return rect
    return (nx1, ny1, nx2, ny2)


def detect_ai_frame(rgb: np.ndarray, inset: float = 0.0, max_skew: float = AUTO_STRAIGHTEN_MAX, keep_sprockets: bool = False) -> Optional[FrameDetection]:
    """The frame in an uint8 RGB picture, or None when the network sees none. `max_skew` 0 means the picture is already upright: the rectangle is then the average of the frame's
    four sides (so a left-over tenth of a degree does not make it a little bigger); otherwise the tilt is reported for the caller to straighten.
    By default the rectangle is pulled in past any row of sprocket holes it takes in (the frame only); `keep_sprockets=True` leaves it as the network drew it (the frame plus a thin edge of the border)."""
    h, w = rgb.shape[:2]
    if h < 32 or w < 32 or not available():
        return None
    quad = quad_from_probability(frame_probability(rgb), (h, w))
    if quad is None:
        return None
    a, b = quad[1] - quad[0], quad[3] - quad[0]
    area = float(abs(a[0] * b[1] - a[1] * b[0]))
    if area < _MIN_AREA:
        return None
    skew = tilt_deg(quad, (h, w)) if max_skew > 0 else 0.0
    tl, tr, br, bl = quad
    x1, x2 = (tl[0] + bl[0]) / 2, (tr[0] + br[0]) / 2
    y1, y2 = (tl[1] + tr[1]) / 2, (bl[1] + br[1]) / 2
    if max_skew > 0 and abs(skew) > 1e-6:       # tilted: the rectangle that holds the whole turned frame (the caller straightens and asks again for the exact one)
        x1, x2, y1, y2 = quad[:, 0].min(), quad[:, 0].max(), quad[:, 1].min(), quad[:, 1].max()
    px, py = inset * w, inset * h
    x1, y1 = max(0.0, x1 * w + px), max(0.0, y1 * h + py)
    x2, y2 = min(float(w), x2 * w - px), min(float(h), y2 * h - py)
    if x2 - x1 < 8 or y2 - y1 < 8:
        return None
    rect = (round(x1), round(y1), round(x2), round(y2))
    if not keep_sprockets and abs(skew) <= 1.0:      # a tilted frame is trimmed on the upright pass, after the caller has straightened it
        rect = trim_sprockets(rgb, rect)
    return FrameDetection(rect=rect, skew_deg=round(skew, 2), coverage=float((rect[2] - rect[0]) * (rect[3] - rect[1]) / (w * h)))
