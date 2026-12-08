"""The first-run window and the themes it offers: NegPy and Lightroom come with the program (assets/themes) and the window puts one in force."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.settings import logic as S  # noqa: E402
from photoeditor.theme import elements, themes  # noqa: E402


def test_negpy_and_lightroom_come_with_the_program_and_are_offered_with_the_built_in_ones():
    ids = [spec.id for spec in themes.bundled_specs()]
    assert "bundled:negpy" in ids and "bundled:lightroom" in ids, ids
    assert {"bundled:negpy", "bundled:lightroom"} <= {spec.id for spec in themes.all_specs()}
    spec = themes.find("bundled:lightroom")
    assert spec is not None and spec.name == "Lightroom" and spec.builtin and spec.path.endswith("theme.css")
    assert themes.find("bundled:nothing") is None
    assert themes.remove_user_theme("bundled:lightroom") is False, "a theme that comes with the program cannot be removed"


def test_lightroom_is_arranged_like_lightroom():
    extras = dict(themes.find("bundled:lightroom").extras)
    assert extras["layout_modules"] == "stacked" and extras["layout_view_names"] == "lightroom"
    assert extras["module_arrow_side"] == "right" and extras["module_icons"] == "off" and extras["layout_filmstrip"] == "bottom"
    # Presets, Snapshots and History lead the left column; the single column starts with Convert
    left, tabs = extras["layout_left_panels"].split(","), extras["layout_tool_tabs"].split(",")
    assert left[:3] == ["presets", "snapshots", "history"], left
    assert tabs[0] == "negative", tabs
    assert set(left) == set(elements.LEFT_PANELS), "no panel is lost: the ones Lightroom keeps elsewhere follow its own"


def test_negpy_keeps_the_rail_of_tabs():
    extras = dict(themes.find("bundled:negpy").extras)
    assert extras.get("layout_modules", "tabs") == "tabs" and extras.get("layout_view_names", "efas") == "efas"


def test_the_first_run_window_is_asked_once(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    assert S.get("welcome_done") is False
    S.save({"welcome_done": True})
    assert S.get("welcome_done") is True
    S.save({"welcome_done": "yes"})
    assert S.get("welcome_done") is False, "only a true or false is kept: anything else is the default"


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.theme import runtime
    runtime.apply(app)
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.desktop.view.welcome_dialog import WelcomeDialog, run_welcome
    win = aw.AppWindow(); win.resize(1500, 950); win.show()
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(1.5)
    layout = win._theme_layout

    # --- the dialog: Next waits for a choice, Skip is always there
    d = WelcomeDialog(win); d.show(); pump(0.2)
    assert not d._next.isEnabled() and d._skip.isEnabled()
    d._radios["lightroom"].setChecked(True); pump(0.1)
    assert d._next.isEnabled()
    d._next.click(); pump(0.1)
    assert d.choice == "lightroom", d.choice
    d2 = WelcomeDialog(win); d2.show(); d2._radios["negpy"].setChecked(True); d2._skip.click(); pump(0.1)
    assert d2.choice is None, "Skip chooses nothing"
    assert [r for r in WelcomeDialog(win)._radios] == ["lightroom", "negpy", "other"]

    # --- before anything: the default look, the rail, EFAS's names
    assert not layout.stacked and win._tool_rail.isVisible() and S.get("theme") == "modern" and S.get("welcome_done") is False
    assert [b.text() for b in win._view_buttons.values()] == ["Slideshow", "Maps", "Classroom", "Workbench", "Editor"]

    # --- Lightroom: stacked column, no rail, Library and Develop, the arrow at the right, the theme remembered
    assert run_welcome(win, ask=lambda w: "lightroom") == "lightroom"; pump(1.0)
    assert layout.stacked and not win._tool_rail.isVisible()
    assert S.get("theme") == "bundled:lightroom" and S.get("welcome_done") is True
    assert win._view_buttons["lighttable"].text() == "Library" and win._view_buttons["editor"].text() == "Develop" and win._view_buttons["maps"].text() == "Map"
    row = win._view_row
    order = [row.itemAt(i).widget().text() for i in range(row.count()) if row.itemAt(i).widget() in win._view_buttons.values()]     # (the view buttons: not the warning icon that sits before them)
    assert order[:2] == ["Library", "Develop"], order
    panels = win._tool_tab_panels()
    assert all(p._is_open for p in panels.values()), "every tab is open in the single column"
    column = [row2.widget() for row2 in (layout.rail_row.itemAt(i) for i in range(layout.rail_row.count())) if row2.widget() is not None and row2.widget() in panels.values()]
    assert column[0] is panels["negative"], "Convert comes first"
    tone = win._all_module_panels()["exposure"]
    header = tone._header
    assert header._row.indexOf(header.arrow_button) == header._row.count() - 1, "the arrow is at the right end of the title bar"
    assert header._icon_label.isHidden(), "Lightroom's panel names have no picture"
    left = [layout.left_column.itemAt(i).widget() for i in range(layout.left_column.count()) if layout.left_column.itemAt(i).widget() is not None]
    assert left[0] is win._presets_panel and left[1] is win._snapshots_panel and left[2] is win._history_panel, "Presets, Snapshots, History"

    # --- the keys and the search still work with no rail
    win.go_to_tool_tab("color"); pump(0.3)
    assert all(p._is_open for p in panels.values()), "a tab key scrolls to the tab; it does not close the others"
    win._module_search_edit.setText("sharpen"); win._module_search.run_now(); pump(0.6)
    assert win._module_search.active() and win._search_panel._is_open and not any(p._is_open for p in panels.values())
    win._module_search_edit.clear(); win._module_search.run_now(); pump(0.8)
    assert not win._search_panel._is_open and all(p._is_open for p in panels.values()), "the column is back when the search is cleared"

    # --- asked once: it is not asked again unless forced
    assert run_welcome(win, ask=lambda w: 1 / 0) is None

    # --- NegPy: the rail comes back, one tab at a time, EFAS's names
    assert run_welcome(win, force=True, ask=lambda w: "negpy") == "negpy"; pump(1.0)
    assert not layout.stacked and win._tool_rail.isVisible() and S.get("theme") == "bundled:negpy"
    assert not any(p._is_open for p in panels.values()), "tabs open one at a time again"
    assert win._view_buttons["lighttable"].text() == "Workbench" and win._view_buttons["editor"].text() == "Editor"
    win.go_to_tool_tab("color"); pump(0.6)
    assert panels["color"]._is_open and not panels["exposure"]._is_open

    # --- "None of these" and Skip keep the look as it is
    assert run_welcome(win, force=True, ask=lambda w: "other") == "other"; assert S.get("theme") == "bundled:negpy"
    assert run_welcome(win, force=True, ask=lambda w: None) is None; assert S.get("theme") == "bundled:negpy"
    win.close()
    print("OK welcome")
""")


def test_the_first_run_window_puts_lightroom_or_negpy_in_force_in_the_running_window():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0 and "OK welcome" in r.stdout, r.stdout[-1500:] + r.stderr[-3500:]
