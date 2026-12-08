"""Driving the lens back to the sharpest point: the step counting, the parabola that finds the top of the peak, and the whole drive with the practice camera and with real photos defocused
by a known amount (so the answer is known to the position)."""
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")
sys.path.insert(0, SRC)
sys.path.insert(0, str(Path(__file__).resolve().parent))

from focus_helpers import Feeder, PhotoLens, REGION, blurred, camera_frame, real_photos  # noqa: E402
from photoeditor.features.tether import focusreturn as fr  # noqa: E402
from photoeditor.features.tether import liveview as lv  # noqa: E402
from photoeditor.features.tether import practice_camera as pc  # noqa: E402
from photoeditor.features.tether import session as sm  # noqa: E402


def test_the_lens_is_counted_in_steps_of_each_size_and_a_reading_is_filed_under_where_the_lens_was():
    t = fr.LensTrack()
    t.moved("far", 2, 5, 10.0)
    t.moved("near", 1, 3, 20.0)
    assert t.position == {1: -3, 2: 5, 3: 0}
    assert t.count_at(5.0) == (0, 0, 0) and t.count_at(15.0) == (0, 5, 0) and t.count_at(25.0) == (-3, 5, 0)
    t.note(1.0, 10.0 + fr.LAG_S + 0.01)      # a reading made just after a move shows the lens as it was before it: filed under the count before
    t.note(1.0, 10.0 + fr.LAG_S + 0.01)
    assert t.sharpest()[0] == (0, 5, 0)
    assert t.difference_to((0, 8, 1)) == {1: 3, 2: 3, 3: 1}


def test_a_count_seen_once_does_not_beat_one_with_several_readings_unless_it_is_all_there_is():
    t = fr.LensTrack()
    t.moved("far", 1, 1, 1.0)
    for _ in range(5):
        t.note(10.0, 2.0)
    t.moved("far", 1, 1, 3.0)
    t.note(99.0, 4.0)       # one spike
    assert t.sharpest()[0] == (1, 0, 0), "the spike on its own does not win"
    t.clear_records()
    assert t.sharpest() is None
    t.note(7.0, 5.0)
    assert t.sharpest()[1] == 7.0, "a lone reading is used when there is nothing else"


def test_a_parabola_gives_the_top_of_a_peak_between_the_samples_and_nothing_for_a_dip():
    x = np.arange(-4, 5)
    assert abs(fr.parabola_top(x, 10 - 0.5 * (x - 1.3) ** 2) - 1.3) < 1e-6
    assert fr.parabola_top(x, (x - 1.0) ** 2) is None


def _practice_session():
    cam = pc.PracticeCamera()
    s = sm.TetherSession(cam, "x")
    s.open()
    return cam, s


def test_the_practice_lens_is_driven_back_to_the_sharp_point_it_passed():
    cam, s = _practice_session()
    with Feeder(s):
        time.sleep(0.4)
        for direction in ["far"] * 6 + ["near"] * 5:
            s.focus(direction, "medium")
            time.sleep(0.25)
        assert abs(cam.position - pc.BEST) >= 30
        result = s.go_to_sharpest(settle_s=0.1)
    assert result.ok and abs(cam.position - pc.BEST) <= 2, (cam.position, result)


def test_there_is_nothing_to_go_back_to_before_a_sweep_and_a_changed_exposure_forgets_the_sweep():
    cam, s = _practice_session()
    with Feeder(s):
        time.sleep(0.3)
        s.reset_best()
        result = s.go_to_sharpest(settle_s=0.05)
        assert not result.ok and "Nothing has been recorded" in result.message
        for direction in ["far"] * 3:
            s.focus(direction, "medium")
            time.sleep(0.25)
        assert s.lens.sharpest() is not None
        s.set_exposure("tv", 0x68)
        assert s.lens.sharpest() is None and s.best == s.latest, "readings scale with the light: the best of before means nothing"
        s.set_view(region=(0.3, 0.3, 0.25))
        assert s.lens.sharpest() is None


def test_a_lens_that_does_not_end_up_sharp_says_so_instead_of_claiming_the_sharp_point():
    cam, s = _practice_session()
    with Feeder(s):
        time.sleep(0.3)
        for direction in ["far"] * 6 + ["near"] * 5:
            s.focus(direction, "medium")
            time.sleep(0.25)
        cam._pos = 40                     # the focus ring was turned by hand ...
        cam.focus = lambda *a, **k: None  # ... and the lens now takes no more drive commands (jammed, or at an end the count did not know about)
        result = s.go_to_sharpest(settle_s=0.05)
    assert not result.ok and result.message.startswith("Only") and "turned by hand" in result.message and result.share < 0.9, result


