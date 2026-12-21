"""Shared by the autocrop training scripts: the data, the network, and turning a mask back into a rotated rectangle."""
import json
import math
import os

import cv2
import numpy as np

DATA = os.environ.get("EFAS_AUTOCROP_DATA") or os.path.expanduser("~/autocrop-training-data")      # (the same folder build_dataset.py writes: private photos, kept out of the repository)
S = 160                       # the network sees every picture squashed to S x S (the quad is in fractions, so the squash costs nothing)


def load_set(bad_limit=0.52):
    """[(rgb uint8, quad (4,2) fractions, folder)] for every usable label."""
    out = []
    for lab in json.load(open(os.path.join(DATA, "labels.json"))):
        quad = np.array(lab["quad"], np.float64)
        if np.abs(quad - 0.5).max() > bad_limit:          # a crop saved against another frame size: left out
            continue
        img = cv2.imread(os.path.join(DATA, "images", f"{lab['n']}.png"))[:, :, ::-1].copy()
        out.append((img, np.clip(quad, 0.0, 1.0), lab["folder"], lab["n"]))
    return out


def split(items, seed=7, val_share=0.2):
    """Whole rolls (folders) go to validation, so the test is on rolls the model never saw."""
    folders = sorted({it[2] for it in items})
    rng = np.random.default_rng(seed)
    rng.shuffle(folders)
    val, count = set(), 0
    for f in folders:
        if count >= val_share * len(items):
            break
        val.add(f)
        count += sum(1 for it in items if it[2] == f)
    return [it for it in items if it[2] not in val], [it for it in items if it[2] in val]


def mask_of(quad_fr, size=S):
    m = np.zeros((size, size), np.uint8)
    pts = np.round(np.asarray(quad_fr) * size * 16).astype(np.int32)
    cv2.fillConvexPoly(m, pts, 255, lineType=cv2.LINE_AA, shift=4)
    return m.astype(np.float32) / 255.0


# ------------------------------------------------------------------ the network
def make_net():
    import torch
    from torch import nn

    def block(i, o):
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                             nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))

    class Net(nn.Module):
        """A small U-Net: four halvings, 12-24-48-80-112 channels, a one-channel logit map out."""
        def __init__(self, ch=(12, 24, 48, 80, 112)):
            super().__init__()
            self.enc = nn.ModuleList([block(3 if i == 0 else ch[i - 1], ch[i]) for i in range(len(ch))])
            self.up = nn.ModuleList([nn.ConvTranspose2d(ch[i + 1], ch[i], 2, stride=2) for i in range(len(ch) - 1)])
            self.dec = nn.ModuleList([block(ch[i] * 2, ch[i]) for i in range(len(ch) - 1)])
            self.head = nn.Conv2d(ch[0], 1, 1)
            self.pool = nn.MaxPool2d(2)

        def forward(self, x):
            skips = []
            for i, e in enumerate(self.enc):
                x = e(x if i == 0 else self.pool(x))
                skips.append(x)
            x = skips[-1]
            for i in reversed(range(len(self.dec))):
                x = self.dec[i](torch.cat([self.up[i](x), skips[i]], 1))
            return self.head(x)

    return Net()


def to_tensor_input(rgb_u8):
    """HxWx3 uint8 -> squashed S x S, float 0..1, channels first (numpy; the caller makes the tensor)."""
    small = cv2.resize(rgb_u8, (S, S), interpolation=cv2.INTER_AREA)
    return (small.astype(np.float32) / 255.0).transpose(2, 0, 1)


# ------------------------------------------------------------------ from a mask to a rotated rectangle
def quad_from_prob(prob, hw, threshold=0.5):
    """`prob` (S, S) in 0..1 for a picture of (h, w) pixels -> the frame as 4 points in fractions (clockwise from the top-left after the minimum-area fit), or None.
    The fit is made in the picture's real pixel proportions, not the squashed ones, so the angle is true."""
    h, w = hw
    up = cv2.resize(prob.astype(np.float32), (S * 4, S * 4), interpolation=cv2.INTER_CUBIC)        # smooth the edge between the pixels: sub-pixel corners
    m = (up > threshold).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    if n <= 1:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    ys, xs = np.nonzero(lab == k)
    if len(xs) < 30:
        return None
    pts = np.stack([(xs + 0.5) / (S * 4) * w, (ys + 0.5) / (S * 4) * h], 1).astype(np.float32)
    hull = cv2.convexHull(pts)
    box = cv2.boxPoints(cv2.minAreaRect(hull))
    return order_quad(box / np.array([w, h]))


def order_quad(q):
    """Points ordered top-left, top-right, bottom-right, bottom-left (by position, so the same frame always gives the same order)."""
    q = np.asarray(q, np.float64)
    c = q.mean(0)
    ang = np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0])
    q = q[np.argsort(ang)]                     # clockwise from the point just right of 'east' in image coordinates
    s = q.sum(1)
    start = int(np.argmin(s))
    return np.roll(q, -start, axis=0)


def quad_iou(a, b, hw):
    h, w = hw
    pa = (np.asarray(a) * [w, h]).astype(np.float32)
    pb = (np.asarray(b) * [w, h]).astype(np.float32)
    inter, poly = cv2.intersectConvexConvex(pa, pb)
    ua, ub = cv2.contourArea(pa), cv2.contourArea(pb)
    return float(inter / (ua + ub - inter + 1e-9))


def tilt_deg(q, hw):
    """The frame's tilt from level, in degrees (-45..45), measured on its long edges in real pixels."""
    h, w = hw
    p = np.asarray(q) * [w, h]
    edges = [p[(i + 1) % 4] - p[i] for i in range(4)]
    e = max(edges, key=lambda v: math.hypot(*v))
    a = math.degrees(math.atan2(e[1], e[0]))
    return (a + 45.0) % 90.0 - 45.0
