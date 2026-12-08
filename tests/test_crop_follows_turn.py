"""With the Crop tool open, turning or flipping the picture moves the crop box with the photo (it used to stay where it was on screen while the real crop moved)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = textwrap.dedent('''
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    import numpy as np, cv2
    work = tempfile.mkdtemp()
    img = np.random.default_rng(2).integers(0, 255, (400, 600, 3), dtype=np.uint8)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1400, 900); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    c.set_crop_rect((60, 30, 330, 230)); pump(0.3)
    win._crop_tool.set_crop_mode(True); win._on_crop_mode_toggled(True); pump(0.3)
    box = lambda: win._image_view._label._crop_rect_image
    win._crop_tool.rotate_right_requested.emit(); pump(0.8)
    assert box() == c.state.crop_rect == (170, 60, 370, 330), (box(), c.state.crop_rect)
    win._crop_tool.rotate_left_requested.emit(); pump(0.8)
    assert box() == c.state.crop_rect == (60, 30, 330, 230), (box(), c.state.crop_rect)
    win._crop_tool.flip_h_toggled.emit(True); pump(0.8)
    assert box() == c.state.crop_rect == (270, 30, 540, 230), (box(), c.state.crop_rect)
    print("OK", flush=True)
    os._exit(0)
''')


def test_crop_box_follows_a_turn_and_a_flip():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=180)
    assert "OK" in done.stdout, done.stdout + done.stderr
