"""A Plustek-like film scanner with no scanner behind it, for trying the Scan tab and for the tests. numpy + OpenCV, no Qt.

After NegPy's `negpy/infrastructure/simulated/scanner.py` (GPL-3.0-or-later), which offers simulated devices of each shape of its Scan panel; this one is the shape of a Plustek OpticFilm: a
prescan (a quick full-window preview to set the crop on), an infrared channel, and several resolutions. What it "scans" is one fixed colour negative with a rebate, film grain and a few dozen
specks of dust that are dark in both the colour channels and the infrared one, so the infrared dust cleaning has something to find. A window crops that same picture, so a prescan, a crop and a
scan agree. Nothing here is a model of a real scanner's colour."""

import threading
from typing import Callable

import numpy as np

from .base import ScannerCapabilities, ScannerDevice
from .params import ScanMode, ScanParams
from .result import ScanResult

AREA_MM = (36.0, 24.0)
MAX_EDGE_PX = 2000
_STEPS = 8
_STEP_S = 0.04
_BASE_SIZE = (1200, 1800)       # rows, columns of the picture everything is cut from
_cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}

DEVICE = ScannerDevice(
    id="sim:opticfilm",
    vendor="Plustek",
    model="OpticFilm 8200i SE (simulated)",
    capabilities=ScannerCapabilities(
        ir_channel=True,
        supported_dpi=(900, 1800, 3600, 7200),
        supported_depths=(8, 16),
        sources=(ScanMode.TRANSPARENCY,),
        max_area_mm=AREA_MM,
        dpi_fixed=True,
        prescan=True,
        prescan_dpi=300,
        multi_exposure=True,
        max_n_passes=3,
    ),
)


def negative(seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """The simulated frame: (colour uint16 H x W x 3, infrared uint16 H x W). A colour negative: the orange base, a picture of soft shapes (a bright sky, darker ground), grain and dust."""
    if seed in _cache:
        return _cache[seed]
    import cv2

    rng = np.random.default_rng(seed)
    h, w = _BASE_SIZE
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    scene = 0.25 + 0.55 * (1.0 - yy / h)                                   # a bright sky, darker towards the ground
    for _ in range(6):
        cx, cy, r = rng.uniform(0.15, 0.85) * w, rng.uniform(0.3, 0.9) * h, rng.uniform(0.05, 0.15) * w
        scene -= 0.3 * np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))
    scene = np.clip(scene, 0.02, 0.98)
    base = np.array([0.85, 0.55, 0.30], np.float32)                         # the orange mask: the transmittance of clear film
    dens = np.stack([0.15 + 1.2 * scene, 0.10 + 1.3 * scene, 0.08 + 1.4 * scene], axis=2)
    trans = base[None, None, :] * 10.0 ** (-dens)
    rebate = 70
    trans[:rebate] = base
    trans[-rebate:] = base
    trans[:, :rebate] = base
    trans[:, -rebate:] = base
    trans += rng.normal(0, 0.004, trans.shape).astype(np.float32)          # grain
    ir = (0.9 - 0.08 * xx / w + rng.normal(0, 0.003, (h, w))).astype(np.float32)
    for _ in range(40):                                                    # dust: dark in the colour channels and in the infrared
        cx, cy, r = int(rng.uniform(rebate + 10, w - rebate - 10)), int(rng.uniform(rebate + 10, h - rebate - 10)), int(rng.integers(2, 6))
        cv2.circle(trans, (cx, cy), r, (0.04, 0.03, 0.02), -1, cv2.LINE_AA)
        cv2.circle(ir, (cx, cy), r, 0.2, -1, cv2.LINE_AA)
    rgb16 = np.clip(trans * 65535.0, 0, 65535).astype(np.uint16)
    ir16 = np.clip(ir * 65535.0, 0, 65535).astype(np.uint16)
    _cache[seed] = (rgb16, ir16)
    return rgb16, ir16


def _frame(params: ScanParams) -> tuple[np.ndarray, np.ndarray]:
    import cv2

    rgb, ir = negative(0)
    h, w = rgb.shape[:2]
    x1, y1, x2, y2 = params.window if params.window is not None else (0.0, 0.0, 1.0, 1.0)
    c0, c1, r0, r1 = int(round(x1 * w)), int(round(x2 * w)), int(round(y1 * h)), int(round(y2 * h))
    rgb, ir = rgb[r0:max(r1, r0 + 1), c0:max(c1, c0 + 1)], ir[r0:max(r1, r0 + 1), c0:max(c1, c0 + 1)]
    w_mm, h_mm = AREA_MM[0] * (x2 - x1), AREA_MM[1] * (y2 - y1)
    out_w, out_h = w_mm / 25.4 * params.dpi, h_mm / 25.4 * params.dpi
    scale = min(1.0, MAX_EDGE_PX / max(out_w, out_h, 1.0))
    size = (max(1, int(out_w * scale)), max(1, int(out_h * scale)))
    return cv2.resize(rgb, size, interpolation=cv2.INTER_AREA), cv2.resize(ir, size, interpolation=cv2.INTER_AREA)


class SimulatedBackend:
    """ScannerBackend with the one device above."""

    def list_devices(self) -> list[ScannerDevice]:
        return [DEVICE]

    def refresh_devices(self) -> list[ScannerDevice]:
        return self.list_devices()

    def scan(self, device_id: str, params: ScanParams, progress: Callable[..., None], cancel: threading.Event) -> ScanResult:
        if device_id != DEVICE.id:
            raise RuntimeError(f"Unknown or disconnected device: {device_id}")
        for step in range(_STEPS):
            if cancel.wait(_STEP_S):
                raise RuntimeError("Scan cancelled")
            progress(step / _STEPS, "Scanning")
        progress(1.0, "Scanning")
        rgb, ir = _frame(params)
        if params.depth == 8:
            rgb = (rgb >> 8).astype(np.uint8)
        return ScanResult(rgb=rgb, ir=ir if params.capture_ir else None, dpi=params.dpi, device_model=f"{DEVICE.vendor} {DEVICE.model}")
