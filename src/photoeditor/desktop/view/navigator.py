# SPDX-License-Identifier: GPL-3.0-or-later
# Adapted from NegPy (https://github.com/marcinz606/NegPy, GPL-3.0-or-later, version 0.67.0, commit 04fb7a8): negpy/desktop/view/canvas/navigator.py.
# Changes for EFAS: the colours come from EFAS's theme tokens, the map is drawn from a QPixmap (the picture the view already holds), the zoom is
# written under the map by the view, and the wheel is handed back to the view (it is a sibling of the scroll area here, not a child of the canvas).
"""The Navigator: a small map of the whole frame in a corner of the image view while it is zoomed in, with the part on screen outlined and the zoom under it.
A click or drag on the map moves the view there. It dims when left alone."""

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

from ...theme.tokens import THEME

LONG_EDGE_PX = 160
WIDTH_PX = 200            # wider than the map, so the zoom caption fits under a portrait frame too
CAPTION_H = 20
IDLE_MS = 1500
IDLE_OPACITY = 0.45
SHOWN_BELOW = 0.995       # the map is up while less than this much of the frame, either way, is on screen


def visible_part(frame: QRectF, viewport: QRectF) -> QRectF:
    """The part of `frame` (where the whole picture is, in the viewport's coordinates) that is inside `viewport`, as fractions of the frame."""
    if frame.isEmpty():
        return QRectF()
    seen = frame.intersected(viewport)
    if seen.isEmpty():
        return QRectF()
    return QRectF(
        (seen.x() - frame.x()) / frame.width(),
        (seen.y() - frame.y()) / frame.height(),
        seen.width() / frame.width(),
        seen.height() / frame.height(),
    )


def partly_hidden(visible: QRectF) -> bool:
    """Whether some of the frame is off screen (so there is something to navigate)."""
    return not visible.isEmpty() and (visible.width() < SHOWN_BELOW or visible.height() < SHOWN_BELOW)


def map_size(aspect: float) -> QSize:
    """The map's size for a frame of `aspect` (width / height), long edge fixed."""
    if aspect >= 1.0:
        return QSize(LONG_EDGE_PX, max(1, round(LONG_EDGE_PX / aspect)))
    return QSize(max(1, round(LONG_EDGE_PX * aspect)), LONG_EDGE_PX)


def _alpha(colour: str, alpha: int) -> QColor:
    c = QColor(colour)
    c.setAlpha(alpha)
    return c


class ImageNavigator(QWidget):
    """The corner map. `center_requested` carries the point of the frame (0 to 1 each way) the person pressed or dragged to."""

    center_requested = pyqtSignal(float, float)
    wheeled = pyqtSignal(int)                    # the wheel turned over the map: the view zooms, as it does anywhere else

    def __init__(self, parent=None):
        super().__init__(parent)
        self._image: QPixmap | None = None
        self._image_key: int | None = None
        self._map_size = map_size(1.5)
        self._visible = QRectF()
        self._caption = ""
        self._opacity = 1.0
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.setInterval(IDLE_MS)
        self._idle_timer.timeout.connect(self._dim)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Navigator: click or drag to move the view")
        self.hide()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(WIDTH_PX, self._map_size.height() + CAPTION_H)

    def set_view(self, picture: QPixmap | None, aspect: float, visible: QRectF) -> None:
        """The picture the map shows (scaled down once, again only when it changes), the frame's shape and the part of it on screen."""
        size = map_size(aspect)
        key = None if picture is None else picture.cacheKey()
        if size != self._map_size or key != self._image_key:
            self._map_size = size
            self._image_key = key
            self._image = (
                None if picture is None or picture.isNull()
                else picture.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        if visible != self._visible:
            self._visible = QRectF(visible)
            self.wake()
        self.update()

    def set_caption(self, text: str) -> None:
        if text != self._caption:
            self._caption = text
            self.update()

    def wake(self) -> None:
        self._opacity = 1.0
        self._idle_timer.start()
        self.update()

    def _dim(self) -> None:
        if not self.underMouse():
            self._opacity = IDLE_OPACITY
            self.update()

    def map_rect(self) -> QRectF:
        w = float(self._map_size.width())
        return QRectF(self.width() - w, 0.0, w, float(self._map_size.height()))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._opacity)
        rect = self.map_rect()
        if self._image is not None:
            painter.drawPixmap(rect, self._image, QRectF(self._image.rect()))
        else:
            painter.fillRect(rect, QColor(THEME.bg_input))

        v = QRectF(
            rect.x() + self._visible.x() * rect.width(),
            rect.y() + self._visible.y() * rect.height(),
            self._visible.width() * rect.width(),
            self._visible.height() * rect.height(),
        )
        # What the view does not show is dimmed, so the outline reads over any picture.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 130))
        painter.drawRect(QRectF(rect.left(), rect.top(), rect.width(), v.top() - rect.top()))
        painter.drawRect(QRectF(rect.left(), v.bottom(), rect.width(), rect.bottom() - v.bottom()))
        painter.drawRect(QRectF(rect.left(), v.top(), v.left() - rect.left(), v.height()))
        painter.drawRect(QRectF(v.right(), v.top(), rect.right() - v.right(), v.height()))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(THEME.border_focus, 230), 1.5))
        painter.drawRect(v)
        painter.setPen(QPen(_alpha(THEME.border_focus, 60), 1.0))
        painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

        if self._caption:
            painter.setOpacity(1.0)
            w = min(float(self.width()), painter.fontMetrics().horizontalAdvance(self._caption) + 2 * THEME.space_lg)
            cap = QRectF(self.width() - w, rect.bottom() + THEME.space_sm, w, float(CAPTION_H - THEME.space_sm))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 140))
            painter.drawRoundedRect(cap, THEME.radius_md, THEME.radius_md)
            painter.setPen(QColor(THEME.text_secondary))
            painter.drawText(cap, Qt.AlignmentFlag.AlignCenter, self._caption)

    def _request_center(self, pos: QPointF) -> None:
        rect = self.map_rect()
        nx = min(max((pos.x() - rect.x()) / rect.width(), 0.0), 1.0)
        ny = min(max((pos.y() - rect.y()) / rect.height(), 0.0), 1.0)
        self.center_requested.emit(nx, ny)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if not self.map_rect().contains(event.position()):
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.wake()
            self._request_center(event.position())
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._request_center(event.position())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802
        self.wheeled.emit(event.angleDelta().y())
        event.accept()

    def enterEvent(self, event) -> None:  # noqa: N802
        self.wake()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._idle_timer.start()
        super().leaveEvent(event)
