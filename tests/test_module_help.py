"""The (?) of a module as sections (features/modulehelp, desktop/view/module_help_dialog.py): so far only Retouch has one."""
import numpy as np

from photoeditor.features.modulehelp import logic as H


def test_retouchs_help_has_a_short_top_and_an_advanced_part():
    doc = H.for_title("Retouch")
    assert doc is not None and doc.name == "Retouch" and H.for_title("Exposure") is None, "the other modules keep their block of text"
    assert doc.summary and len(doc.summary) < 220, "the short description stays short"
    assert 2 <= len(doc.when) <= 5 and 2 <= len(doc.why) <= 4, "a few real situations, a few reasons"
    assert all(len(t) < 200 for t in doc.when + doc.why), "each line is short"
    assert any("pimple" in t.lower() or "dust" in t.lower() for t in doc.when), "with real examples"
    titles = [b.title for b in doc.advanced]
    assert "The four tools" in titles and "Heal" in titles and any(b.graph == "wavelet_bands" for b in doc.advanced)


def test_the_layers_always_add_up_to_the_whole_picture():
    freq = np.geomspace(0.002, 0.5, 200)
    bands = H.wavelet_bands(freq, 6)
    assert len(bands) == 7, "6 detail layers and the residual"
    assert np.allclose(sum(bands), 1.0), "nothing is lost: the layers and the residual give the picture back at every size of pattern"
    assert all(b.min() > -1e-9 for b in bands), "no layer holds a negative share"
    peak = [freq[int(np.argmax(b))] for b in bands[:5]]
    assert peak == sorted(peak, reverse=True), "layer 1 is the finest, each next one holds coarser patterns"
    assert bands[0][-1] > 0.99 and bands[-1][0] > 0.9, "the finest pattern is all in layer 1, the broadest (a 500 px pattern, with 6 scales) nearly all in the residual"
    assert np.allclose(H.hat_response(np.array([0.0]), 3), 1.0) and np.allclose(H.hat_response(np.array([0.5]), 0), 0.0), "the hat passes a flat area and stops the finest pattern"


def test_the_dialog_shows_the_sections_and_folds_the_advanced_part_away():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from photoeditor.desktop.view import module_help_dialog as D
    from photoeditor.desktop.view.retouch_panel import RetouchPanel

    dlg = D.ModuleHelpDialog(H.RETOUCH)
    dlg.show()
    app.processEvents()
    assert dlg.windowTitle() == "Retouch - help" and dlg.name_label.text() == "Retouch"
    assert "Paints out" in dlg.summary_label.text()
    assert dlg.sections["when"].text().count("<li") == len(H.RETOUCH.when) and dlg.sections["why"].text().count("<li") == len(H.RETOUCH.why)
    assert not dlg.advanced.isVisible(), "the advanced part starts folded"
    dlg.advanced_button.click()
    app.processEvents()
    assert dlg.advanced.isVisible() and dlg.graphs and dlg.graphs[0].isVisible(), "and opens with its graph"
    img = dlg.grab().toImage()
    assert not img.isNull() and img.width() > 100
    periods, curves = dlg.graphs[0].curves()
    assert len(curves) == 7 and len(periods) == len(curves[0])
    pieces = D.paragraphs("First line\ncontinues.\n\n- one\n  more of one\n- two\n\n    a = b\n    c = d")
    assert pieces == [("prose", ["First line continues."]), ("bullets", ["one more of one", "two"]), ("equation", ["a = b", "c = d"])]
    panel = RetouchPanel()
    assert panel._help_doc is H.RETOUCH, "the panel's (?) opens it"
    dlg.close()
