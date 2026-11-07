"""The Navigator: the corner map of the picture while it is zoomed past the window (desktop/view/navigator.py), after NegPy's."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from photoeditor.desktop.view.image_view import ImageView
from photoeditor.desktop.view.navigator import ImageNavigator, map_size, partly_hidden, visible_part

_APP = None


def _app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _view(width=900, height=600):
    _app()
    view = ImageView()
    view.resize(width, height)
    view.show()
    QApplication.processEvents()
    yy, xx = np.mgrid[0:1200, 0:1800]
    pixels = np.dstack([xx * 255 // 1800, yy * 255 // 1200, np.full_like(xx, 90)]).astype(np.uint8)
    view.set_image(pixels)
    QApplication.processEvents()
    return view


def test_visible_part_is_the_fraction_of_the_frame_on_screen():
    frame = QRectF(-100, -50, 400, 200)
    seen = visible_part(frame, QRectF(0, 0, 200, 100))
    assert (seen.x(), seen.y(), seen.width(), seen.height()) == (0.25, 0.25, 0.5, 0.5)
    assert visible_part(QRectF(), QRectF(0, 0, 10, 10)).isEmpty()
    assert visible_part(QRectF(500, 500, 10, 10), QRectF(0, 0, 10, 10)).isEmpty()


def test_it_is_only_wanted_when_part_of_the_frame_is_off_screen():
    assert not partly_hidden(QRectF(0, 0, 1, 1))
    assert not partly_hidden(QRectF())
    assert partly_hidden(QRectF(0.2, 0, 0.6, 1))
    assert partly_hidden(QRectF(0, 0.3, 1, 0.5))


def test_map_keeps_the_long_edge_and_the_shape():
    wide, tall = map_size(2.0), map_size(0.5)
    assert (wide.width(), wide.height()) == (160, 80)
    assert (tall.width(), tall.height()) == (80, 160)


def test_hidden_at_fit_and_shown_once_zoomed_in():
    view = _view()
    assert not view.navigator.isVisible()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    assert view.navigator.isVisible()
    view.reset_zoom()
    QApplication.processEvents()
    assert not view.navigator.isVisible()
    view.close()


def test_the_zoom_is_written_under_the_map():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    assert view.navigator._caption == "100%"
    view.close()


def test_a_press_on_the_map_centers_the_view_there():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    nav = view.navigator
    rect = nav.map_rect()
    # the middle of the map's left edge, a quarter of the way down
    QTest.mouseClick(nav, Qt.MouseButton.LeftButton, pos=QPointF(rect.x() + 1, rect.y() + rect.height() * 0.25).toPoint())
    QApplication.processEvents()
    seen = visible_part(QRectF(view._label.geometry()), QRectF(view._scroll.viewport().rect()))
    assert seen.x() < 0.02                                 # as far left as it goes
    assert abs((seen.y() + seen.height() / 2) - 0.25) < 0.03
    view.close()


def test_the_outline_follows_the_scroll_bars():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    before = QRectF(view.navigator._visible)
    view._scroll.horizontalScrollBar().setValue(view._scroll.horizontalScrollBar().maximum())
    QApplication.processEvents()
    assert view.navigator._visible.x() > before.x()
    assert abs(view.navigator._visible.right() - 1.0) < 0.01
    view.close()


def test_the_wheel_over_the_map_still_zooms():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    zoomed = []
    view.zoom_changed.connect(zoomed.append)
    view.navigator.wheeled.emit(120)
    assert zoomed and zoomed[-1] > 100
    view.close()


def test_it_goes_when_the_picture_is_cleared():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    view.clear()
    assert not view.navigator.isVisible()
    view.close()


def test_the_map_sits_clear_of_the_scroll_bars_and_inside_the_view():
    view = _view()
    view.set_zoom_percent(100)
    QApplication.processEvents()
    nav = view.navigator
    assert nav.geometry().right() < view.width() - view._scroll.verticalScrollBar().width()
    assert nav.geometry().bottom() < view.height() - view._scroll.horizontalScrollBar().height()
    view.close()


def test_the_navigator_paints_without_a_picture():
    _app()
    nav = ImageNavigator()
    nav.resize(nav.sizeHint())
    nav.set_view(None, 1.5, QRectF(0.1, 0.1, 0.5, 0.5))
    nav.set_caption("250%")
    assert not nav.grab().isNull()
