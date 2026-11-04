"""Dust Guard - dust and hairs found like Auto Dust Removal finds them, but each find is judged before anything is repaired. numpy + OpenCV only, no Qt.

Auto Dust Removal repairs every thin, elongated mark it finds as a hair, however long: a power line, a railing, a cable or a spider's web that happens to be thin and lighter than what is
behind it is "a hair" to it. Dust Guard takes the same candidates (the statistics of retouch/logic.py, so the Threshold means the same) and measures each one: how big, how thin, how
long beside the frame, how straight, and whether the line goes on past its ends. A speck is a speck; a hair is short, and ends; a mark that is long, or that runs on beyond its own ends
as a line in the picture does, is left alone and counted, not repaired. Those it repairs go through the same repair as the other dust tools (grain borrowed from the nearest clean pixel).
The idea of telling dust from structure in the picture by its shape, and of keeping the marks it declines, is after negaflow's GrainMend (its documentation); the rules here are our own.
"""

from dataclasses import dataclass, field

import numpy as np

from ..retouch import logic as rt

DEFAULT_THRESHOLD = rt.DEFAULT_THRESHOLD
DEFAULT_SIZE = rt.DEFAULT_SIZE
THRESHOLD_RANGE = (0.0, 1.0)
SIZE_RANGE = rt.DUST_SIZE_RANGE

HAIR_MAX = 0.12          # the longest a hair is, as a share of the picture's long side: longer than that is a line in the picture, or a scratch
SPECK_MAX = 0.015        # the widest a speck is, as a share of the picture's long side (its area is up to the square of this)
THIN_MIN = 6.0           # how many times as long as thick a mark is before it is called a line (the detector's own hair test is 8, by area)
STRAIGHT = 0.03          # a line is straight when its pixels are within this share of its length of the best line through them
CONTINUES = 0.5          # a line goes on past its end when this share of the points beyond it still show the same mark


LAST: dict = {}      # photo token -> (what was repaired by kind, what was left alone by reason), the last time the module looked at it: for the panel to say (a render thread writes it)


@dataclass
class GuardResult:
    mask: np.ndarray | None = None          # 1 where a mark is repaired, at the size the detection was made (the picture reduced to 1600 px)
    kept: np.ndarray | None = None          # 1 where a mark was found and left alone
    repaired: dict = field(default_factory=dict)      # kind -> how many marks
    left: dict = field(default_factory=dict)          # why -> how many marks


def clean(raw) -> dict:
    """The settings of the module as stored: {"threshold", "size", "lines"}; an empty dict for off. A value outside its range is brought back, a bad one dropped to its default."""
    if not isinstance(raw, dict):
        return {}
    try:
        threshold = min(max(float(raw.get("threshold", DEFAULT_THRESHOLD)), THRESHOLD_RANGE[0]), THRESHOLD_RANGE[1])
    except (TypeError, ValueError):
        threshold = DEFAULT_THRESHOLD
    try:
        size = int(min(max(int(round(float(raw.get("size", DEFAULT_SIZE)))), SIZE_RANGE[0]), SIZE_RANGE[1]))
    except (TypeError, ValueError):
        size = DEFAULT_SIZE
    return {"threshold": round(threshold, 4), "size": size, "lines": raw.get("lines") is not False}


def _features(sub: np.ndarray, area: int) -> dict:
    """What one mark is like. `sub` is its mask (a crop of the picture, 0/1)."""
    cv2 = rt._cv()
    pts = np.column_stack(np.nonzero(sub))[:, ::-1].astype(np.float32)        # x, y
    dist = cv2.distanceTransform(np.pad(sub.astype(np.uint8), 1), cv2.DIST_L2, 5)
    thickness = max(1.0, 2.0 * float(dist.max()))
    if len(pts) >= 5:
        (_cx, _cy), (rw, rh), _a = cv2.minAreaRect(pts)
        length = max(rw, rh, thickness)
    else:
        length = thickness
    straight, direction = 1.0, None
    if len(pts) >= 5:
        vx, vy, x0, y0 = (float(v[0]) for v in cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01))
        direction = (vx, vy)
        off = (pts[:, 0] - x0) * -vy + (pts[:, 1] - y0) * vx
        straight = float(np.sqrt(np.mean(off * off))) / max(length, 1.0)
        along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        ends = ((x0 + float(along.min()) * vx, y0 + float(along.min()) * vy), (x0 + float(along.max()) * vx, y0 + float(along.max()) * vy))
    else:
        ends = None
    return {"area": area, "thickness": thickness, "length": length, "elong": length / thickness, "straight": straight, "direction": direction, "ends": ends}


