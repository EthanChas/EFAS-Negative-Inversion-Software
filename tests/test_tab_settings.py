"""Settings > General: the Scan tab can be switched off, and the tab strip can stay icons only instead of widening when the mouse is over it."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from photoeditor.features.settings import logic as S

SRC = str(Path(__file__).resolve().parents[1] / "src")


def test_both_settings_are_on_by_default_and_a_wrong_value_falls_back():
    assert S.DEFAULTS["scan_tab"] is True and S.DEFAULTS["tabs_expand_on_hover"] is True
    clean = S._clean({"scan_tab": "no", "tabs_expand_on_hover": False})
    assert clean["scan_tab"] is True and clean["tabs_expand_on_hover"] is False


_SCRIPT = textwrap.dedent(r'''
    import os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"; os.environ["PHOTOEDITOR_GPU"] = "off"
    from PyQt6.QtCore import QEvent, QPointF
    from PyQt6.QtGui import QEnterEvent
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show()
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(0.5)
    rail = win._tool_rail
    assert rail.tab_visible("scan") and rail.expands_on_hover(), "on by default"
    rail.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5))); pump(0.4)
    assert rail.maximumWidth() > 100, "widens on hover by default"
    rail.leaveEvent(QEvent(QEvent.Type.Leave)); pump(0.4)
    assert rail.maximumWidth() <= 44
    # the Scan tab open, then switched off: it closes and goes
    win.go_to_tool_tab("scan"); pump(0.4)
    assert win._scan_panel._is_open
    S.save({"scan_tab": False, "tabs_expand_on_hover": False})
    win._apply_tab_settings(); pump(0.4)
    assert not rail.tab_visible("scan") and not win._scan_panel._is_open and not win._scan_panel.isVisible()
    win.go_to_tool_tab("scan"); pump(0.2)
    assert not win._scan_panel._is_open, "its key does nothing while it is off"
    assert rail.tab_visible("negative") and rail.tab_visible("exposure"), "the others stay"
    # icons only: no widening, a tooltip names the tab
    assert not rail.expands_on_hover()
    rail.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5))); pump(0.4)
    assert rail.maximumWidth() <= 44, "does not widen"
    assert rail._buttons["negative"].toolTip() == "Convert" and rail._buttons["exposure"].toolTip() == "Tone"
    # and back on
    S.save({"scan_tab": True, "tabs_expand_on_hover": True})
    win._apply_tab_settings(); pump(0.4)
    assert rail.tab_visible("scan") and rail.expands_on_hover() and rail._buttons["negative"].toolTip() == ""
    win.go_to_tool_tab("scan"); pump(0.4)
    assert win._scan_panel._is_open and win._scan_panel.isVisible()
    # the settings dialog carries both
    from photoeditor.desktop.view.settings_dialog import SettingsDialog
    d = SettingsDialog(win, win.controller)
    v = d.values()
    assert v["scan_tab"] is True and v["tabs_expand_on_hover"] is True
    d._scan_tab.setChecked(False); d._tabs_expand_on_hover.setChecked(False)
    v = d.values(); assert v["scan_tab"] is False and v["tabs_expand_on_hover"] is False
    print("OK")
''')


def test_the_scan_tab_goes_away_and_the_rail_stays_icons_only_in_the_real_window():
    out = subprocess.run([sys.executable, "-c", _SCRIPT], env=dict(os.environ, PYTHONPATH=SRC), capture_output=True, text=True, timeout=240)
    assert "OK" in out.stdout, out.stdout[-1200:] + out.stderr[-2000:]
