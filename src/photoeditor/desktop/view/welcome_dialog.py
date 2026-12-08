"""The first-run window: asks which program a new user comes from and, on Next, puts EFAS in that program's look and arrangement (a theme: colours, fonts, which panels are where).

It appears once, the first time EFAS starts with no settings saved yet. Skip closes it and keeps EFAS as it is; either way it does not come back by itself. Settings > Choose a Look from
Another Program... opens it again, and Settings > Themes has every theme (these are the bundled ones: assets/themes)."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout, QWidget

from ...features.settings import logic as settings
from ...theme import runtime as theme_runtime
from ...theme.tokens import THEME

#: (id, name, what it looks like, the theme it puts in force: "" keeps the look EFAS has)
CHOICES = (
    ("lightroom", "Adobe Lightroom", "Library and Develop at the top, Presets, Snapshots and History on the left, one column of panels on the right and the filmstrip below.", "bundled:lightroom"),
    ("negpy", "NegPy", "A flat dark slate with a muted red accent and the rail of tabs beside the modules, as NegPy looks.", "bundled:negpy"),
    ("other", "None of these", "Keep EFAS as it is. You can still pick a look any time in Settings > Themes.", ""),
)


class WelcomeDialog(QDialog):
    """Which of these programs are you coming from? Next is there once one is chosen; Skip is always there. `choice` is the id chosen, or None after Skip."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to EFAS")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.choice: str | None = None
        outer = QVBoxLayout(self)
        outer.setSpacing(THEME.space_lg)
        outer.setContentsMargins(THEME.space_xl, THEME.space_xl, THEME.space_xl, THEME.space_xl)

        title = QLabel("Welcome to EFAS")
        title.setStyleSheet(f"font-size: {THEME.font_size_title + 6}pt; font-weight: bold;")
        outer.addWidget(title)
        question = QLabel("Which of these programs are you coming from?")
        question.setStyleSheet("font-weight: bold;")
        outer.addWidget(question)
        hint = QLabel("EFAS will be coloured and arranged like it, so you know where everything is. You can change this at any time in Settings > Themes.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {THEME.text_secondary};")
        outer.addWidget(hint)

        self._group = QButtonGroup(self)
        self._radios: dict[str, QRadioButton] = {}
        for ident, name, about, _theme in CHOICES:
            card = QFrame()
            card.setFrameShape(QFrame.Shape.StyledPanel)
            column = QVBoxLayout(card)
            column.setSpacing(2)
            radio = QRadioButton(name)
            radio.setStyleSheet("font-weight: bold;")
            radio.setCursor(Qt.CursorShape.PointingHandCursor)
            radio.toggled.connect(lambda _on: self._sync())
            self._group.addButton(radio)
            self._radios[ident] = radio
            column.addWidget(radio)
            detail = QLabel(about)
            detail.setWordWrap(True)
            detail.setContentsMargins(24, 0, 0, 0)
            detail.setStyleSheet(f"color: {THEME.text_secondary};")
            detail.mousePressEvent = lambda _e, r=radio: r.setChecked(True)
            column.addWidget(detail)
            outer.addWidget(card)

        row = QHBoxLayout()
        self._skip = QPushButton("Skip")
        self._skip.setToolTip("Keep EFAS as it is")
        self._skip.clicked.connect(self.reject)
        self._next = QPushButton("Next")
        self._next.setDefault(True)
        self._next.setEnabled(False)
        self._next.clicked.connect(self._accept)
        row.addWidget(self._skip)
        row.addStretch(1)
        row.addWidget(self._next)
        outer.addLayout(row)

    def _sync(self) -> None:
        self._next.setEnabled(any(r.isChecked() for r in self._radios.values()))

    def _accept(self) -> None:
        self.choice = next((ident for ident, r in self._radios.items() if r.isChecked()), None)
        self.accept()

    def reject(self) -> None:
        self.choice = None
        super().reject()


def theme_for(choice: str | None) -> str:
    """The theme a choice puts in force ("" for none: the look EFAS has is kept)."""
    return next((theme for ident, _n, _a, theme in CHOICES if ident == choice), "")


def run_welcome(window: QWidget, force: bool = False, ask=None) -> str | None:
    """Ask once which program the person comes from and put its look in force. `force` asks again (the Settings menu); `ask(window)` stands in for the dialog (the tests). Returns the choice
    (None after Skip, or when it was not asked)."""
    if not force and settings.get("welcome_done"):
        return None
    if ask is not None:
        choice = ask(window)
    else:
        dialog = WelcomeDialog(window)
        choice = dialog.choice if dialog.exec() == QDialog.DialogCode.Accepted else None
    settings.save({"welcome_done": True})
    theme = theme_for(choice)
    if theme:
        values = {**theme_runtime.saved_values(), "theme": theme}
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            theme_runtime.apply(None, values)        # restyles everything that is open, and the window arranges itself as the theme says
            settings.save(values)
        finally:
            QApplication.restoreOverrideCursor()
    return choice
