"""Diffuse or Sharpen on a picture too big for the card in one go: HQ and Export used to wait minutes (the work fell to the processor) with a preset of a big radius (dehaze, local contrast, the fast
sharpness). Now the coarse work is done on a smaller copy and put back on the full picture, matching what the editing preview (itself a smaller picture) shows; fine presets are untouched."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import cv2
import numpy as np
import pytest

from photoeditor.features.diffuse import logic as D
from photoeditor.features.gpu import diffuse as gpu_diffuse

SRC = str(Path(__file__).resolve().parents[1] / "src")


def _photo(w=1200, h=800, seed=3):
    rng = np.random.default_rng(seed)
    base = cv2.GaussianBlur(rng.integers(0, 255, (h // 40, w // 40, 3), dtype=np.uint8), (0, 0), 1.2)
    img = cv2.resize(base, (w, h), interpolation=cv2.INTER_CUBIC)
    for _ in range(30):
        cv2.circle(img, (int(rng.integers(0, w)), int(rng.integers(0, h))), int(rng.integers(20, 120)), tuple(int(v) for v in rng.integers(20, 235, 3)), -1)
    return np.clip(img.astype(np.int16) + rng.integers(-8, 8, img.shape, dtype=np.int16), 0, 255).astype(np.uint8)


def test_the_presets_that_need_it_are_the_coarse_ones():
    coarse = [n for n, v in D.PRESETS.items() if D.scales_for({**D.DEFAULTS, **v}, 1.0) >= D.REDUCE_MIN_SCALES]
    assert set(coarse) == {"dehaze | default", "dehaze | extra contrast", "local contrast | normal", "local contrast | fine", "sharpness | fast", "local contrast | fast"}, coarse
    for fine in ("lens deblur | soft", "lens deblur | hard", "sharpen demosaicing | AA filter", "sharpness | normal", "surface blur"):
        assert D.scales_for({**D.DEFAULTS, **D.PRESETS[fine]}, 1.0) < D.REDUCE_MIN_SCALES, fine


def test_a_big_picture_with_a_coarse_preset_goes_the_reduced_way_and_a_fine_preset_does_not(monkeypatch):
    img = _photo()
    monkeypatch.setattr(D, "REDUCE_MIN_PIXELS", 500_000)
    monkeypatch.setattr(D, "REDUCED_PIXELS", 200_000)
    seen = []
    real = D._diffuse_reduced
    monkeypatch.setattr(D, "_diffuse_reduced", lambda *a, **k: (seen.append(1), real(*a, **k))[1])
    out = D.apply_diffuse(img, D.PRESETS["local contrast | fast"], 1.0, use_gpu=False)
    assert seen == [1] and out.shape == img.shape and out.dtype == np.uint8 and not np.array_equal(out, img)
    seen.clear()
    D.apply_diffuse(img, D.PRESETS["sharpen demosaicing | no AA filter"], 1.0, use_gpu=False)
    assert seen == [], "a fine preset is worked on the whole picture, as before"
    small = _photo(600, 400)
    D.apply_diffuse(small, D.PRESETS["local contrast | fast"], 1.0, use_gpu=False)
    assert seen == [], "and a picture below the limit is too (the editing preview)"


def test_the_reduced_result_follows_what_the_preview_shows_and_keeps_the_fine_detail():
    img = _photo(1600, 1066)
    full = {**D.DEFAULTS, **D.PRESETS["local contrast | fast"]}
    reduced = D._diffuse_reduced(img, full, 1.0, False)
    # what the editing preview makes: a smaller picture, `zoom` saying how much smaller
    pw = 800
    small = cv2.resize(img, (pw, int(round(img.shape[0] * pw / img.shape[1]))), interpolation=cv2.INTER_AREA)
    preview = cv2.resize(D.apply_diffuse(small, full, img.shape[1] / pw, use_gpu=False), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_CUBIC)
    ref = cv2.resize(small, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_CUBIC)
    a, b = (reduced.astype(np.float32) - img).ravel(), (preview.astype(np.float32) - ref).ravel()
    assert np.corrcoef(a, b)[0, 1] > 0.85, "the full-size result changes the picture the way the preview does"
    # the change is smooth: the picture's own fine detail (its high frequencies) is what it was
    def fine(x):
        return x.astype(np.float32) - cv2.GaussianBlur(x, (0, 0), 3).astype(np.float32)
    assert np.abs(fine(reduced) - fine(img)).mean() < 0.35 * np.abs(fine(img)).mean(), "the fine detail is the original's"


def test_a_neutral_module_returns_the_picture_untouched_and_an_8_bit_picture_stays_8_bit():
    img = _photo(300, 200)
    assert D.apply_diffuse(img, dict(D.DEFAULTS), 1.0) is img


def test_the_card_takes_a_strip_that_fits_its_memory_and_leaves_the_rest_to_the_reduced_route():
    # a 6000-wide picture: lens deblur | hard (overlap 320 rows) fits as strips; the 3000-row overlap of dehaze never does
    width, rows = 6000, 7_000_000 // 6000
    hard = {**D.DEFAULTS, **D.PRESETS["lens deblur | hard"]}
    scales = D.scales_for(hard, 1.0)
    overlap = (1 << scales) * 5
    assert rows >= 2 * overlap and gpu_diffuse.strip_bytes(rows + 2 * overlap, width, scales) <= gpu_diffuse.STRIP_BYTES
    dehaze = {**D.DEFAULTS, **D.PRESETS["dehaze | default"]}
    s2 = D.scales_for(dehaze, 1.0)
    o2 = (1 << s2) * 3
    assert rows < 2 * o2 or gpu_diffuse.strip_bytes(rows + 2 * o2, width, s2) > gpu_diffuse.STRIP_BYTES


_SCRIPT = textwrap.dedent(r"""
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False, "gpu_enabled": False})     # the processor only: the slowest case
    rng = np.random.default_rng(0)
    base = cv2.GaussianBlur(rng.integers(0, 255, (340, 500, 3), dtype=np.uint8), (0, 0), 3)
    img = cv2.resize(base, (4000, 2700), interpolation=cv2.INTER_CUBIC)
    path = os.path.join(work, "big.png"); cv2.imwrite(path, img)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(3.0)
    assert c.apply_darktable_module_preset("diffuse", "local contrast | fast"); pump(2.0)
    t0 = time.time(); win._hq_btn.setChecked(True)
    while time.time() - t0 < 90:
        app.processEvents(); time.sleep(0.02)
        if c.state.hq_enabled and not c._hq_busy: break
    took = time.time() - t0
    assert c.state.hq_enabled and not c._hq_busy, ("HQ did not finish", took)
    assert c.state.image_rgb.shape[1] == 4000, c.state.image_rgb.shape
    print("HQ with a big-radius preset finished in %.1f s" % took, flush=True)
    os._exit(0)
""")


def test_hq_with_a_big_radius_preset_finishes_even_on_the_processor():
    done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=240)
    assert "HQ with a big-radius preset finished" in done.stdout, done.stdout[-1500:] + done.stderr[-3000:]
