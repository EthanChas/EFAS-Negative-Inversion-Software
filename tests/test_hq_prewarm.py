"""HQ pre-warm: after a photo opens and things go quiet, the full-size render is run once in the background with nothing shown (Settings > General can turn it off)."""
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
    img = np.random.default_rng(2).integers(0, 255, (1700, 2600, 3), dtype=np.uint8)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.settings import logic as S
    win = aw.AppWindow(); win.resize(1400, 900); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path)
    t0 = time.time()
    while time.time() - t0 < 60 and (c.state.image_rgb is None or c.opening): app.processEvents(); time.sleep(0.01)
    pump(0.5)
    s = c.state
    assert s.original_rgb.shape[1] >= 1.3 * s.preview_rgb.shape[1], (s.original_rgb.shape, s.preview_rgb.shape)
    assert c._prewarm_timer.isActive() or c._prewarmed is not None, "the warm-up is scheduled after the photo is drawn"
    shown = s.image_rgb
    S.save({**S.load(), "hq_prewarm": False}); c._prewarmed = None; c._prewarm_hq()
    assert c._prewarmed is None, "off in settings: no warm-up"
    S.save({**S.load(), "hq_prewarm": True}); c._prewarm_hq()
    assert c._prewarmed is not None
    c._loupe_thread.wait_idle(60); pump(0.5)
    assert s.image_rgb is shown and not s.hq_enabled, "nothing on screen changed"
    first = c._prewarmed; c._prewarm_hq()
    assert c._prewarmed == first
    print("OK", flush=True)
    os._exit(0)
''')


def test_prewarm_runs_once_quietly_and_obeys_the_setting():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=240)
    assert "OK" in done.stdout, done.stdout + done.stderr
