"""The little histogram icon beside the White Balance panel's ? makes shutting the panel shrink the histogram into a small, mouse-transparent one that stays in the panel under its title (and opening it grow back)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def test_bins_and_heights():
    from photoeditor.desktop.view.mini_histogram import BINS, heights, reduce_bins

    counts = list(range(256))
    assert reduce_bins(counts).shape == (BINS,) and reduce_bins(counts).sum() == sum(counts)
    h = heights(counts)
    assert h.max() == 1.0 and h.min() >= 0
    assert np.all(heights([0] * 256) == 0)
    thin_and_big = [1] + [0] * 7 + [1000] + [0] * 247        # a thin tail in the first group of levels, a big peak in the third
    assert heights(thin_and_big, log=True)[0] > heights(thin_and_big, log=False)[0], "log lifts the thin tails"


SCRIPT = textwrap.dedent('''
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    import numpy as np, cv2
    work = tempfile.mkdtemp()
    img = np.random.default_rng(2).integers(0, 255, (400, 600, 3), dtype=np.uint8)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img)
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.settings import logic as S
    win = aw.AppWindow(); win.resize(1400, 900); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    win.open_folder(work, prefer=path); pump(2.5)
    mini = win._mini_histogram
    morph = win._morph
    panel = win._wb_panel
    btn = win._hist_mini_btn
    assert mini.parent() is panel, "the small histogram stays in the White Balance panel"
    assert btn.isVisible() and btn.isCheckable() and btn.isChecked() and btn.property("kind") == "png:hist-mini", "the icon sits in the panel header"
    header_buttons = [btn.parent().layout().itemAt(i).widget() for i in range(btn.parent().layout().count()) if btn.parent().layout().itemAt(i).widget() is not None]
    assert header_buttons.index(btn) + 1 == header_buttons.index(panel._header.help_button), "right next to the ?"
    assert panel.is_open() and not mini.isVisible() and panel.shut_slot().height() == 0, "panel open: no mini"
    big = win._histogram_panel.mapTo(panel, win._histogram_panel.rect().topLeft())
    panel.set_expanded(False)                                  # shut the panel: the histogram shrinks into the small one, inside the panel
    pump(0.15)
    assert mini.isVisible() and morph.animating(), "the shrink is playing"
    assert mini.geometry().height() > 100, "it starts as big as the histogram was"
    pump(0.8)
    assert not morph.animating() and mini.geometry() == morph.target() and mini.opacity == 1.0, (mini.geometry(), morph.target())
    assert panel.shut_slot().height() == 100 and mini.geometry().top() >= panel.header_rect().bottom(), "in a strip under the title, in the panel"
    assert mini.width() <= 260 and 2.0 <= mini.width() / mini.height() <= 3.0, ("it keeps a histogram's proportions, not squashed across the panel", mini.size())
    assert mini.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    before = [list(map(float, mini._rgb[k])) for k in ("r", "g", "b")]
    win.controller.set_exposure_ev(1.5); pump(2.5)                # an edit to the open photo while the panel is shut
    after = [list(map(float, mini._rgb[k])) for k in ("r", "g", "b")]
    assert after != before, "the small histogram follows an edit made to the open photo"
    assert [list(map(float, win.controller.state.histogram[k])) for k in ("r", "g", "b")] == after, "and shows the same data as the big one"
    win._exposure_btn.setChecked(True); win._on_mode_button_clicked(win._exposure_btn); pump(0.2)
    assert mini._mode == "exposure"
    win._hist_log_btn.setChecked(True); pump(0.2)
    assert mini._log is True
    panel.set_expanded(True)                                   # open it again: the small histogram grows back into the big one's place
    pump(0.15)
    assert morph.animating()
    pump(0.8)
    assert not mini.isVisible() and panel.shut_slot().height() == 0, "back to the big histogram"
    btn.setChecked(False); pump(0.1)
    assert S.load()["histogram_mini"] is False
    panel.set_expanded(False); pump(0.8)
    assert not mini.isVisible() and panel.shut_slot().height() == 0, "icon off: shutting the panel just shuts it"
    print("OK", flush=True)
    os._exit(0)
''')


def test_shutting_the_panel_shrinks_the_histogram_in_place():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=180)
    assert "OK" in done.stdout, done.stdout + done.stderr


def test_the_small_graph_is_a_smooth_curve_not_steps():
    from photoeditor.desktop.view.mini_histogram import BINS, MiniHistogram, smooth

    comb = np.tile([0.0, 10.0], BINS // 2)                               # every other group empty: the worst case for steps
    s = smooth(comb)
    assert s.shape == comb.shape and abs(s.sum() - comb.sum()) / comb.sum() < 0.02, "blurring moves counts around, it does not lose them"
    assert np.abs(np.diff(s)).max() < 0.2 * np.abs(np.diff(comb)).max(), "no step is left"
    peak = np.zeros(BINS); peak[20] = 100.0
    assert int(np.argmax(smooth(peak))) == 20 and smooth(peak).max() < 100.0, "the peak stays where it was, a little lower and wider"
    assert np.array_equal(smooth(np.zeros(BINS)), np.zeros(BINS))

    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    mini = MiniHistogram()
    rng = np.random.default_rng(1)
    counts = (np.exp(-0.5 * ((np.arange(256) - 110) / 25.0) ** 2) * 5000 + rng.integers(0, 400, 256)).astype(int).tolist()     # a bell with noisy levels
    mini.set_data({"r": counts, "g": counts[::-1], "b": counts}, counts)
    for mode in ("color", "exposure"):
        mini.set_mode(mode)
        for log in (False, True):
            mini.set_log(log)
            for _colour, g in mini._series():
                assert abs(float(g.max()) - 1.0) < 1.0 and float(g.min()) >= 0.0
            mini.resize(260, 94)
            image = mini.grab().toImage()                              # draws without error in every mode
            assert not image.isNull() and image.width() == 260
    mini.set_mode("exposure"); mini.set_log(False)
    assert abs(float(mini._series()[0][1].max()) - 1.0) < 1e-9, "the tallest point of the curve fills the height"
