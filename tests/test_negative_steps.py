"""The Negative module's layout: numbered, foldable steps, and sliding selectors for the film type and the conversion method."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _panel():
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from photoeditor.desktop.view.negative_tool_panel import NegativeToolPanel

    return app, NegativeToolPanel()


def test_the_panel_is_numbered_steps_with_the_advanced_ones_folded_away():
    _app, p = _panel()
    titles = [s.title() for s in p._steps]
    assert sorted(titles) == sorted(["FILM", "FILM BASE", "CONVERSION", "METERING", "COLOUR TRIM", "ADVANCED"])
    numbered = [s for s in p._steps if s.title() != "ADVANCED"]
    assert [s._badge._text for s in numbered] == ["1", "2", "3", "4", "5"], "numbered in the order they stand in the panel, whatever order they were built in"
    advanced = p._step("Advanced")
    assert not advanced.is_open() and not p._step("Colour trim").is_open(), "Advanced and Colour trim start folded (Colour trim did before, too)"
    assert all(s.is_open() for s in numbered if s.title() != "COLOUR TRIM")
    assert p._advanced.isHidden() is False and not p._advanced.isVisibleTo(p), "the scientific switch is inside the folded Advanced step"
    order = [p.body().itemAt(i).widget() for i in range(p.body().count())]
    assert order[-1] is advanced, "Advanced is last in the column"


def test_folding_a_step_hides_its_controls_and_keeps_their_values():
    _app, p = _panel()
    metering = p._collect()
    step = p._step("Metering")
    step.set_open(False)
    assert not p._margin.isVisibleTo(p) and p._collect() == metering
    step.set_open(True)
    assert p._margin.isVisibleTo(p)


def test_the_steps_the_person_folded_are_restored_and_remembered():
    _app, p = _panel()
    saved = []
    p.restore_folds({"negative/metering": True, "negative/advanced": False}, lambda key, closed: saved.append((key, closed)))
    assert not p._step("Metering").is_open() and p._step("Advanced").is_open(), "the saved state wins over the defaults"
    assert saved == [], "putting them back is not a change to remember"
    p._step("Film").set_open(False)
    assert saved == [("negative/film", True)]


def test_film_type_and_conversion_are_sliders_that_answer_like_the_dropdowns_they_replaced():
    from photoeditor.desktop.view.segmented import SegmentedControl

    _app, p = _panel()
    assert isinstance(p._type_combo, SegmentedControl) and isinstance(p._conversion, SegmentedControl)
    assert [p._type_combo.itemData(i) for i in range(p._type_combo.count())] == ["auto", "c41", "bw", "e6"]
    assert p._type_combo.itemText(1) == "Color negative (C41)", "the segment says Colour; the item's text is the full name"
    got = []
    p.film_type_changed.connect(got.append)
    p._type_combo.setCurrentIndex(p._type_combo.findData("bw"))
    assert got == ["bw"] and p._step("Film")._summary.text() == "Black & white negative"
    p.set_film_type("e6")
    assert got == ["bw"], "set_film_type syncs without emitting"


def test_choosing_a_conversion_changes_the_description_and_the_header_summary():
    _app, p = _panel()
    assert "NegPy Conversion" in p._conv_info.text()
    p._conversion.setCurrentIndex(p._conversion.findData("noritsu"))
    assert "Noritsu look" in p._conv_info.text() and "minilab" in p._conv_info.text()
    assert p._step("Conversion")._summary.text() == "Noritsu look"
    assert p._collect().engine == "noritsu"


def test_the_film_base_step_says_whether_the_base_was_sampled():
    _app, p = _panel()
    assert p._step("Film base")._summary.text() == "Estimated"
    p.set_film_base((200, 120, 60))
    assert p._step("Film base")._summary.text() == "Sampled"
    p.set_film_base(None)
    assert p._step("Film base")._summary.text() == "Estimated"


def test_a_segmented_control_can_show_a_short_word_and_answer_with_the_long_name():
    from PyQt6.QtWidgets import QApplication
    from photoeditor.desktop.view.segmented import SegmentedControl

    QApplication.instance() or QApplication([])
    s = SegmentedControl(padding=3)
    s.addItem("0.56", "negpy056", full="NegPy 0.56 (old)")
    s.addItem("Plain", "plain")
    assert [s.itemText(0), s.itemText(1)] == ["NegPy 0.56 (old)", "Plain"] and s._buttons[0].text() == "0.56"
