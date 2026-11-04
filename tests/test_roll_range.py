"""The Noritsu look's roll density range: one Dmin and Dmax for every frame of a roll (median of its frames, features/negative/rollrange.py), off unless asked for, and nothing else changed."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.negative import noritsu as N  # noqa: E402
from photoeditor.features.negative import rollrange as R  # noqa: E402
from photoeditor.features.negative.metering import Metering  # noqa: E402
from photoeditor.features.persistence import edit_store  # noqa: E402


def _reading(lo, hi):
    return (tuple(lo), tuple(hi))


def test_the_roll_range_is_the_median_of_the_frames_and_needs_three():
    frames = [_reading((0.25, 0.5, 0.75), (1.4, 1.9, 2.4)), _reading((0.26, 0.5, 0.76), (1.8, 2.2, 2.7)), _reading((0.27, 0.52, 0.77), (1.0, 1.5, 2.0)), _reading((0.26, 0.51, 0.76), (1.5, 2.0, 2.5))]
    got = R.estimate(frames)
    assert got.frames == 4 and got.checked == 4
    assert got.dmax == pytest.approx((1.45, 1.95, 2.45)) and got.dmin == pytest.approx((0.26, 0.505, 0.76))
    assert got.spread == pytest.approx(0.45), "the frame furthest from the roll's white point"
    assert R.estimate(frames[:2]) is None, "two frames are not a roll"
    bad = [_reading((0.3, 0.3, 0.3), (0.31, 0.31, 0.31)), _reading((0.3, 0.3, 0.3), (float("nan"),) * 3)]
    assert R.estimate(frames[:2] + bad) is None, "a frame with no picture in it, or no number, is not counted"
    assert R.estimate(frames[:3] + bad).frames == 3 and R.estimate(frames[:3] + bad, checked=9).checked == 9


def test_a_stored_range_is_checked_before_it_reaches_the_conversion():
    assert R.clean((0.2, 0.3, 0.4), (1.4, 1.5, 1.6)) == ((0.2, 0.3, 0.4), (1.4, 1.5, 1.6))
    for lo, hi in (((0.2, 0.3), (1.4, 1.5, 1.6)), ((0.2, 0.3, 0.4), (0.21, 1.5, 1.6)), (("x", 0, 0), (1, 1, 1)), ((0.2, 0.3, 0.4), (float("inf"), 1, 1)), (None, None)):
        assert R.clean(lo, hi) is None


def test_the_range_is_kept_per_folder_and_cleared(tmp_path):
    conn = edit_store.connect(str(tmp_path / "t.db"))
    a, b = edit_store.folder_key(str(tmp_path / "roll1" / "x.cr2")), edit_store.folder_key(str(tmp_path / "roll2" / "x.cr2"))
    assert edit_store.get_roll_range(conn, a) is None and edit_store.get_roll_range_frames(conn, a) == 0
    edit_store.set_roll_range(conn, a, (0.25, 0.5, 0.75), (1.4, 1.9, 2.4), 9)
    assert edit_store.get_roll_range(conn, a) == ((0.25, 0.5, 0.75), (1.4, 1.9, 2.4)) and edit_store.get_roll_range_frames(conn, a) == 9
    assert edit_store.get_roll_range(conn, b) is None, "another folder has its own"
    assert edit_store.get_linear_ref(conn, a, "base") is None, "and the film base readings are not touched"
    edit_store.set_roll_range(conn, a, (0.3, 0.5, 0.75), (1.5, 1.9, 2.4), 4)
    assert edit_store.get_roll_range(conn, a)[0][0] == 0.3 and edit_store.get_roll_range_frames(conn, a) == 4
    edit_store.delete_roll_range(conn, a)
    assert edit_store.get_roll_range(conn, a) is None
    with pytest.raises(ValueError):
        edit_store.set_linear_ref(conn, a, "nonsense", (1, 1, 1))
    conn.close()


def _density(rng_top, seed=1):
    rng = np.random.default_rng(seed)
    h, w = 300, 450
    d = np.full((h, w, 3), 0.28, np.float32) + np.array([0.0, 0.25, 0.5], np.float32)
    d[40:-40, 40:-40] += rng.uniform(0.0, rng_top, (h - 80, w - 80, 1)).astype(np.float32)
    return d


def test_the_noritsu_plan_uses_the_roll_range_only_when_given_one():
    dense, thin = _density(1.6), _density(0.7, seed=2)
    plain_dense, plain_thin = N.plan_from_density(dense, N.Settings()), N.plan_from_density(thin, N.Settings())
    assert not np.allclose(plain_dense.dmax, plain_thin.dmax, atol=0.2), "each picture's own white point differs"
    roll = ((0.28, 0.53, 0.78), (1.6, 1.85, 2.1))
    a = N.plan_from_density(dense, N.Settings(roll_dmin=roll[0], roll_dmax=roll[1]))
    b = N.plan_from_density(thin, N.Settings(roll_dmin=roll[0], roll_dmax=roll[1]))
    assert np.allclose(a.dmax, roll[1]) and np.allclose(b.dmax, roll[1]) and np.allclose(a.dmin, roll[0]) and np.allclose(b.dmin, roll[0])
    assert np.allclose(a.rng, b.rng) and np.allclose(a.rng, np.array(roll[1]) - np.array(roll[0]), atol=1e-5)
    off = N.plan_from_density(dense, N.Settings(roll_dmin=None, roll_dmax=None))
    assert np.array_equal(off.dmin, plain_dense.dmin) and np.array_equal(off.dmax, plain_dense.dmax), "no range: the conversion is as it was"
    only_one = N.plan_from_density(dense, N.Settings(roll_dmax=roll[1]))
    assert np.array_equal(only_one.dmax, plain_dense.dmax), "half a range is no range"


def test_the_option_is_off_by_default_and_written_only_when_on():
    m = Metering(engine="noritsu")
    assert m.nor_roll_range is False and "nor_roll_range" not in m.to_dict() and Metering.from_dict({}).nor_roll_range is False
    on = Metering(engine="noritsu", nor_roll_range=True)
    assert on.to_dict()["nor_roll_range"] is True and Metering.from_dict(on.to_dict()).nor_roll_range is True
    assert Metering.from_dict({"engine": "noritsu", "nor_roll_range": "yes"}).nor_roll_range is False, "only a true means it"


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    import numpy as np
    from PIL import Image
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    work = tempfile.mkdtemp(); folder = os.path.join(work, "roll"); os.makedirs(folder)
    H, W = 400, 600
    base = np.array([205, 140, 90], np.float32)      # an orange mask
    def frame(top, seed):
        # a rebate band round a picture whose densest part is `top` (a thin or a dense negative), and a patch of the same transmittance in every frame
        rng = np.random.default_rng(seed)
        img = np.zeros((H, W, 3), np.float32) + base
        dens = rng.uniform(0.0, top, (H - 100, W - 100, 1))
        img[50:-50, 50:-50] = base * 10.0 ** -dens
        img[200:240, 100:160] = base * 10.0 ** -0.5      # the shared patch
        return np.clip(img, 0, 255).astype(np.uint8)
    paths = []
    for i, top in enumerate((0.5, 1.0, 1.4, 1.9, 0.8)):
        p = os.path.join(folder, "f%d.png" % i); Image.fromarray(frame(top, i)).save(p); paths.append(p)
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.negative.metering import Metering
    win = aw.AppWindow(); win.resize(1400, 900); c = win.controller; win.show(); win.open_folder(folder, prefer=paths[0])
    def pump(secs):
        end = time.time() + secs
        while time.time() < end:
            app.processEvents(); time.sleep(0.01)
    pump(2)
    c.set_metering(Metering(engine="noritsu", nor_border=False)); pump(2)
    def patch_value(path):
        c.open_file(path); pump(2)
        c.set_metering(c.state.metering if c.state.metering.engine == "noritsu" else Metering(engine="noritsu", nor_border=False)); pump(1.5)
        img = c.state.image_rgb.astype(float)
        scale = img.shape[1] / W
        return img[int(220 * scale), int(130 * scale)]
    off = [patch_value(p) for p in paths[:3]]
    assert max(abs(off[0] - off[2])) > 8, ("with the option off the same patch is converted differently by frame", off)
    # measure the roll: at least three frames, the median kept for the folder
    c.open_file(paths[0]); pump(1.5)
    assert not c.roll_range_info()["stored"]
    got = c.measure_roll_range()
    assert got["found"] and got["frames"] == 5, got
    assert c.roll_range_info() == {"stored": True, "frames": 5}
    # still off: nothing changed
    again = [patch_value(p) for p in paths[:3]]
    assert max(abs(a - b).max() for a, b in zip(off, again)) < 1.01, "measuring does not change a photo that does not use it"
    import dataclasses
    m = dataclasses.replace(Metering(engine="noritsu", nor_border=False), nor_roll_range=True)
    c.set_metering(m); pump(1.5)
    on = []
    for p in paths[:3]:
        c.open_file(p); pump(2); c.set_metering(dataclasses.replace(c.state.metering, nor_roll_range=True)); pump(1.5)
        img = c.state.image_rgb.astype(float); s = img.shape[1] / W
        on.append(img[int(220 * s), int(130 * s)])
    assert max(abs(on[0] - on[2])) < 4, ("with the roll's range the same patch converts alike in every frame", on)
    assert max(abs(on[0] - on[2])) < max(abs(off[0] - off[2])) / 2, (on, off)
    c.clear_roll_range(); assert not c.roll_range_info()["stored"]
    win.close()
    print("OK roll range")
""")


def test_with_the_roll_range_the_same_patch_converts_alike_in_every_frame():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=400)
    assert r.returncode == 0 and "OK roll range" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]
