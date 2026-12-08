"""The histogram's Curve view: the conversion's paper curve over the negative's density histogram (features/negative/curveview.py and the panel that draws it)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np

SRC = str(Path(__file__).resolve().parents[1] / "src")
sys.path.insert(0, SRC)

from photoeditor.features.negative import curveview as cv  # noqa: E402
from photoeditor.features.negative import printengine as pe  # noqa: E402


def _ramp_lut(n=65536):
    x = np.linspace(0.0, 1.0, n, dtype=np.float32)
    return np.stack([x * 255.0] * 3)


def test_a_density_image_gives_the_curve_at_each_density_and_the_density_histogram():
    codes = np.zeros((40, 40, 3), np.uint16)
    codes[..., :] = int(1.0 * pe.DENSITY_SCALE)
    lut = np.zeros((3, 65536), np.float32)
    lut[:, : int(1.5 * pe.DENSITY_SCALE)] = 100.0
    lut[:, int(1.5 * pe.DENSITY_SCALE):] = 200.0
    data = cv.build(codes, lut, True, pe.DENSITY_SCALE)
    d = data["density"]
    assert d[0] == 0.0 and d[-1] == cv.D_MAX and data["curve"].shape == (3, cv.POINTS) and data["hist"].shape == (4, cv.BINS)
    assert data["curve"][0][np.searchsorted(d, 1.0)] == 100.0 and data["curve"][0][np.searchsorted(d, 2.0)] == 200.0, "the table's level at each density"
    peak = int(np.argmax(data["hist"][3]))
    assert abs((peak + 0.5) / cv.BINS * cv.D_MAX - 1.0) < 0.03, "every pixel is at density 1"
    assert abs(data["range"][0] - 1.0) < 0.01 and abs(data["range"][1] - 1.0) < 0.01


def test_a_scan_codes_table_is_read_by_the_density_of_the_light():
    codes = np.full((20, 20, 3), 6553, np.uint16)     # a tenth of the light: density 1
    data = cv.build(codes, _ramp_lut(), False, pe.DENSITY_SCALE)
    d = data["density"]
    i1 = int(np.searchsorted(d, 1.0))
    assert abs(float(data["curve"][1][i1]) - 25.5) < 1.5, "at density 1 the light is a tenth: level 25.5 on this straight table"
    assert float(data["curve"][1][0]) > 250 and float(data["curve"][1][-1]) < 1.0, "clear film is the most light, the densest the least"
    assert abs((int(np.argmax(data["hist"][3])) + 0.5) / cv.BINS * cv.D_MAX - 1.0) < 0.03


def test_nothing_to_draw_gives_none():
    assert cv.build(None, _ramp_lut(), True, 13000.0) is None
    assert cv.build(np.zeros((4, 4), np.uint16), _ramp_lut(), True, 13000.0) is None


def test_the_density_scale_fills_the_graph_and_a_clipped_level_takes_the_lowest_density():
    from photoeditor.desktop.view.histogram_panel import HistogramPanel as H

    bottom, top, step = H._density_axis(0.2, 1.1)
    assert bottom < 0.2 and top > 1.1 and top - bottom < 1.5, "the scale is the range the picture uses with a margin, not the film's 0 to 3"
    assert (top - bottom) / step <= 7.5 and step in (0.1, 0.2, 0.25, 0.5, 1.0, 2.0)
    assert H._density_axis(0.0, 0.05)[1] - H._density_axis(0.0, 0.05)[0] >= 0.2, "a very thin range still gets a usable scale"
    density = np.linspace(0.0, 3.0, 256)
    table = np.minimum(np.linspace(0.0, 255.0, 256) * 3.0, 255.0)      # prints white from a third of the way up: every density past that is the same level
    at = H._density_at_levels(table, density, np.array([0.0, 128.0, 255.0, 300.0]))
    assert at[0] == 0.0 and abs(at[1] - 128.0 / 3.0 / 255.0 * 3.0) < 0.03
    assert abs(at[2] - 1.0) < 0.02, "level 255 is reached at density 1, not at the top of the scale where the table is flat"
    assert np.isnan(at[3]), "a level the curve never reaches is not drawn"


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp(); folder = os.path.join(work, "r"); os.makedirs(folder)
    import numpy as np, cv2
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    from photoeditor.features.negative.metering import Metering
    S.save({"scan_quality": False})
    assert S.DEFAULTS["histogram_curve"] is False
    g = np.linspace(40, 215, 600, dtype=np.float32)[None, :, None] * np.ones((400, 1, 3), np.float32)
    cv2.imwrite(os.path.join(folder, "a.png"), np.clip(g + np.random.default_rng(0).normal(0, 3, g.shape), 0, 255).astype(np.uint8))
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); c = win.controller; win.show(); app.processEvents(); win.open_folder(folder, prefer=os.path.join(folder, "a.png"))
    def pump(secs):
        end = time.time() + secs
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(3)
    panel = win._histogram_panel
    assert not hasattr(win, "_hist_density_btn") and not hasattr(panel, "set_density"), "the separate Density graph is gone"
    c.set_negative_inverted(True); pump(1.5)
    assert c.state.curve_view is not None and c.state.curve_view["curve"].shape[0] == 3
    for engine in ("print", "standard", "negpy056", "noritsu"):
        c.set_metering(Metering(engine=engine, transfer="srgb")); pump(1.0)
        data = c.state.curve_view
        assert data is not None and data["hist"].shape[0] == 4, engine
        assert panel._curve_data is data, "the panel is given the curve"
        assert float(data["curve"].max()) > float(data["curve"].min()), ("a curve that is not flat", engine)
    # the density curve shows the tone the picture really gets: Exposure and Contrast move it, not only the conversion's own table
    before = np.asarray(c.state.curve_view["curve"]).copy()
    c.set_exposure_ev(1.0); pump(2.0)
    after = np.asarray(c.state.curve_view["curve"])
    assert not np.allclose(before, after), "the density curve follows the Exposure module"
    c.set_exposure_ev(0.0); pump(1.5)
    win._hist_curve_btn.setChecked(True); pump(0.5)
    assert panel.curve_view() and S.load()["histogram_curve"] is True
    panel.resize(600, 260); pump(0.3)
    assert panel.grab() is not None
    plot = panel._plot_rect()
    assert panel.rect().right() - plot.right() >= 20, "room on the right for the density scale while the curve is on"
    panel.set_mode("color"); pump(0.2); panel.grab()
    panel.set_mode("exposure"); pump(0.2); panel.grab()
    panel._cursor_value = 128; panel.grab(); panel._cursor_value = None
    win._hist_curve_btn.setChecked(False); pump(0.3)
    assert not panel.curve_view()
    assert panel.rect().right() - panel._plot_rect().right() <= 14, "no gap on the right while it is off"
    panel.set_curve_view(True); panel.set_curve_data(None); panel.grab()      # no conversion: nothing is drawn, and nothing breaks
    print("OK histogram curve")
""")


