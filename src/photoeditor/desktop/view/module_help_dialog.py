"""A module's (?) as sections: the name, a short description, when it is used and why on top, and the advanced part (controls, how it works, maths, graphs) folded away until it is asked for
(features/modulehelp/logic.py holds the words and the numbers of the graphs)."""
import html

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ...features.modulehelp import logic as H
from ...theme.tokens import THEME

_BAND_COLOURS = ("#ff6b6b", "#ffa94d", "#ffd43b", "#6bdc6b", "#4dd4d4", "#6ba8ff", "#c58bff")      # scale 1 (finest) ... the residual


class WaveletGraph(QWidget):
    """How much of a pattern of each size each layer of Retouch's decomposition holds (the curves of modulehelp.wavelet_bands, on a log axis of the pattern's size in pixels)."""

    SCALES = 6
    PERIODS = (2, 4, 8, 16, 32, 64, 128, 256)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(250)
        self.setMinimumWidth(320)

    def curves(self, n: int = 240) -> tuple[np.ndarray, list[np.ndarray]]:
        periods = np.geomspace(self.PERIODS[0], self.PERIODS[-1] * 1.5, n)
        return periods, H.wavelet_bands(1.0 / periods, self.SCALES)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = QColor(THEME.text_secondary)
        p.fillRect(self.rect(), QColor(THEME.bg_input))
        left, right, top, bottom = 34.0, 10.0, 10.0, 68.0
        plot = QRectF(left, top, self.width() - left - right, self.height() - top - bottom)
        periods, bands = self.curves()
        lo, hi = np.log2(self.PERIODS[0]), np.log2(self.PERIODS[-1] * 1.5)

        def x_of(period):
            return plot.left() + (np.log2(period) - lo) / (hi - lo) * plot.width()

        def y_of(v):
            return plot.bottom() - v * plot.height()

        p.setPen(QPen(QColor(THEME.border_color), 1))
        font = QFont(self.font())
        font.setPointSize(max(6, font.pointSize() - 1))
        p.setFont(font)
        fm = QFontMetricsF(font)
        for v in (0.0, 0.5, 1.0):
            p.setPen(QPen(QColor(THEME.track), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(plot.left(), y_of(v)), QPointF(plot.right(), y_of(v)))
            p.setPen(text)
            p.drawText(QPointF(4, y_of(v) + fm.ascent() / 2 - 1), f"{v:g}")
        for period in self.PERIODS:
            x = x_of(period)
            p.setPen(QPen(QColor(THEME.track), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            p.setPen(text)
            label = str(period)
            p.drawText(QPointF(x - fm.horizontalAdvance(label) / 2, plot.bottom() + fm.height()), label)
        p.drawText(QPointF(plot.left() + 70, plot.top() + fm.ascent() + 2), "how much of a pattern each layer holds (1 = all of it)")
        p.drawText(QPointF(plot.left(), plot.bottom() + 2 * fm.height() + 2), "size of the pattern, in pixels from crest to crest (small = fine detail)")
        for i, band in enumerate(bands):
            colour = QColor(_BAND_COLOURS[min(i, len(_BAND_COLOURS) - 1)])
            p.setPen(QPen(colour, 2))
            poly = QPolygonF([QPointF(float(x_of(per)), float(y_of(v))) for per, v in zip(periods, band)])
            p.drawPolyline(poly)
        # legend
        x = plot.left() + 6
        for i in range(len(bands)):
            label = str(i + 1) if i < len(bands) - 1 else "residual"
            colour = QColor(_BAND_COLOURS[min(i, len(_BAND_COLOURS) - 1)])
            p.setPen(QPen(colour, 3))
            p.drawLine(QPointF(x, plot.bottom() + 3 * fm.height() + 6), QPointF(x + 12, plot.bottom() + 3 * fm.height() + 6))
            p.setPen(text)
            p.drawText(QPointF(x + 15, plot.bottom() + 3 * fm.height() + 6 + fm.ascent() / 2 - 1), label)
            x += 15 + fm.horizontalAdvance(label) + 12
        p.end()


GRAPHS = {"wavelet_bands": WaveletGraph}


def _label(text: str, *, role: str = "", bold: bool = False, mono: bool = False, size_extra: int = 0, colour: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    f = lab.font()
    if bold:
        f.setBold(True)
    if mono:
        f.setFamily(THEME.mono_family)
    if size_extra:
        f.setPointSize(f.pointSize() + size_extra)
    lab.setFont(f)
    if colour:
        lab.setStyleSheet(f"color: {colour};")
    return lab


def _bullets(items) -> QLabel:
    body = "".join(f"<li style='margin-bottom:4px'>{html.escape(i)}</li>" for i in items)
    return _label(f"<ul style='margin:0 0 0 14px; padding:0'>{body}</ul>")


def paragraphs(text: str) -> list[tuple[str, list[str]]]:
    """A block's text as ("prose" | "bullets" | "equation", lines) pieces: blank lines separate them, "- " starts a bullet, four spaces start an equation line."""
    out = []
    for chunk in text.split("\n\n"):
        lines = [ln for ln in chunk.split("\n") if ln.strip()]
        if not lines:
            continue
        if all(ln.startswith("    ") for ln in lines):
            out.append(("equation", [ln[4:] for ln in lines]))
        elif lines[0].startswith("- "):
            items: list[str] = []
            for ln in lines:
                if ln.startswith("- "):
                    items.append(ln[2:])
                elif items:
                    items[-1] += " " + ln.strip()
            out.append(("bullets", items))
        else:
            out.append(("prose", [" ".join(ln.strip() for ln in lines)]))
    return out


class ModuleHelpDialog(QDialog):
    """Name, short description, when it is used, why - then a button that opens the advanced part."""

    def __init__(self, doc: H.ModuleHelp, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle(f"{doc.name} - help")
        self.resize(600, 640)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)
        page = QWidget()
        scroll.setWidget(page)
        col = QVBoxLayout(page)
        col.setSpacing(THEME.space_md)
        col.setContentsMargins(THEME.space_lg, THEME.space_lg, THEME.space_xl, THEME.space_lg)      # (room on the right for the scroll bar)

        self.name_label = _label(html.escape(doc.name), bold=True, size_extra=4)
        col.addWidget(self.name_label)
        self.summary_label = _label(html.escape(doc.summary))
        col.addWidget(self.summary_label)
        self.sections: dict[str, QLabel] = {}
        for key, title, items in (("when", "When it is used", doc.when), ("why", "Why it is used", doc.why)):
            col.addWidget(_label(html.escape(title), bold=True, colour=THEME.accent_hover))
            body = _bullets(items)
            self.sections[key] = body
            col.addWidget(body)

        self.advanced_button = QPushButton("Advanced: controls, how it works, the maths  ▸")
        self.advanced_button.setCheckable(True)
        self.advanced_button.toggled.connect(self._toggle_advanced)
        col.addWidget(self.advanced_button)
        self.advanced = QWidget()
        adv = QVBoxLayout(self.advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.setSpacing(THEME.space_md)
        self.graphs: list[QWidget] = []
        for block in doc.advanced:
            adv.addWidget(_label(html.escape(block.title), bold=True, colour=THEME.accent_hover))
            for kind, lines in paragraphs(block.text):
                if kind == "bullets":
                    adv.addWidget(_bullets(lines))
                elif kind == "equation":
                    box = _label("<br>".join(html.escape(ln).replace(" ", "&nbsp;") for ln in lines), mono=True)
                    box.setStyleSheet(f"background-color: {THEME.bg_input}; padding: 6px;")
                    adv.addWidget(box)
                else:
                    adv.addWidget(_label(html.escape(lines[0])))
            if block.graph in GRAPHS:
                graph = GRAPHS[block.graph]()
                self.graphs.append(graph)
                adv.addWidget(graph)
        self.advanced.hide()
        col.addWidget(self.advanced)
        col.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        outer.addLayout(buttons)

    def _toggle_advanced(self, on: bool) -> None:
        self.advanced.setVisible(on)
        self.advanced_button.setText("Advanced: controls, how it works, the maths  " + ("▾" if on else "▸"))
