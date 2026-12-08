"""The darktable method (features/negative/negadoctor.py, a port of darktable's negadoctor): the maths is checked against numbers darktable itself produced, against a literal step-by-step
reading of the C source, and the method is exercised in the real window."""
import math
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np

from photoeditor.features.negative import negadoctor as N
from photoeditor.features.negative.metering import ENGINES, Metering

SRC = str(Path(__file__).resolve().parents[1] / "src")

# What darktable 5.6 (darktable-cli, linear Rec2020 out, a neutral ramp of 16-bit linear codes in) made of these settings: (input code, [red, green, blue] 16-bit outputs)
COLOUR = N.Settings(film="color", dmin=(1.13, 0.49, 0.27), wb_high=(1.05, 1.0, 0.93), wb_low=(1.0, 1.04, 0.97), d_max=1.7, offset=-0.04, black=0.06, gamma=4.0, soft_clip=0.75, exposure=0.95)
COLOUR_REF = [(2917, [41119, 26371, 14087]), (14162, [15427, 3300, 193]), (27013, [5756, 175, 0]), (39865, [2014, 0, 0]), (52716, [589, 0, 0]), (63961, [151, 0, 0])]
BW = N.Settings(film="bw", dmin=(0.8, 0.8, 0.8), wb_high=(1.0, 1.0, 1.0), wb_low=(1.0, 1.0, 1.0), d_max=2.2, offset=-0.05, black=0.0755, gamma=5.0, soft_clip=0.75, exposure=1.0)
BW_REF = [(2917, [26725] * 3), (14162, [4448] * 3), (27013, [818] * 3), (39865, [131] * 3), (52716, [13] * 3), (63961, [1] * 3)]


def _as_16_bit(settings, code):
    return np.rint(N.process(np.array([[code / 65535.0] * 3]), settings)[0] * 65535).astype(int)


def test_the_port_gives_the_numbers_darktable_gave_for_colour_film():
    for code, expected in COLOUR_REF:
        assert np.abs(_as_16_bit(COLOUR, code) - np.array(expected)).max() <= 1, (code, _as_16_bit(COLOUR, code), expected)


def test_the_port_gives_the_numbers_darktable_gave_for_black_and_white_film():
    for code, expected in BW_REF:
        assert np.abs(_as_16_bit(BW, code) - np.array(expected)).max() <= 1, (code, _as_16_bit(BW, code), expected)


def _c_pixel(pix, s):
    """negadoctor.c's commit_params and _process_pixel, one pixel, one statement at a time as the C has them."""
    wb_high = [s.wb_high[c] / s.d_max for c in range(3)]
    offset = [s.wb_high[c] * s.offset * s.wb_low[c] for c in range(3)]
    dmin = [s.dmin[c] for c in range(3)] if s.film == "color" else [s.dmin[0]] * 3
    black = -s.exposure * (1.0 + s.black)
    soft_clip_comp = 1.0 - s.soft_clip
    out = []
    for c in range(3):
        clamped = max(pix[c], 2.3283064365386963e-10)
        log_density = -math.log2(dmin[c] / clamped) * 0.3010299956
        corrected = wb_high[c] * log_density + offset[c]
        print_linear = max(-(s.exposure * 10.0 ** corrected + black), 0.0)
        print_gamma = print_linear ** s.gamma
        clipped = -(print_gamma - s.soft_clip) / soft_clip_comp
        out.append(s.soft_clip + (1.0 - math.exp(clipped)) * soft_clip_comp if print_gamma > s.soft_clip else print_gamma)
    return out


def test_the_vectorised_module_is_the_c_source_read_line_by_line():
    rng = np.random.default_rng(5)
    for settings in (COLOUR, BW, N.Settings(), N.PRESETS["color film"], N.PRESETS["black and white film"]):
        pixels = rng.uniform(0.0, 1.2, (50, 3))
        mine = N.process(pixels, settings)
        for p, got in zip(pixels, mine):
            assert np.allclose(got, _c_pixel(p, settings), atol=2e-6), (settings, p)


def test_nothing_below_minus_32_ev_is_read_and_a_black_pixel_is_finite():
    out = N.process(np.zeros((2, 3)), N.Settings())
    assert np.isfinite(out).all() and (out >= 0).all()


