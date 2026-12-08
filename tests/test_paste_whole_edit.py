"""Ctrl+C / Ctrl+V carry the whole edit as in darktable: crop, turn, the conversion and the switched-off modules too, not only the tone and colour look."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

_SCRIPT = textwrap.dedent(r'''
    import os, tempfile, time, dataclasses
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    rng = np.random.default_rng(4)
    paths = []
    for n in "abc":
        p = os.path.join(work, n + ".png"); cv2.imwrite(p, rng.integers(0, 255, (400, 600, 3), dtype=np.uint8)); paths.append(p)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.persistence import edit_store
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=paths[0]); pump(2.5)
    st = c.state
    st.crop_rect = (20, 30, 420, 330); st.rotation_quarter_turns = 1; st.flip_h = True; st.modules_off = ["sharpen"]
    st.metering = dataclasses.replace(st.metering, engine="standard", grade=0.3)
    c.set_exposure_ev(0.5); pump(1.0)
    assert st.crop_rect == (20, 30, 420, 330)
    win._copy_settings_action.trigger(); pump(0.2)
    win.open_folder(work, prefer=paths[1]); pump(2.5)
    st = c.state
    assert st.crop_rect is None and st.rotation_quarter_turns == 0 and not st.flip_h and st.metering.engine != "standard"
    before = len(st.history)
    win._paste_settings_action.trigger(); pump(1.5)
    assert tuple(st.crop_rect) == (20, 30, 420, 330), st.crop_rect
    assert st.rotation_quarter_turns == 1 and st.flip_h, "turn and flip"
    assert st.modules_off == ["sharpen"], st.modules_off
    assert st.metering.engine == "standard" and abs(st.metering.grade - 0.3) < 1e-9, "the conversion comes over"
    assert abs(st.exposure_ev - 0.5) < 1e-6 and len(st.history) == before + 1, "one undoable step"
    assert st.history[-1].description == "Pasted settings"
    # a crop that does not fit this photo is left out; the rest still goes
    assert not c._crop_fits((0, 0, 9999, 9999)) and c._crop_fits((0, 0, 100, 100)) and c._crop_fits(None)
    # onto a photo that is not open (the Workbench's paste): saved straight into its edits, keeping its own metering rectangle
    done = c.paste_settings_to_paths([paths[2]])
    saved = edit_store.load_edit_state(c._db, paths[2])
    assert done == 1 and tuple(saved["crop_rect"]) == (20, 30, 420, 330) and saved["rotation_quarter_turns"] == 1 and saved["modules_off"] == ["sharpen"]
    assert saved["metering"]["engine"] == "standard"
    # onto a whole folder only the look goes: each photo keeps its own crop and conversion
    own = edit_store.load_edit_state(c._db, paths[2]); own["crop_rect"] = (5, 5, 55, 55); own["metering"] = {**own["metering"], "engine": "print"}
    edit_store.save_edit_state(c._db, paths[2], own)
    win.controller.paste_settings_to_folder(); pump(1.0)
    saved = edit_store.load_edit_state(c._db, paths[2])
    assert tuple(saved["crop_rect"]) == (5, 5, 55, 55) and saved["metering"]["engine"] == "print", "a folder paste keeps each photo's crop and conversion"
    print("OK")
''')


def test_the_pasted_edit_takes_crop_turn_conversion_and_modules_but_a_folder_paste_takes_only_the_look():
    out = subprocess.run([sys.executable, "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=300)
    assert "OK" in out.stdout, out.stdout[-1200:] + out.stderr[-2500:]
