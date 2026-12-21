"""Helpers for the focus tests that use real photos: finding them, making them live-view sized, defocusing them by a known amount, and a camera backend whose lens is a counted position."""
import glob
import os
import random
import threading
import time

import cv2
import numpy as np

from photoeditor.features.tether.backend import CameraInfo, Capabilities

W, H = 960, 640
REGION = (0.5, 0.5, 0.25)


def photo_folder() -> str:
    return os.environ.get("EFAS_FOCUS_PHOTOS") or os.path.join(os.path.expanduser("~"), "Pictures")


def film_folder() -> str | None:
    """A folder of film scans (Canon RAW files of negatives, as the tether rig shoots them): EFAS_FOCUS_SCANS is the folder itself; EFAS_FOCUS_SCANS_ROOT is a folder of dated folders (a Hotstack),
    and the newest of those is used. With neither set there are none, and the tests that need film scans skip."""
    env = os.environ.get("EFAS_FOCUS_SCANS")
    if env:
        return env if os.path.isdir(env) else None
    root = os.environ.get("EFAS_FOCUS_SCANS_ROOT", "")
    if not root or not os.path.isdir(root):
        return None
    dated = [d for d in glob.glob(os.path.join(root, "*")) if os.path.isdir(d) and glob.glob(os.path.join(d, "*.CR2"))]
    return max(dated, key=os.path.getmtime) if dated else None