def test_the_highlights_roll_off_and_never_reach_one():
    ramp = np.repeat(np.linspace(0.0001, 1.0, 400)[:, None], 3, axis=1)
    out = N.process(ramp, N.PRESETS["color film"])
    assert (out < 1.0).all() and (out >= 0).all()
    assert (np.diff(out[:, 1]) <= 1e-12).all(), "the thinner the scan, the lower the print: it never turns round"


def test_the_presets_and_the_defaults_are_darktables():
    assert N.Settings() == N.Settings(film="color", dmin=(1.0, 0.45, 0.25), d_max=2.046, offset=-0.05, black=0.0755, gamma=4.0, soft_clip=0.75, exposure=0.9245)
    c, b = N.PRESETS["color film"], N.PRESETS["black and white film"]
    assert (c.dmin, c.d_max, c.gamma, c.exposure) == ((1.13, 0.49, 0.27), 1.6, 4.0, 0.9245) and (b.film, b.dmin, b.d_max, b.gamma, b.exposure) == ("bw", (1.0, 1.0, 1.0), 2.2, 5.0, 1.0)


def test_black_and_white_film_has_one_film_base_and_keeps_the_white_balance_for_a_tone():
    sepia = N.Settings(film="bw", dmin=(0.5, 0.9, 0.9), wb_high=(1.2, 1.0, 0.8))
    grey = np.array([[0.2, 0.2, 0.2]])
    out = N.process(grey, sepia)[0]
    assert out[0] != out[2], "the white balance still tints it"
    plain = N.process(grey, N.Settings(film="bw", dmin=(0.5, 0.5, 0.5), wb_high=(1.2, 1.0, 0.8)))[0]
    assert np.allclose(out, plain), "only the first of the three film bases is used"


def test_the_lut_is_indexed_by_density_and_is_sRGB_encoded():
    lut = N.build_lut(N.PRESETS["color film"], 13000.0)
    assert lut.shape == (3, 65536) and lut.dtype == np.float32 and lut.min() >= 0 and lut.max() <= 255
    # a code of density d is a light of 10^-d: the table is the module's answer for that light, in sRGB
    for code in (3000, 12000, 20000):
        light = 10.0 ** (-code / 13000.0)
        want = N.encode_srgb(N.process(np.array([[light] * 3]), N.PRESETS["color film"]))[0] * 255.0
        assert np.allclose(lut[:, code], want, atol=1e-3)
    assert (np.diff(lut[1]) >= -1e-4).all(), "a denser negative prints lighter: the table only ever rises with density"


def test_the_auto_tuners_work_in_darktables_order_and_keep_the_print_inside_the_paper():
    rng = np.random.default_rng(1)
    light = 10.0 ** (-(np.array([0.30, 0.50, 0.70]) + rng.uniform(0.0, 1.6, (4000, 3))))      # an orange-based negative: the base is the thinnest
    density = np.rint(-np.log10(light) * 13000.0).astype(np.uint16).reshape(40, 100, 3)
    picks = N.picks_from_density(density, 13000.0)
    assert (picks["min"] <= picks["max"]).all() and (picks["max"] <= 1.0).all()
    tuned = N.auto_settings(N.Settings(), picks)
    for key in ("dmin", "wb_low", "wb_high"):
        assert all(N.RANGES[key][0] <= v <= N.RANGES[key][1] for v in getattr(tuned, key)), key
    assert N.RANGES["d_max"][0] <= tuned.d_max <= N.RANGES["d_max"][1] and N.RANGES["exposure"][0] <= tuned.exposure <= N.RANGES["exposure"][1]
    printed = N.process(light, tuned)
    assert printed.min() >= 0 and printed.max() < 1.0 and 0.2 < printed.mean() < 0.8, "a picture that fills the paper, not one crushed to either end"
    # the same picture made one-channel keeps one film base
    mono = N.auto_settings(N.Settings(film="bw"), picks)
    assert len(set(round(v, 9) for v in mono.dmin)) == 1


def test_the_pickers_use_the_film_base_that_was_sampled_when_there_is_one():
    density = np.full((10, 10, 3), 8000, dtype=np.uint16)
    picks = N.picks_from_density(density, 13000.0, base_light=(0.9, 0.5, 0.3))
    assert tuple(picks["dmin"]) == (0.9, 0.5, 0.3)