def test_the_panel_draws_the_curve_view_for_every_conversion():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK histogram curve" in r.stdout, r.stdout[-1500:] + r.stderr[-3000:]


def test_a_line_goes_through_the_flat_ends_of_its_curve_so_it_does_not_start_or_stop_in_mid_air():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from photoeditor.desktop.view.histogram_panel import HistogramPanel

    density = np.linspace(0.0, cv.D_MAX, cv.POINTS)
    levels = np.arange(256, dtype=float)
    # black below a density of 1, a ramp up to a density of 2, white above: the paper's flat ends
    curve = np.interp(density, [0.0, 1.0, 2.0, cv.D_MAX], [40.0, 40.0, 200.0, 200.0])
    pts = HistogramPanel._line_points(curve, density, levels)
    assert pts[0] == (40.0, 0.0), "it starts at the bottom of the graph, at its black level"
    assert pts[1][0] == 40.0 and 0.95 <= pts[1][1] <= 1.05, "straight up as far as the density where the paper leaves black"
    assert pts[-1] == (200.0, cv.D_MAX) and pts[-2][0] == 200.0 and 1.95 <= pts[-2][1] <= 2.05, "and straight up from where it reaches white to the top"
    middle = pts[2:-2]
    assert all(40.0 <= x <= 200.0 for x, _d in middle) and all(b[1] >= a[1] - 1e-9 and b[0] >= a[0] for a, b in zip(pts, pts[1:])), "never back down or to the left"
    # two colours with another black and white (an orange mask) start and stop at their own levels, but both with the vertical ends
    other = np.interp(density, [0.0, 1.5, 2.5, cv.D_MAX], [22.0, 22.0, 215.0, 215.0])
    pts2 = HistogramPanel._line_points(other, density, levels)
    assert pts2[0] == (22.0, 0.0) and pts2[-1] == (215.0, cv.D_MAX)
    # a table that does not move at all is not given ends to draw
    flat = np.full(cv.POINTS, 100.0)
    assert HistogramPanel._line_points(flat, density, levels) == [(100.0, 0.0)], "just the one point it has"


def test_a_scans_codes_are_turned_back_into_light_with_the_curve_that_encoded_them():
    """The density chart used to read every scan's codes as linear light: an sRGB code for a density of 1.0 showed as 0.46. It now uses the Print Engine's own code-to-density table."""
    for transfer in ("srgb", "bt709", "linear"):
        table = pe.density_table(np.uint8, transfer)
        code = int(np.argmin(np.abs(table - 1.0)))
        codes = np.full((20, 20, 3), code, np.uint8)
        lut = np.tile(np.arange(256, dtype=np.float32), (3, 1))
        data = cv.build(codes, lut, False, pe.DENSITY_SCALE, transfer)
        assert abs(data["range"][0] - float(table[code])) < 0.01 and abs(data["range"][0] - 1.0) < 0.02, (transfer, data["range"])
        assert abs((int(np.argmax(data["hist"][3])) + 0.5) / cv.BINS * cv.D_MAX - 1.0) < 0.03, transfer
        i1 = int(np.searchsorted(data["density"], 1.0))
        assert abs(float(data["curve"][0][i1]) - code) <= 1.0, (transfer, "the curve is read at the code that has this density")
    srgb_code = int(np.argmin(np.abs(pe.density_table(np.uint8, "srgb") - 1.0)))
    wrong = cv.build(np.full((20, 20, 3), srgb_code, np.uint8), np.tile(np.arange(256, dtype=np.float32), (3, 1)), False, pe.DENSITY_SCALE, "linear")
    assert wrong["range"][0] < 0.6, "the same code read as linear light is the old, wrong reading (0.46)"