def film_scans(n: int, seed: int = 11, min_sharpness: float = 1.0) -> list:
    """`n` pieces of the newest film scans, each a 960 x 640 crop taken 1:1 from the full-size RAW (so the grain is in it, as in the camera's 10x live view zoom), at the spot with the most
    detail, and given the exposure a live view would have (the bright end of the negative near 215). Cached as PNGs in the temp folder: reading a RAW takes seconds. Empty when there are no scans."""
    import tempfile

    folder = film_folder()
    if not folder:
        return []
    try:
        import rawpy
    except ImportError:
        return []
    from photoeditor.features.tether import liveview as lv

    cache = os.path.join(tempfile.gettempdir(), "efas_focus_film_cache")
    os.makedirs(cache, exist_ok=True)
    files = sorted(glob.glob(os.path.join(folder, "*.CR2")))
    random.Random(seed).shuffle(files)
    out = []
    for path in files:
        png = os.path.join(cache, f"{os.path.basename(folder)}_{os.path.basename(path)}_{int(os.path.getmtime(path))}.png")
        if os.path.isfile(png):
            rgb = cv2.cvtColor(cv2.imread(png), cv2.COLOR_BGR2RGB)
        else:
            try:
                with rawpy.imread(path) as raw:
                    full = raw.postprocess(use_camera_wb=True, no_auto_bright=True, output_bps=8)
            except Exception:
                continue
            h, w = full.shape[:2]
            best = None
            for cy in np.linspace(0.3, 0.7, 5):
                for cx in np.linspace(0.3, 0.7, 5):
                    y0, x0 = int(cy * h - H / 2), int(cx * w - W / 2)
                    crop = full[y0:y0 + H, x0:x0 + W]
                    score = lv.sharpness(crop, REGION)
                    if best is None or score > best[0]:
                        best = (score, crop)
            crop = best[1].astype(np.float32)
            bright = np.percentile(crop.max(axis=2), 99)
            rgb = np.clip(crop * (215.0 / max(float(bright), 1.0)), 0, 255).astype(np.uint8)
            cv2.imwrite(png, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        if lv.sharpness(rgb, REGION) >= min_sharpness:
            out.append((path, rgb))
        if len(out) >= n:
            break
    return out


def real_photos(n: int, seed: int = 11, min_sharpness: float = 3.0) -> list:
    """`n` real photographs (from the Pictures folder, or EFAS_FOCUS_PHOTOS), chosen the same way every time, each made live-view sized (960 x 640, area-averaged, as a Canon sends it) and
    with enough detail in the middle square to focus on. Fewer when the folder has fewer."""
    from photoeditor.features.tether import liveview as lv

    if not os.environ.get("EFAS_FOCUS_PHOTOS"):
        film = film_scans(n, seed)          # the newest film scans first (grain is what the rig has to focus on); other photographs only when there are none
        if len(film) >= min(n, 5):
            return film
    files = sorted(f for f in glob.glob(os.path.join(photo_folder(), "**", "*.*"), recursive=True) if f.lower().endswith((".jpg", ".jpeg")))
    random.Random(seed).shuffle(files)
    out = []
    for path in files[:n * 6]:
        im = cv2.imread(path)
        if im is None:
            continue
        h, w = im.shape[:2]
        k = max(W / w, H / h)
        im = cv2.resize(im, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
        y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
        rgb = cv2.cvtColor(np.ascontiguousarray(im[y0:y0 + H, x0:x0 + W]), cv2.COLOR_BGR2RGB)
        if lv.sharpness(rgb, REGION) >= min_sharpness:
            out.append((path, rgb))
        if len(out) >= n:
            break
    return out


def blurred(rgb, sigma):
    return rgb if sigma < 0.05 else cv2.GaussianBlur(rgb, (0, 0), sigma)


def camera_frame(rgb, noise_sigma, rng, quality=85):
    """What the camera sends of this picture: sensor noise, then a JPEG; back as RGB."""
    f = rgb.astype(np.float32) + (rng.normal(0, noise_sigma, rgb.shape[:2] + (1,)).astype(np.float32) if noise_sigma else 0)
    ok, data = cv2.imencode(".jpg", cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, quality])
    return cv2.cvtColor(cv2.imdecode(data, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)


class PhotoLens:
    """A camera backend whose live picture is a real photo defocused by how far a counted lens is from its focus (Gaussian blur of `k` pixels per lens position), with sensor noise and the
    JPEG round trip. `unit` is how far a step of each size moves the lens (EFAS counts steps and does not know these), `backlash` the positions lost when the direction of travel reverses,
    `stops` the ends of the lens's travel."""

    info = CameraInfo("Photo lens", "test", "test")
    capabilities = Capabilities(focus_drive=True)

    def __init__(self, rgb, best=0, k=0.12, unit=None, backlash=0, stops=(-400, 400), noise=1.2, start=0, seed=1, fps=30.0):
        self.rgb, self.best, self.k, self.noise = rgb, best, k, noise
        self.unit = unit or {1: 1, 2: 3, 3: 9}
        self.backlash, self.stops = backlash, stops
        self.pos, self._dir, self._owed = float(start), 0, 0
        self.rng = np.random.default_rng(seed)
        self._cache, self._frame, self._interval = {}, (None, b""), 1.0 / fps

    def open(self):
        pass

    def close(self):
        pass

    def focus(self, direction, size=2, steps=1):
        move = self.unit[size] * steps * (-1 if direction == "near" else 1)
        d = 1 if move > 0 else -1
        if self._dir and d != self._dir and self.backlash:
            self._owed = self.backlash       # the first positions after a reversal only take up the slack
        self._dir = d
        amount = abs(move)
        slack = min(self._owed, amount)
        self._owed -= slack
        self.pos = float(min(max(self.pos + d * (amount - slack), self.stops[0]), self.stops[1]))
        time.sleep(0.002)

    def set_zoom(self, level, center=None):
        return ""

    def exposure(self):
        return None

    def live_frame(self):
        step = int(time.monotonic() / self._interval)
        if self._frame[0] != step:
            sigma = round(self.k * abs(self.pos - self.best) * 8) / 8
            if sigma not in self._cache:
                if len(self._cache) > 60:
                    self._cache.clear()
                self._cache[sigma] = blurred(self.rgb, sigma)
            noisy = camera_frame(self._cache[sigma], self.noise, self.rng, 85)
            ok, data = cv2.imencode(".jpg", cv2.cvtColor(noisy, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 95])
            self._frame = (step, data.tobytes())
        return self._frame


class Feeder:
    """Does what the window's live thread does: takes each new picture through the session, so the sharpness readings come in."""

    def __init__(self, session):
        self.session, self._stop = session, False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        last = -1
        while not self._stop:
            last, _ = self.session.step(last)
            time.sleep(0.003)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self._stop = True
        self.thread.join(2)
