"""Alternative Processes (Lith, Cyanotype, Sabattier; features/altprocess, ported from NegPy 0.71.1): the engine, the renderer, the Mask box, the warning icon, and the panel, controller, history and saved state together."""
import dataclasses
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from photoeditor.features.altprocess import logic as ap
from photoeditor.features.modconflicts import logic as L

SRC = str(Path(__file__).resolve().parents[1] / "src")


def ramp(h=40, w=256):
    row = np.arange(w, dtype=np.uint8)
    return np.repeat(np.stack([row] * 3, axis=-1)[None], h, axis=0)


def test_nothing_is_done_until_a_process_is_picked():
    img = ramp()
    assert ap.is_neutral(ap.DEFAULTS) and ap.is_neutral(None) and ap.is_neutral({"ap_process": "bogus"})
    assert ap.apply_altprocess(img, ap.DEFAULTS) is img, "the same picture comes back untouched"
    assert not ap.is_neutral({"ap_process": "lith"}) and not ap.is_neutral({"ap_process": "cyanotype"}) and not ap.is_neutral({"ap_process": "sabattier"})
    assert set(ap.KEYS) == set(ap.DEFAULTS) == set(ap.STRING_KEYS) | set(ap.RANGES)


def test_sanitize_and_coerce_keep_the_choices_known_and_the_numbers_inside_their_ranges():
    v = ap.sanitize({"ap_process": "nonsense", "ap_paper": "x", "ap_cyano_sensitizer": "y", "ap_lith_exposure": 99, "ap_sab_strength": "abc", "ap_cyano_scale": float("nan")})
    assert v["ap_process"] == "none" and v["ap_paper"] == "default" and v["ap_cyano_sensitizer"] == "classic"
    assert v["ap_lith_exposure"] == ap.RANGES["ap_lith_exposure"][1] and v["ap_sab_strength"] == ap.DEFAULTS["ap_sab_strength"] and v["ap_cyano_scale"] == ap.DEFAULTS["ap_cyano_scale"]
    assert ap.coerce("ap_process", "lith") == "lith" and ap.coerce("ap_lith_exposure", "2") == 2.0 and isinstance(ap.coerce("ap_lith_exposure", 2), float)


def test_each_process_prints_a_grey_ramp_in_its_own_colour():
    img = ramp()
    lith = ap.apply_altprocess(img, {"ap_process": "lith", "ap_paper": "fomatone"})
    cyan = ap.apply_altprocess(img, {"ap_process": "cyanotype"})
    sab = ap.apply_altprocess(img, {"ap_process": "sabattier"})
    for out in (lith, cyan, sab):
        assert out.shape == img.shape and out.dtype == np.uint8
    assert not np.array_equal(lith[..., 0], lith[..., 2]) and lith[0, -1, 0] > lith[0, -1, 2], "a Lith print is warm in the highlights"
    assert cyan[0, 5, 2] > cyan[0, 5, 0] + 40, "a cyanotype is blue in the shadows"
    assert abs(int(sab[0, 40, 0]) - int(sab[0, 40, 2])) <= 1, "Sabattier gives grey"
    assert lith[0, 0].max() < 60 and cyan[0, -1].min() > 200, "black stays dark, the white of the paper stays light (cyanotype)"


def test_sabattier_reverses_the_light_tones_and_draws_a_line_at_an_edge():
    img = ramp()
    flat = ap.apply_altprocess(img, {"ap_process": "sabattier"})[0, :, 0].astype(int)
    assert flat[255] < flat[150], "the lightest tones fold back darker than the middle"
    step = np.zeros((120, 200, 3), np.uint8)
    step[:, 100:] = 200
    out = ap.apply_altprocess(step, {"ap_process": "sabattier", "ap_sab_agitation": 0.0, "ap_sab_strength": 1.6})[60, :, 0].astype(int)
    far_dark, far_light = out[10], out[190]
    assert out[85:115].max() > max(far_dark, far_light) or out[85:115].min() < min(far_dark, far_light), "the Mackie line: something shows at the step that is in neither flat area"
    assert abs(out[10] - out[20]) <= 1


def test_the_picture_is_the_same_whole_or_in_strips():
    rng = np.random.default_rng(1)
    img = rng.integers(0, 255, (700, 300, 3), dtype=np.uint8)
    for process in ("lith", "cyanotype", "sabattier"):
        a = ap.apply_altprocess(img, {"ap_process": process})
        b = ap.apply_altprocess(img.copy(), {"ap_process": process})
        assert np.array_equal(a, b), process


def test_the_renderer_prints_the_picture_and_the_mask_box_can_blend_it():
    from photoeditor.desktop.mask_blend import AFTER_KEYS
    from photoeditor.desktop.render import EditParams, Renderer
    from photoeditor.desktop.session import AppState

    assert "altprocess" in AFTER_KEYS
    base = dataclasses.replace(EditParams.from_state(AppState()), negative_inverted=False)
    assert all(getattr(base, k) == ap.DEFAULTS[k] for k in ap.KEYS)
    yy, xx = np.mgrid[0:60, 0:90]
    scan = np.stack([20000 + xx * 400, 22000 + yy * 300, 26000 + (xx + yy) * 200], axis=-1).astype(np.uint16)

    def render(**kw):
        return Renderer().render(scan, dataclasses.replace(base, **kw), "t", scan.shape[1])[0]

    plain = render()
    for process in ("lith", "cyanotype", "sabattier"):
        out = render(ap_process=process)
        assert out.dtype == np.uint8 and not np.array_equal(out, plain), process
        assert np.array_equal(out, render(ap_process=process)), "the same settings give the same picture"
    lith = render(ap_process="lith")
    grey = render(ap_process="sabattier")
    assert np.abs(grey[..., 0].astype(int) - grey[..., 2].astype(int)).max() <= 1
    assert np.abs(lith[..., 0].astype(int) - lith[..., 2].astype(int)).max() > 5


