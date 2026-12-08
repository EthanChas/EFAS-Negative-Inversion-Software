"""The in-app loading screen (shown while a photo opens, e.g. when switching photos) plays the film-loader GIF; the startup intro is its own typed-out screen and is left alone."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIF = ROOT / "src" / "photoeditor" / "assets" / "loader" / "film-loader.gif"


def test_the_gif_ships_with_the_program_and_is_the_film_loader():
    from PIL import Image

    assert GIF.is_file()
    with Image.open(GIF) as im:
        assert im.format == "GIF" and im.size == (480, 268) and im.n_frames == 60


def test_the_startup_intro_has_no_gif_in_it():
    from photoeditor import splash_process, startup_screen

    assert "gif" not in startup_screen.config(__import__("photoeditor.theme.tokens", fromlist=["x"]).modern_theme())
    assert not hasattr(splash_process.Splash, "_paint_movie")


def test_the_loading_overlay_plays_the_gif_while_shown_and_stops_when_hidden():
    script = f'''
import os, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication, QWidget
app = QApplication([])
from photoeditor.desktop.view.loading_overlay import LOADER_GIF, LoadingOverlay
assert str(LOADER_GIF) == {str(GIF)!r}
host = QWidget(); host.resize(900, 600); host.show()
o = LoadingOverlay(host)
assert o._movie is not None
o.show_over(host)
end = time.time() + 0.8
while time.time() < end: app.processEvents(); time.sleep(0.005)
assert o._movie.currentFrameNumber() > 5, "it plays while shown"
shot = o.grab()
assert not shot.isNull() and shot.width() == 900
o.hide()
frame = o._movie.currentFrameNumber()
end = time.time() + 0.3
while time.time() < end: app.processEvents(); time.sleep(0.005)
assert o._movie.currentFrameNumber() == frame, "it stops when hidden"
print("OK", flush=True)
os._exit(0)
'''
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=120)
    assert "OK" in done.stdout, done.stdout + done.stderr
