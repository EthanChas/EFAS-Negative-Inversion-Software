"""The trichrome dialog end to end: three filtered grey frames (as files, one of them a black-and-white negative) are combined in the background into a 16-bit colour TIFF that the editor opens."""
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
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    work = tempfile.mkdtemp()
    h, w = 240, 360
    rng = np.random.default_rng(3)
    tex = cv2.GaussianBlur(rng.random((h, w, 3)).astype(np.float32), (0, 0), 3)
    tex = (tex - tex.min()) / (tex.max() - tex.min())
    scene = 0.25 + 0.5 * tex
    scene[40:120, 60:160] = (0.9, 0.2, 0.2); scene[130:210, 180:300] = (0.1, 0.8, 0.3); scene[20:70, 250:330] = (0.2, 0.3, 0.95)
    paths = []
    for c, (name, dx, dy) in enumerate((("red", 5, -3), ("green", 0, 0), ("blue", -4, 6))):
        m = np.float32([[1, 0, dx], [0, 1, dy]])
        plane = cv2.warpAffine(scene[..., c], m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        neg = 1.0 - plane                      # black-and-white negatives, as scanned: EFAS inverts each one (and sets its levels) before it supplies its channel
        p = os.path.join(work, f"frame_{name}.png"); cv2.imwrite(p, np.round(neg * 65535).astype(np.uint16)); paths.append(p)
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1300, 800); win.show(); c = win.controller
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    from photoeditor.desktop.view.trichrome_dialog import TrichromeDialog
    dlg = TrichromeDialog(c.db_path, paths, win)
    dlg.open_requested.connect(c.open_file)
    assert dlg.paths() == paths and dlg.output.text().endswith("frame_red_trichrome.tif"), dlg.output.text()
    dlg._reverse(); assert dlg.paths() == paths[::-1]; dlg._reverse()
    dlg.combine_button.click()
    end = time.time() + 120
    while time.time() < end and not dlg.open_button.isEnabled():
        app.processEvents(); time.sleep(0.02)
    assert dlg.open_button.isEnabled(), dlg.status.toPlainText()
    out = dlg.output.text()
    back = cv2.imdecode(np.fromfile(out, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    assert back.dtype == np.uint16 and back.ndim == 3 and back.shape[2] == 3, (back.dtype, back.shape)
    rgb = back[..., ::-1] / 65535.0
    hh, ww = rgb.shape[:2]
    # the trimmed picture is the scene's centre part: compare against the scene at the offset the trim implies
    summary = dlg.status.toPlainText()
    print("SUMMARY", summary.replace(chr(10), " | "))
    def corr(a, b): return float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    best = max(((t, l) for t in range(0, h - hh + 1) for l in range(0, w - ww + 1)), key=lambda tl: sum(corr(rgb[..., k], scene[tl[0]:tl[0] + hh, tl[1]:tl[1] + ww, k]) for k in range(3)))
    t, l = best
    cs = [corr(rgb[..., k], scene[t:t + hh, l:l + ww, k]) for k in range(3)]
    print("CORR", [round(x, 3) for x in cs], "SIZE", ww, hh, "OFFSET", l, t)
    assert min(cs) > 0.95 and "Alignment: red moved +" in summary, (cs, summary)                 # each channel is its own frame, inverted, and sits where the scene's channel sits (the levels are EFAS's)
    # taking the picture into the editor
    dlg.open_button.click(); pump(1.5)
    print("OPENED", os.path.basename(c.state.image_path or ""), "inverted", c.state.negative_inverted)
    dlg.wait()
    texts = lambda n: [a.text() for a in win._filmstrip.build_selection_menu([f"x{i}.png" for i in range(n)]).actions()]
    print("MENU3", "Combine into Colour (Trichrome)..." in texts(3), "MENU2", "Combine into Colour (Trichrome)..." in texts(2))
    print("FILEMENU", win._trichrome_action.text())
''')


def test_three_filtered_frames_become_a_colour_tiff_the_editor_opens():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, (done.stdout[-1500:], done.stderr[-2000:])
    print(done.stdout)
    assert "OPENED frame_red_trichrome.tif inverted False" in done.stdout, done.stdout[-800:]
    assert "MENU3 True MENU2 False" in done.stdout and "Combine Photos into Colour" in done.stdout, done.stdout[-400:]
