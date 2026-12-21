"""Training-time changes to a picture and its frame quad: orientation, tilt, zoom, light, colour, grain, inversion and frames pasted on made-up backdrops."""
import math

import cv2
import numpy as np

from common import S, mask_of


def _rot90_points(pts, w, h, k):
    """np.rot90(img, k) moves a point (x, y) to (y, w - x) for k=1 (counter-clockwise)."""
    for _ in range(k % 4):
        pts = np.stack([pts[:, 1], w - pts[:, 0]], 1)
        w, h = h, w
    return pts, w, h


def backdrop(rng, w, h):
    kind = rng.integers(0, 5)
    if kind == 0:
        base = np.full((h, w, 3), rng.integers(0, 40), np.float32)                                # a dark holder
    elif kind == 1:
        base = np.full((h, w, 3), rng.integers(200, 256), np.float32)                             # a bright light panel
    elif kind == 2:
        base = np.full((h, w, 3), rng.integers(60, 200), np.float32)
    elif kind == 3:
        a, b = rng.integers(0, 255, 3), rng.integers(0, 255, 3)                                   # a colour gradient
        t = np.linspace(0, 1, w)[None, :, None] if rng.random() < 0.5 else np.linspace(0, 1, h)[:, None, None]
        base = (a * (1 - t) + b * t).astype(np.float32) * np.ones((h, w, 1), np.float32)
    else:
        base = rng.integers(0, 255, 3).astype(np.float32) * np.ones((h, w, 3), np.float32)
    return base + rng.normal(0, rng.uniform(0, 6), base.shape).astype(np.float32)


def rectified(img, quad_fr, out_h=None):
    """The picture's frame, warped upright (a rectangle) - the part that gets pasted onto a backdrop."""
    h, w = img.shape[:2]
    p = (quad_fr * [w, h]).astype(np.float32)
    cw = int(max(math.dist(p[0], p[1]), math.dist(p[3], p[2])))
    ch = int(max(math.dist(p[0], p[3]), math.dist(p[1], p[2])))
    if cw < 16 or ch < 16:
        return None
    m = cv2.getPerspectiveTransform(p, np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], np.float32))
    return cv2.warpPerspective(img, m, (cw, ch), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)


def composite(rng, items, own):
    """A frame from `own` on a made-up backdrop, at a random place and tilt, sometimes with another frame next to it (like a strip). -> (img, quad pixels)."""
    W, H = (int(v) for v in rng.choice([(768, 512), (512, 768), (768, 768), (640, 480)]))
    canvas = backdrop(rng, W, H)
    crop = rectified(own[0], own[1])
    if crop is None:
        return None
    ch, cw = crop.shape[:2]
    target = rng.uniform(0.35, 0.8) * min(W, H) * (max(cw, ch) / min(cw, ch))
    k = min(target / max(cw, ch), 0.95 * W / cw, 0.95 * H / ch)
    crop = cv2.resize(crop, (max(8, int(cw * k)), max(8, int(ch * k))), interpolation=cv2.INTER_AREA)
    ch, cw = crop.shape[:2]
    cx, cy = rng.uniform(0.35, 0.65) * W, rng.uniform(0.35, 0.65) * H
    ang = rng.normal(0, 3) if rng.random() < 0.8 else rng.uniform(-30, 30)

    def paste(piece, cx, cy):
        M = cv2.getRotationMatrix2D((piece.shape[1] / 2, piece.shape[0] / 2), -ang, 1.0)
        M[:, 2] += [cx - piece.shape[1] / 2, cy - piece.shape[0] / 2]
        layer = cv2.warpAffine(piece, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        a = cv2.warpAffine(np.full(piece.shape[:2], 255, np.uint8), M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[..., None] / 255.0
        return layer, a, M

    if rng.random() < 0.45:                         # a neighbouring frame in the strip, not part of the label
        other = items[int(rng.integers(len(items)))]
        piece = rectified(other[0], other[1])
        if piece is not None:
            piece = cv2.resize(piece, (cw, ch), interpolation=cv2.INTER_AREA)
            gap = rng.uniform(0.01, 0.05) * max(cw, ch)
            along = rng.integers(0, 2)
            dx, dy = ((cw + gap) * rng.choice([-1, 1]), 0) if along == 0 else (0, (ch + gap) * rng.choice([-1, 1]))
            r = math.radians(ang)
            ox, oy = dx * math.cos(r) - dy * math.sin(r), dx * math.sin(r) + dy * math.cos(r)
            layer, a, _ = paste(piece, cx + ox, cy + oy)
            canvas = canvas * (1 - a) + layer * a
    layer, a, M = paste(crop, cx, cy)
    canvas = canvas * (1 - a) + layer * a
    corners = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], np.float64)
    quad = (M[:, :2] @ corners.T).T + M[:, 2]
    return np.clip(canvas, 0, 255).astype(np.uint8), quad


def geometry(rng, img, pts):
    """Flip, quarter turn, tilt (mostly small, sometimes large), zoom and shift: the picture and the points move together."""
    h, w = img.shape[:2]
    if rng.random() < 0.5:
        img = img[:, ::-1]
        pts = np.stack([w - pts[:, 0], pts[:, 1]], 1)
    k = int(rng.integers(0, 4))
    if k:
        img = np.rot90(img, k)
        pts, w, h = _rot90_points(pts, w, h, k)
    img = np.ascontiguousarray(img)
    ang = rng.normal(0, 3.0) if rng.random() < 0.7 else rng.uniform(-35, 35)
    scale = rng.uniform(0.62, 1.12)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, scale)
    M[:, 2] += [rng.normal(0, 0.05 * w), rng.normal(0, 0.05 * h)]
    border = rng.choice([0, 20, 128, 235, -1]) if rng.random() < 0.9 else -1
    if border == -1:
        out = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    else:
        out = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(int(border),) * 3)
    pts = (M[:, :2] @ pts.T).T + M[:, 2]
    return out, pts, w, h


def photometric(rng, img):
    f = img.astype(np.float32) / 255.0
    if rng.random() < 0.2:
        f = 1.0 - f                                                              # the app may hand it an inverted (positive) picture
    f = np.clip(f, 0, 1) ** rng.uniform(0.6, 1.7)
    f = (f - 0.5) * rng.uniform(0.55, 1.5) + 0.5 + rng.uniform(-0.15, 0.15)
    f *= rng.uniform(0.85, 1.15, 3).astype(np.float32)[None, None, :]            # a colour cast
    if rng.random() < 0.3:
        g = f.mean(2, keepdims=True)
        f = g + (f - g) * rng.uniform(0.0, 1.6)                                  # less or more colour (a black and white negative has none)
    if rng.random() < 0.4:
        f = cv2.GaussianBlur(f, (0, 0), rng.uniform(0.4, 1.8))
    if rng.random() < 0.6:
        f += rng.normal(0, rng.uniform(0.005, 0.04), f.shape).astype(np.float32)  # grain / sensor noise
    return np.clip(f, 0, 1)


def sample(rng, items, i, composite_share=0.25):
    img, quad, _folder, _n = items[i]
    h, w = img.shape[:2]
    pts = quad * [w, h]
    if rng.random() < composite_share:
        got = composite(rng, items, (img, quad))
        if got is not None:
            img, pts = got
    img, pts, w, h = geometry(rng, img, pts)
    f = photometric(rng, img)
    x = cv2.resize(f, (S, S), interpolation=cv2.INTER_AREA).transpose(2, 0, 1)
    y = mask_of(pts / [w, h])
    return x.astype(np.float32), y[None].astype(np.float32)
