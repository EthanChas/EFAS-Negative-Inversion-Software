"""Stitching: overlapping tiles of one big negative joined into one picture (features/stitching, File > Stitch Scans, the `stitch` command)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")
sys.path.insert(0, SRC)

import cv2  # noqa: E402

from photoeditor.features.stitching import job  # noqa: E402
from photoeditor.features.stitching import logic as S  # noqa: E402


def _scene(h=1000, w=1600, seed=3):
    """A textured picture with detail at several sizes, as RGB floats 0..1."""
    rng = np.random.default_rng(seed)
    base = np.zeros((h, w), np.float32)
    for sigma, amp in ((120, 1.0), (40, 0.6), (10, 0.4), (3, 0.25)):
        base += amp * cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigma) * (sigma ** 0.5)
    base = 0.15 + 0.6 * (base - base.min()) / (base.max() - base.min())
    return np.clip(np.stack([base, base * 0.9 + 0.03, base * 0.8 + 0.06], axis=2), 0, 1)


def _cut(scene, x, y, w, h, gain=1.0, noise=0.004, seed=0):
    t = scene[y:y + h, x:x + w] * gain + np.random.default_rng(seed).normal(0, noise, (h, w, 3))
    return (np.clip(t, 0, 1) * 65535).astype(np.uint16)


SPEC = [(0, 0, 1.00), (500, 0, 0.96), (900, 0, 1.04), (0, 450, 1.02), (500, 450, 0.98), (900, 450, 1.0)]      # (x, y, brightness) of six 700 x 550 tiles in a 2 x 3 grid


def _tiles(scene):
    return [_cut(scene, x, y, 700, 550, g, seed=i) for i, (x, y, g) in enumerate(SPEC)]


def test_tiles_in_any_order_land_where_they_were_cut_and_their_brightness_is_evened():
    scene = _scene()
    tiles = _tiles(scene)
    order = [4, 0, 5, 2, 3, 1]                              # shuffled: no arrangement is given
    result = S.stitch([tiles[i] for i in order])
    ox, oy = result.matrices[0][0, 2] - SPEC[order[0]][0], result.matrices[0][1, 2] - SPEC[order[0]][1]      # where the scene's corner is in the mosaic
    for k, i in enumerate(order):
        m = result.matrices[k]
        assert abs(m[0, 2] - (SPEC[i][0] + ox)) < 0.5 and abs(m[1, 2] - (SPEC[i][1] + oy)) < 0.5, (i, m)
        assert abs(m[0, 1]) < 1e-3 and abs(m[1, 0]) < 1e-3, "no turn was invented"
    assert result.image.dtype == np.uint16 and abs(result.image.shape[1] - 1600) <= 3 and abs(result.image.shape[0] - 1000) <= 3
    # the brightness: each tile was darkened or lightened on purpose; the gains undo it, so the picture matches the scene and has no steps at the seams
    gains = {i: result.gains[k].mean() for k, i in enumerate(order)}
    mean_gain = np.mean(list(gains.values()))
    for i, (_x, _y, g) in enumerate(SPEC):
        assert abs(gains[i] * g / mean_gain - 1.0) < 0.01, (i, gains[i], g)
    ix, iy = int(round(ox)), int(round(oy))                 # the mosaic pixel (u, v) is the scene's pixel (u - ix, v - iy)
    mh, mw = result.image.shape[:2]
    u0, v0, u1, v1 = max(0, ix), max(0, iy), min(mw, ix + 1600), min(mh, iy + 1000)
    ref = scene[v0 - iy:v1 - iy, u0 - ix:u1 - ix] * 65535
    err = np.abs(result.image[v0:v1, u0:u1].astype(np.float64) - ref)
    assert err.mean() < 0.012 * 65535, err.mean()
    seam = result.image[:, 640:660].astype(np.float64).mean(axis=(0, 2))      # across a join (x about 500..700) no step: neighbouring columns agree
    assert np.abs(np.diff(seam)).max() < 0.02 * 65535


def test_a_slightly_turned_tile_is_joined_with_its_turn():
    scene = _scene()
    a = _cut(scene, 0, 100, 800, 700)
    m = cv2.getRotationMatrix2D((400, 350), 1.2, 1.0)                               # the next tile was shot 1.2 degrees turned
    turned = cv2.warpAffine((scene * 65535).astype(np.uint16), m, (1600, 1000))     # (the whole scene turned, then cut)
    b = np.ascontiguousarray(turned[100:800, 700:1500])
    result = S.stitch([a, b], even_exposure=False)
    assert abs(np.degrees(np.arctan2(result.matrices[1][1, 0], result.matrices[1][0, 0]))) > 0.8, "the turn between the tiles was found"
    assert not result.warnings or all("matching points" not in w for w in result.warnings)


def test_tiles_with_nothing_in_common_are_refused_and_the_tile_is_named():
    scene = _scene()
    a, b = _cut(scene, 0, 0, 700, 550), _cut(scene, 500, 0, 700, 550, seed=1)
    stranger = _cut(_scene(seed=99), 0, 0, 700, 550, seed=2)
    with pytest.raises(S.StitchError, match="Tile 3"):
        S.stitch([a, b, stranger])


def test_a_flat_tile_and_a_single_tile_are_refused():
    flat = np.full((300, 300, 3), 20000, np.uint16)
    with pytest.raises(S.StitchError, match="flat"):
        S.stitch([flat, flat])
    with pytest.raises(S.StitchError, match="at least two"):
        S.stitch([flat])


def test_eight_bit_tiles_are_joined_into_sixteen_bits():
    scene = _scene()
    tiles = [(_cut(scene, x, 0, 700, 550) >> 8).astype(np.uint8) for x in (0, 500)]
    result = S.stitch(tiles)
    assert result.image.dtype == np.uint16 and result.image.max() > 255


def test_the_job_writes_a_tiff_and_a_record_and_will_not_overwrite_a_tile(tmp_path):
    scene = _scene()
    paths = []
    for i, x in enumerate((0, 500, 900)):
        p = str(tmp_path / f"t{i}.tif")
        cv2.imwrite(p, _cut(scene, x, 0, 700, 550, seed=i)[..., ::-1])
        paths.append(p)
    out = str(tmp_path / "whole.tif")
    info = job.run(paths, out)
    assert os.path.isfile(out) and job.is_stitched_scan(out) and "Joined 3 tiles" in info["summary"]
    back = cv2.imread(out, cv2.IMREAD_UNCHANGED | cv2.IMREAD_ANYDEPTH)
    assert back.dtype == np.uint16 and abs(back.shape[1] - 1600) <= 3
    with pytest.raises(S.StitchError, match="overwrite"):
        job.run(paths, paths[0])
    with pytest.raises(S.StitchError, match="not found"):
        job.run([paths[0], str(tmp_path / "missing.tif")], out)


def test_the_stitch_command_joins_tiles(tmp_path):
    scene = _scene()
    paths = []
    for i, x in enumerate((0, 500)):
        p = str(tmp_path / f"c{i}.tif")
        cv2.imwrite(p, _cut(scene, x, 0, 700, 550, seed=i)[..., ::-1])
        paths.append(p)
    out = str(tmp_path / "joined.tif")
    r = subprocess.run([sys.executable, "-m", "photoeditor", "--data-dir", str(tmp_path / "data"), "stitch", *paths, "--out", out, "--quiet"], capture_output=True, text=True,
                       timeout=300, env={**os.environ, "PYTHONPATH": SRC})
    assert r.returncode == 0 and os.path.isfile(out), r.stdout + r.stderr
    bad = subprocess.run([sys.executable, "-m", "photoeditor", "--data-dir", str(tmp_path / "data"), "stitch", paths[0], "--quiet"], capture_output=True, text=True, timeout=300,
                         env={**os.environ, "PYTHONPATH": SRC})
    assert bad.returncode == 1 and "at least two" in bad.stdout


_DIALOG = textwrap.dedent(r"""
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    import numpy as np, cv2
    from PyQt6.QtWidgets import QApplication
    sys.path.insert(0, sys.argv[1])
    from test_stitching import _scene, _cut
    work = tempfile.mkdtemp(); scene = _scene(); paths = []
    for i, x in enumerate((0, 500)):
        p = os.path.join(work, f"d{i}.tif"); cv2.imwrite(p, _cut(scene, x, 0, 700, 550, seed=i)[..., ::-1]); paths.append(p)
    app = QApplication([])
    from photoeditor.desktop.view.stitch_dialog import StitchDialog
    dlg = StitchDialog(); dlg.show()
    opened = []; dlg.open_requested.connect(opened.append)
    dlg.stitch_button.click(); assert "at least two" in dlg.status.toPlainText()
    dlg.add_paths(paths); dlg.add_paths(paths)
    assert dlg.paths() == paths, "the same tile is not added twice"
    assert dlg.output.text().endswith("d0_stitched.tif"), dlg.output.text()
    dlg.stitch_button.click()
    end = time.time() + 120
    while time.time() < end and not dlg.open_button.isEnabled():
        app.processEvents(); time.sleep(0.05)
    assert dlg.open_button.isEnabled(), dlg.status.toPlainText()
    assert "Joined 2 tiles" in dlg.status.toPlainText() and os.path.isfile(dlg.output.text())
    dlg.open_button.click()
    assert opened == [dlg.output.text()], opened
    print("OK")
""")


def test_the_stitch_dialog_joins_tiles_and_opens_the_result():
    out = subprocess.run([sys.executable, "-c", _DIALOG, str(Path(__file__).parent)], capture_output=True, text=True, timeout=300, env={**os.environ, "PYTHONPATH": SRC})
    assert out.returncode == 0 and "OK" in out.stdout, out.stdout[-1500:] + out.stderr[-3000:]
