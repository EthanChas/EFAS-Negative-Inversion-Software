"""The Favorites tab: the modules (and plugin modules) a person stars, gathered in their own order (features/quicktab/logic.py, desktop/view/quick_tab.py)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

from photoeditor.features.quicktab import logic as Q  # noqa: E402
from photoeditor.features.settings import logic as S  # noqa: E402


def test_the_list_is_cleaned_to_strings_each_once_in_order():
    assert Q.clean(["exposure", "", 7, "contrast", "exposure", None, "tonecurve"]) == ["exposure", "contrast", "tonecurve"]
    assert Q.clean("exposure") == [] and Q.clean(None) == []
    assert len(Q.clean([f"m{i}" for i in range(500)])) == Q.MAX_ITEMS


def test_a_starred_module_goes_to_the_end_and_a_second_star_does_not_double_it():
    keys = Q.add(["exposure"], "contrast")
    assert keys == ["exposure", "contrast"] and Q.add(keys, "exposure") == keys
    assert Q.remove(keys, "exposure") == ["contrast"] and Q.remove(keys, "nothing") == keys


def test_a_module_moves_past_the_next_one_the_person_sees():
    keys = ["a", "b", "c", "d"]
    assert Q.move(keys, "b", -1) == ["b", "a", "c", "d"]
    assert Q.move(keys, "b", 1) == ["a", "c", "b", "d"]
    assert Q.move(keys, "a", -1) == keys and Q.move(keys, "d", 1) == keys          # (the ends stay put)
    assert Q.move(keys, "zzz", 1) == keys
    # "b" is a plugin that is switched off: it is stepped over, and keeps its place in the list
    assert Q.move(keys, "a", 1, shown=["a", "c", "d"]) == ["b", "c", "a", "d"]
    assert Q.to_top(keys, "c") == ["c", "a", "b", "d"] and Q.to_top(keys, "x") == keys


def test_only_the_modules_that_are_there_are_arranged():
    assert Q.arrange(["b", "x", "a"], {"a": 1, "b": 2}) == [2, 1]


def test_plugin_modules_have_their_own_keys():
    key = Q.plugin_key("demo", "Demo tool")
    assert key == "plugin:demo:Demo tool" and Q.is_plugin_key(key) and not Q.is_plugin_key("exposure")


def test_the_list_is_kept_in_the_settings_and_cleaned_on_the_way_in(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    assert S.get("quick_modules") == []
    S.save({"quick_modules": ["exposure", "contrast", "exposure", 3]})
    assert S.get("quick_modules") == ["exposure", "contrast"]


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    from PyQt6.QtWidgets import QApplication
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    win = aw.AppWindow(); win.resize(1500, 950); win.show()
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(1.5)
    panels = win._all_module_panels()
    quick = win._quick

    # --- the tab is under Enabled modules, and starts empty
    assert list(win._tool_rail._buttons)[:3] == ["active", "quick", "scan"], list(win._tool_rail._buttons)
    assert win._tab_actions["quick"].shortcut().toString() == "Ctrl+Shift+Q", win._tab_actions["quick"].shortcut().toString()
    win.go_to_tool_tab("quick"); pump(0.6)
    assert win._quick_tab_open and win._search_panel._is_open and win._module_search.result_titles() == []
    assert win._module_search_status.text().startswith("Your Favorites tab is empty"), win._module_search_status.text()
    win.go_to_tool_tab("exposure"); pump(0.4)
    assert not win._quick_tab_open and not win._tool_rail._buttons["quick"].isChecked()

    # --- every module has a star; pressing it adds the module, again takes it off
    for key in ("exposure", "contrast", "colormixer", "denoise"):
        assert not panels[key].quick_button.isHidden(), key
    panels["exposure"].quick_button.click(); panels["contrast"].quick_button.click(); panels["colormixer"].quick_button.click(); pump(0.2)
    assert quick.keys == ["exposure", "contrast", "colormixer"], quick.keys
    assert S.get("quick_modules") == ["exposure", "contrast", "colormixer"], "kept in the settings"
    assert panels["exposure"].quick_button._on and not panels["denoise"].quick_button._on
    panels["colormixer"].quick_button.click(); pump(0.1)
    assert quick.keys == ["exposure", "contrast"] and not panels["colormixer"].quick_button._on

    # --- the tab gathers them from their own tabs, in the person's order, and puts the arrows on
    exposure_tab = win._wb_tools_panel
    win.go_to_tool_tab("quick"); pump(0.6)
    assert win._module_search.result_titles() == [panels["exposure"]._title, panels["contrast"]._title], win._module_search.result_titles()
    assert win._module_search_status.text() == "2 modules", win._module_search_status.text()
    assert win._search_panel.isAncestorOf(panels["exposure"]) and not exposure_tab.isAncestorOf(panels["exposure"])
    assert not panels["exposure"].quick_up_button.isHidden() and not panels["exposure"].quick_down_button.isHidden()
    assert panels["denoise"].quick_up_button.isHidden(), "only the modules on the tab have arrows"

    # --- the arrows (and the right-click menu) move a module
    panels["exposure"].quick_down_button.click(); pump(0.3)
    assert win._module_search.result_titles() == [panels["contrast"]._title, panels["exposure"]._title], win._module_search.result_titles()
    assert quick.keys == ["contrast", "exposure"] and S.get("quick_modules") == ["contrast", "exposure"]
    labels = [label for label, _f in panels["exposure"]._header.context_actions()]
    assert labels[0] == "Remove from the Favorites tab" and "Move up in the Favorites tab" in labels and "Move down in the Favorites tab" not in labels, labels
    dict(panels["exposure"]._header.context_actions())["Move to the top of the Favorites tab"](); pump(0.3)
    assert quick.keys == ["exposure", "contrast"] and win._module_search.result_titles()[0] == panels["exposure"]._title
    # a module that is not on the tab is offered the star's job in its menu
    assert [l for l, _f in panels["denoise"]._header.context_actions()] == ["Add to the Favorites tab"]

    # --- taking one off, in the tab, sends it back to its own tab
    panels["contrast"].quick_button.click(); pump(0.3)
    assert win._module_search.result_titles() == [panels["exposure"]._title] and quick.keys == ["exposure"]
    assert win._tool_tab_panels()["exposure"].isAncestorOf(panels["contrast"]), "back in the Tone tab"
    # and emptying it says so
    panels["exposure"].quick_button.click(); pump(0.3)
    assert win._module_search.result_titles() == [] and win._module_search_status.text().startswith("Your Favorites tab is empty")
    panels["exposure"].quick_button.click(); pump(0.3)

    # --- another tab: the modules go home, the arrows go, and the rail button pops up
    win.go_to_tool_tab("color"); pump(0.5)
    assert not win._module_search.active() and not win._quick_tab_open and not win._tool_rail._buttons["quick"].isChecked()
    assert exposure_tab.isAncestorOf(panels["exposure"]) and panels["exposure"].quick_up_button.isHidden()
    assert panels["exposure"].quick_button._on, "still starred"

    # --- the Enabled tab and the Favorites tab take turns
    win.go_to_tool_tab("quick"); pump(0.4)
    win.go_to_tool_tab("active"); pump(0.5)
    assert win._active_tab_open and not win._quick_tab_open and not win._tool_rail._buttons["quick"].isChecked()
    win.go_to_tool_tab("quick"); pump(0.5)
    assert win._quick_tab_open and not win._active_tab_open and not win._tool_rail._buttons["active"].isChecked()
    # typing in the search box puts the Favorites list away
    win._module_search_edit.setText("sharpen"); pump(0.2)
    assert not win._quick_tab_open
    win._module_search_edit.clear(); win._module_search.run_now(); pump(0.4)

    # --- a plugin's module can be starred like any other, and its place is kept when the plugin is switched off
    view = win._plugin_host.add_module("demo", "Demo plugin", "Demo tool", "exposure", True); pump(0.3)
    pk = "plugin:demo:Demo tool"
    assert view.panel.quick_key == pk and pk in quick._panels and not view.panel.quick_button.isHidden()
    view.panel.quick_button.click(); pump(0.2)
    assert quick.keys == ["exposure", pk]
    win.go_to_tool_tab("quick"); pump(0.5)
    assert win._module_search.result_titles() == [panels["exposure"]._title, "Demo tool"], win._module_search.result_titles()
    view.remove(); pump(0.5)                       # (the plugin is switched off while the Favorites tab is showing)
    assert not win._module_search.active() and quick.keys == ["exposure", pk], quick.keys
    assert panels["exposure"].quick_up_button.isHidden() and exposure_tab.isAncestorOf(panels["exposure"])
    view2 = win._plugin_host.add_module("demo", "Demo plugin", "Demo tool", "exposure", True); pump(0.3)   # (and back on)
    win.go_to_tool_tab("quick"); pump(0.5)
    assert win._module_search.result_titles() == [panels["exposure"]._title, "Demo tool"], "it comes back in its place"
    win.go_to_tool_tab("color"); pump(0.3)

    # --- the list is there the next time
    from photoeditor.desktop.view.quick_tab import QuickTab
    again = QuickTab(win._module_search, lambda: False, win._quick_key_of)
    assert again.keys == ["exposure", pk], again.keys
    win.close()
    print("OK quick tab")
""")


def test_the_quick_tab_gathers_the_starred_modules_in_the_persons_order():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "OK quick tab" in r.stdout, r.stdout[-1500:] + r.stderr[-3500:]
