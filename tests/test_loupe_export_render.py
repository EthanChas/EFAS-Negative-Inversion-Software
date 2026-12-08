"""The grain focuser renders the photo at its full size in the background (NegPy 0.71's export view), so the glass shows real pixels 1:1 without HQ being switched on."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

_SCRIPT = textwrap.dedent(r'''
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    img = np.random.default_rng(4).integers(0, 255, (2000, 3000, 3), dtype=np.uint8)
    path = os.path.join(work, "big.png"); cv2.imwrite(path, img)
    from PyQt6.QtCore import QPointF, QEvent, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    def until(cond, limit=60):
        end = time.time() + limit
        while time.time() < end and not cond(): app.processEvents(); time.sleep(0.02)
        return cond()
    win.open_folder(work, prefer=path); pump(3)
    st = c.state
    preview_w = st.image_rgb.shape[1]
    assert preview_w < 3000 and not st.hq_enabled
    assert c.loupe_view() is None and not c.loupe_pending(), "nothing is rendered until the glass is on"
    win.toggle_loupe(); pump(0.1)
    assert c.loupe_pending(), "the glass is on and the full-size render is on its way"
    label = win._image_view._label
    def move(x, y):
        ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y), label.mapToGlobal(QPointF(x, y)), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        app.sendEvent(label, ev); pump(0.1)
    move(label.width() * 0.5, label.height() * 0.5)
    assert win._image_view.loupe_figure() is not None, "the glass works on the preview while it waits"
    assert until(lambda: c.loupe_view() is not None), "the full-size render landed"
    big = c.loupe_view()
    assert big.shape[1] > preview_w and big.shape[1] >= 2900, big.shape
    assert not c.loupe_pending() and not st.hq_enabled, "without HQ being switched on"
    move(label.width() * 0.5 + 3, label.height() * 0.5)
    assert win._image_view.loupe_figure() is not None
    # an edit drops it and a new one is made
    c.set_exposure_ev(0.4); pump(0.3)
    assert c.loupe_view() is None and c.loupe_pending(), "the edit has moved past it"
    assert until(lambda: c.loupe_view() is not None), "and a new one is made"
    # off: freed; HQ on: no extra render, the picture shown is the full one
    win.toggle_loupe(); pump(0.2)
    assert c.loupe_view() is None and not c.loupe_pending()
    win.toggle_loupe(); pump(0.1)
    assert until(lambda: c.loupe_view() is not None)
    win._hq_btn.setChecked(True)
    assert until(lambda: not c._hq_busy)
    pump(0.5)
    assert c.loupe_view() is None and not c.loupe_pending(), "with HQ on the picture shown is the full one: no second render"
    print("OK")
''')


def test_the_loupe_renders_the_full_size_picture_by_itself_and_follows_the_edit():
    out = subprocess.run([sys.executable, "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=400)
    assert "OK" in out.stdout, out.stdout[-1500:] + out.stderr[-3000:]