def test_the_method_is_a_conversion_method_and_its_settings_round_trip():
    assert "darktable" in ENGINES
    m = Metering(engine="darktable", dt_film="bw", dt_gamma=5.5, dt_dmin=(1.1, 0.5, 0.3), dt_auto=False, dt_exposure=1.2)
    back = Metering.from_dict(m.to_dict())
    assert back == m and Metering.from_dict(Metering(engine="darktable").to_dict()).dt_auto is True
    wild = Metering.from_dict({"engine": "darktable", "dt_dmin": [9, -1, "x"], "dt_gamma": 99, "dt_film": "xyz", "dt_exposure": 0})
    assert wild.dt_dmin[0] == 1.5 and wild.dt_dmin[1] == 0.00001 and wild.dt_gamma == 8.0 and wild.dt_film == "color" and wild.dt_exposure == 0.5


_SCRIPT = textwrap.dedent(r"""
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    H, W = 400, 600
    yy, xx = np.mgrid[0:H, 0:W]
    scene = np.clip(0.15 + 0.7 * xx / W, 0, 1)[..., None] * np.ones((H, W, 3))
    scene[(yy - 200) ** 2 + (xx - 300) ** 2 < 70 ** 2] = (0.6, 0.35, 0.2)
    density = np.stack([0.25 + 1.4 * scene[..., 0], 0.45 + 1.4 * scene[..., 1], 0.65 + 1.4 * scene[..., 2]], axis=-1)
    light = 10 ** (-density)
    codes = np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055)
    path = os.path.join(work, "neg.png"); cv2.imwrite(path, (np.clip(codes, 0, 1) * 255).round().astype(np.uint8)[..., ::-1])
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    panel = win._negative_tool
    assert [panel._conversion.itemData(i) for i in range(panel._conversion.count())][-1] == "darktable"
    panel._conversion.setCurrentIndex(panel._conversion.findData("darktable")); pump(2.5)
    m = c.state.metering
    assert m.engine == "darktable" and m.dt_auto
    img = c.state.image_rgb.astype(float)
    assert img[200, 20].mean() < img[200, 580].mean() - 60, "a positive: the dark end of the scene is dark"
    disc = img[200, 300]
    assert disc[0] > disc[2] + 40, ("the orange disc is orange", disc)
    assert abs(img[100, 300:310].mean(axis=0) - img[100, 300:310].mean()).max() < 20, "the grey ramp stays grey"
    first = c.negadoctor_values()
    assert first is not None and 0.1 <= first["dt_dmax"] <= 6.0
    assert not panel._dt_rows["dt_dmax"].isEnabled() and panel._dt_rows["dt_gamma"].isEnabled(), "automatic: the picked ones are greyed, the paper grade is not"
    panel._dt_auto.setChecked(False); pump(2.0)
    m = c.state.metering
    assert not m.dt_auto and abs(m.dt_dmax - first["dt_dmax"]) < 1e-3 and abs(m.dt_exposure - first["dt_exposure"]) < 2e-3, "turning it off keeps what the picture gave (to the sliders' three decimals)"
    assert panel._dt_rows["dt_dmax"].isEnabled()
    assert np.abs(c.state.image_rgb.astype(int) - img.astype(int)).max() <= 2, "and the picture does not change"
    panel._dt_rows["dt_gamma"].set_value(6.0); panel._dt_rows["dt_gamma"].value_changed.emit(6.0); pump(2.0)
    assert c.state.metering.dt_gamma == 6.0 and c.state.image_rgb.astype(float).mean() < img.mean() - 10, "a harder paper grade prints darker"
    panel._dt_preset.setCurrentIndex(panel._dt_preset.findData("black and white film")); panel._on_dt_preset(0); pump(1.5)
    assert c.state.metering.dt_film == "bw" and not c.state.metering.dt_auto and c.state.metering.dt_gamma == 5.0, "darktable's own preset"
    c._save_edit_state()
    from photoeditor.features.persistence import edit_store
    saved = edit_store.load_edit_state(c._db, path)
    assert saved["metering"]["engine"] == "darktable" and saved["metering"]["dt_film"] == "bw" and saved["metering"]["dt_gamma"] == 5.0, saved["metering"]
    print("DARKTABLE METHOD OK", flush=True)
    os._exit(0)
""")


def test_the_darktable_method_in_the_real_window():
    done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=300)
    assert "DARKTABLE METHOD OK" in done.stdout, done.stdout[-1500:] + done.stderr[-3500:]
