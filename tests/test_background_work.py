"""Work nobody is waiting for must not make the window wait: background strip passes use a pool of their own, and the measurement after a photo opens is made off the window thread."""
import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import numpy as np

from photoeditor.features.lut import strips

ROOT = Path(__file__).resolve().parents[1]


def test_background_strips_use_their_own_small_pool_and_give_the_same_picture():
    pixels = np.random.default_rng(1).integers(0, 255, (1200, 300, 3), dtype=np.uint8)
    seen: set[str] = set()

    def fn(strip):
        seen.add(threading.current_thread().name)
        return 255 - strip

    normal = strips.run_strips(fn, pixels)
    assert strips.workers() == strips._WORKERS and not strips.is_background()
    assert all(name.startswith("strips") and not name.startswith("strips-bg") for name in seen)
    seen.clear()
    result: list = []

    def in_background():
        strips.set_background(True)
        try:
            assert strips.is_background() and strips.workers() <= strips.BACKGROUND_WORKERS
            result.append(strips.run_strips(fn, pixels))
        finally:
            strips.set_background(False)

    t = threading.Thread(target=in_background)
    t.start()
    t.join(30)
    assert seen and all(name.startswith("strips-bg") for name in seen), seen
    assert np.array_equal(result[0], normal), "the same numbers either way"
    assert not strips.is_background(), "the flag belongs to the thread that set it"


SCRIPT = textwrap.dedent('''
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    import numpy as np, cv2
    work = tempfile.mkdtemp()
    img = np.random.default_rng(2).integers(20, 235, (900, 1400, 3), dtype=np.uint8)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    from photoeditor.desktop import controller as ctl
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.settings import logic as S
    S.save({**S.load(), "scan_quality": True})
    started = []
    real = ctl.MeasureWorker.start
    ctl.MeasureWorker.start = lambda self, *a: (started.append(1), real(self, *a))[1]
    win = aw.AppWindow(); win.resize(1400, 900); win.show(); c = win.controller
    def until(cond, limit=90):
        t0 = time.time()
        while time.time() - t0 < limit and not cond(): app.processEvents(); time.sleep(0.01)
        return cond()
    win.open_folder(work, prefer=path)
    assert until(lambda: c.state.image_rgb is not None and not c.opening)
    c.request_linear()          # (a PNG is not measured on opening, only a RAW scan is; asking is the same path the Scan panels use)
    assert until(lambda: c.current_measurement() is not None), ("the measurement arrives", c.linear_error(), c.linear_ready())
    assert started, "it was made by a MeasureWorker, not on the window thread"
    first = c.current_measurement()
    c._on_measured(("an out-of-date key",), "stale")                # a result for something no longer on screen is thrown away
    until(lambda: not c._measure_workers, 30)
    assert c.current_measurement() is first or c.current_measurement() is not None and c.current_measurement() != "stale"
    print("OK", flush=True)
    os._exit(0)
''')


def test_the_measurement_after_opening_is_made_off_the_window_thread():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=240)
    assert "OK" in done.stdout, done.stdout + done.stderr
