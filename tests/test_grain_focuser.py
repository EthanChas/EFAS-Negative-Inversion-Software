"""The grain focuser (features/loupe, NegPy's): where the glass looks, the acutance figure, and the loupe in the real window (Shift+L, follows the cursor, magnifies without smoothing)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np

from photoeditor.features.keybinds import logic as binds
from photoeditor.features.loupe import logic as L

SRC = str(Path(__file__).resolve().parents[1] / "src")


def test_the_window_stays_inside_the_picture_and_keeps_its_size():
    side = L.window_side()
    assert side == 200.0, "NegPy 0.71's 200 px glass at two screen pixels per picture pixel"
    x, y, w, h = L.source_window(1600, 1066, 800, 500)
    assert (x, y, w, h) == (700, 400, 200, 200), "centred"
    assert L.source_window(1600, 1066, 5, 5)[:2] == (0, 0) and L.source_window(1600, 1066, 5, 5)[2:] == (200, 200), "shifted, not cut, at a corner"
    x, y, w, h = L.source_window(1600, 1066, 1599, 1065)
    assert (x + w, y + h) == (1600, 1066)
    assert L.source_window(90, 60, 45, 30) == (15, 0, 60, 60), "a picture smaller than the glass: the glass takes what there is"


def test_a_sharp_edge_reads_higher_than_a_soft_one_and_a_smooth_ramp_reads_nothing():
    import cv2

    hard = np.zeros((96, 96, 3), dtype=np.uint8)
    hard[:, 48:] = 220
    soft = cv2.GaussianBlur(hard, (0, 0), 4)
    ramp = np.repeat(np.linspace(0, 255, 96).astype(np.uint8)[None, :, None], 96, axis=0).repeat(3, axis=2)
    assert L.acutance(hard) > 3 * L.acutance(soft) > 0
    assert L.acutance(ramp) < 1.0, "a smooth gradient is not sharp"
    assert L.acutance(np.zeros((2, 2, 3), dtype=np.uint8)) == 0.0 and L.acutance(np.zeros((9, 9), dtype=np.uint8)) == 0.0
    assert abs(L.acutance(hard.astype(np.uint16) * 257) - L.acutance(hard)) < 0.5, "16-bit patches read the same"


def test_the_badge_says_which_picture_it_was_read_on_as_negpys_does():
    assert L.figure_text(12.34, False) == "acutance 12.3 · preview res"
    assert L.figure_text(12.34, False, pending=True) == "acutance 12.3 · rendering export…", "while the full-size render is on its way"
    assert L.figure_text(0.0, True).endswith("export")
    assert L.figure_text(3.0, True, (6000, 4000)).endswith("export 6000 × 4000 px"), "the full-size picture is named by its pixel size"


def test_on_the_full_resolution_the_glass_is_one_to_one_on_the_monitors_own_dots_and_on_the_preview_it_is_twice():
    assert L.magnification(False) == 2.0 and L.magnification(True) == 1.0
    assert L.magnification(True, 2.0) == 0.5, "a 200% display: a picture pixel is one dot, two thirds of a logical pixel less"
    assert L.window_side(L.magnification(True)) == 400.0, "the glass shows 400 picture pixels across at 1:1"


def test_shift_l_is_the_key_and_ctrl_c_ctrl_v_copy_and_paste_like_darktable():
    assert binds.DEFAULT_BINDINGS["grain_focuser"] == "Shift+L"
    assert binds.DEFAULT_BINDINGS["copy_settings"] == "Ctrl+C" and binds.DEFAULT_BINDINGS["paste_settings"] == "Ctrl+V"
    assert binds.DEFAULT_BINDINGS["copy_settings_alt"] == "Ctrl+Shift+C" and binds.DEFAULT_BINDINGS["paste_settings_alt"] == "Ctrl+Shift+V"
    keys = [v for v in binds.DEFAULT_BINDINGS.values() if v]
    assert len(keys) == len(set(keys)), "no two actions on one key"


_SCRIPT = textwrap.dedent(r"""
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    rng = np.random.default_rng(4)
    img = rng.integers(0, 255, (400, 600, 3), dtype=np.uint8)
    img[:, 300:] = (img[:, 300:] // 4)                    # a noisy half and a calm one
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    path2 = os.path.join(work, "b.png"); cv2.imwrite(path2, img[::-1])
    from PyQt6.QtCore import QPointF, QEvent, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    view = win._image_view; label = view._label
    assert not view.loupe_on()
    before = label.grab().toImage()
    win.toggle_loupe(); pump(0.2)
    assert view.loupe_on() and win._loupe_action.isChecked()
    def move(x, y):
        ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y), label.mapToGlobal(QPointF(x, y)), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        app.sendEvent(label, ev); pump(0.1)
    w, h = label.width(), label.height()
    move(w * 0.25, h * 0.5)
    noisy = view.loupe_figure()
    after = label.grab().toImage()
    assert noisy is not None and noisy > 5, noisy
    assert after != before, "the glass is drawn"
    move(w * 0.8, h * 0.5)
    calm = view.loupe_figure()
    assert calm is not None and calm < noisy / 2, (noisy, calm)
    label.leaveEvent(QEvent(QEvent.Type.Leave)); pump(0.1)
    assert view.loupe_figure() is None, "gone with the cursor"
    win.toggle_loupe(); pump(0.2)
    assert not view.loupe_on() and not win._loupe_action.isChecked()
    assert label.grab().toImage() == before, "and gone when it is switched off"
    # Ctrl+C / Ctrl+V on the Edit menu's actions: the keys are bound
    assert win._copy_settings_action.shortcut().toString() == "Ctrl+C" and win._paste_settings_action.shortcut().toString() == "Ctrl+V"
    assert "Ctrl+Shift+C" in [k.toString() for k in win._copy_settings_action.shortcuts()]
    c.set_exposure_ev(0.5); pump(1.0)
    win._copy_settings_action.trigger(); pump(0.2)
    assert c.has_copied_settings()
    win.open_folder(work, prefer=path2); pump(2.5)
    assert abs(c.state.exposure_ev) < 1e-6
    win._paste_settings_action.trigger(); pump(1.5)
    assert abs(c.state.exposure_ev - 0.5) < 1e-6, "pasted onto the other photo"
    # and the real keys: Ctrl+C / Ctrl+V on the window, Shift+L for the glass
    from PyQt6.QtTest import QTest
    win.activateWindow(); label.setFocus(); pump(0.3)
    c.set_exposure_ev(-0.4); pump(1.0)
    QTest.keyClick(win, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); pump(0.3)
    win.open_folder(work, prefer=path); pump(2.5)
    assert abs(c.state.exposure_ev - 0.5) < 1e-6, c.state.exposure_ev        # (a.png keeps what was pasted on it before)
    QTest.keyClick(win, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier); pump(1.5)
    assert abs(c.state.exposure_ev - (-0.4)) < 1e-6, ("Ctrl+C then Ctrl+V with the keys", c.state.exposure_ev)
    QTest.keyClick(win, Qt.Key.Key_L, Qt.KeyboardModifier.ShiftModifier); pump(0.3)
    assert view.loupe_on(), "Shift+L"
    QTest.keyClick(win, Qt.Key.Key_Escape); pump(0.3)
    assert not view.loupe_on(), "Escape puts the glass away"
    print("GRAIN FOCUSER AND COPY PASTE OK", flush=True)
    os._exit(0)
