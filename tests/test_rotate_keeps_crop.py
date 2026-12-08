"""Turning a cropped photo turns the crop with it, with any mix of flips: the cropped picture afterwards is the cropped picture before, turned the way the button says."""
import itertools
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = textwrap.dedent('''
    import itertools, os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    import numpy as np, cv2
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    work = tempfile.mkdtemp(); path = os.path.join(work, "a.png")
    h, w = 200, 300
    yy, xx = np.mgrid[0:h, 0:w]
    img = np.stack([xx / w, yy / h, (xx * 7 + yy * 3) % 50 / 50.0], axis=-1)
    cv2.imwrite(path, np.round(img * 65535).astype(np.uint16)[..., ::-1])
    app = QApplication([])
    from photoeditor.desktop.view.app_window import AppWindow
    win = AppWindow(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    c.open_file(path); pump(1.0)
    wrong = []
    for fh, fv, turns, d in itertools.product([False, True], [False, True], [0, 1], [1, -1]):
        c.set_crop_rect(None)
        c.state.rotation_quarter_turns = turns; c.state.flip_h = fh; c.state.flip_v = fv
        c._recompute_image(); pump(0.15)
        fh_, fw_ = c._current_frame_size()
        c.set_crop_rect((int(fw_ * .1), int(fh_ * .2), int(fw_ * .5), int(fh_ * .6))); pump(0.15)
        before = np.asarray(c.state.image_rgb).astype(float)
        c.rotate(d); pump(0.3)
        after = np.asarray(c.state.image_rgb).astype(float)
        exp = np.rot90(before, k=-d)
        if not (after.shape == exp.shape and np.abs(after - exp).mean() < 3):
            wrong.append((fh, fv, turns, d))
    print("WRONG", wrong)
''')


def test_rotating_a_cropped_photo_keeps_the_crop_framing_with_every_flip():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-2000:]
    assert "WRONG []" in done.stdout, done.stdout[-1500:]
