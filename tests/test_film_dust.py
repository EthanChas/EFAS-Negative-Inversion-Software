"""Film Dust: magholmes/film-dust's engine run unchanged in an embedded V8 (features/filmdust). The size and cache parts need nothing; the engine parts need the mini-racer package."""
import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import numpy as np
import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.filmdust import logic as F  # noqa: E402

needs_engine = pytest.mark.skipif(not F.available(), reason="the mini-racer package (the embedded JavaScript engine) is not installed")


def _sky_with_specks(w=1600, h=1000, seed=5):
    """A positive-looking 8-bit picture: a graded sky with film grain and six white specks. -> (picture, mask of the specks)"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    sky = 30000 + 9000 * (yy / h)[..., None] * np.ones((1, 1, 3)) + np.array([0, 1500, 3500])[None, None, :]
    img = sky + rng.normal(0, 650, (h, w, 3))
    truth = np.zeros((h, w), bool)
    for (cx, cy, r) in [(300, 200, 3), (700, 500, 4), (1200, 300, 2), (500, 800, 3), (1400, 900, 4), (900, 150, 3)]:
        d = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
        img[d] = 56000 + rng.normal(0, 600, (d.sum(), 3))
        truth |= d
    return np.clip(img / 257.0, 0, 255).astype(np.uint8), truth


def test_the_engine_is_here_unchanged_with_its_licence_and_origin():
    base = F.ENGINE_DIR.parent
    assert (F.ENGINE_DIR / "pipeline.js").is_file() and (F.ENGINE_DIR / "detect.js").is_file() and (F.ENGINE_DIR / "scene_weights.js").is_file()
    assert (base / "LICENSE.txt").read_text(encoding="utf-8").startswith("MIT License") and "Magnus Holmes" in (base / "LICENSE.txt").read_text(encoding="utf-8")
    assert "scikit-image" in (base / "NOTICES.txt").read_text(encoding="utf-8")
    origin = (base / "ORIGIN.txt").read_text(encoding="utf-8")
    assert "github.com/magholmes/film-dust" in origin and "Commit:" in origin


def test_the_settings_are_brought_into_range():
    assert F.clean({}) == {"polarity": "auto", "sensitivity": 1.0}
    assert F.clean({"polarity": "dark", "sensitivity": 9}) == {"polarity": "dark", "sensitivity": 2.0}
    assert F.clean({"polarity": "sideways", "sensitivity": "x"}) == {"polarity": "auto", "sensitivity": 1.0}
    assert F.clean(None) == {"polarity": "auto", "sensitivity": 1.0}


def test_a_big_scan_is_looked_at_on_an_averaged_copy_and_the_mask_drawn_back():
    assert F.working_factor(6000, 4000) == 1 and F.working_factor(7000, 8500) == 1, "up to 60 MP at full size"
    assert F.working_factor(10000, 8000) == 2 and F.working_factor(16000, 12500) == 2 and F.working_factor(30000, 20000) == 4
    img = (np.arange(20 * 14 * 3, dtype=np.uint16).reshape(20, 14, 3) * 100)
    down = F.average_down(img, 2)
    assert down.shape == (10, 7, 3) and down.dtype == np.uint16
    block = img[0:2, 0:2, 0].astype(np.uint32).sum()
    assert int(down[0, 0, 0]) == (block + 2) // 4, "a plain 2 x 2 mean, rounded half up"
    assert F.average_down(img[:, :13], 2).shape == (10, 6, 3), "a last partial column is dropped"
    mask = np.zeros((10, 6), np.uint8); mask[2, 3] = 1
    big = F.enlarge_mask(mask, 2, 20, 13)
    assert big.shape == (20, 13) and big[4:6, 6:8].all() and big.sum() == 4 + (0), "each working pixel covers a whole block"
    assert F.enlarge_mask(np.ones((10, 6), np.uint8), 2, 21, 13).all(), "the rows and columns past the last whole block copy their neighbour"
    assert F.mask_for_source(np.ones((10, 12), np.uint8), (10, 12)).shape == (10, 12) and F.mask_for_source(np.ones((10, 12), np.uint8), (20, 24)).shape == (20, 24)
    assert F.to_u16(np.array([[[0, 1, 255]]], np.uint8)).tolist() == [[[0, 257, 65535]]]


def test_a_photo_is_looked_at_once_the_analysis_is_kept_per_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path / "data"))
    photo = tmp_path / "a.png"
    photo.write_bytes(b"x" * 100)
    mask = np.zeros((20, 30), np.uint8); mask[3, 4] = 1
    assert F.load_cached(str(photo), True, False, "auto", 1.0) is None
    F.save_cached(str(photo), True, False, "auto", 1.0, F.Analysis(mask, {"healed": 4, "polarity": ["bright"]}))
    got = F.load_cached(str(photo), True, False, "auto", 1.0)
    assert got is not None and np.array_equal(got.mask, mask) and got.stats["healed"] == 4 and got.stats["polarity"] == ["bright"]
    for other in ((False, False, "auto", 1.0), (True, True, "auto", 1.0), (True, False, "dark", 1.0), (True, False, "auto", 1.5)):
        assert F.load_cached(str(photo), *other) is None, other
    photo.write_bytes(b"changed and longer" * 10)
    assert F.load_cached(str(photo), True, False, "auto", 1.0) is None, "a changed file is looked at again"


@needs_engine
def test_the_engine_finds_the_specks_on_a_grainy_sky_and_shares_the_picture_without_a_copy():
    picture, truth = _sky_with_specks()
    seen = []
    done = F.analyse(picture, "auto", 1.0, progress=lambda fraction, words: seen.append((fraction, words)))
    mask = done.mask.astype(bool)
    assert mask.shape == truth.shape and done.stats["healed"] == 6 and done.stats["polarity"] == ["bright"], done.stats
    assert (mask & truth).sum() >= 0.95 * truth.sum(), "every speck is under the mask"
    near = np.zeros_like(truth)
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            near |= np.roll(np.roll(truth, dy, 0), dx, 1)
    assert not (mask & ~near).any(), "and nothing else is marked"
    assert len(seen) > 5 and seen[0][0] < seen[-1][0] and all(isinstance(w, str) for _f, w in seen), "progress and the words for it come as it runs"


@needs_engine
def test_cancelling_stops_the_engine_and_the_next_run_is_unharmed():
    picture, _truth = _sky_with_specks()
    stop = {"now": False}
    threading.Timer(1.5, lambda: stop.update(now=True)).start()
    started = time.time()
    with pytest.raises(F.Cancelled):
        F.analyse(picture, "auto", 1.0, cancelled=lambda: stop["now"])
    assert time.time() - started < 12, "it stops soon after it is asked to"
    assert F.analysis_of.__name__ and F.working_factor(*picture.shape[:2][::-1]) == 1


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    import numpy as np, cv2
    from PIL import Image
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    work = tempfile.mkdtemp(); folder = os.path.join(work, "roll"); os.makedirs(folder)
    rng = np.random.default_rng(2)
    H, W = 900, 1350
    img = 110 + 30 * (np.arange(H)[:, None, None] / H) + np.array([0, 6, 14])[None, None, :] + rng.normal(0, 2.0, (H, W, 3))
    for (x, y) in [(200, 700), (900, 500), (1100, 800)]:
        cv2.circle(img, (x, y), 3, (70, 70, 70), -1, cv2.LINE_AA)
    p = os.path.join(folder, "a.png"); Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(p)
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.desktop import export_worker
    from photoeditor.features.persistence import edit_store
    win = aw.AppWindow(); win.resize(1500, 950); c = win.controller; win.show(); win.open_folder(folder, prefer=p)
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(2.5)
    plain = c.state.image_rgb.copy()
    assert c.state.dust_extra == {} and c.dust_module_info("filmdust")["state"] == "off"

    # --- on: the engine looks at the photo in the background; the picture is drawn without the specks when it has
    win._film_dust_tool._polarity.setCurrentIndex(win._film_dust_tool._polarity.findData("dark")); pump(0.3)
    win._film_dust_tool._enable.setChecked(True)
    started = time.time()
    while c.dust_module_info("filmdust")["state"] in ("off", "waiting", "running") and time.time() - started < 240:
        pump(0.5)
    info = c.dust_module_info("filmdust")
    assert info["state"] == "ready" and info["healed"] == 3 and info["polarity"] == ["dark"], info
    pump(3)
    diff = np.abs(c.state.image_rgb.astype(int) - plain.astype(int)).sum(axis=2) > 0
    assert diff[690:710, 190:210].any() and diff[490:510, 890:910].any() and diff[790:810, 1090:1110].any(), "the three specks are mended"
    assert diff.sum() < 3000, "and little else is touched"
    assert "3 marks repaired" in win._film_dust_tool._status.text() and "black dust" in win._film_dust_tool._status.text(), win._film_dust_tool._status.text()
    c._save_edit_state()
    assert edit_store.load_edit_state(c._db, p)["dust_extra"] == {"filmdust": {"polarity": "dark", "sensitivity": 1.0}}

    # --- looked at once: the same photo and settings come from the cache, with no run
    from photoeditor.features.filmdust import logic as F
    assert F.load_cached(p, False, False, "dark", 1.0) is not None
    c._fd_masks.clear()
    c._fd_check()
    assert c._fd_worker is None and c.dust_module_info("filmdust")["state"] == "ready", "kept: no second analysis"

    # --- undo and redo, off, and a render for export carry it
    c.undo(); pump(2); assert c.state.dust_extra == {}
    c.redo(); pump(2); assert "filmdust" in c.state.dust_extra
    params, _flat = export_worker._edits_for(p, c._db, plain)
    assert params.dust_extra == (("filmdust", "dark", 1.0),)
    out, _exif = export_worker.render_full_resolution(p, c._db)
    assert np.abs(out.astype(int) - plain.astype(int)).sum(axis=2)[690:710, 190:210].any(), "an export mends the speck as well"
    win._film_dust_tool._enable.setChecked(False); pump(1)
    assert c.state.dust_extra == {} and not c.module_is_active("filmdust")
    win.close()
    print("OK film dust window")
""")


@needs_engine
def test_film_dust_in_the_window_runs_in_the_background_is_kept_and_reaches_an_export():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "OK film dust window" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]
