"""A middle click zooms (fit <-> 100% on the spot clicked, like darktable); Esc throws away what is half drawn and then puts the current tool down."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from photoeditor.desktop.view.image_view import ImageView

SRC = str(Path(__file__).resolve().parents[1] / "src")
_APP = None


def _view(width=900, height=600):
    global _APP
    _APP = QApplication.instance() or QApplication([])
    view = ImageView()
    view.resize(width, height)
    view.show()
    QApplication.processEvents()
    yy, xx = np.mgrid[0:1200, 0:1800]
    view.set_image(np.dstack([xx * 255 // 1800, yy * 255 // 1200, np.full_like(xx, 90)]).astype(np.uint8))
    QApplication.processEvents()
    return view


def _zoom_percent(view):
    seen = []
    view.zoom_changed.connect(seen.append)
    return seen


def test_a_middle_click_zooms_in_to_100_percent_on_the_spot_and_a_second_returns_to_fit():
    view = _view()
    seen = _zoom_percent(view)
    label = view._label
    spot = QPoint(int(label.width() * 0.8), int(label.height() * 0.2))        # towards the top right of the picture
    QTest.mouseClick(label, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, spot)
    QApplication.processEvents()
    assert seen and abs(seen[-1] - 100.0) < 0.5, seen
    hbar, vbar = view._scroll.horizontalScrollBar(), view._scroll.verticalScrollBar()
    viewport = view._scroll.viewport().size()
    centre_x = (hbar.value() + viewport.width() / 2) / label.width()
    centre_y = (vbar.value() + viewport.height() / 2) / label.height()
    assert 0.7 < centre_x < 0.9 and 0.1 < centre_y < 0.3, ("the spot that was clicked is in the middle of the window", centre_x, centre_y)
    QTest.mouseClick(label, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, QPoint(50, 50))
    QApplication.processEvents()
    assert seen[-1] < 100.0 and abs(view._zoom - 1.0) < 1e-6, "back to fit"


def test_dragging_with_the_middle_button_pans_and_does_not_zoom():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    seen = _zoom_percent(view)
    label = view._label
    hbar = view._scroll.horizontalScrollBar()
    before = hbar.value()
    QTest.mousePress(label, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, QPoint(300, 300))
    for step in range(1, 6):
        QTest.mouseMove(label, QPoint(300 - step * 20, 300))
    QTest.mouseRelease(label, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, QPoint(200, 300))
    QApplication.processEvents()
    assert hbar.value() > before and seen == [], "the picture moved with the hand and the zoom stayed"


def test_a_tremor_of_a_pixel_or_two_is_still_a_click():
    view = _view()
    seen = _zoom_percent(view)
    label = view._label
    QTest.mousePress(label, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, QPoint(400, 300))
    QTest.mouseMove(label, QPoint(402, 301))
    QTest.mouseRelease(label, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, QPoint(402, 301))
    QApplication.processEvents()
    assert seen and abs(seen[-1] - 100.0) < 0.5


def test_esc_puts_down_a_half_drawn_stroke_first_and_then_the_brush():
    view = _view()
    label = view._label
    view.set_tool("polyline")
    label._stroke = [(10.0, 10.0), (50.0, 60.0)]
    assert view.cancel_pending() and label._stroke == [], "the half-laid polyline is thrown away"
    assert view.tool_mode() == "polyline" and not view.cancel_pending(), "the tool itself is still in hand with nothing pending"


_WINDOW = textwrap.dedent(r'''
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp()
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    p = os.path.join(work, "a.png")
    cv2.imwrite(p, np.random.default_rng(0).integers(60, 200, (200, 300, 3), dtype=np.uint8))
    app = QApplication([])
    from photoeditor.theme import runtime as theme_runtime
    theme_runtime.apply(app)
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.show(); win.resize(1500, 900)
    win.open_folder(work, prefer=p)
    def pump(s):
        end = time.time() + s
        while time.time() < end:
            app.processEvents(); time.sleep(0.01)
    pump(1.5)
    iv = win._image_view
    assert not win.stop_current_tool(), "no tool in hand: Esc does nothing, so the key goes on to whatever else uses it"
    # a Retouch brush
    win._dust_tool._tool_buttons["heal"].setChecked(True); pump(0.2)
    assert win._dust_tool.active_tool() == "heal" and iv.tool_mode() == "heal"
    assert win.stop_current_tool()
    assert win._dust_tool.active_tool() is None and iv.tool_mode() is None and not win._dust_tool._tool_buttons["heal"].isChecked()
    assert not win.stop_current_tool(), "the second Esc has nothing left to do"
    # the same through the key, as a person presses it (the application-wide key filter)
    win.activateWindow(); win.raise_(); pump(0.3)
    win._dust_tool._tool_buttons["clone"].setChecked(True); pump(0.2)
    assert win._dust_tool.active_tool() == "clone"
    QTest.keyClick(win, Qt.Key.Key_Escape); pump(0.3)
    if win.isActiveWindow():
        assert win._dust_tool.active_tool() is None, "Esc on the keyboard puts the brush down"
    else:
        print("note: the offscreen window was not active, the key filter was not exercised")
        win.stop_current_tool()
    # a dropper on the Negative module
    win._negative_tool._droppers["white"].setChecked(True); pump(0.2)
    assert getattr(win, "_point_dropper", None) is not None
    assert win.stop_current_tool() and win._point_dropper is None and not win._negative_tool._droppers["white"].isChecked()
    # the curve eyedropper
    win._curve_tool._eyedropper_btn.setChecked(True); pump(0.2)
    assert win._curve_tool.eyedropper_active() and win.stop_current_tool() and not win._curve_tool.eyedropper_active()
    print("ok")
''')


def test_esc_puts_down_the_current_tool_in_the_window():
    env = dict(os.environ, PYTHONPATH=SRC + os.pathsep + os.environ.get("PYTHONPATH", ""))
    r = subprocess.run([sys.executable, "-X", "faulthandler", "-c", _WINDOW], env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "ok" in r.stdout, r.stdout[-2000:] + r.stderr[-3500:]
