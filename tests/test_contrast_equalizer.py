"""The Contrast Equalizer (features/contrasteq, a port of darktable's atrous / eaw / Catmull-Rom code): checked against what darktable 5.6 itself made of the same picture and curves, against the
source's formulas, and in the real window. Its presets are darktable's less the three about denoising."""
import math
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

from photoeditor.features.contrasteq import logic as C
from photoeditor.features.contrasteq import presets as P

SRC = str(Path(__file__).resolve().parents[1] / "src")
DATA = Path(__file__).resolve().parent / "data" / "contrasteq"


def texture(w=128, h=96):
    """The picture the reference outputs were made from (deterministic, no random numbers): soft sine texture, hard rectangles and a fine checker. Its 16-bit codes were fed to darktable-cli as
    linear light, with the curves below in a hand-made atrous XMP, exported to linear Rec2020."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 0.5 + 0.18 * np.sin(xx / 7.0) * np.cos(yy / 9.0) + 0.1 * np.sin((xx + yy) / 3.1)
    base[20:50, 15:60] = 0.78
    base[55:90, 70:120] = 0.2
    base[8:30, 80:110] = 0.55 + 0.12 * (((xx[8:30, 80:110] // 2) + (yy[8:30, 80:110] // 2)) % 2)
    return np.clip(base, 0.03, 0.97).astype(np.float32)


def _custom(mix=1.0):
    x = np.array([[k / 5.0 for k in range(6)]] * 5, dtype=np.float32)
    y = np.array([[0.5] * 6, [0.5] * 6, [0.1, 0.3, 0.2, 0.0, 0.1, 0.2], [0.0, 0.1, 0.0, 0.05, 0.0, 0.0], [0.0] * 6], dtype=np.float32)
    y[0] = [0.85, 0.7, 0.35, 0.5, 0.65, 0.55]
    x[0] = [0.0, 0.18, 0.4, 0.6, 0.85, 1.0]
    return C.values_from(x, y, mix)


REFERENCES = {"clarity": P.PRESETS["clarity"], "custom": _custom(), "deblur_large_3": P.PRESETS["deblur | large blur | strength 3"], "custom_mix": _custom(1.5)}


@pytest.mark.parametrize("name", list(REFERENCES))
def test_the_port_gives_what_darktable_gave(name):
    light = texture()
    expected = np.load(DATA / f"ref_{name}.npy").astype(np.float64) / 65535.0
    mine = C.lab_to_rgb(C.equalize_lab(C.rgb_to_lab(np.repeat(light[..., None], 3, axis=2)), REFERENCES[name], 1.0, (light.shape[1], light.shape[0])))
    error = np.abs(expected - np.clip(mine[..., 1], 0, 1)).max() * 65535
    assert error < 6.0, (name, error)
    assert np.abs(expected - light).mean() * 65535 > 30, "and the module really did something to the picture"


def test_the_curves_are_darktables_catmull_rom():
    flat = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    assert all(abs(C.catmull_rom(flat, [0.3] * 6, t) - 0.3) < 1e-9 for t in (0.0, 0.33, 1.0))
    assert abs(C.catmull_rom(flat, flat, 0.5) - 0.5) < 1e-9, "a straight line through the points stays straight"
    assert C.catmull_rom(flat, [2.0] * 6, 0.5) == 1.0 and C.catmull_rom(flat, [-1.0] * 6, 0.5) == 0.0, "kept in [0, 1]"
    assert C.catmull_rom([0.0, 0.5, 0.5, 1.0], [0.1, 0.2, 0.3, 0.4], 0.2) == 0.0, "points that do not strictly increase: darktable gives nothing"
    y = [0.5, 0.9, 0.1, 0.6, 0.2, 0.5]
    for k, xk in enumerate(flat):
        assert abs(C.catmull_rom(flat, y, xk) - y[k]) < 1e-9 or k == 5, "it goes through its points"


def test_nothing_changes_while_the_boost_curves_are_flat_and_the_thresholds_at_the_bottom():
    assert C.is_neutral(None) and C.is_neutral(C.DEFAULTS) and C.is_neutral({**C.DEFAULTS, "ce_mix": 0.3})
    vals = dict(C.DEFAULTS)
    vals[C.key_y("L", 2)] = 0.6
    assert not C.is_neutral(vals)
    vals = dict(C.DEFAULTS)
    vals[C.key_y("Lt", 4)] = 0.1
    assert not C.is_neutral(vals)
    edge = {**C.DEFAULTS, **{C.key_y("s", k): 0.9 for k in range(6)}}
    assert C.is_neutral(edge), "the edge curve alone changes nothing (the details come back whole)"
    assert C.is_neutral({**P.PRESETS["clarity"], "ce_mix": 0.0}), "a mix of 0 puts every point back on its default"
    pixels = np.random.default_rng(1).integers(0, 255, (40, 50, 3), dtype=np.uint8)
    assert C.apply_contrast_equalizer(pixels, C.DEFAULTS) is pixels
    same = C.equalize_lab(C.rgb_to_lab(np.random.default_rng(2).random((64, 64, 3), dtype=np.float32)), C.DEFAULTS)
    assert np.abs(same - C.rgb_to_lab(np.random.default_rng(2).random((64, 64, 3), dtype=np.float32))).max() < 1e-3


def test_how_many_scales_a_picture_has_and_where_each_sits_on_the_curve():
    thrs, boost, sharp, full = C.get_scales(C.DEFAULTS, 6000, 4000)
    assert full == 8, "a full-size picture takes all eight scales"
    assert np.allclose(boost[:full], 1.0) and np.allclose(thrs[:full], 0.0) and np.allclose(sharp[:full], 0.00125), "all flat: boost (2 * 0.5)^2 = 1, no threshold, edge sharpness 0.0025 * 0.5"
    preview = C.get_scales(C.DEFAULTS, 1600, 1066, zoom=3.75, full=(6000, 4000))[3]
    assert 0 < preview < full, "the smaller preview of the same picture has fewer scales: the finest ones are not there"
    assert C.get_scales(C.DEFAULTS, 40, 40)[3] <= 3, "a tiny picture is held to what fits"
    loud = {**C.DEFAULTS, **{C.key_y("L", k): 0.75 for k in range(6)}}
    assert np.allclose(C.get_scales(loud, 6000, 4000)[1][:8, 0], 2.25), "(2 * 0.75)^2"


def test_the_mix_pushes_every_point_away_from_its_default():
    base = P.PRESETS["clarity"]
    flat = C.get_scales({**base, "ce_mix": 0.0}, 3000, 2000)[1][:7, 0]
    assert np.allclose(flat, 1.0)
    one = C.get_scales(base, 3000, 2000)[1][:7, 0]
    two = C.get_scales({**base, "ce_mix": 2.0}, 3000, 2000)[1][:7, 0]
    assert np.allclose(one, (2 * 0.6) ** 2) and np.allclose(two, (2 * 0.7) ** 2), "0.6 became 0.7 at mix 2: the point moved as far again from 0.5"


def test_the_presets_are_darktables_without_the_denoise_ones():
    assert P.NAMES == ("coarse", "sharpen", "bloom", "clarity", "deblur | large blur | strength 3", "deblur | medium blur | strength 3", "deblur | fine blur | strength 3",
                       "deblur | large blur | strength 2", "deblur | medium blur | strength 2", "deblur | fine blur | strength 2", "deblur | large blur | strength 1",
                       "deblur | medium blur | strength 1", "deblur | fine blur | strength 1")
    assert not any("denoise" in n for n in P.NAMES)
    for name, v in P.PRESETS.items():
        assert set(v) == set(C.KEYS), name
        assert all(0.0 <= val <= 1.0 for key, val in v.items() if key != "ce_mix"), name
    y = lambda name, ch: [P.PRESETS[name][C.key_y(ch, k)] for k in range(6)]
    assert np.allclose(y("coarse", "L"), [0.75, 0.65, 0.55, 0.5, 0.5, 0.5]) and np.allclose(y("coarse", "s"), [0.2, 0.27, 0.34, 0.41, 0.48, 0.5])
    assert np.allclose(y("sharpen", "L"), [0.5 + 0.25 * k / 6 for k in range(6)]), "(k / BANDS, not k / (BANDS - 1))"
    assert np.allclose(y("bloom", "L"), [0.5, 0.37, 0.44, 0.5, 0.5, 0.5]) and np.allclose(y("bloom", "s"), 0.0), "the first point is put back to 0.5"
    assert np.allclose(y("clarity", "L"), 0.6) and np.allclose(y("clarity", "c"), 0.55) and np.allclose(y("clarity", "s"), 0.0)

    def gauss(x, sigma):
        return math.exp(-(1.0 - x) * (1.0 - x) / (sigma * sigma)) / (2.0 * sigma * math.sqrt(math.pi))
    sigma = 3.0 / 5
    want = [0.5 + (gauss(k / 5, 0.5 * sigma) + gauss(k / 5, sigma) + gauss(k / 5, 2 * sigma)) / 16.0 for k in range(6)]
    assert np.allclose(y("deblur | large blur | strength 3", "L"), want, atol=1e-6) and np.allclose(y("deblur | large blur | strength 3", "s"), want, atol=1e-6)
    assert np.allclose(y("deblur | fine blur | strength 1", "Lt"), [gauss(k / 5, 0.5 * sigma) / 128.0 for k in range(6)], atol=1e-7)
    for name in P.NAMES:
        assert not C.is_neutral(P.PRESETS[name]), name


def test_a_lab_round_trip_gives_the_colour_back():
    rng = np.random.default_rng(3)
    rgb = rng.random((30, 30, 3), dtype=np.float32) * 0.9 + 0.02
    back = C.lab_to_rgb(C.rgb_to_lab(rgb))
    assert np.abs(back - rgb).max() < 2e-4
    grey = C.rgb_to_lab(np.full((2, 2, 3), 0.18, dtype=np.float32))
    assert abs(grey[0, 0, 1]) < 0.1 and abs(grey[0, 0, 2]) < 0.1 and 48 < grey[0, 0, 0] < 50, "18 % grey is L 49.5 with no colour"


_SCRIPT = textwrap.dedent(r"""
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False, "gpu_enabled": False})
    rng = np.random.default_rng(2)
    img = cv2.resize(cv2.GaussianBlur(rng.integers(0, 255, (30, 45, 3), dtype=np.uint8), (0, 0), 1.2), (900, 600), interpolation=cv2.INTER_CUBIC)
    for _ in range(25): cv2.circle(img, (int(rng.integers(0, 900)), int(rng.integers(0, 600))), int(rng.integers(15, 90)), tuple(int(v) for v in rng.integers(20, 235, 3)), -1)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.persistence import edit_store
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    panel = win._contrast_eq_tool
    assert panel._title == "Contrast Equalizer" and panel in win._detail_panel.findChildren(type(panel)), "under the Detail tab"
    assert c.module_title("contrasteq") == "Contrast Equalizer" and "contrasteq" in win._module_menus._panels
    names = c.module_darktable_presets("contrasteq")
    assert len(names) == 13 and not any("denoise" in n for n in names) and "clarity" in names
    start = c.state.image_rgb.copy()
    assert panel.values()["ce_mix"] == 1.0 and all(abs(panel.values()[k] - v) < 1e-9 for k, v in __import__("photoeditor.features.contrasteq.logic", fromlist=["x"]).DEFAULTS.items())
    assert c.apply_darktable_module_preset("contrasteq", "clarity"); pump(25)
    changed = np.abs(c.state.image_rgb.astype(int) - start.astype(int)).mean()
    assert changed > 2.0, changed
    assert abs(panel.values()["ce_y_L_3"] - 0.6) < 1e-3, "the panel shows the preset's curve"
    saved = edit_store.load_edit_state(c._db, path)
    assert abs(saved["ce_y_L_3"] - 0.6) < 1e-3 and saved["ce_mix"] == 1.0, "saved with the photo"
    panel._move_node(0, 2, 0.5, 0.9)
    pump(1.0)
    assert abs(c.state.ce_y_L_2 - 0.9) < 1e-3 and abs(c.state.ce_x_L_2 - 0.5) < 1e-3, "a point dragged on the graph"
    panel._reset_curve(0); pump(1.0)
    assert abs(c.state.ce_y_L_2 - 0.5) < 1e-3 and abs(c.state.ce_x_L_2 - 0.4) < 1e-3, "double-click: the curve is put back"
    print("CONTRAST EQUALIZER OK", flush=True)
    os._exit(0)
