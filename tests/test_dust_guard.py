"""Dust Guard: dust and hairs found like Auto Dust Removal finds them, each judged before it is repaired; a long line, or a line that goes on past its ends, is left alone."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import cv2
import numpy as np
import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.dustguard import logic as G  # noqa: E402
from photoeditor.features.dustmodules import logic as DM  # noqa: E402
from photoeditor.features.retouch import logic as R  # noqa: E402

H, W = 1200, 1800
WIRE = (slice(290, 395), slice(60, 1740))
HAIR = (slice(780, 815), slice(895, 995))
SPECK = (slice(590, 612), slice(290, 312))
STRAIGHT = (slice(890, 950), slice(1495, 1590))


def _scene(*, wire=True, v=0.02):
    """A grainy, softly lit scan (linear light) with a long thin line across it, a short curved hair, a speck and a short straight hair."""
    rng = np.random.default_rng(1)
    base = 0.25 * (1 + 0.04 * rng.standard_normal((H, W))) * (0.8 + 0.4 * np.linspace(0, 1, W))[None, :]
    lin = np.repeat(base[..., None], 3, axis=2).astype(np.float32).copy()
    if wire:
        cv2.line(lin, (60, 300), (1740, 380), (v, v, v), 2, cv2.LINE_AA)
    cv2.polylines(lin, [np.array([[900, 800], [930, 790], [960, 805], [985, 800]], np.int32)], False, (v, v, v), 2, cv2.LINE_AA)
    cv2.circle(lin, (300, 600), 3, (v, v, v), -1, cv2.LINE_AA)
    cv2.line(lin, (1500, 900), (1580, 940), (v, v, v), 2, cv2.LINE_AA)
    return np.clip(lin, 1e-4, 1.0)


def _count(mask, box):
    return 0 if mask is None else int(G.mask_for_source(mask, (H, W))[box].sum())


def test_specks_and_short_hairs_are_repaired_and_a_long_line_is_left_alone():
    found = G.analyse(_scene(), G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, True)
    assert _count(found.mask, SPECK) > 0 and _count(found.mask, HAIR) > 0 and _count(found.mask, STRAIGHT) > 0
    assert _count(found.mask, WIRE) == 0, "the line across the picture is not repaired"
    assert _count(found.kept, WIRE) > 1000, "and it is counted as left alone"
    assert found.repaired.get("speck") == 1 and found.repaired.get("hair") == 2 and found.left == {"a long line": 1}


def test_with_the_protection_off_a_long_line_is_repaired_like_a_hair():
    found = G.analyse(_scene(), G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, False)
    assert _count(found.mask, WIRE) > 1000 and found.left == {} and found.repaired.get("long line") == 1


def test_a_mark_that_goes_on_past_its_own_ends_is_a_line_in_the_picture_not_a_hair():
    lin = _scene(wire=False)
    # a straight mark 90 px long that is the middle of a line that runs on, fainter, to both sides
    cv2.line(lin, (500, 500), (590, 500), (0.02,) * 3, 2, cv2.LINE_AA)
    cv2.line(lin, (250, 500), (500, 500), (0.04,) * 3, 2, cv2.LINE_AA)
    cv2.line(lin, (590, 500), (800, 500), (0.04,) * 3, 2, cv2.LINE_AA)
    found = G.analyse(np.clip(lin, 1e-4, 1.0), G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, True)
    on_it = (slice(485, 515), slice(240, 810))
    assert _count(found.mask, on_it) == 0, "no part of a line that runs on is repaired as a hair"
    ends = G.analyse(_scene(wire=False), G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, True)
    assert _count(ends.mask, STRAIGHT) > 0, "while the same kind of mark that ends is"


def test_a_mark_too_big_for_dust_is_left_alone():
    lin = _scene(wire=False)
    cv2.circle(lin, (1000, 300), 45, (0.02,) * 3, -1, cv2.LINE_AA)       # a dark disc far bigger than any speck
    cv2.circle(lin, (400, 300), 18, (0.02,) * 3, -1, cv2.LINE_AA)        # and one just over the size of a speck
    found = G.analyse(lin, G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, True)
    assert _count(found.mask, (slice(240, 360), slice(940, 1060))) == 0, "the big disc is not repaired"
    assert _count(found.mask, (slice(270, 330), slice(360, 440))) == 0, "nor the one too big for a speck"
    assert sum(found.left.values()) >= 1, "and they are counted as left alone"
    assert _count(found.mask, SPECK) > 0, "the speck is still mended"


def test_a_clean_picture_gives_nothing_and_the_threshold_matters():
    rng = np.random.default_rng(3)
    clean = np.repeat((0.25 * (1 + 0.04 * rng.standard_normal((H, W))))[..., None], 3, axis=2).astype(np.float32)
    nothing = G.analyse(clean, G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, True)
    assert nothing.mask is None and nothing.kept is None and nothing.repaired == {} and nothing.left == {}
    scene = _scene()
    careful = G.analyse(scene, 1.0, G.DEFAULT_SIZE, True)
    keen = G.analyse(scene, 0.3, G.DEFAULT_SIZE, True)
    assert sum(careful.repaired.values()) <= sum(keen.repaired.values())


def test_the_settings_are_brought_into_range():
    assert G.clean({}) == {"threshold": G.DEFAULT_THRESHOLD, "size": G.DEFAULT_SIZE, "lines": True}
    assert G.clean({"threshold": 5, "size": 99, "lines": False}) == {"threshold": 1.0, "size": 8, "lines": False}
    assert G.clean({"threshold": "x", "size": None}) == {"threshold": G.DEFAULT_THRESHOLD, "size": G.DEFAULT_SIZE, "lines": True}
    assert G.clean(None) == {} and G.clean("on") == {}
    assert DM.clean({"dustguard": {}, "nonsense": 1}).keys() == {"dustguard"} and DM.clean(None) == {}
    assert DM.spec({"dustguard": {"threshold": 0.5}}) == (("dustguard", 0.5, G.DEFAULT_SIZE, True),) and DM.spec({}) == ()


def test_the_repair_leaves_the_long_line_and_mends_the_rest_where_auto_dust_removal_would_erase_it():
    lin = _scene()
    pixels = np.clip(np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.clip(lin, 1e-6, None), 1 / 2.4) - 0.055) * 255 + 0.5, 0, 255).astype(np.uint8)
    guarded = R.remove_dust_and_scratches(pixels, auto=False, guard=(G.DEFAULT_THRESHOLD, G.DEFAULT_SIZE, True), stats_cache=R.DustStatsCache(), cache_token=("t", pixels.shape))
    auto = R.remove_dust_and_scratches(pixels, auto=True, threshold=G.DEFAULT_THRESHOLD, size=G.DEFAULT_SIZE, stats_cache=R.DustStatsCache(), cache_token=("t2", pixels.shape))
    def changed(result, box):
        return int((np.abs(result.pixels[box].astype(int) - pixels[box].astype(int)).sum(axis=2) > 0).sum())
    assert changed(guarded, SPECK) > 0 and changed(guarded, HAIR) > 0, "the speck and the hair are mended"
    assert changed(guarded, WIRE) == 0, "and the line is exactly as it was"
    assert changed(auto, WIRE) > 500, "(Auto Dust Removal does erase it)"
    assert G.LAST["t"] == (guarded_counts := G.LAST["t"]) and guarded_counts[1] == {"a long line": 1}
    none = R.remove_dust_and_scratches(pixels, auto=False)
    assert none.pixels is pixels, "no module, no work"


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
    cv2.line(img, (40, 250), (1300, 300), (70, 70, 70), 2, cv2.LINE_AA)
    cv2.polylines(img, [np.array([[600, 600], [625, 592], [650, 604], [672, 600]], np.int32)], False, (70, 70, 70), 2, cv2.LINE_AA)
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
    assert c.state.dust_extra == {} and not c.module_is_active("dustguard") and c.dust_module_info("dustguard") == {"state": "off"}
    plain = c.state.image_rgb.copy()

    # --- on: the module repairs the specks and the hair, leaves the line, and says so
    win._dust_guard_tool._enable.setChecked(True); pump(3)
    assert c.state.dust_extra == {"dustguard": {"threshold": 0.66, "size": 4, "lines": True}} and c.module_is_active("dustguard")
    info = c.dust_module_info("dustguard")
    assert info["state"] == "ready" and info["repaired"].get("speck") == 3 and info["left"] == {"a long line": 1}, info
    assert "left alone" in win._dust_guard_tool._status.text() and "3 specks" in win._dust_guard_tool._status.text(), win._dust_guard_tool._status.text()
    diff = np.abs(c.state.image_rgb.astype(int) - plain.astype(int)).sum(axis=2) > 0
    assert diff[690:710, 190:210].any() and diff[590:610, 600:680].any(), "the speck and the hair are mended"
    assert not diff[240:320, 40:1300].any(), "the line across the picture is not touched"

    # --- the slider and the box reach the state, one undoable step each
    win._dust_guard_tool._lines.setChecked(False); pump(3)
    assert c.state.dust_extra["dustguard"]["lines"] is False
    assert np.abs(c.state.image_rgb.astype(int) - plain.astype(int)).sum(axis=2)[240:320, 40:1300].any(), "with the protection off the line is mended too"
    c.undo(); pump(2); assert c.state.dust_extra["dustguard"]["lines"] is True and win._dust_guard_tool._lines.isChecked()

    # --- saved with the photo, carried to an export
    c._save_edit_state()
    saved = edit_store.load_edit_state(c._db, p)
    assert saved["dust_extra"] == {"dustguard": {"threshold": 0.66, "size": 4, "lines": True}}
    params, _flat = export_worker._edits_for(p, c._db, plain)
    assert params.dust_extra == (("dustguard", 0.66, 4, True),)

    # --- reset puts it back to off as one step
    assert c.reset_dust_module("dustguard"); pump(2)
    assert c.state.dust_extra == {} and not win._dust_guard_tool._enable.isChecked() and not c.module_is_active("dustguard")
    c.undo(); pump(2); assert "dustguard" in c.state.dust_extra
    win.close()
    print("OK dust guard window")
""")


def test_dust_guard_in_the_window_undo_save_export_and_reset():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=400)
    assert r.returncode == 0 and "OK dust guard window" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]
