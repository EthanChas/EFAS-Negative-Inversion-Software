"""A numbered, foldable section for a long panel (the Negative module's Film / Film base / Conversion steps): a header with the step's number, its name and a line saying
what it is set to, and under it the controls. Click the header to fold it; the controls inside keep their values."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...theme.tokens import THEME
from .module_style import STYLE


class _Badge(QWidget):
    """The step's number in a small circle, lit in the accent colour once the step has what it needs (`done`)."""

    def __init__(self, text: str):
        super().__init__()
        self._text, self._done = text, False
        self.setFixedSize(20, 20)

    def set_done(self, done: bool) -> None:
        self._done = done
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = QColor(THEME.accent_primary)
        fill = QColor(accent.red(), accent.green(), accent.blue(), 46) if self._done else QColor(THEME.bg_input)
        painter.setPen(QPen(accent if self._done else QColor(THEME.border_color), 1))
        painter.setBrush(fill)
        painter.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        painter.setPen(QColor(THEME.accent_hover if self._done else THEME.text_hint))
        font = painter.font()
        font.setBold(True)
        font.setPointSizeF(max(font.pointSizeF() - 1.0, 6.0))
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._text)


class _Header(QWidget):
    clicked = pyqtSignal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        event.accept()


class StepSection(QFrame):
    """One step of a panel. Put its controls in `.content` (a QVBoxLayout). `set_summary` is the line on its header that says what it is set to; `set_open` folds and unfolds it."""

    toggled = pyqtSignal(bool)
    folded = pyqtSignal(str, bool)      # (key, closed): the same as FoldSection's, so the program can remember which steps the person closed

    def __init__(self, number: str, title: str, open_: bool = True, key: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.key = key
        self.setObjectName("stepsection")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._open = open_
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._header = _Header()
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.clicked.connect(lambda: self.set_open(not self._open))
        head = QHBoxLayout(self._header)
        head.setContentsMargins(8, 6, 8, 6)
        head.setSpacing(THEME.space_md)
        self._badge = _Badge(number)
        head.addWidget(self._badge)
        self._title = QLabel(title.upper())
        self._title.setProperty("role", "subtitle")
        head.addWidget(self._title)
        head.addStretch(1)
        self._summary = QLabel("")
        self._summary.setProperty("role", "hint")
        self._summary.setMinimumWidth(1)        # (it gives way to the title when the panel is narrow)
        head.addWidget(self._summary)
        self._chevron = QLabel()
        self._chevron.setFixedWidth(10)
        head.addWidget(self._chevron)
        outer.addWidget(self._header)

        self._body = QWidget()
        self.content = QVBoxLayout(self._body)
        self.content.setContentsMargins(8, 2, 8, 8)
        self.content.setSpacing(THEME.space_sm)
        outer.addWidget(self._body)
        self._apply_open()
        self._restyle()
        STYLE.changed.connect(self._restyle)

    def _restyle(self) -> None:
        self.setStyleSheet(f"#stepsection {{ border: 1px solid {THEME.border_color}; border-radius: {max(THEME.radius_md, 0)}px; }}")
        self._badge.update()

    def _apply_open(self) -> None:
        self._body.setVisible(self._open)
        self._summary.setVisible(bool(self._summary.text()))
        self._chevron.setText("\u25BE" if self._open else "\u25B8")

    def set_open(self, open_: bool) -> None:
        if open_ == self._open:
            return
        self._open = open_
        self._apply_open()
        self.toggled.emit(open_)
        self.folded.emit(self.key, not open_)

    def is_open(self) -> bool:
        return self._open

    def set_summary(self, text: str) -> None:
        """What the step is set to, shown on the header while the step is folded."""
        self._summary.setText(text)
        self._summary.setToolTip(text)
        self._summary.setVisible(bool(text))

    def set_done(self, done: bool) -> None:
        self._badge.set_done(done)

    def title(self) -> str:
        return self._title.text()