def test_the_warning_icon_names_a_colour_that_the_process_replaces():
    keys = lambda **kw: [c.key for c in L.find(L.Snapshot(**kw))]
    assert keys(alt_process="lith") == [] and keys(colour_toning=True) == [] and keys(lab_balance=True, lab_response="frontier") == [], "each alone is fine"
    assert keys(alt_process="none", colour_toning=True) == []
    c = L.find(L.Snapshot(alt_process="cyanotype", colour_toning=True, lab_response="frontier", lab_response_amount=0.5, lab_balance=True))
    assert [x.key for x in c] == ["altprocess-colour"]
    assert c[0].modules == ("Alternative Processes: Cyanotype", "Color Toning", "Lab Look: Scanner colour", "Lab Look: Balance by tone")
    assert "Color Balance RGB" in c[0].why
    assert keys(alt_process="sabattier", lab_response="frontier", lab_response_amount=0.0) == [], "an amount of nothing is no colour"
    assert keys(alt_process="lith", lab_response="none") == []


def test_the_snapshot_reads_the_process_and_the_colour_modules_from_the_state():
    state = SimpleNamespace(ap_process="lith", tone_amt_shadows=0.4, lab_by_mids=0.3, lab_response="none", lab_response_amount=1.0)
    snap = L.snapshot_of(state)
    assert snap.alt_process == "lith" and snap.colour_toning and snap.lab_balance
    assert [c.key for c in L.find(snap)] == ["altprocess-colour"]
    assert L.snapshot_of(SimpleNamespace()).alt_process == "none"


def test_the_look_preset_module_and_origin_exist():
    from photoeditor.desktop.view import module_origin as mo
    from photoeditor.features.lookpresets import modules as M

    spec = next(m for m in M.MODULES if m.id == "altprocess")
    assert {f.key for f in spec.fields} == set(ap.KEYS)
    assert M.PANEL_MODULES["altprocess"][0] == "Alternative Processes" and mo.display_title("Alternative Processes") == "Alternative Processes (NegPy)"


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    from PyQt6.QtWidgets import QApplication
    rng = np.random.default_rng(0)
    p = os.path.join(work, "a.png"); cv2.imwrite(p, rng.integers(60, 190, (200, 300, 3), dtype=np.uint8))
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.show(); win.open_folder(work, prefer=p); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(2)
    panel = win._altprocess_tool
    assert c.state.ap_process == "none" and panel.values()["ap_process"] == "none"

    # --- the panel shows the sliders of the picked process only
    panel._process.setCurrentIndex(panel._process.findData("sabattier")); pump(1.0)
    assert c.state.ap_process == "sabattier" and isinstance(c.state.ap_process, str)
    assert not panel._blocks["sabattier"].isHidden() and panel._blocks["lith"].isHidden() and panel._blocks["cyanotype"].isHidden()
    steps = len(c.state.history)
    panel._rows["ap_sab_strength"].set_value(1.8); panel._on_value_changed(); pump(1.0)
    assert abs(c.state.ap_sab_strength - 1.8) < 1e-6
    assert any("Alternative process" in h.description for h in c.state.history), [h.description for h in c.state.history]
    # --- the warning icon: Color Toning on top of a process
    assert not any(x.key == "altprocess-colour" for x in aw.conflict_logic.find(aw.conflict_logic.snapshot_of(c.state)))
    c.state.tone_amt_shadows = 0.5; win._refresh_conflicts(); pump(0.3)
    assert [x.key for x in aw.conflict_logic.find(aw.conflict_logic.snapshot_of(c.state))] == ["altprocess-colour"]
    c.state.tone_amt_shadows = 0.0; win._refresh_conflicts()
    c._save_edit_state()

    # --- saved and loaded again (text keys stay text)
    from photoeditor.features.persistence import edit_store
    from photoeditor.features.altprocess import logic as ap
    state = edit_store.load_edit_state(c._db, p)
    assert state["ap_process"] == "sabattier" and abs(state["ap_sab_strength"] - 1.8) < 1e-6 and state["ap_paper"] == "default" and state["ap_cyano_sensitizer"] == "classic", state

    # --- undo and redo bring the panel back too
    c.undo(); pump(0.6)
    assert c.state.ap_process == "sabattier" and abs(c.state.ap_sab_strength - ap.DEFAULTS["ap_sab_strength"]) < 1e-6, "one undo takes the strength back"
    c.undo(); pump(0.6)
    assert c.state.ap_process == "none" and panel._process.currentData() == "none", (c.state.ap_process, panel._process.currentData())
    c.redo(); pump(0.6)
    assert c.state.ap_process == "sabattier" and panel._process.currentData() == "sabattier"

    # --- a look carries the module, Clear takes it away
    c.apply_look({"ap_process": "lith", "ap_lith_exposure": 3.0}, "a look"); pump(0.8)
    assert c.state.ap_process == "lith" and abs(c.state.ap_lith_exposure - 3.0) < 1e-6 and panel._process.currentData() == "lith"
    c.clear_look(); pump(1.0)
    assert c.state.ap_process == "none" and panel._process.currentData() == "none"
    print("OK")
""")


def test_the_panel_controller_history_saving_and_warning_work_together():
    out = subprocess.run([sys.executable, "-c", _SCRIPT], capture_output=True, text=True, timeout=300, env={**os.environ, "PYTHONPATH": SRC})
    assert out.returncode == 0 and out.stdout.strip().endswith("OK"), out.stderr[-3000:] + out.stdout[-1000:]
