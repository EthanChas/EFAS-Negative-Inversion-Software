"""Stitching: join overlapping tiles of one big negative (a 120 or 4x5 frame scanned in sections, or a long strip) into one picture - numpy and OpenCV only, no Qt.

The tiles can be given in any order and any arrangement (a row, a column, a grid): every tile is matched to every other one by the picture's own detail (SIFT points, kept only
where they agree on one movement), the best-matched links form a tree from the first tile to all the others, and each tile is placed by following that tree. A link is a shift plus a small
turn (a similarity with the scale held near 1: the camera moved, it did not zoom). Nothing here knows about film: a negative's tones are joined as they are, before any conversion.

Each tile's brightness is then evened against its neighbours in the overlaps (a gain per tile and colour, kept close to 1), and the tiles are blended with feathered edges, in horizontal bands
so a big mosaic never needs more than one band of working memory. What it cannot do: tiles with too little detail in common (a flat sky), a lens that bends the picture a lot (the seams then
show a doubled edge: correct the lens first), or tiles shot with a different focus or tilt - it tells the user which link is weak instead of hiding it."""
from dataclasses import dataclass, field

import numpy as np

MAX_TILES = 40
MAX_MOSAIC_PIXELS = 600_000_000         # the mosaic's size is refused above this (a mistaken link can make it huge)
ANALYSIS_EDGE = 2000                    # the long edge, in pixels, the tiles are matched at
MIN_INLIERS = 12                        # fewer agreeing points than this is no link
WEAK_INLIERS = 40                       # a link with fewer is joined but reported as weak
SCALE_RANGE = (0.9, 1.1)                # a link whose scale is outside this is a mistake (the tiles were not shot at one zoom)
RATIO = 0.75                            # Lowe's ratio test for a match
RANSAC_PIXELS = 3.0                     # (analysis pixels) how far a point may be from the shared movement and still agree
GAIN_REGULARISATION = 0.05              # pulls every tile's gain towards 1, so a whole mosaic cannot drift in brightness
GAIN_LIMITS = (0.7, 1.4)
FEATHER = 0.2                           # the blend ramp at a tile's edge, as a part of its shorter side
BAND_ROWS = 384


class StitchError(ValueError):
    """The tiles cannot be joined: the message says why in plain words."""


@dataclass(frozen=True)
class Link:
    a: int                      # tile numbers (0 = the first tile given)
    b: int
    inliers: int                # how many points agree on the shift
    rms: float                  # how far they are from it, in pixels of the full tiles
    used: bool                  # whether this link is on the tree the placement followed


@dataclass
class StitchResult:
    image: np.ndarray                                 # HxWx3 uint16, RGB
    matrices: list                                    # per tile, the 2x3 matrix from the tile's pixels to the mosaic's
    gains: np.ndarray                                 # (tiles, 3) brightness factors applied
    links: list = field(default_factory=list)
    labels: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


# ------------------------------------------------------------------------------------------------------------------ looking at the tiles
def _cv():
    import cv2

    return cv2


def to_uint16(tile: np.ndarray) -> np.ndarray:
    """A tile as HxWx3 uint16 (an 8-bit tile is widened, a grey one made into three colours, an alpha channel dropped)."""
    t = np.asarray(tile)
    if t.ndim == 2:
        t = np.repeat(t[:, :, None], 3, axis=2)
    if t.ndim != 3 or t.shape[2] < 3:
        raise StitchError("A tile is not a colour or grey picture.")
    t = t[:, :, :3]
    if t.dtype == np.uint8:
        return t.astype(np.uint16) * np.uint16(257)
    if t.dtype != np.uint16:
        raise StitchError("A tile must be an 8-bit or 16-bit picture.")
    return np.ascontiguousarray(t)


def _analysis(tile16: np.ndarray):
    """(an 8-bit grey picture of the tile for finding points, the factor it was shrunk by). Contrast is stretched on its own percentiles, because a negative's tones sit in a narrow
    range, and a small blur takes off the grain, which would make false points."""
    cv2 = _cv()
    h, w = tile16.shape[:2]
    s = min(1.0, ANALYSIS_EDGE / max(h, w))
    grey = tile16.astype(np.float32).mean(axis=2)
    if s < 1.0:
        grey = cv2.resize(grey, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)
    lo, hi = np.percentile(grey, (1.0, 99.0))
    if hi - lo < 1e-3:
        raise StitchError("A tile is a flat colour: there is nothing in it to join by.")
    grey = np.clip((grey - lo) / (hi - lo), 0.0, 1.0)
    grey = cv2.GaussianBlur(grey, (0, 0), 1.0)
    return (grey * 255.0 + 0.5).astype(np.uint8), s


