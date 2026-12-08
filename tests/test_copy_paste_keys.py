"""Ctrl+C / Ctrl+V copy and paste the photo's settings even while the cursor sits in a number or text box (which would otherwise swallow the keys)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

_SCRIPT = textwrap.dedent(r'''
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    rng = np.random.default_rng(4)
    img = rng.integers(0, 255, (400, 600, 3), dtype=np.uint8)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    path2 = os.path.join(work, "b.png"); cv2.imwrite(path2, img[::-1])
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QWidget
    from PyQt6.QtTest import QTest
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    c.set_exposure_ev(0.5); pump(1.0)
    win.activateWindow(); pump(0.3)
    calls = {"copy": 0, "paste": 0}
    orig_c, orig_p = c.copy_settings, c.paste_settings
    c.copy_settings = lambda: (calls.__setitem__("copy", calls["copy"] + 1), orig_c())[1]
    c.paste_settings = lambda: (calls.__setitem__("paste", calls["paste"] + 1), orig_p())[1]
    seen = {}
    for w in win.findChildren(QWidget):
        if w.focusPolicy() != Qt.FocusPolicy.NoFocus and w.isVisible() and w.isEnabled():
            seen.setdefault(type(w).__name__, []).append(w)
    print({k: len(v) for k, v in seen.items()})
    bad = {}
    for name, widgets in seen.items():
        w = widgets[0]
        calls.update(copy=0, paste=0)
        w.setFocus(); pump(0.05)
        QTest.keyClick(w, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); pump(0.1)
        QTest.keyClick(w, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier); pump(0.1)
        if calls["copy"] == 0 or calls["paste"] == 0:
            bad[name] = dict(calls)
    assert not bad, bad
    # a box with selected text keeps Ctrl+C, and one with a text on the clipboard keeps Ctrl+V
    from PyQt6.QtWidgets import QLineEdit
    box = next(w for w in win.findChildren(QLineEdit) if w.isVisible() and w.isEnabled() and not w.isReadOnly() and w.parentWidget().__class__.__name__ not in ("QDoubleSpinBox", "QSpinBox"))
    box.setText("hello"); box.setFocus(); box.selectAll(); calls.update(copy=0, paste=0)
    QTest.keyClick(box, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier); pump(0.1)
    assert calls["copy"] == 0 and QApplication.clipboard().text() == "hello", "selected text is still copied as text"
    box.setText(""); QTest.keyClick(box, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier); pump(0.1)
    assert calls["paste"] == 0 and box.text() == "hello", "text on the clipboard is still pasted as text"
    print("OK")
''')


def test_the_settings_keys_work_with_focus_in_any_widget_and_boxes_keep_text_copy_and_paste():
    env = dict(os.environ, PYTHONPATH=SRC)
    out = subprocess.run([sys.executable, "-c", _SCRIPT], env=env, capture_output=True, text=True, timeout=240)
    assert out.returncode == 0 and "OK" in out.stdout, out.stdout[-1500:] + out.stderr[-1500:]
