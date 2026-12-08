from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ...features.contrasteq import logic as ce
from ...theme.tokens import THEME
from .dt_panel import DtModulePanel

_MARGIN = 10
_NODE_RADIUS = 5.0
_MIN_GAP = 0.001          # darktable keeps neighbouring points this far apart


class EqualizerGraph(QWidget):
    """One of the module's five curves, as darktable's equalizer draws it: the six points joined by a Catmull-Rom spline, with the coarse scales on the left and the fine ones on the right. Drag a
    point up or down to change what that size of detail gets; the four inner points also slide sideways (they stay between their neighbours). Double-click puts the curve back."""

    node_moved = pyqtSignal(int, int, float, float)      # the channel (0..4), the point (0..5), its x and its y
    reset_requested = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)
        self._values: dict = dict(ce.DEFAULTS)
        self._channel = 0
        self._drag = -1
        self._hover = -1

    def set_values(self, values: dict) -> None:
        self._values = {**ce.DEFAULTS, **values}
        self.update()

    def set_channel(self, channel: int) -> None:
        self._channel = int(channel)
        self._drag = self._hover = -1
        self.update()

    # ------------------------------------------------------------ geometry
    def _frame(self) -> QRectF:
        return QRectF(_MARGIN, _MARGIN + 6, self.width() - 2 * _MARGIN, self.height() - 2 * _MARGIN - 18)

    def _point(self, k: int) -> QPointF:
        f = self._frame()
        ch = ce.CHANNELS[self._channel]
        x, y = float(self._values[ce.key_x(ch, k)]), float(self._values[ce.key_y(ch, k)])
        return QPointF(f.left() + x * f.width(), f.bottom() - y * f.height())       # coarse (x = 0) on the left, fine on the right, as darktable draws it

    def _nearest(self, pos: QPointF) -> int:
        best, dist = -1, 14.0
        for k in range(ce.BANDS):
            p = self._point(k)
            d = ((p.x() - pos.x()) ** 2 + (p.y() - pos.y()) ** 2) ** 0.5
            if d < dist:
                best, dist = k, d
        return best

    # ------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        f = self._frame()
        p.fillRect(self.rect(), QColor(THEME.bg_input))
        grid = QColor(THEME.text_muted)
        grid.setAlpha(80)
        p.setPen(QPen(grid, 1))
        for i in range(ce.BANDS):
            x = f.left() + i / (ce.BANDS - 1.0) * f.width()
            p.drawLine(QPointF(x, f.top()), QPointF(x, f.bottom()))
        boost = self._channel < 3
        for level in ((0.0, 0.5, 1.0) if boost else (0.0, 0.25, 0.5, 0.75, 1.0)):
            y = f.bottom() - level * f.height()
            line = QColor(THEME.text_muted)
            line.setAlpha(170 if (boost and level == 0.5) else 70)
            p.setPen(QPen(line, 1.4 if (boost and level == 0.5) else 1))
            p.drawLine(QPointF(f.left(), y), QPointF(f.right(), y))
        ch = ce.CHANNELS[self._channel]
        xs = [float(self._values[ce.key_x(ch, k)]) for k in range(ce.BANDS)]
        ys = [float(self._values[ce.key_y(ch, k)]) for k in range(ce.BANDS)]
        path = QPainterPath()
        steps = 120
        for i in range(steps + 1):
            t = i / steps
            y = ce.catmull_rom(xs, ys, t)
            point = QPointF(f.left() + t * f.width(), f.bottom() - y * f.height())
            path.moveTo(point) if i == 0 else path.lineTo(point)
        p.setPen(QPen(QColor(THEME.accent_hover), 2))
        p.drawPath(path)
        for k in range(ce.BANDS):
            pt = self._point(k)
            active = k in (self._drag, self._hover)
            p.setPen(QPen(QColor(THEME.text_primary), 1.5))
            p.setBrush(QColor(THEME.accent_hover) if active else QColor(THEME.bg_input))
            p.drawEllipse(pt, _NODE_RADIUS + (1.5 if active else 0.0), _NODE_RADIUS + (1.5 if active else 0.0))
        font = QFont(self.font())
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        p.setFont(font)
        p.setPen(QColor(THEME.text_secondary))
        p.drawText(QRectF(f.left(), f.bottom() + 2, f.width() / 2, 14), Qt.AlignmentFlag.AlignLeft, "coarse")
        p.drawText(QRectF(f.center().x(), f.bottom() + 2, f.width() / 2, 14), Qt.AlignmentFlag.AlignRight, "fine")
        p.drawText(QRectF(f.left() + 4, f.top() - 2, f.width() - 8, 14), Qt.AlignmentFlag.AlignHCenter, ce.LABELS[ch])
        top, bottom = {"L": ("contrasty", "smooth"), "c": ("contrasty", "smooth"), "Lt": ("smooth", "noisy"), "ct": ("smooth", "noisy")}.get(ch, ("bold", "dull"))      # darktable's own hints
        p.drawText(QRectF(f.left() + 4, f.top() + 12, f.width() - 8, 14), Qt.AlignmentFlag.AlignRight, top)
        p.drawText(QRectF(f.left() + 4, f.bottom() - 16, f.width() - 8, 14), Qt.AlignmentFlag.AlignRight, bottom)

    # ------------------------------------------------------------ the mouse
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = self._nearest(event.position())
            self._move(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._drag >= 0:
            self._move(event.position())
        else:
            hover = self._nearest(event.position())
            if hover != self._hover:
                self._hover = hover
                self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag = -1
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        self.reset_requested.emit(self._channel)

    def leaveEvent(self, event) -> None:
        self._hover = -1
        self.update()

    def _move(self, pos: QPointF) -> None:
        k = self._drag
        if k < 0:
            return
        f = self._frame()
        ch = ce.CHANNELS[self._channel]
        y = min(max((f.bottom() - pos.y()) / f.height(), 0.0), 1.0)
        x = float(self._values[ce.key_x(ch, k)])
        if 0 < k < ce.BANDS - 1:                      # only the inner points slide sideways, between their neighbours
            mx = min(max((pos.x() - f.left()) / f.width(), 0.0), 1.0)
            lo = float(self._values[ce.key_x(ch, k - 1)]) + _MIN_GAP
            hi = float(self._values[ce.key_x(ch, k + 1)]) - _MIN_GAP
            x = min(hi, max(lo, mx))
        self.node_moved.emit(self._channel, k, x, y)


class ContrastEqualizerPanel(DtModulePanel):
    """Contrast Equalizer, under Detail: darktable's module (features/contrasteq/logic.py): a curve for each of five things - how much each size of detail is boosted in luma and in chroma,
    how sharply edges are told apart, and the noise thresholds of luma and chroma - read at the size of each scale of the picture's wavelet, from the finest on the right to the coarsest on the left."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(
            "Contrast Equalizer",
            (
                "darktable's contrast equalizer: the picture is cut into bands of detail, from the coarsest (left) to the finest (right), and each band is given back multiplied by what its curve says. "
                "luma: a curve above the middle line boosts the contrast of that size of detail, below it softens it. chroma: the same for colour. edges: how strongly an edge is kept apart from its "
                "surroundings when the bands are made (the higher, the more the filter avoids edges). The two threshold curves are noise: detail smaller than the curve is dropped. With every boost "
                "curve at the middle line and the thresholds at the bottom the module does nothing. Drag a point to change a curve (the inner points slide sideways too); double-click to put the curve "
                "back. The presets are darktable's, except the ones for denoising. mix scales how far every point is from where it started."
            ),
            ce.DEFAULTS,
            parent,
        )
        body = self.body()
        body.setSpacing(THEME.space_sm)
        holder = QWidget()                              # the 60 numbers of the curves: held by sliders no one sees, so they travel, save and reset like every other module's
        holder_layout = QVBoxLayout(holder)
        for key in ce.KEYS:
            if key != "ce_mix":
                self.add_slider(holder_layout, key, key, "", (0.0, 1.0), decimals=4)
        body.addWidget(holder)
        holder.hide()
        line = QHBoxLayout()
        label = QLabel("curve")
        label.setFixedWidth(56)
        line.addWidget(label)
        self._channel = QComboBox()
        for i, ch in enumerate(ce.CHANNELS):
            self._channel.addItem({"L": "luma", "c": "chroma", "s": "edges", "Lt": "luma noise", "ct": "chroma noise"}[ch], i)
        self._channel.setToolTip("Which curve the graph shows and edits: the boost of luma and of chroma, the edge sharpness, and the two noise thresholds.")
        line.addWidget(self._channel, 1)
        body.addLayout(line)
        self._graph = EqualizerGraph()
        body.addWidget(self._graph)
        self._channel.currentIndexChanged.connect(lambda _i: self._graph.set_channel(self._channel.currentData()))
        self._graph.node_moved.connect(self._move_node)
        self._graph.reset_requested.connect(self._reset_curve)
        self.add_slider(body, "ce_mix", "mix", "How far every point is pushed from where it started: above 1 exaggerates the curves, below 1 flattens them toward the middle, a negative number inverts them.", (-2.0, 2.0), decimals=2)

    def values_set(self) -> None:
        self._graph.set_values(self.values())

    def _move_node(self, channel: int, node: int, x: float, y: float) -> None:
        ch = ce.CHANNELS[channel]
        for key, value in ((ce.key_x(ch, node), x), (ce.key_y(ch, node), y)):
            row = self._rows[key]
            row.blockSignals(True)
            row.set_value(value)
            row.blockSignals(False)
        self._on_value_changed()

    def _reset_curve(self, channel: int) -> None:
        ch = ce.CHANNELS[channel]
        for k in range(ce.BANDS):
            for key in (ce.key_x(ch, k), ce.key_y(ch, k)):
                row = self._rows[key]
                row.blockSignals(True)
                row.set_value(float(self._defaults[key]))
                row.blockSignals(False)
        self._on_value_changed()