def _features(tile16: np.ndarray):
    cv2 = _cv()
    grey, s = _analysis(tile16)
    sift = cv2.SIFT_create(nfeatures=5000, contrastThreshold=0.02)
    keypoints, descriptors = sift.detectAndCompute(grey, None)
    pts = np.array([k.pt for k in keypoints], dtype=np.float32).reshape(-1, 2) / np.float32(s)      # (in the full tile's pixels)
    return pts, descriptors


def _match(fa, fb):
    """The similarity (2x3, from b's pixels to a's) that the points of two tiles agree on, with its inlier count and rms, or None."""
    cv2 = _cv()
    pa, da = fa
    pb, db = fb
    if da is None or db is None or len(pa) < MIN_INLIERS or len(pb) < MIN_INLIERS:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(db, da, k=2)
    good = [m[0] for m in pairs if len(m) == 2 and m[0].distance < RATIO * m[1].distance]
    if len(good) < MIN_INLIERS:
        return None
    src = pb[[m.queryIdx for m in good]]
    dst = pa[[m.trainIdx for m in good]]
    threshold = RANSAC_PIXELS * max(1.0, float(np.ptp(pa[:, 0]) / ANALYSIS_EDGE))      # (the threshold is in analysis pixels; the points are in full ones)
    m, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=threshold, maxIters=4000, confidence=0.999, refineIters=20)
    if m is None or inliers is None:
        return None
    inliers = inliers.ravel().astype(bool)
    n = int(inliers.sum())
    if n < MIN_INLIERS:
        return None
    scale = float(np.hypot(m[0, 0], m[1, 0]))
    if not SCALE_RANGE[0] <= scale <= SCALE_RANGE[1]:
        return None
    moved = src[inliers] @ m[:, :2].T + m[:, 2]
    rms = float(np.sqrt(np.mean(np.sum((moved - dst[inliers]) ** 2, axis=1))))
    return m.astype(np.float64), n, rms


def _compose(outer: np.ndarray, inner: np.ndarray) -> np.ndarray:
    """The 2x3 matrix that does `inner` and then `outer`."""
    return (np.vstack([outer, [0, 0, 1]]) @ np.vstack([inner, [0, 0, 1]]))[:2]


def place_tiles(tiles: list[np.ndarray], progress=None) -> tuple[list[np.ndarray], list[Link]]:
    """Where each tile goes: 2x3 matrices from the tiles' own pixels to the first tile's, and every link found between two tiles. Raises StitchError when the tiles do not all join."""
    n = len(tiles)
    feats = []
    for i, t in enumerate(tiles):
        if progress:
            progress(i, n, f"Finding detail in tile {i + 1}")
        feats.append(_features(t))
    found: dict[tuple[int, int], tuple] = {}
    for a in range(n):
        for b in range(a + 1, n):
            r = _match(feats[a], feats[b])
            if r is not None:
                found[(a, b)] = r      # (matrix from b to a, inliers, rms)
    order = sorted(found, key=lambda k: -found[k][1])
    # the strongest links first, joined as a tree (Kruskal): a weak link is used only when it is the only way to a tile
    parent = list(range(n))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    tree = []
    for key in order:
        ra, rb = root(key[0]), root(key[1])
        if ra != rb:
            parent[rb] = ra
            tree.append(key)
    if len(tree) < n - 1:
        lost = sorted({i for i in range(n) if root(i) != root(0)})
        names = ", ".join(str(i + 1) for i in lost)
        raise StitchError(f"Tile {names} could not be joined to the first tile: they share too little detail with any other tile. "
                          "Tiles need to overlap by about a fifth, and the overlap needs some detail (not a flat sky).")
    adjacent: dict[int, list] = {i: [] for i in range(n)}
    for a, b in tree:
        m = found[(a, b)][0]                       # b -> a
        adjacent[a].append((b, m))
        inverse = np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]
        adjacent[b].append((a, inverse))
    matrices: list = [None] * n
    matrices[0] = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    stack = [0]
    while stack:
        i = stack.pop()
        for j, m_ji in adjacent[i]:                # m_ji: j -> i
            if matrices[j] is None:
                matrices[j] = _compose(matrices[i], m_ji)
                stack.append(j)
    links = [Link(a, b, found[(a, b)][1], found[(a, b)][2], (a, b) in tree) for (a, b) in order]
    return matrices, links


