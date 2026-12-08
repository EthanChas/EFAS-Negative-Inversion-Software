"""The small warning icon at the top right of the window: it shows only while modules that are not meant to be used together are on together, and its tool tip says which (features/modconflicts)."""
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QCursor, QIcon
from PyQt6.QtWidgets import QToolButton, QToolTip, QWidget

from ...features.modconflicts import logic as conflicts_logic
from ...theme.tokens import THEME
from . import panel_icons


class ConflictBadge(QToolButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._conflicts: list[conflicts_logic.Conflict] = []
        self._in_editor = True
        self.setAutoRaise(True)
        self.setCursor(Qt.CursorShape.WhatsThisCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setIconSize(QSize(16, 16))
        self.setFixedSize(24, 22)
        self.setStyleSheet("QToolButton { border: none; background: transparent; padding: 0px; }")
        policy = self.sizePolicy()
        policy.setRetainSizeWhenHidden(True)        # its place is kept while it is hidden: the menu bar does not measure its corner again when it shows, and the view buttons beside it do not move
        self.setSizePolicy(policy)
        self.clicked.connect(self._show_now)
        self.hide()
        self.apply_theme()

    def apply_theme(self) -> None:
        self.setIcon(QIcon(panel_icons.pixmap("triangle-alert", 16, THEME.status_warning)))

    def set_conflicts(self, found: list[conflicts_logic.Conflict]) -> None:
        """The modules that clash now (an empty list: nothing to warn about, the icon goes away)."""
        self._conflicts = list(found)
        self.setToolTip(conflicts_logic.tooltip(self._conflicts))
        self._sync()

    def set_in_editor(self, on: bool) -> None:
        """The warning is about the photo in the editor, so it is only shown there."""
        self._in_editor = on
        self._sync()

    def conflicts(self) -> list[conflicts_logic.Conflict]:
        return list(self._conflicts)

    def _sync(self) -> None:
        self.setVisible(bool(self._conflicts) and self._in_editor)

    def _show_now(self) -> None:
        """A click shows the tip at once, for those who do not hover."""
        QToolTip.showText(QCursor.pos(), self.toolTip(), self)