def _goes_on(z: np.ndarray, floor: float, f: dict, x_off: int, y_off: int) -> bool:
    """Whether the mark's line is still there past either end: points on its own line, beyond the ends, that show the same kind of mark (z above `floor`)."""
    if f["direction"] is None or f["ends"] is None:
        return False
    h, w = z.shape
    vx, vy = f["direction"]
    reach = max(6, int(0.6 * f["length"]))
    for sign, (ex, ey) in zip((-1.0, 1.0), f["ends"]):
        hits = total = 0
        for t in range(int(f["thickness"]) + 2, reach + int(f["thickness"]) + 2):
            x, y = int(round(ex + x_off + sign * vx * t)), int(round(ey + y_off + sign * vy * t))
            if not (1 <= x < w - 1 and 1 <= y < h - 1):
                continue
            total += 1
            if float(z[y - 1:y + 2, x - 1:x + 2].max()) >= floor:
                hits += 1
        if total >= 4 and hits / total >= CONTINUES:
            return True
    return False


def analyse(lin: np.ndarray, threshold: float = DEFAULT_THRESHOLD, size: int = DEFAULT_SIZE, protect_lines: bool = True, stats_cache=None, cache_token=None) -> GuardResult:
    """Find the marks in a scan (linear light, float32 H x W x 3) and judge each; see the module's docstring. The result is at the size the detection is made (the picture reduced to 1600 px)."""
    cv2 = rt._cv()
    small = rt._min_pool(lin, rt._DETECT_REF)
    key = (cache_token, int(size), small.shape)
    if stats_cache is not None and stats_cache.key == key:
        stats = stats_cache.stats
    else:
        stats = rt.compute_dust_stats(small, int(size))
        if stats_cache is not None:
            stats_cache.key, stats_cache.stats = key, stats
    proxy, _background, z, texture = stats[:4]
    hi = rt.detect_bar(threshold)
    seeds = (z >= hi) & (proxy > rt._DETECT_PROXY_MIN)
    result = GuardResult()
    if not np.any(seeds):
        return result
    scale = rt.film_scale(proxy.shape)
    lo = max(rt._DETECT_Z_GROW, hi * rt._DETECT_Z_GROW_FRAC)
    reach = int(round(rt._DETECT_GROW_REACH * max(1, size) * scale))
    near = cv2.dilate(seeds.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1,) * 2)) > 0
    n_lbl, lab, cc, _ = cv2.connectedComponentsWithStats((near & (z >= lo)).astype(np.uint8), connectivity=8)
    bar = hi * (1.0 + rt._DETECT_TEXTURE_GAIN * np.maximum(texture - rt._DETECT_TEXTURE_KNEE, 0.0))
    strong = np.zeros(n_lbl, dtype=bool)
    strong[np.unique(lab[seeds & (z >= bar)])] = True
    seeded = np.zeros(n_lbl, dtype=bool)
    seeded[np.unique(lab[seeds])] = True

    long_side = float(max(proxy.shape))
    accept = np.zeros(n_lbl, dtype=bool)
    refuse = np.zeros(n_lbl, dtype=bool)
    repaired: dict = {}
    left: dict = {}

    def say(table: dict, what: str) -> None:
        table[what] = table.get(what, 0) + 1

    for i in np.flatnonzero(seeded[1:]) + 1:
        x0, y0 = int(cc[i, cv2.CC_STAT_LEFT]), int(cc[i, cv2.CC_STAT_TOP])
        bw, bh = int(cc[i, cv2.CC_STAT_WIDTH]), int(cc[i, cv2.CC_STAT_HEIGHT])
        area = int(cc[i, cv2.CC_STAT_AREA])
        sub = lab[y0:y0 + bh, x0:x0 + bw] == i
        thin = rt._is_hair(sub, area)
        if not (strong[i] or thin):
            refuse[i] = True       # a mark in a textured part that is not clearly above the texture: the picture
            say(left, "texture")
            continue
        f = _features(sub, area)
        if thin or f["elong"] >= THIN_MIN:
            if f["length"] > HAIR_MAX * long_side:
                if protect_lines:
                    refuse[i] = True
                    say(left, "a long line")
                    continue
                accept[i] = True
                say(repaired, "long line")
                continue
            if protect_lines and f["straight"] <= STRAIGHT and f["length"] >= 0.03 * long_side and _goes_on(z, lo, f, x0, y0):
                refuse[i] = True
                say(left, "a line that goes on")
                continue
            accept[i] = True
            say(repaired, "hair")
        else:
            if area > (SPECK_MAX * long_side) ** 2:
                refuse[i] = True
                say(left, "too big for dust")
                continue
            accept[i] = True
            say(repaired, "speck")
    result.mask = accept[lab].astype(np.uint8)
    result.kept = refuse[lab].astype(np.uint8)
    result.repaired, result.left = repaired, left
    if not result.mask.any():
        result.mask = None
    if not result.kept.any():
        result.kept = None
    return result


def mask_for_source(mask: np.ndarray | None, shape: tuple[int, int]) -> np.ndarray | None:
    """The mask at the size of the scan it is repaired in (nearest: the repair widens each mark by a pixel or two itself)."""
    if mask is None:
        return None
    if mask.shape == tuple(shape):
        return mask
    cv2 = rt._cv()
    return cv2.resize(mask, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