# ------------------------------------------------------------------------------------------------------------------ brightness
def _corners(shape, m: np.ndarray) -> np.ndarray:
    h, w = shape[:2]
    c = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float64)
    return c @ m[:, :2].T + m[:, 2]


def mosaic_frame(tiles, matrices) -> tuple[list[np.ndarray], int, int]:
    """The matrices moved so the mosaic starts at (0, 0), and its width and height in pixels."""
    pts = np.vstack([_corners(t.shape, m) for t, m in zip(tiles, matrices)])
    x0, y0 = np.floor(pts.min(axis=0))
    x1, y1 = np.ceil(pts.max(axis=0))
    w, h = int(x1 - x0), int(y1 - y0)
    if w < 1 or h < 1 or w * h > MAX_MOSAIC_PIXELS:
        raise StitchError(f"The joined picture would be {w} x {h} pixels, which is too large: a tile was probably matched wrongly. Check the tiles and their order.")
    shifted = []
    for m in matrices:
        s = m.copy()
        s[0, 2] -= x0
        s[1, 2] -= y0
        shifted.append(s)
    return shifted, w, h


def _feather(h: int, w: int) -> np.ndarray:
    """A tile's blend weight, 0 at its edge rising to 1 inside, as 8 bits (the first pixels of the edge are zero, so the half-blended border pixel never counts)."""
    ramp = max(2.0, FEATHER * min(h, w))
    y = np.minimum(np.arange(h), np.arange(h)[::-1]).astype(np.float32)
    x = np.minimum(np.arange(w), np.arange(w)[::-1]).astype(np.float32)
    wy = np.clip((y - 1.0) / ramp, 0.0, 1.0)
    wx = np.clip((x - 1.0) / ramp, 0.0, 1.0)
    return (np.outer(wy, wx) * 255.0 + 0.5).astype(np.uint8)


def solve_gains(tiles, shifted, width: int, height: int) -> np.ndarray:
    """A brightness factor per tile and colour that makes the tiles agree where they overlap (Brown and Lowe's gain compensation, on a small copy), pulled towards 1."""
    cv2 = _cv()
    n = len(tiles)
    s = min(1.0, 600.0 / max(width, height))
    sw, sh = max(1, round(width * s)), max(1, round(height * s))
    scale = np.diag([s, s, 1.0])
    layers, masks = [], []
    for t, m in zip(tiles, shifted):
        small = cv2.resize(t, (max(1, round(t.shape[1] * s)), max(1, round(t.shape[0] * s))), interpolation=cv2.INTER_AREA).astype(np.float32)
        sm = (scale @ np.vstack([m, [0, 0, 1]]) @ np.diag([1.0 / s, 1.0 / s, 1.0]))[:2]      # the tile's small copy to the small mosaic
        layers.append(cv2.warpAffine(small, sm, (sw, sh), flags=cv2.INTER_LINEAR))
        mask = cv2.warpAffine(np.ones(small.shape[:2], np.uint8), sm, (sw, sh), flags=cv2.INTER_NEAREST)
        masks.append(cv2.erode(mask, np.ones((3, 3), np.uint8)).astype(bool))
    gains = np.ones((n, 3))
    for c in range(3):
        rows, rhs = [], []
        for a in range(n):
            for b in range(a + 1, n):
                both = masks[a] & masks[b]
                count = int(both.sum())
                if count < 200:
                    continue
                ma, mb = float(layers[a][..., c][both].mean()), float(layers[b][..., c][both].mean())
                if ma <= 0 or mb <= 0:
                    continue
                weight = np.sqrt(count)
                row = np.zeros(n)
                row[a], row[b] = ma * weight, -mb * weight
                rows.append(row)
                rhs.append(0.0)
        if not rows:
            continue
        for a in range(n):      # keep the gains near 1 (this only settles the one thing the overlaps cannot: the brightness of the whole mosaic)
            area = int(masks[a].sum())
            if area == 0:
                continue
            row = np.zeros(n)
            row[a] = GAIN_REGULARISATION * np.sqrt(area) * float(layers[a][..., c][masks[a]].mean())
            rows.append(row)
            rhs.append(row[a])
        g, *_ = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)
        gains[:, c] = np.clip(g, *GAIN_LIMITS)
    return gains


