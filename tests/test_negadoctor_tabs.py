"""The negadoctor controls sit in darktable's three tabs; black and white film shows one D min and the film's dynamic range (D max) in stops."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_negadoctor_has_darktables_three_tabs_and_bw_film_has_one_dmin():
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from photoeditor.desktop.view.negative_tool_panel import NegativeToolPanel

    panel = NegativeToolPanel()
    panel.show()
    panel._conversion.setCurrentIndex(panel._conversion.findData("darktable"))
    app.processEvents()
    tabs = panel._dt_tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["film properties", "corrections", "print properties"]
    film, corrections, prints = (tabs.widget(i) for i in range(3))
    rows = panel._dt_rows
    for key in ("dt_dmin_0", "dt_dmin_1", "dt_dmin_2", "dt_dmax", "dt_offset"):
        assert rows[key].parent() is film or film.isAncestorOf(rows[key]), key
    for key in ("dt_wb_low_0", "dt_wb_high_2"):
        assert corrections.isAncestorOf(rows[key]), key
    for key in ("dt_black", "dt_gamma", "dt_soft_clip", "dt_exposure_ev"):
        assert prints.isAncestorOf(rows[key]), key
    assert rows["dt_dmin_0"].label_text == "D min red" and rows["dt_dmax"].label_text == "D max"
    panel._dt_film.setCurrentIndex(panel._dt_film.findData("bw"))
    app.processEvents()
    assert rows["dt_dmin_0"].label_text == "D min" and not rows["dt_dmin_1"].isVisibleTo(film) and not rows["dt_dmin_2"].isVisibleTo(film)
    rows["dt_dmax"].set_value(3.01)
    panel._dt_show_range()
    assert "black and white film" in panel._dt_range.text() and "10.0 stops" in panel._dt_range.text(), panel._dt_range.text()
    panel._dt_film.setCurrentIndex(panel._dt_film.findData("color"))
    assert rows["dt_dmin_0"].label_text == "D min red"
