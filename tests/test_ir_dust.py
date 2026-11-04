"""Infrared dust cleaning: a scanner's infrared channel (the fourth sample of an RGB TIFF) as a dust mask, and the scanner the file says it came from."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import cv2
import numpy as np
import pytest
import tifffile

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.dustmodules import logic as DM  # noqa: E402
from photoeditor.features.irdust import logic as I  # noqa: E402


def _channel(h=2000, w=3000, seed=1):
    """An infrared channel: a lamp falling off to one side, a little noise, a dark holder beside the film, four specks and a scratch. -> (channel, mask of the marks)"""
    rng = np.random.default_rng(seed)
    ir = (0.85 - 0.1 * np.linspace(0, 1, w)[None, :] + rng.normal(0, 0.004, (h, w))).astype(np.float32)
    ir[:, :120] = 0.05
    truth = np.zeros((h, w), np.uint8)
    for cx, cy, r in [(600, 500, 4), (1500, 900, 6), (2300, 1500, 3), (900, 1700, 5)]:
        cv2.circle(ir, (cx, cy), r, 0.25, -1)
        cv2.circle(truth, (cx, cy), r, 1, -1)
    cv2.line(ir, (1200, 100), (1210, 1900), 0.3, 2)
    cv2.line(truth, (1200, 100), (1210, 1900), 1, 2)
    return np.clip(ir * 65535, 0, 65535).astype(np.uint16), truth.astype(bool)


def test_the_marks_are_found_and_a_wide_dark_edge_and_a_gradient_are_not():
    ir, truth = _channel()
    found, k = I.analyse(ir, np.random.default_rng(2).random(ir.shape).astype(np.float32), I.DEFAULT_THRESHOLD, I.DEFAULT_GROW)
    full = I.mask_for_source(found.mask, ir.shape).astype(bool)
    assert not found.picture and (full & truth).sum() / truth.sum() > 0.97, "every speck and the scratch are marked"
    assert full[:, :140].sum() == 0, "the dark film holder beside the picture is not dust"
    near = cv2.dilate(truth.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    assert not (full & ~near & ~np.pad(np.ones((ir.shape[0], 160), bool), ((0, 0), (0, ir.shape[1] - 160)))).any(), "and nothing else is"
    assert 0.0 < found.marked < 0.01


def test_threshold_and_grow_change_what_is_marked():
    ir, _truth = _channel()
    careful, _ = I.analyse(ir, None, 0.55, 0)
    keen, _ = I.analyse(ir, None, 0.05, 0)
    assert (careful.marked or 0) <= keen.marked
    thin, _ = I.analyse(ir, None, 0.15, 0)
    wide, _ = I.analyse(ir, None, 0.15, 5)
    assert wide.marked > thin.marked, "grow widens each mark"


def test_a_clean_channel_marks_nothing():
    rng = np.random.default_rng(3)
    flat = np.clip((0.8 + rng.normal(0, 0.004, (800, 1200))) * 65535, 0, 65535).astype(np.uint16)
    found, _ = I.analyse(flat, None, I.DEFAULT_THRESHOLD, I.DEFAULT_GROW)
    assert found.mask is None and found.marked == 0.0 and not found.picture


def test_a_silver_film_whose_infrared_is_its_picture_is_left_alone():
    rng = np.random.default_rng(4)
    picture = cv2.GaussianBlur(rng.random((1000, 1500)).astype(np.float32), (0, 0), 3)
    silver = np.clip((0.2 + 0.7 * picture) * 65535, 0, 65535).astype(np.uint16)
    found, _ = I.analyse(silver, picture * 0.9 + 0.05, I.DEFAULT_THRESHOLD, I.DEFAULT_GROW)
    assert found.picture and found.mask is None
    colour, _ = I.analyse(*_channel(1000, 1500)[:1], rng.random((1000, 1500)).astype(np.float32), I.DEFAULT_THRESHOLD, I.DEFAULT_GROW)
    assert not colour.picture and colour.mask is not None, "a channel with no connection to the picture is dust, not the picture"


def test_the_settings_are_brought_into_range_and_join_the_other_modules():
    assert I.clean({}) == {"threshold": I.DEFAULT_THRESHOLD, "grow": I.DEFAULT_GROW}
    assert I.clean({"threshold": 9, "grow": 99}) == {"threshold": 0.6, "grow": 6} and I.clean({"threshold": 0}) ["threshold"] == 0.04
    assert I.clean({"threshold": "x", "grow": None}) == {"threshold": I.DEFAULT_THRESHOLD, "grow": I.DEFAULT_GROW} and I.clean(None) == {}
    assert DM.clean({"irdust": {}}) == {"irdust": {"threshold": I.DEFAULT_THRESHOLD, "grow": I.DEFAULT_GROW}}
    assert DM.spec({"irdust": {"grow": 3}}) == (("irdust", I.DEFAULT_THRESHOLD, 3),) and DM.entry(DM.spec({"irdust": {}}), "irdust") is not None
    assert DM.TITLES["irdust"] == "Infrared Dust" and "irdust" in DM.KEYS


def _write(path, rgb, ir=None, make=None, model=None, bits=16):
    data = rgb if ir is None else np.concatenate([rgb, ir[..., None]], axis=2)
    extra = [(271, "s", 0, make, True), (272, "s", 0, model, True)] if make else None
    tifffile.imwrite(path, data, photometric="rgb", extrasamples=None if ir is None else ["unspecified"], extratags=extra)


def test_the_channel_and_the_scanner_are_read_from_the_file(tmp_path):
    rng = np.random.default_rng(5)
    rgb = rng.integers(2000, 60000, (200, 300, 3)).astype(np.uint16)
    ir = rng.integers(0, 65535, (200, 300)).astype(np.uint16)
    plain, withir, plustek = str(tmp_path / "a.tif"), str(tmp_path / "b.tif"), str(tmp_path / "c.tif")
    _write(plain, rgb)
    _write(withir, rgb, ir)
    _write(plustek, rgb, ir, make="Plustek", model="OpticFilm 8200i")
    assert not I.has_infrared(plain) and I.load_infrared(plain) is None
    assert I.has_infrared(withir) and np.array_equal(I.load_infrared(withir), ir) and I.load_infrared(withir).dtype == np.uint16
    assert I.scanner_of(withir) == "" and I.scanner_of(plain) == "", "a file that does not say is not guessed"
    assert I.scanner_of(plustek) == "plustek-opticfilm-8200i" and I.scanner_name("plustek-opticfilm-8200i") == "Plustek OpticFilm 8200i" and I.scanner_name("x") == ""
    assert not I.has_infrared(str(tmp_path / "nothing.tif")) and not I.has_infrared(str(tmp_path / "a.jpg"))
    gray = str(tmp_path / "g.tif")
    tifffile.imwrite(gray, rgb[..., 0], photometric="minisblack")
    assert not I.has_infrared(gray)
    eight = str(tmp_path / "e.tif")
    tifffile.imwrite(eight, np.concatenate([(rgb >> 8).astype(np.uint8), (ir >> 8).astype(np.uint8)[..., None]], axis=2), photometric="rgb", extrasamples=["unspecified"])
    assert I.has_infrared(eight) and I.load_infrared(eight).dtype == np.uint8


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    import numpy as np, cv2, tifffile
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    work = tempfile.mkdtemp(); folder = os.path.join(work, "roll"); os.makedirs(folder)
    rng = np.random.default_rng(7)
    H, W = 900, 1350
    rgb = (30000 + 9000 * (np.arange(H)[:, None, None] / H) + np.array([0, 1500, 3500])[None, None, :] + rng.normal(0, 400, (H, W, 3)))
    ir = 0.85 + rng.normal(0, 0.004, (H, W))
    spots = [(200, 700), (900, 500), (1100, 800)]
    for (x, y) in spots:
        cv2.circle(rgb, (x, y), 4, (62000, 62000, 62000), -1, cv2.LINE_AA)       # dust in the colour picture ...
        cv2.circle(ir, (x, y), 4, 0.2, -1, cv2.LINE_AA)                          # ... and in the infrared
    cv2.line(rgb, (40, 250), (1300, 300), (62000, 62000, 62000), 2, cv2.LINE_AA)  # a wire in the picture: not in the infrared, so not dust
    rgb16 = np.clip(rgb, 0, 65535).astype(np.uint16); ir16 = np.clip(ir * 65535, 0, 65535).astype(np.uint16)
    def save(name, with_ir=True, make=None, model=None, ir_plane=None):
        data = np.concatenate([rgb16, (ir16 if ir_plane is None else ir_plane)[..., None]], axis=2) if with_ir else rgb16
        extra = [(271, "s", 0, make, True), (272, "s", 0, model, True)] if make else None
        p = os.path.join(folder, name); tifffile.imwrite(p, data, photometric="rgb", extrasamples=["unspecified"] if with_ir else None, extratags=extra); return p
    a = save("a.tif", make="Plustek", model="OpticFilm 8200i")
    b = save("b.tif", with_ir=False)
    grey = rgb16.mean(axis=2)
    silver = save("c.tif", ir_plane=np.clip(grey, 0, 65535).astype(np.uint16))      # an infrared channel that is the picture
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.desktop import export_worker
    from photoeditor.features.persistence import edit_store
    win = aw.AppWindow(); win.resize(1500, 950); c = win.controller; win.show(); win.open_folder(folder, prefer=a)
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(3.5)
    panel = win._ir_dust_tool

    # --- a photo with an infrared channel starts with the module on, and says which scanner it came from
    assert "irdust" in c.state.dust_extra and c.module_is_active("irdust") and panel._enable.isChecked()
    info = c.dust_module_info("irdust")
    assert info["state"] == "ready" and info["scanner"] == "Plustek OpticFilm 8200i" and 0 < info["marked"] < 0.01, info
    assert "Scanner: Plustek OpticFilm 8200i" in panel._status.text() and "marked as dust" in panel._status.text(), panel._status.text()

    # --- the dust is repaired and the wire in the picture, which the infrared does not show, is not
    off_img = c.state.image_rgb.astype(int)
    sx = off_img.shape[1] / W
    mended = [off_img[int(y * sx) - 4:int(y * sx) + 5, int(x * sx) - 4:int(x * sx) + 5].mean() for (x, y) in spots]
    sky = off_img[int(650 * sx), int(600 * sx)].mean()
    assert all(m < sky + 60 for m in mended), (mended, sky)
    wire = off_img[int(250 * sx) - 2:int(300 * sx) + 3, int(300 * sx):int(1000 * sx)]
    assert wire.max() > sky + 40, "the wire is still there"

    # --- switching it off brings the dust back; undo and redo carry it
    win._ir_dust_tool._enable.setChecked(False); pump(2.5)
    dust_back = c.state.image_rgb.astype(int)
    assert dust_back[int(700 * sx), int(200 * sx)].mean() > sky + 60, "off: the dust is there again"
    c.undo(); pump(2.5); assert "irdust" in c.state.dust_extra

    # --- saved with the photo, and a render for export mends the same dust
    c._save_edit_state()
    assert edit_store.load_edit_state(c._db, a)["dust_extra"]["irdust"] == {"threshold": 0.15, "grow": 2}
    params, _flat = export_worker._edits_for(a, c._db, np.zeros((10, 10, 3), np.uint8))
    assert params.dust_extra == (("irdust", 0.15, 2),)
    out, _exif = export_worker.render_full_resolution(a, c._db)
    assert out[700 - 3:700 + 4, 200 - 3:200 + 4].astype(int).mean() < sky + 60 * 257, "an export mends the dust"

    # --- a file with no infrared channel: the module says so and is not switched on
    win.open_folder(folder, prefer=b); pump(3)
    assert c.dust_module_info("irdust")["state"] == "none" and c.state.dust_extra == {} and not panel._enable.isEnabled() and "no infrared channel" in panel._status.text(), panel._status.text()

    # --- an infrared channel that is the picture (silver film) is not used
    win.open_folder(folder, prefer=silver); pump(3.5)
    info = c.dust_module_info("irdust")
    assert info["state"] == "picture" and "silver film" in panel._status.text() and info["scanner"] == "", (info, panel._status.text())
    win.close()
    print("OK infrared dust window")
""")


def test_infrared_dust_in_the_window_defaults_on_repairs_only_the_dust_and_reaches_an_export():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=400)
    assert r.returncode == 0 and "OK infrared dust window" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]
