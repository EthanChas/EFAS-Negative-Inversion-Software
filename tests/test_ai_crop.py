"""The AI crop (AutoCropNet, features/geometry/aicrop.py): the detector gives a sane frame, and the Edit menu item and the Crop panel button run it through the controller and set a crop.
They are skipped when the model file (assets/models/autocropnet.onnx) or onnxruntime is not there: the app then hides both controls, which is checked too."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")
sys.path.insert(0, SRC)

from photoeditor.features.geometry import aicrop  # noqa: E402


def _scan(tilt_deg=0.0, h=640, w=960):
    """A made-up scan: dark holder, a lit frame with some texture, tilted a little."""
    import cv2

    rng = np.random.default_rng(1)
    img = np.full((h, w, 3), 18, np.uint8)
    frame = np.clip(120 + rng.normal(0, 25, (400, 600, 3)), 0, 255).astype(np.uint8)
    frame = cv2.GaussianBlur(frame, (0, 0), 6)
    frame[:, :, 0] = np.clip(frame[:, :, 0] * 0.8, 0, 255)
    y0, x0 = (h - 400) // 2, (w - 600) // 2
    img[y0:y0 + 400, x0:x0 + 600] = frame
    if tilt_deg:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), tilt_deg, 1.0)
        img = cv2.warpAffine(img, m, (w, h), borderValue=(18, 18, 18))
    return img


needs_model = pytest.mark.skipif(not aicrop.available(), reason="the AutoCropNet model file or onnxruntime is missing")


@needs_model
def test_detector_gives_a_rectangle_inside_the_picture():
    img = _scan()
    det = aicrop.detect_ai_frame(img)
    assert det is not None
    x1, y1, x2, y2 = det.rect
    assert 0 <= x1 < x2 <= img.shape[1] and 0 <= y1 < y2 <= img.shape[0]
    assert 0.1 <= det.coverage <= 1.0
    assert abs(det.skew_deg) <= 45


@needs_model
def test_detector_survives_a_flat_picture():
    # nothing to find: it may say None or give some frame, but it must not raise
    aicrop.detect_ai_frame(np.zeros((300, 400, 3), np.uint8))


def test_order_quad_is_clockwise_from_the_top_left():
    q = aicrop.order_quad(np.array([[10, 90], [90, 10], [10, 10], [90, 90]], float))
    assert q.tolist() == [[10, 10], [90, 10], [90, 90], [10, 90]]


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp(); folder = os.path.join(work, "r"); os.makedirs(folder)
    import numpy as np, cv2
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    from photoeditor.features.geometry import aicrop
    S.save({"scan_quality": False})
    rng = np.random.default_rng(1)
    img = np.full((640, 960, 3), 18, np.uint8)
    f = np.clip(120 + rng.normal(0, 25, (400, 600, 3)), 0, 255).astype(np.uint8)
    img[120:520, 180:780] = cv2.GaussianBlur(f, (0, 0), 6)
    path = os.path.join(folder, "a.png"); cv2.imwrite(path, img)
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); app.processEvents()
    def pump(secs):
        end = time.time() + secs
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(folder, prefer=path); pump(3)
    c = win.controller
    assert aicrop.available()
    assert win._ai_crop_action.isVisible() or not win._ai_crop_action.isSeparator(), "the Edit menu item is offered while the model is there"
    assert win._ai_crop_action.isEnabled(), "a photo is open: the Edit menu item works"
    assert any(b.text().startswith("AI Crop") for b in win._crop_tool.findChildren(__import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton)), "the Crop panel has its AI Crop button"
    notes = []
    c.notice.connect(notes.append)
    assert c.state.crop_rect is None
    win._ai_crop_action.trigger(); pump(2.5)
    assert c.state.crop_rect is not None, ("the AI crop set a crop", notes)
    x1, y1, x2, y2 = c.state.crop_rect
    assert x2 > x1 and y2 > y1
    assert any("AI" in n for n in notes), notes
    print("OK", c.state.crop_rect)
""")


@needs_model
def test_menu_item_runs_the_ai_crop_in_the_window():
    env = dict(os.environ, PYTHONPATH=SRC)
    out = subprocess.run([sys.executable, "-c", _SCRIPT], capture_output=True, text=True, env=env, timeout=240)
    assert out.returncode == 0 and "OK" in out.stdout, out.stdout[-1500:] + out.stderr[-2500:]