@pytest.mark.parametrize("turned_to", [60, 220])
def test_what_it_says_about_a_lens_turned_by_hand_is_true_whether_the_search_recovers_or_not(turned_to):
    cam, s = _practice_session()
    with Feeder(s):
        time.sleep(0.3)
        for direction in ["far"] * 6 + ["near"] * 5:
            s.focus(direction, "medium")
            time.sleep(0.25)
        cam._pos = turned_to              # turned by hand: the count is wrong, and the search may or may not have the picture to find its way back by
        result = s.go_to_sharpest(settle_s=0.05)
    assert result.ok == (abs(cam.position - pc.BEST) <= 3), (cam.position, result)


# ------------------------------------------------------------------ real photographs, defocused by a known amount
_PHOTOS = real_photos(8)
needs_photos = pytest.mark.skipif(len(_PHOTOS) < 5, reason="needs real photographs: a Pictures folder with JPEGs, or EFAS_FOCUS_PHOTOS")


@needs_photos
def test_the_meter_ranks_real_photos_by_how_defocused_they_are_and_sees_a_blur_of_one_pixel():
    rng = np.random.default_rng(5)
    radii = (0, 0.7, 1.0, 1.5, 2, 3, 4, 6)
    from scipy.stats import spearmanr

    drops_07, drops_10, ratios, noise = [], [], [], []
    for _path, rgb in _PHOTOS:
        readings = np.array([[lv.sharpness(camera_frame(blurred(rgb, s), 1.2, rng), REGION) for _ in range(3)] for s in radii])
        mean = readings.mean(axis=1)
        assert spearmanr(radii, mean).statistic < -0.95, ("not in order of blur", mean)
        drops_07.append(1 - mean[1] / mean[0])
        drops_10.append(1 - mean[2] / mean[0])
        ratios.append(mean[0] / max(mean[-1], 1e-9))
        noise.append(readings[0].std(ddof=1) / mean[0])
    assert np.median(drops_07) > 0.15 and np.median(drops_10) > 0.30, "a blur of 0.7 / 1.0 pixel is a clear drop in the reading"
    assert min(ratios) > 3 and np.median(noise) < 0.01, "readings repeat to within about a per cent"


@needs_photos
def test_the_top_of_the_peak_is_found_to_a_fraction_of_a_lens_step_with_a_parabola_and_to_a_step_or_two_without_one():
    rng = np.random.default_rng(9)
    positions = np.arange(-25, 26)
    k = 0.12      # blur sigma in pixels per lens position out of focus
    plain, fitted = [], []
    for _path, rgb in _PHOTOS[:6]:
        cache = {a: blurred(rgb, k * a) for a in range(26)}
        for _sweep in range(2):
            readings = np.array([lv.sharpness(camera_frame(cache[abs(p)], 1.2, rng), REGION) for p in positions])
            plain.append(abs(positions[int(np.argmax(readings))]))
            smooth = np.convolve(readings, np.ones(3) / 3, mode="same")
            smooth[[0, -1]] = 0
            i = int(np.argmax(smooth))
            lo, hi = max(0, i - 3), min(len(positions), i + 4)
            top = fr.parabola_top(positions[lo:hi], readings[lo:hi])
            fitted.append(abs(top if top is not None else positions[i]))
    assert np.mean(fitted) < 0.3 and max(fitted) < 1.5, ("parabola", fitted)
    assert max(plain) <= 3, ("the highest single reading", plain)


@needs_photos
@pytest.mark.parametrize("name,options", [("a plain lens", {}), ("a lens with backlash", {"backlash": 4}),
                                           ("noisy pictures, backlash, other step sizes", {"backlash": 6, "unit": {1: 1, 2: 4, 3: 15}, "noise": 3.0})])
def test_the_lens_is_driven_back_to_within_a_few_positions_of_the_true_focus_on_real_photos(name, options):
    rng = np.random.default_rng(3)
    errors = []
    for _path, rgb in _PHOTOS[:3]:
        best = int(rng.integers(-25, 25))
        cam = PhotoLens(rgb, best=best, start=best - 60, seed=int(rng.integers(1e6)), **options)
        s = sm.TetherSession(cam, "x")
        s.set_view(positive=False)
        s.open()
        with Feeder(s):
            time.sleep(0.3)
            step = cam.unit[2] * 5
            for _ in range(int(60 / step) + 4):
                s.focus("far", "medium")
                time.sleep(0.2)
            for _ in range(int(60 / step) + 3):
                s.focus("near", "medium")
                time.sleep(0.2)
            result = s.go_to_sharpest(settle_s=0.1)
        errors.append(abs(cam.pos - best))
        assert result.ok, (name, result.message)
    assert max(errors) <= 3, (name, errors)       # three positions of a lens that blurs 0.12 pixel for each is a blur of 0.36 pixel
