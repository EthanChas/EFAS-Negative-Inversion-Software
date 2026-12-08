from PyQt6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QBoxLayout, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from ...theme.tokens import THEME
from . import panel_icons
from .bevel_widgets import thin_sunken_panel

_COLLAPSED_WIDTH = 44
_EXPANDED_WIDTH = 150
_BUTTON_SIZE = 40
_BLANK_ICON_SIZE = 22
_HOVER_DURATION_MS = 150
_HOVER_EASING = QEasingCurve.Type.InOutQuad
_NO_MAX = 16777215


class ToolRail(QWidget):
    """A vertical strip of icon tool buttons on the left of the tool-panel
    row - narrow (icon only) normally, widening on hover to show each tab's
    name next to its icon. Clicking a tab toggles it on/off; the caller
    (AppWindow) decides what that means - here it's just a rail."""

    tab_toggled = pyqtSignal(str, bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumWidth(_COLLAPSED_WIDTH)
        self.setMaximumWidth(_COLLAPSED_WIDTH)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, THEME.space_sm, 2, THEME.space_sm)
        self._layout.setSpacing(2)
        self._layout.addStretch(1)

        self._buttons: dict[str, QToolButton] = {}
        self._frames: dict[str, QWidget] = {}
        self._wanted: dict[str, bool] = {}       # the window's own say on whether a tab shows (the Plugins tab only while a plugin has put something in it)
        self._listed: set[str] | None = None     # the tabs a theme lists (None: all of them)
        self._expand_on_hover = True             # Settings > General: widen to show the names while the mouse is over the rail (off: icons only, a tooltip names each tab)

        self._max_animation = QPropertyAnimation(self, b"maximumWidth", self)
        self._max_animation.setDuration(_HOVER_DURATION_MS)
        self._max_animation.setEasingCurve(_HOVER_EASING)
        self._max_animation.finished.connect(self._on_animation_finished)

        self._min_animation = QPropertyAnimation(self, b"minimumWidth", self)
        self._min_animation.setDuration(_HOVER_DURATION_MS)
        self._min_animation.setEasingCurve(_HOVER_EASING)

    def add_tab(self, tab_id: str, icon: QPixmap | None, label: str) -> None:
        button = QToolButton()
        button.setCheckable(True)
        if icon is None:
            icon = QPixmap(_BLANK_ICON_SIZE, _BLANK_ICON_SIZE)
            icon.fill(Qt.GlobalColor.transparent)
        button.setIcon(QIcon(icon))
        button.setText(label.replace("&", "&&"))   # a lone & would make the next letter a keyboard mnemonic ("Frame _Clean")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setMinimumHeight(_BUTTON_SIZE)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.clicked.connect(lambda checked, tid=tab_id: self.tab_toggled.emit(tid, checked))
        self._buttons[tab_id] = button

        frame = thin_sunken_panel(h_margin=1, v_margin=1)
        frame.layout().addWidget(button)
        self._frames[tab_id] = frame
        self._layout.insertWidget(self._layout.count() - 1, frame)

    def apply_theme(self) -> None:
        """A theme was put in force: each tab's icon is made again (a theme can bring its own)."""
        for tab_id, button in self._buttons.items():
            pixmap = panel_icons.for_tab(tab_id, 18, THEME.text_primary)
            if not pixmap.isNull():
                button.setIcon(QIcon(pixmap))

    def set_tab_visible(self, tab_id: str, visible: bool) -> None:
        """Show or hide a tab's button (the Plugins tab is only there while a plugin has put something in it)."""
        frame = self._frames.get(tab_id)
        if frame is not None:
            self._wanted[tab_id] = visible
            frame.setVisible(visible and (self._listed is None or tab_id in self._listed))

    def tab_visible(self, tab_id: str) -> bool:
        frame = self._frames.get(tab_id)
        return frame is not None and not frame.isHidden()

    def set_theme_tabs(self, order: list[str]) -> None:
        """A theme's tabs: these, in this order; the others are put away (and come back when the theme lists them again)."""
        listed = [t for t in order if t in self._frames]
        self._listed = set(listed)
        rest = [t for t in self._frames if t not in self._listed]
        stretch = self._layout.takeAt(self._layout.count() - 1)
        for tab_id in (*listed, *rest):
            self._layout.removeWidget(self._frames[tab_id])
        for tab_id in (*listed, *rest):
            self._layout.addWidget(self._frames[tab_id])
        self._layout.addItem(stretch)
        for tab_id, frame in self._frames.items():
            frame.setVisible(self._wanted.get(tab_id, True) and tab_id in self._listed)

    def set_tab_checked(self, tab_id: str, checked: bool) -> None:
        """Sync a tab's checked look to an external toggle without
        re-emitting tab_toggled - setChecked() alone never fires clicked(),
        only a real user click does, so this can't loop back into whatever
        called it."""
        button = self._buttons.get(tab_id)
        if button is not None:
            button.setChecked(checked)

    def set_expand_on_hover(self, on: bool) -> None:
        """Whether the rail widens, while the mouse is over it, to show each tab's name. When it does not, each tab's name is its tooltip instead."""
        self._expand_on_hover = bool(on)
        for button in self._buttons.values():
            button.setToolTip("" if on else button.text().replace("&&", "&"))
        if not on:
            for button in self._buttons.values():
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            self._animate_to(_COLLAPSED_WIDTH)

    def expands_on_hover(self) -> bool:
        return self._expand_on_hover

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if not self._expand_on_hover:
            return
        for button in self._buttons.values():
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._animate_to(_EXPANDED_WIDTH)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._animate_to(_COLLAPSED_WIDTH)

    def _animate_to(self, target: int) -> None:
        self._max_animation.stop()
        self._min_animation.stop()
        self._max_animation.setStartValue(self.maximumWidth())
        self._max_animation.setEndValue(target)
        self._min_animation.setStartValue(self.minimumWidth())
        self._min_animation.setEndValue(target)
        self._max_animation.start()
        self._min_animation.start()

    def _on_animation_finished(self) -> None:
        if self.maximumWidth() <= _COLLAPSED_WIDTH:
            for button in self._buttons.values():
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)


