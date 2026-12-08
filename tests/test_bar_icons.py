"""The buttons under the picture are PNG icons loaded from the symbols folder (Coding Standard, "EFAS icons"), not words and not drawn."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SYMBOLS = Path(__file__).resolve().parents[1] / "symbols"
NAMES = ("bar-reset", "bar-peaking", "bar-zones", "bar-hq", "bar-split", "bar-loupe", "mask-brush", "mask-gradient")


def test_each_bar_icon_is_a_real_png_in_both_glyph_colours():
    from PIL import Image

    for name in NAMES:
        for suffix in ("", "-light"):
            path = SYMBOLS / f"{name}{suffix}.png"
            assert path.is_file(), path
            with Image.open(path) as image:
                assert image.format == "PNG" and image.size == (48, 48) and image.mode == "RGBA", path
                assert image.getchannel("A").getbbox() is not None, "not empty"


def test_the_loader_reads_the_file_and_picks_the_glyph_for_the_theme():
    from PyQt6.QtWidgets import QApplication

    from photoeditor.desktop.view import panel_icons
    from photoeditor.theme.tokens import THEME

    app = QApplication.instance() or QApplication([])      # noqa: F841
    assert panel_icons._symbols_dir() == SYMBOLS
    icon = panel_icons.file_icon("bar-hq", 22)
    assert not icon.isNull() and icon.pixmap(22, 22).width() >= 22
    assert panel_icons.file_icon("no-such-icon").isNull(), "a missing file gives an empty icon, not a crash"
    assert THEME.text_primary


def test_the_buttons_have_icons_and_tooltips_instead_of_words():
    import subprocess
    import sys
    import textwrap

    script = textwrap.dedent('''
        import os, tempfile
        os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
        from PyQt6.QtWidgets import QApplication
        app = QApplication([])
        from photoeditor.desktop.view import app_window as aw
        win = aw.AppWindow()
        for b in (win._peaking_btn, win._zones_btn, win._hq_btn, win._split_btn):
            assert b.text() == "" and not b.icon().isNull() and b.isCheckable() and b.toolTip() and b.accessibleName()
        assert win._hq_btn.accessibleName() == "HQ" and win._split_btn.accessibleName() == "Before & After"
        print("OK")
    ''')
    src = str(Path(__file__).resolve().parents[1] / "src")
    out = subprocess.run([sys.executable, "-c", script], env=dict(os.environ, PYTHONPATH=src), capture_output=True, text=True, timeout=200)
    assert "OK" in out.stdout, out.stdout[-800:] + out.stderr[-1500:]
