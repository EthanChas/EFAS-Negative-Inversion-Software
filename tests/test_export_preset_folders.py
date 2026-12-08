"""Export > Folder per preset: each preset's files go in a folder named after it in capitals, inside the date folder (23-11-2026/SOCIAL)."""
import os
from datetime import datetime

from photoeditor.features.export import logic as X


def _src(tmp_path):
    src = tmp_path / "shoot" / "a.png"
    src.parent.mkdir()
    src.write_bytes(b"x")
    return str(src), datetime.fromtimestamp(os.path.getmtime(src)).strftime("%d-%m-%Y")


def test_the_preset_folder_is_under_the_date_folder_in_capitals(tmp_path):
    src, day = _src(tmp_path)
    out = str(tmp_path / "out")
    opts = X.ExportOptions(folder=out, date_folders=True, preset_folders=True)
    assert X.resolve_directory(src, opts, "Social") == os.path.join(out, day, "SOCIAL")
    assert X.resolve_directory(src, opts, "print") == os.path.join(out, day, "PRINT")
    path = X.resolve_output_path(src, 1, (10, 10), opts, "Regular")
    assert os.path.dirname(path) == os.path.join(out, day, "REGULAR")


def test_without_the_date_folders_the_preset_folder_is_straight_in_the_destination(tmp_path):
    src, _day = _src(tmp_path)
    out = str(tmp_path / "out")
    assert X.resolve_directory(src, X.ExportOptions(folder=out, preset_folders=True), "Social") == os.path.join(out, "SOCIAL")
    beside = X.ExportOptions(dest_mode="beside", subfolder="Export", preset_folders=True, date_folders=True)
    assert os.path.relpath(X.resolve_directory(src, beside, "Social"), os.path.dirname(src)).split(os.sep)[0] == "Export"


def test_off_gives_no_preset_folder_and_a_name_with_bad_characters_stays_a_folder_name(tmp_path):
    src, day = _src(tmp_path)
    out = str(tmp_path / "out")
    assert X.resolve_directory(src, X.ExportOptions(folder=out, date_folders=True), "Social") == os.path.join(out, day)
    on = X.ExportOptions(folder=out, preset_folders=True)
    assert X.resolve_directory(src, on, "Web: small/1") == os.path.join(out, "WEB_ SMALL_1")
    assert X.resolve_directory(src, on, None) == out, "no preset (the CLI's single export, say): no folder"
    assert X.resolve_directory(src, on, "  ") == os.path.join(out, "PRESET") and X.preset_folder_name("") == "PRESET"


def test_the_panel_checkbox_is_in_the_settings_every_preset_shares():
    assert "preset_folders" in X.GLOBAL_FIELDS
