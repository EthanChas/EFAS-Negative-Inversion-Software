"""The mask toggle in a module's header (darktable's): it is there only while the module has a mask on, it shows the mask on the picture like the eye in the Mask box, the two
follow each other, it lets go when the mask goes off or the module is folded, and its icon is a PNG in the symbols folder."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")

_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp(); folder = os.path.join(work, "r"); os.makedirs(folder)
    import numpy as np, cv2
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    from photoeditor.features.masks import blend as B
    S.save({"scan_quality": False})
    rng = np.random.default_rng(0)
    path = os.path.join(folder, "a.png"); cv2.imwrite(path, np.clip(110 + rng.normal(0, 5, (300, 450, 3)), 0, 255).astype(np.uint8))
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); app.processEvents(); win.open_folder(folder, prefer=path)
    def pump(secs):
        end = time.time() + secs
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(3)
    key = "exposure"
    box = win._blend_boxes[key]; editor = win._mask_editor; label = win._image_view._label
    panel = box.parentWidget()
    while panel is not None and not hasattr(panel, "mask_button"):
        panel = panel.parentWidget()
    assert panel is not None, "the module's panel has the header toggle"
    toggle = panel.mask_button
    def mode(m):
        i = box._mode.findData(m); box._mode.setCurrentIndex(i); box._mode.activated.emit(i); pump(0.6)

    assert toggle.isHidden(), "no mask on: no toggle in the header"
    mode(B.UNIFORM)
    assert not toggle.isHidden(), "a mask is on (Uniformly): the toggle is there"
    assert "uniform" in toggle.toolTip().lower(), toggle.toolTip()
    assert not toggle.isChecked() and label._mask_show is None

    toggle.click(); pump(1.5)
    assert editor._show_key == key and label._mask_show is not None, "the header toggle shows the mask on the picture"
    assert toggle.isChecked() and box._show.isChecked(), "and the eye in the Mask box agrees"
    toggle.click(); pump(0.8)
    assert editor._show_key is None and label._mask_show is None, "clicking again takes it away"
    assert not toggle.isChecked() and not box._show.isChecked()

    box._show.click(); pump(1.5)
    assert editor._show_key == key and toggle.isChecked(), "the eye in the box presses the header toggle too"
    mode(B.OFF)
    assert toggle.isHidden() and not toggle.isChecked(), "the mask went off: the toggle goes and lets go"
    assert editor._show_key is None and label._mask_show is None, "and the yellow is taken off the picture"

    mode(B.DRAWN)
    assert not toggle.isHidden() and "drawn mask" in toggle.toolTip().lower(), toggle.toolTip()
    assert not panel.is_open(), "(the module starts folded: its header toggle works there too, which is what it is for)"
    toggle.click(); pump(1.0)
    assert toggle.isChecked() and label._mask_show is not None, "the toggle shows the mask of a folded module"
    panel.set_expanded(True); pump(0.8)
    assert toggle.isChecked(), "opening the module does not put it away"
    panel.set_expanded(False); pump(0.8)
    assert editor._show_key is None and not toggle.isChecked(), "folding the module puts its mask away, as the eye always did"

    # --- Retouch has no Mask box: its header toggle is there while it has shapes, and is the same view as its "display masks" button
    rp = win._retouch_tool; c = win.controller
    assert rp.mask_button.isHidden(), "no shapes: no toggle"
    rp.set_expanded(True); pump(0.5)
    fid = c.add_retouch_form("circle", [(0.4, 0.4), (0.05, 0.05)], (0.6, 0.6)); pump(1.0)
    assert fid and not rp.mask_button.isHidden(), ("a shape was drawn: the toggle appears", fid)
    rp.mask_button.click(); pump(1.2)
    assert rp.view() == "mask" and rp._show_mask.isChecked() and rp.mask_button.isChecked() and c.state.retouch_view == "mask", "the header toggle shows Retouch's mask"
    rp._show_mask.click(); pump(0.8)
    assert rp.view() == "" and not rp.mask_button.isChecked(), "the panel's own button takes it away and the header follows"
    rp._show_mask.click(); pump(0.8)
    assert rp.mask_button.isChecked()
    rp._suppress.click(); pump(0.8)
    assert rp.view() == "suppress" and not rp.mask_button.isChecked(), "another view replaces it"
    c.undo(); pump(0.8)

    from photoeditor.desktop.view import panel_icons
    for dark in (False, True):
        icon_file = Path(panel_icons._symbols_dir()) / ("mask-show-light.png" if dark else "mask-show.png")
        assert icon_file.is_file(), icon_file
    assert not panel_icons.file_icon("mask-show", 16).isNull(), "the icon loads"
    print("OK")
""")


def test_the_headers_mask_toggle_shows_the_mask_and_follows_the_blend():
    out = subprocess.run([sys.executable, "-c", _SCRIPT], capture_output=True, text=True, timeout=300, env={**os.environ, "PYTHONPATH": SRC})
    assert out.returncode == 0 and "OK" in out.stdout, out.stdout[-1500:] + out.stderr[-3000:]


def test_the_icon_is_a_png_in_the_symbols_folder_and_listed():
    assert (ROOT / "symbols" / "mask-show.png").is_file() and (ROOT / "symbols" / "mask-show-light.png").is_file()
    assert "mask-show.png" in (ROOT / "symbols" / "README.md").read_text(encoding="utf-8")