""")


def test_the_contrast_equalizer_in_the_real_window():
    done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=400)
    assert "CONTRAST EQUALIZER OK" in done.stdout, done.stdout[-1500:] + done.stderr[-3500:]


def test_a_neutral_start_state_carries_every_contrast_equalizer_key():
    # (a state made for a photo that has no saved edits - used when a look is pasted to a folder - must be saveable: every module key is in it)
    from photoeditor.desktop.export_worker import default_edit_state

    state = default_edit_state(True)
    for key, default in C.DEFAULTS.items():
        assert state[key] == default


@pytest.fixture()
def card(monkeypatch):
    from photoeditor.features import gpu
    from photoeditor.features.gpu import device

    monkeypatch.setenv("PHOTOEDITOR_GPU", "on")      # (the tests switch the card off by default)
    gpu.configure(enabled=True, limit=100)
    device.reset()
    if not device.available():
        pytest.skip("no Vulkan graphics card on this computer")
    yield
    device.reset()


def test_the_graphics_card_gives_what_the_processor_gives(card):
    from photoeditor.features.gpu import contrasteq as gpu_contrasteq
    from photoeditor.features.gpu import device

    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:400, 0:600]
    base = 0.5 + 0.3 * np.sin(xx / 37.0) * np.cos(yy / 23.0)
    picture = (np.clip(np.stack([base, base * 0.8, base * 0.6], -1) + rng.normal(0, 0.03, (400, 600, 3)), 0, 1) * 255).astype(np.uint8)
    for name in ("clarity", "deblur | large blur | strength 3", "sharpen"):
        values = dict(C.DEFAULTS, **P.PRESETS[name])
        runs = gpu_contrasteq.STATS["runs"]
        card = C.apply_contrast_equalizer(picture, values, 1.0, None)
        assert gpu_contrasteq.STATS["runs"] == runs + 1, "the card did the work"
        processor = C.apply_contrast_equalizer(picture, values, 1.0, None, use_gpu=False)
        assert np.abs(card.astype(int) - processor.astype(int)).max() <= 2, name
        assert np.abs(card.astype(int) - picture.astype(int)).mean() > 1.0, "and the module did something"
    assert device.available()


def test_a_picture_too_big_for_the_cards_buffers_goes_to_the_processor(card, monkeypatch):
    from photoeditor.features.gpu import contrasteq as gpu_contrasteq

    monkeypatch.setattr(gpu_contrasteq, "_fits", lambda device, n: False)
    picture = (np.random.default_rng(1).random((400, 600, 3)) * 255).astype(np.uint8)
    runs = gpu_contrasteq.STATS["runs"]
    out = C.apply_contrast_equalizer(picture, dict(C.DEFAULTS, **P.PRESETS["sharpen"]), 1.0, None)
    assert gpu_contrasteq.STATS["runs"] == runs and np.abs(out.astype(int) - picture.astype(int)).mean() > 0.5


_SLOW_SCRIPT = textwrap.dedent(r"""
    import os, sys, tempfile, threading, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    rng = np.random.default_rng(2)
    img = cv2.resize(cv2.GaussianBlur(rng.integers(0, 255, (30, 45, 3), dtype=np.uint8), (0, 0), 1.2), (900, 600), interpolation=cv2.INTER_CUBIC)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.contrasteq import logic as ce
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    assert c.apply_darktable_module_preset("contrasteq", "clarity"); c.wait_for_render(120)
    calls = []
    real = ce.APPLY
    ce.APPLY = lambda *a, **k: (calls.append(threading.current_thread() is threading.main_thread()), real(*a, **k))[1]
    started = time.time()
    c._recompute_image()                 # (what opening a photo or switching the conversion method does, on the window's own thread)
    assert calls == [], ("the window's thread must not do the slow module", calls)
    assert time.time() - started < 2.5, time.time() - started
    c.wait_for_render(120)
    assert calls and not any(calls), ("the worker thread makes the picture with it", calls)
    print("SLOW MODULE OFF THE WINDOW THREAD OK", flush=True)
    os._exit(0)
""")


def test_the_processor_never_holds_the_window_with_the_contrast_equalizer():
    done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _SLOW_SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=400)
    assert "SLOW MODULE OFF THE WINDOW THREAD OK" in done.stdout, done.stdout[-1500:] + done.stderr[-3500:]