# ------------------------------------------------------------------------------------------------------------------ the picture
def render(tiles, shifted, width: int, height: int, gains: np.ndarray, progress=None) -> np.ndarray:
    """The mosaic as uint16 RGB, made band by band: each tile's pixels are warped into the band and averaged with their feathered weights."""
    cv2 = _cv()
    weights = [_feather(*t.shape[:2]) for t in tiles]
    boxes = []
    for t, m in zip(tiles, shifted):
        c = _corners(t.shape, m)
        boxes.append((c[:, 1].min() - 2, c[:, 1].max() + 2))
    out = np.empty((height, width, 3), np.uint16)
    bands = list(range(0, height, BAND_ROWS))
    for k, y0 in enumerate(bands):
        y1 = min(height, y0 + BAND_ROWS)
        if progress:
            progress(k, len(bands), "Blending the tiles")
        acc = np.zeros((y1 - y0, width, 3), np.float32)
        total = np.zeros((y1 - y0, width), np.float32)
        for i, (t, m) in enumerate(zip(tiles, shifted)):
            if boxes[i][1] < y0 or boxes[i][0] > y1:
                continue
            mb = m.copy()
            mb[1, 2] -= y0
            img = cv2.warpAffine(t, mb, (width, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(np.float32)
            w = cv2.warpAffine(weights[i], mb, (width, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(np.float32) * np.float32(1.0 / 255.0)
            acc += img * (w[..., None] * gains[i].astype(np.float32))
            total += w
        covered = total > 1e-6
        band = np.zeros_like(acc)
        band[covered] = acc[covered] / total[covered][:, None]
        out[y0:y1] = np.clip(band + 0.5, 0, 65535).astype(np.uint16)
    return out


def stitch(tiles: list[np.ndarray], labels: list[str] | None = None, even_exposure: bool = True, progress=None) -> StitchResult:
    """Join `tiles` (HxWx3 pictures, uint8 or uint16) into one uint16 picture. Raises StitchError, in plain words, when they cannot be joined."""
    if len(tiles) < 2:
        raise StitchError("Give at least two tiles to join.")
    if len(tiles) > MAX_TILES:
        raise StitchError(f"At most {MAX_TILES} tiles can be joined at once.")
    tiles = [to_uint16(t) for t in tiles]
    labels = list(labels) if labels else [f"tile {i + 1}" for i in range(len(tiles))]
    matrices, links = place_tiles(tiles, progress)
    shifted, width, height = mosaic_frame(tiles, matrices)
    gains = solve_gains(tiles, shifted, width, height) if even_exposure else np.ones((len(tiles), 3))
    warnings = []
    for link in links:
        if link.used and link.inliers < WEAK_INLIERS:
            warnings.append(f"The join between {labels[link.a]} and {labels[link.b]} rests on only {link.inliers} matching points: check that seam.")
        if link.used and link.rms > 1.5:
            warnings.append(f"{labels[link.a]} and {labels[link.b]} do not fit exactly (off by about {link.rms:.1f} px): the seam may show a doubled edge, which a lens that bends the picture causes.")
    if even_exposure:
        for i in range(len(tiles)):
            if np.abs(gains[i] - 1.0).max() > 0.15:
                warnings.append(f"{labels[i]} was made {abs(gains[i].mean() - 1.0) * 100:.0f}% {'brighter' if gains[i].mean() < 1 else 'darker'} to match its neighbours: the exposure changed between tiles.")
    image = render(tiles, shifted, width, height, gains, progress)
    if image.shape[0] > 4 and image.shape[1] > 4:
        image = np.ascontiguousarray(image[1:-1, 1:-1])      # (a tile's outermost pixel has no weight, so the mosaic's own edge would be a dark line)
        for m in shifted:
            m[:, 2] -= 1.0
    return StitchResult(image=image, matrices=shifted, gains=gains, links=links, labels=labels, warnings=warnings)


def summarise(result: StitchResult) -> str:
    """The outcome in a few plain lines."""
    h, w = result.image.shape[:2]
    used = [l for l in result.links if l.used]
    weakest = min((l.inliers for l in used), default=0)
    lines = [f"Joined {len(result.labels)} tiles into one picture, {w} x {h} pixels ({w * h / 1e6:.1f} megapixels).",
             f"Every join rests on at least {weakest} matching points" + (", worst off by %.1f px." % max(l.rms for l in used) if used else ".")]
    lines.extend(result.warnings)
    return "\n".join(lines)
