"""The mini histogram: the White Balance panel's histogram in a small form that stays in the panel. With the little histogram icon beside the panel's "?" on, shutting the panel shrinks the
graph (with an animation, PanelMorph) into a strip under the panel's title, and opening the panel grows it back. It follows the big histogram's Color / Exposure mode and Log setting,
and lets the mouse through."""

import math

import numpy as np
from PyQt6.QtCore import QEasingCurve, QObject, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRect, QRectF, QEvent, Qt, pyqtProperty
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from ...theme.tokens import THEME

WIDTH_PX = 200
HEIGHT_PX = 86
PAD = 7
BINS = 64            # the graph is drawn from 64 groups of levels: at this size every one of the 256 levels would only be noise
SMOOTH_SIGMA = 1.0   # (in groups) how far each group is blurred into its neighbours, so the curve has no comb or stairs in it


def _alpha(colour: str, alpha: int) -> QColor:
    c = QColor(colour)
    c.setAlpha(alpha)
    return c


def reduce_bins(counts, bins: int = BINS) -> np.ndarray:
    """The 256 counts of a histogram added up into `bins` groups of levels."""
    a = np.asarray(counts, dtype=np.float64)
    if a.size == 0:
        return np.zeros(bins)
    return a[: a.size // bins * bins].reshape(bins, -1).sum(axis=1)


def smooth(values, sigma: float = SMOOTH_SIGMA) -> np.ndarray:
    """The groups blurred with a gaussian, the edges mirrored (so nothing is lost off the ends): a curve instead of steps. Heights only: it does not change where the peaks are."""
    a = np.asarray(values, dtype=np.float64)
    if a.size < 3 or sigma <= 0:
        return a
    radius = max(1, int(math.ceil(3 * sigma)))
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.pad(a, radius, mode="reflect") if a.size > radius else np.pad(a, radius, mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def _curve_to(path: QPainterPath, points: list[tuple[float, float]], low: float, high: float) -> None:
    """Carry the path through the points as a smooth curve (a Catmull-Rom spline, as cubic Beziers, as the big histogram's smooth style does), from where the path is now to the last point.
    The curve's handles are kept between `low` and `high` (the graph's top and bottom), so a steep peak cannot swing below the baseline."""
    n = len(points)
    for i in range(n - 1):
        p0, p1, p2, p3 = points[max(0, i - 1)], points[i], points[i + 1], points[min(n - 1, i + 2)]
        y1 = min(max(p1[1] + (p2[1] - p0[1]) / 6.0, low), high)
        y2 = min(max(p2[1] - (p3[1] - p1[1]) / 6.0, low), high)
        path.cubicTo(p1[0] + (p2[0] - p0[0]) / 6.0, y1, p2[0] - (p3[0] - p1[0]) / 6.0, y2, p2[0], p2[1])


def heights(counts, log: bool = False) -> np.ndarray:
    """The groups' heights as fractions of the tallest (0 to 1), on a log scale when asked."""
    g = reduce_bins(counts)
    if log:
        g = np.log1p(g)
    peak = float(g.max()) if g.size else 0.0
    return g / peak if peak > 0 else g


class MiniHistogram(QWidget):
    """The graph itself. It holds the picture's histogram (set_data) and draws it small."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.resize(WIDTH_PX, HEIGHT_PX)        # (not fixed: the morph from the histogram panel animates the size)
        self._opacity = 1.0
        self._rgb: dict | None = None
        self._lum: list | None = None
        self._mode = "color"
        self._log = False
        self.hide()

    def _get_opacity(self) -> float:
        return self._opacity

    def _set_opacity(self, value: float) -> None:
        self._opacity = max(0.0, min(1.0, float(value)))
        self.update()

    opacity = pyqtProperty(float, _get_opacity, _set_opacity)       # (animated while the panel turns into the graph and back)

    def set_data(self, rgb_histogram, luminance_histogram) -> None:
        self._rgb, self._lum = rgb_histogram, luminance_histogram
        self.update()

    def set_mode(self, mode: str) -> None:
        self._mode = "exposure" if mode == "exposure" else "color"
        self.update()

    def set_log(self, on: bool) -> None:
        self._log = bool(on)
        self.update()

    def has_data(self) -> bool:
        return bool(self._rgb or self._lum)

    def _series(self) -> list[tuple[str, np.ndarray]]:
        if self._mode == "exposure" and self._lum:
            g = smooth(reduce_bins(self._lum))
            g = np.log1p(g) if self._log else g
            peak = float(g.max()) if g.size else 0.0
            return [(THEME.channel_luminance, g / peak if peak > 0 else g)]
        if self._rgb:
            groups = {k: smooth(reduce_bins(self._rgb[k])) for k in ("r", "g", "b")}
            peak = max(float(g.max()) for g in groups.values()) or 1.0
            out = []
            for key, colour in (("r", THEME.channel_red), ("g", THEME.channel_green), ("b", THEME.channel_blue)):
                g = groups[key]
                g = np.log1p(g) / math.log1p(peak) if self._log else g / peak           # (the three share one scale, as the big graph's blended colour mode does)
                out.append((colour, g))
            return out
        return []

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._opacity)
        p.setPen(QPen(_alpha(THEME.text_primary, 70), 1))
        p.setBrush(_alpha(THEME.bg_app, 190))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 6, 6)
        box = QRectF(PAD, PAD, self.width() - 2 * PAD, self.height() - 2 * PAD)
        series = self._series()
        if not series:
            return
        p.setPen(QPen(_alpha(THEME.text_primary, 40), 1))
        for k in (1, 2, 3):                                    # quarter lines
            x = box.left() + box.width() * k / 4
            p.drawLine(int(x), int(box.top()), int(x), int(box.bottom()))
        blend = len(series) > 1
        if blend:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
        step = box.width() / len(series[0][1])
        p.setClipRect(box.adjusted(-1, -2, 1, 1))
        for colour, g in series:
            points = [(box.left() + (i + 0.5) * step, box.bottom() - float(v) * box.height()) for i, v in enumerate(g)]
            points = [(box.left(), points[0][1])] + points + [(box.right(), points[-1][1])]        # (out to both edges at the height of the first and last group)
            fill = QPainterPath()
            fill.moveTo(box.left(), box.bottom())
            fill.lineTo(*points[0])
            _curve_to(fill, points, box.top(), box.bottom())
            fill.lineTo(box.right(), box.bottom())
            fill.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_alpha(colour, 150 if blend else 190))
            p.drawPath(fill)
            line = QPainterPath()
            line.moveTo(*points[0])
            _curve_to(line, points, box.top(), box.bottom())
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_alpha(colour, 235), 1.2))
            p.drawPath(line)
        p.setClipping(False)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)


SLOT_H = 100        # the strip the mini graph has under the panel's title while the panel is shut
SLOT_MARGIN = 6
MINI_MAX_W = 260    # the small graph keeps a histogram's proportions (about 2.7 : 1) and is centred in the strip, instead of stretching across the whole panel


class PanelMorph(QObject):
    """Turns a panel's histogram into the mini histogram when the panel is shut, and back when it is opened: the mini graph (a child of the panel, drawn over it) grows or shrinks between the
    big graph's place and size and the strip under the panel's title, fading as it goes, while the strip opens (or closes) so the panel does not jump."""

    DURATION_MS = 380

    def __init__(self, panel, graph: QWidget, mini: MiniHistogram):
        super().__init__(panel)
        self.panel, self.graph, self.mini = panel, graph, mini
        self.slot = panel.shut_slot()
        self.shown = False                     # the panel is shut and the mini graph is its picture
        self._origin: QRect | None = None      # where the big graph was (in the panel's coordinates), for the way back
        self._group: QParallelAnimationGroup | None = None
        panel.installEventFilter(self)

    def target(self) -> QRect:
        """Where the mini graph rests: the strip under the panel's title."""
        header = self.panel.header_rect()
        height = SLOT_H - 6
        width = max(20, min(MINI_MAX_W, self.panel.width() - 2 * SLOT_MARGIN))
        return QRect((self.panel.width() - width) // 2, header.bottom() + 3, width, height)

    def animating(self) -> bool:
        return self._group is not None and self._group.state() == QParallelAnimationGroup.State.Running

    def _graph_rect(self) -> QRect | None:
        if self.graph.isVisible() and self.graph.height() > 24:
            return QRect(self.graph.mapTo(self.panel, QPoint(0, 0)), self.graph.size())
        return None

    def _stop(self) -> None:
        if self._group is not None:
            self._group.stop()
            self._group = None

    def shut(self, animate: bool = True) -> None:
        """The panel was shut: the graph shrinks into the strip under the title (without animation: it is simply there)."""
        self.shown = True
        self._stop()
        if not self.mini.has_data():
            return                                          # (nothing to draw yet: it appears when the first histogram arrives)
        origin = self._graph_rect() or self._origin
        if self._graph_rect() is not None:
            self._origin = self._graph_rect()
        target = self.target()
        if not animate or origin is None or not self.panel.isVisible():
            self.slot.setFixedHeight(SLOT_H)
            self.mini.setGeometry(target)
            self.mini.opacity = 1.0
            self.mini.show()
            self.mini.raise_()
            return
        self.mini.setGeometry(origin)
        self.mini.opacity = 0.0
        self.mini.show()
        self.mini.raise_()
        self._run(self.slot.height(), SLOT_H, origin, target, 0.0, 1.0, hide_after=False)

    def open(self, animate: bool = True) -> None:
        """The panel was opened (or the mini graph switched off): the graph grows back into the big one's place."""
        self.shown = False
        self._stop()
        visible = self.mini.isVisible()
        if not visible or not animate or not self.panel.isVisible():
            self.slot.setFixedHeight(0)
            self.mini.hide()
            return
        self._run(self.slot.height(), 0, self.mini.geometry(), self._origin or self.mini.geometry(), self.mini.opacity, 0.0, hide_after=True)

    def data_arrived(self) -> None:
        """The picture's histogram was made: if the panel is shut and the graph was waiting for it, it appears."""
        if self.shown and not self.mini.isVisible() and self.mini.has_data():
            self.shut(animate=False)

    def _run(self, slot_from: int, slot_to: int, start: QRect, end: QRect, fade_from: float, fade_to: float, hide_after: bool) -> None:
        group = QParallelAnimationGroup(self)
        for target, name, a, b in ((self.slot, b"slot_height", slot_from, slot_to), (self.mini, b"geometry", start, end), (self.mini, b"opacity", fade_from, fade_to)):
            anim = QPropertyAnimation(target, name, group)
            anim.setStartValue(a)
            anim.setEndValue(b)
            anim.setDuration(self.DURATION_MS)
            anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
            group.addAnimation(anim)
        if hide_after:
            group.finished.connect(lambda: None if self.shown else self.mini.hide())
        self._group = group
        group.start()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.panel and event.type() == QEvent.Type.Resize and self.shown and not self.animating() and self.mini.isVisible():
            self.mini.setGeometry(self.target())
        return False