""")


def test_the_grain_focuser_and_ctrl_c_ctrl_v_in_the_real_window():
    done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=300)
    assert "GRAIN FOCUSER AND COPY PASTE OK" in done.stdout, done.stdout[-1500:] + done.stderr[-3500:]


_WORKBENCH = textwrap.dedent(r"""
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    work=tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    paths=[]
    for n in "abc":
        p=os.path.join(work,n+".png"); cv2.imwrite(p,(np.random.default_rng(ord(n)).integers(0,255,(200,300,3))).astype(np.uint8)); paths.append(p)
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtTest import QTest
    from PyQt6.QtCore import Qt
    app=QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.persistence import edit_store
    win=aw.AppWindow(); win.resize(1500,950); win.show(); c=win.controller
    def pump(s):
        end=time.time()+s
        while time.time()<end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=paths[0]); pump(2.5)
    c.set_exposure_ev(0.7); pump(1.0)
    win.set_view("lighttable"); pump(1.5)
    lt=win._lighttable
    assert lt.row_count() == 3
    lt._list.selectAll(); pump(0.3)
    assert len(lt.selected_paths()) == 3
    win.activateWindow(); pump(0.2)
    QTest.keyClick(win, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); pump(0.3)
    assert not c.has_copied_settings() and "Select one photo" in win._coord_label.text(), "with three selected there is nothing to say which to copy from"
    # select one (the first) and copy
    lt._list.clearSelection(); lt._list.setCurrentIndex(lt._list.model().index(0,0)); lt._list.selectionModel().select(lt._list.model().index(0,0), lt._list.selectionModel().SelectionFlag.ClearAndSelect); pump(0.3)
    assert len(lt.selected_paths()) == 1
    QTest.keyClick(win, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); pump(0.3)
    assert c.has_copied_settings() and "Copied settings from a.png" in win._coord_label.text()
    lt._list.selectAll(); pump(0.3)
    QTest.keyClick(win, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier); pump(1.5)
    for p in paths:
        st = edit_store.load_edit_state(c._db, p)
        assert st is not None and abs(st["exposure_ev"] - 0.7) < 1e-6, (p, st and st["exposure_ev"])
    print("WORKBENCH COPY PASTE OK", flush=True)
    os._exit(0)
""")


def test_ctrl_c_and_ctrl_v_in_the_workbench_copy_from_the_selected_photo_and_paste_onto_the_selected_ones():
    done = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _WORKBENCH], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=300)
    assert "WORKBENCH COPY PASTE OK" in done.stdout, done.stdout[-1500:] + done.stderr[-3500:]