class SlideOutPanel(QWidget):
    """Wraps a single content widget, animating its own maximumWidth between
    0 and the content's natural width - the horizontal counterpart to
    CollapsiblePanel's vertical slide, used for a tool tab's dropdown.

    Also overrides sizeHint() to follow that same open/closed target: a box
    layout sizes a stretch-0 item from its sizeHint(), not its
    maximumWidth() (that's only an upper cap on top of it) - without this,
    the panel would default to its content's own smallest possible layout
    even with maximumWidth raised to let it be wider.

    The caller keeps this at stretch=0 with a trailing addStretch(1) in its
    row (see AppWindow), the same structure that reliably pins the rail to
    the left when this is closed - a real widget's stretch factor is no
    substitute for an actual spacer: when this is capped to 0 width, a
    stretch factor on it just leaves unclaimed surplus space that Qt has no
    guaranteed left-aligned way to dispose of (it can end up centering the
    row instead), where a plain addStretch(1) always absorbs it. Instead,
    sizeHint() itself reports "fill the rest" (recomputed live, not a
    cached value) while open, which a stretch-0 item still gets in full
    before any trailing stretch sees a leftover to claim."""

    def __init__(self, content: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMaximumWidth(0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content)
        self._content = content
        self._is_open = False

        self._animation = QPropertyAnimation(self, b"maximumWidth", self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._animation.finished.connect(self._on_animation_finished)
        self.hide()      # (a closed panel is 0 wide but would still be an item in the row, and the row puts a gap beside every item: the open one was that many gaps short of the row's end)

    def sizeHint(self) -> QSize:
        return QSize(self._target_width(), super().sizeHint().height())

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            parent.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self.parentWidget()
            and event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest)
            and self._is_open
        ):
            self.updateGeometry()
        return False

    def _target_width(self) -> int:
        if not self._is_open:
            return 0
        parent = self.parentWidget()
        # (the content's smallest width, not its natural one: with the natural one this asked for more than the row had, and the layout then gave it less than it could have, leaving a gap
        # between the tab's modules and the scroll bar)
        fallback = self._content.minimumSizeHint().width()
        return max(fallback, self._room(parent)) if parent else self._content.sizeHint().width()

    def _room(self, parent: QWidget) -> int:
        """What the row has left for this panel: from where it starts to the row's right edge, less the gaps the layout puts after it (one before each of the closed panels, which are 0
        wide but are still items) and its right margin."""
        layout = parent.layout()
        if layout is None:
            return parent.width() - self.x()
        if isinstance(layout, QBoxLayout) and layout.direction() in (QBoxLayout.Direction.TopToBottom, QBoxLayout.Direction.BottomToTop):      # stacked: the whole width
            margins = layout.contentsMargins()
            return parent.width() - margins.left() - margins.right()
        after = sum(1 for i in range(layout.indexOf(self) + 1, layout.count()) if not (layout.itemAt(i).widget() is not None and layout.itemAt(i).widget().isHidden()))
        return parent.width() - self.x() - after * max(layout.spacing(), 0) - layout.contentsMargins().right()

    def set_open(self, open_: bool) -> None:
        self._is_open = open_
        if open_:
            self.show()
        target = self._target_width()

        self._animation.stop()
        self._animation.setStartValue(self.width())
        self._animation.setEndValue(target)
        self._animation.start()
        self.updateGeometry()

    def _on_animation_finished(self) -> None:
        if not self._is_open:
            self.hide()
        if self._is_open:
            self.setMaximumWidth(_NO_MAX)
