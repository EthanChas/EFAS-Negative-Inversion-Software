import os

import numpy as np
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QImage, QPixmap, QWheelEvent
from PyQt6.QtWidgets import QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QListView, QListWidget, QListWidgetItem, QMenu, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ...theme.tokens import THEME
from ...features.browse.processor import load_cached_thumbnail, load_edited_thumbnail, save_edited_thumbnail
from ..paths import thumbnail_cache_dir
from ..workers import ThumbnailLoader
from .thumbnail_delegate import FLAG_ROLE, GRADE_ROLE, OPEN_ROLE, RATING_ROLE, ThumbnailDelegate

_THUMB_SIZE = 90
_STRIP_HEIGHT = 110

FILTERS = (
    ("all", "All photos"),
    ("keepers", "Keepers"),
    ("not_rejected", "Not rejected"),
    ("rejected", "Rejected"),
    ("unedited", "Unedited"),
    ("rated", "Rated (1+ stars)"),
    ("soft", "Soft or blurred (graded)"),
)


class _FilmstripList(QListWidget):
    """A QListWidget whose wheel always scrolls its horizontal scrollbar -
    without this, a plain mouse wheel scrolls the (disabled, so invisible
    but still logically present) vertical axis instead of sliding along the
    strip, the same reasoning _ZoomScrollArea repurposes the wheel for in
    image_view.py."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y() or event.angleDelta().x()
        hbar = self.horizontalScrollBar()
        hbar.setValue(hbar.value() - delta)
        event.accept()

    release_modifiers = Qt.KeyboardModifier.NoModifier   # the keys held when the last click was let go: Shift and Ctrl build the selection and open nothing

    def mouseReleaseEvent(self, event) -> None:
        self.release_modifiers = event.modifiers()
        super().mouseReleaseEvent(event)


class Filmstrip(QWidget):
    """A darktable-style filmstrip along the bottom of the main editor -
    double-clicking a folder in the Library panel (above Masking) loads its
    images here instead of only opening the separate Import window, so you
    can flip between a roll's photos without leaving the single-image edit
    view. Click a thumbnail to open it; Shift-click selects every photo from the
    open one (or the last one clicked) to the one clicked, Ctrl-click adds or takes one
    away, a drag round some tiles selects them, and Ctrl+A selects the whole strip: a
    selection of several photos is what the right-click menu, and the rating and flag
    keys, then act on, and it does not open any of them. The currently open image is
    drawn with its own mark (see ThumbnailDelegate), tracked automatically as the file
    changes however it was opened (this strip, the Import window, File >
    Open Image...). Its thumbnail updates live from the actual edited
    pixels once an edit settles (see update_active_thumbnail) - not on
    every preview tick, the same settle-only cost tier as history logging,
    since regenerating a scaled pixmap on every slider tick would undo the
    whole point of the two-tier preview architecture."""

    image_selected = pyqtSignal(str)
    filter_changed = pyqtSignal(str)
    remove_requested = pyqtSignal(list)
    retake_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(list)
    move_requested = pyqtSignal(list)
    rate_requested = pyqtSignal(list, int)
    flag_requested = pyqtSignal(list, object)
    paste_requested = pyqtSignal(list)
    set_settings_requested = pyqtSignal(list)
    combine_requested = pyqtSignal(list)              # three photos picked to be combined into one colour picture (trichrome)
    crop_roll_requested = pyqtSignal()
    reset_crops_requested = pyqtSignal()
    undo_roll_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        bar = QHBoxLayout()
        bar.setContentsMargins(THEME.space_sm, 0, THEME.space_sm, 0)
        bar.addWidget(QLabel("Show"))
        self._filter = QComboBox()
        for key, label in FILTERS:
            self._filter.addItem(label, key)
        self._filter.setToolTip("Only show some of this roll's photos: keepers, the ones not rejected, the ones you haven't touched yet...")
        self._filter.currentIndexChanged.connect(self._on_filter_picked)
        bar.addWidget(self._filter)
        self._count = QLabel("")
        bar.addWidget(self._count)
        self._crop_roll_btn = QPushButton("Crop Roll")
        self._crop_roll_btn.setToolTip("Auto-crop every photo of this roll to the picture inside its scan border (and straighten it if slightly tilted). You are asked first.")
        self._crop_roll_btn.clicked.connect(self.crop_roll_requested)
        bar.addWidget(self._crop_roll_btn)
        self._reset_crops_btn = QPushButton("Reset Crops")
        self._reset_crops_btn.setToolTip("Take the crop off every photo of this roll. Rotation, straightening and every other edit stay. You are asked first.")
        self._reset_crops_btn.clicked.connect(self.reset_crops_requested)
        bar.addWidget(self._reset_crops_btn)
        self._undo_roll_btn = QPushButton("Undo")
        self._undo_roll_btn.setEnabled(False)
        self._undo_roll_btn.clicked.connect(self.undo_roll_requested)
        bar.addWidget(self._undo_roll_btn)
        self._bulk_progress = QProgressBar()
        self._bulk_progress.setFixedWidth(170)
        self._bulk_progress.setTextVisible(True)
        self._bulk_progress.hide()
        bar.addWidget(self._bulk_progress)
        bar.addStretch(1)
        layout.addLayout(bar)

        self._list = _FilmstripList()
        self._list.setViewMode(QListWidget.ViewMode.IconMode)
        self._list.setFlow(QListView.Flow.LeftToRight)
        self._list.setWrapping(False)
        self._list.setMovement(QListView.Movement.Static)   # tiles are not dragged about: a drag selects
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._list.setIconSize(QSize(_THUMB_SIZE, _THUMB_SIZE))
        self._list.setSpacing(THEME.space_sm)
        self._list.setFixedHeight(self._strip_height())
        self._list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setItemDelegate(ThumbnailDelegate(self._list))
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._on_context_menu)
        self._can_retake = lambda _path: False
        self._can_paste = lambda: False
        layout.addWidget(self._list)

        self._loader: ThumbnailLoader | None = None
        self._active_path: str | None = None
        self._active_icon: QIcon | None = None
        self._paths: list[str] = []
        self._flags: dict[str, str] = {}
        self._ratings: dict[str, int] = {}
        self._grades: dict[str, tuple[str, float]] = {}    # the sharpness grade of each graded photo: (severity, score)
        self._edited: set[str] = set()
        self._panels_hidden = False
        self._in_editor = True   # the strip belongs to the editor: the window says when another view is showing (set_in_editor)
        self.setVisible(False)

    def set_bulk_busy(self, busy: bool) -> None:
        """While a whole-roll crop runs: Crop Roll becomes Stop, Reset Crops is off and a progress bar shows."""
        self._crop_roll_btn.setText("Stop" if busy else "Crop Roll")
        self._reset_crops_btn.setEnabled(not busy)
        if not busy:
            self._bulk_progress.setValue(self._bulk_progress.maximum())
        self._bulk_progress.setVisible(busy)
        if busy:
            self.set_bulk_progress(0, 1, "Starting...")

    def set_roll_undo(self, label: str | None, detail: str = "") -> None:
        """The Undo button for the last whole-roll action in this folder (disabled when there is none)."""
        self._undo_roll_btn.setEnabled(bool(label))
        self._undo_roll_btn.setText(f"Undo {label}" if label else "Undo")
        self._undo_roll_btn.setToolTip(detail if label else "Nothing to undo: the last Crop Roll, Reset Crops or paste to folder can be undone here.")

    def set_bulk_progress(self, done: int, total: int, text: str = "") -> None:
        self._bulk_progress.setRange(0, max(1, total))
        self._bulk_progress.setValue(min(done, max(1, total)))
        self._bulk_progress.setFormat(f"{done} of {total}")
        self._bulk_progress.setToolTip(text)

    def _strip_height(self) -> int:
        """Tall enough for the tallest tile - a portrait photo's, whose thumbnail fills the icon's height and whose file name sits under it - with the scroll bar and the gaps round it,
        so a portrait tile's name is not cut off at the bottom."""
        lst = self._list
        tile = _THUMB_SIZE + lst.fontMetrics().height() + 4   # the picture, and the name under it
        return max(_STRIP_HEIGHT, tile + 2 * THEME.space_sm + lst.horizontalScrollBar().sizeHint().height() + 2 * lst.frameWidth())

    def reload_tiles(self, paths: list[str]) -> None:
        """Read these photos' thumbnails from the cache again (their crop changed behind the editor's back). Nothing is decoded here: a photo with no cached thumbnail keeps its tile."""
        cache = thumbnail_cache_dir()
        for path in paths:
            item = self._find_item(path)
            data = load_edited_thumbnail(cache, path) or load_cached_thumbnail(cache, path)
            if item is not None and data:
                pix = QPixmap()
                pix.loadFromData(data)
                item.setIcon(QIcon(pix))

    def paths(self) -> list[str]:
        """The folder currently loaded into the strip."""
        return list(self._paths)

    def _refresh_visible(self) -> None:
        """The one rule for showing the strip: there are photos in it, the side panels are not hidden, and the editor is the view on screen - whatever just changed the photos."""
        self.setVisible(bool(self._paths) and not self._panels_hidden and self._in_editor)

    def set_in_editor(self, on: bool) -> None:
        """Whether the editor is the view on screen. The Workbench, Slideshow, Maps and Classroom have no filmstrip: it stays hidden there, even when photos are removed or a folder is loaded."""
        self._in_editor = on
        self._refresh_visible()

    def set_panels_hidden(self, hidden: bool) -> None:
        self._panels_hidden = hidden
        self._refresh_visible()

    def load_folder(
        self, paths: list[str], flags: dict[str, str] | None = None, ratings: dict[str, int] | None = None, edited: set[str] | None = None, grades: dict | None = None
    ) -> None:
        self._list.clear()
        self._paths = list(paths)
        self._flags = dict(flags or {})
        self._ratings = dict(ratings or {})
        self._grades = dict(grades or {})
        self._edited = set(edited or ())
        self._refresh_visible()
        if not paths:
            return
        self._loader = ThumbnailLoader(paths, thumbnail_cache_dir())
        self._loader.thumb_ready.connect(self._add_tile)
        self._loader.finished.connect(self._loader.deleteLater)
        self._loader.start()

    def set_active_path(self, path: str | None) -> None:
        self._active_path = path
        self._active_icon = None
        item = self._find_item(path)
        if self.filter_mode() != "all":
            self._apply_filter()
        self._list.setCurrentItem(item)
        self._mark_open()
        if item is not None:
            self._list.scrollToItem(item)

    def _mark_open(self) -> None:
        """The open photo has its own mark, whether or not it is part of the selection."""
        for i in range(self._list.count()):
            item = self._list.item(i)
            item.setData(OPEN_ROLE, item.data(Qt.ItemDataRole.UserRole) == self._active_path)
        self._list.viewport().update()

    def selected_paths(self) -> list[str]:
        """The photos selected in the strip, in the strip's order (the ones a filter hides are not counted)."""
        return [self._list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self._list.count())
                if self._list.item(i).isSelected() and not self._list.item(i).isHidden()]

    def select_all_visible(self) -> None:
        self._list.selectAll()

    def update_active_thumbnail(self, pixels: np.ndarray) -> None:
        """Refreshes the active path's tile icon from pixels (the live
        edited image) - looked up by path, not Qt's currentItem(), so this
        still finds the right tile regardless of the list's own selection
        state. Doesn't touch the on-disk thumbnail cache, which
        deliberately stays a neutral read of the untouched source file (see
        features/browse/processor.py). If that tile hasn't finished loading
        in from the background thumbnailer yet, the icon is remembered and
        applied the moment it does (see _add_tile) instead of being
        silently dropped and overwritten by the plain cached one."""
        if self._active_path is None:
            return
        step = max(1, max(pixels.shape[:2]) // 800)
        pixels = pixels[::step, ::step]
        save_edited_thumbnail(thumbnail_cache_dir(), self._active_path, pixels)
        self._active_icon = QIcon(_make_thumbnail_pixmap(pixels, _THUMB_SIZE))
        item = self._find_item(self._active_path)
        if item is not None:
            item.setIcon(self._active_icon)

    def flags(self) -> dict[str, str]:
        return dict(self._flags)

    def ratings(self) -> dict[str, int]:
        return dict(self._ratings)

    def set_flag(self, path: str, flag: str | None) -> None:
        """Marks a tile keeper (light green) / rejected (red) / neither."""
        if flag is None:
            self._flags.pop(path, None)
        else:
            self._flags[path] = flag
        item = self._find_item(path)
        if item is not None:
            item.setData(FLAG_ROLE, flag)
            item.setHidden(not self._passes(path))
            self._list.viewport().update()
        self._update_count()

    def set_rating(self, path: str, stars: int) -> None:
        if stars:
            self._ratings[path] = stars
        else:
            self._ratings.pop(path, None)
        item = self._find_item(path)
        if item is not None:
            item.setData(RATING_ROLE, stars)
            item.setHidden(not self._passes(path))
            self._list.viewport().update()
        self._update_count()

    def grades(self) -> dict[str, tuple[str, float]]:
        return dict(self._grades)

    def set_grade(self, path: str, severity: str, score: float = 0.0) -> None:
        """Marks a tile with its sharpness grade (a small chip with the score, coloured by how it came out); an empty severity takes the mark off."""
        if severity:
            self._grades[path] = (severity, float(score))
        else:
            self._grades.pop(path, None)
        item = self._find_item(path)
        if item is not None:
            item.setData(GRADE_ROLE, self._grades.get(path))
            item.setHidden(not (self._passes(path) or path == self._active_path))
            self._list.viewport().update()
        self._update_count()

    def mark_edited(self, path: str) -> None:
        """The photo now has edits that change something (so the Unedited filter no longer shows it)."""
        if path in self._edited:
            return
        self._edited.add(path)
        item = self._find_item(path)
        if item is not None:
            item.setHidden(not self._passes(path))
        self._update_count()

    def filter_mode(self) -> str:
        return self._filter.currentData()

    def set_filter(self, mode: str) -> None:
        i = self._filter.findData(mode)
        if i >= 0 and i != self._filter.currentIndex():
            self._filter.setCurrentIndex(i)

    def _passes(self, path: str) -> bool:
        mode = self._filter.currentData()
        flag = self._flags.get(path)
        if mode == "keepers":
            return flag == "keeper"
        if mode == "not_rejected":
            return flag != "rejected"
        if mode == "rejected":
            return flag == "rejected"
        if mode == "unedited":
            return path not in self._edited
        if mode == "rated":
            return self._ratings.get(path, 0) > 0
        if mode == "soft":
            return self._grades.get(path, ("", 0.0))[0] in ("warning", "critical")
        return True

    def _apply_filter(self) -> None:
        for i in range(self._list.count()):
            item = self._list.item(i)
            path = item.data(Qt.ItemDataRole.UserRole)
            item.setHidden(not (self._passes(path) or path == self._active_path))
        self._update_count()

    def _on_filter_picked(self, _index: int) -> None:
        self._apply_filter()
        self.filter_changed.emit(self._filter.currentData())

    def _update_count(self) -> None:
        total = len(self._paths)
        shown = sum(1 for p in self._paths if self._passes(p))
        self._count.setText(f"{shown} of {total}" if total and self.filter_mode() != "all" else (f"{total} photos" if total else ""))

    def _visible_paths(self) -> list[str]:
        out = []
        for i in range(self._list.count()):
            item = self._list.item(i)
            if not item.isHidden():
                out.append(item.data(Qt.ItemDataRole.UserRole))
        return out

    def neighbor(self, delta: int) -> str | None:
        """The photo delta places along the visible strip from the open one (-1 previous, +1 next); None at either end."""
        visible = self._visible_paths()
        if not visible:
            return None
        if self._active_path in visible:
            j = visible.index(self._active_path) + delta
            return visible[j] if 0 <= j < len(visible) else None
        return visible[0] if delta > 0 else visible[-1]

    def edge(self, last: bool) -> str | None:
        visible = self._visible_paths()
        return (visible[-1] if last else visible[0]) if visible else None

    def step(self, delta: int) -> bool:
        """Open the previous/next photo of the strip."""
        path = self.neighbor(delta)
        if path is None:
            return False
        self.image_selected.emit(path)
        return True

    def remove_paths(self, paths: list[str]) -> None:
        """Drop photos from the strip (they were removed from the Workbench or deleted); tiles still being loaded for them are ignored."""
        gone = {os.path.normcase(os.path.abspath(p)) for p in paths}
        self._paths = [p for p in self._paths if os.path.normcase(os.path.abspath(p)) not in gone]
        for i in reversed(range(self._list.count())):
            p = self._list.item(i).data(Qt.ItemDataRole.UserRole)
            if p and os.path.normcase(os.path.abspath(p)) in gone:
                self._list.takeItem(i)
        self._update_count()
        self._refresh_visible()

    def set_paste_filter(self, can_paste) -> None:
        """`can_paste()` says whether there is a copied look to paste (the menu offers Paste Settings only then)."""
        self._can_paste = can_paste

    def set_retake_filter(self, can_retake) -> None:
        """`can_retake(path)` says whether a photo may be retaken: only the ones in a hotstack folder get the Retake entry."""
        self._can_retake = can_retake

    def build_context_menu(self, path: str) -> QMenu:
        menu = QMenu(self)
        name = os.path.basename(path)
        menu.addAction("Open", lambda: self.image_selected.emit(path))
        menu.addSeparator()
        if self._can_retake(path):
            menu.addAction(f"Retake {name}", lambda: self.retake_requested.emit(path))
        menu.addAction(f"Remove {name} from Workbench", lambda: self.remove_requested.emit([path]))
        menu.addAction(f"Move {name} to Folder...", lambda: self.move_requested.emit([path]))
        menu.addAction(f"Delete {name} from Disk...", lambda: self.delete_requested.emit([path]))
        return menu

    def build_selection_menu(self, paths: list[str]) -> QMenu:
        """The right-click menu over a selection of several photos: what can be done to all of them at once."""
        menu = QMenu(self)
        n = len(paths)
        label = f"{n} photos"
        rate = menu.addMenu(f"Rate {label}")
        for stars in range(1, 6):
            rate.addAction("\u2605" * stars, lambda s=stars: self.rate_requested.emit(list(paths), s))
        rate.addAction("No rating", lambda: self.rate_requested.emit(list(paths), 0))
        flag = menu.addMenu(f"Flag {label}")
        flag.addAction("Keeper", lambda: self.flag_requested.emit(list(paths), "keeper"))
        flag.addAction("Rejected", lambda: self.flag_requested.emit(list(paths), "rejected"))
        flag.addAction("Clear the flag", lambda: self.flag_requested.emit(list(paths), None))
        paste = menu.addAction(f"Paste Settings to {label}", lambda: self.paste_requested.emit(list(paths)))
        paste.setEnabled(bool(self._can_paste()))
        menu.addAction(f"Set Settings for {label}...", lambda: self.set_settings_requested.emit(list(paths)))
        if n == 3:
            menu.addAction("Combine into Colour (Trichrome)...", lambda: self.combine_requested.emit(list(paths)))
        menu.addSeparator()
        menu.addAction(f"Remove {label} from Workbench", lambda: self.remove_requested.emit(list(paths)))
        menu.addAction(f"Move {label} to Folder...", lambda: self.move_requested.emit(list(paths)))
        menu.addAction(f"Delete {label} from Disk...", lambda: self.delete_requested.emit(list(paths)))
        return menu

    def _on_context_menu(self, pos) -> None:
        item = self._list.itemAt(pos)
        path = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not path:
            return
        selected = self.selected_paths()
        if len(selected) > 1 and path in selected:
            menu = self.build_selection_menu(selected)   # right-clicking a selected photo acts on the whole selection
        else:
            if not item.isSelected():
                self._list.clearSelection()
                item.setSelected(True)   # right-clicking another photo selects just that one, as in a file list
            menu = self.build_context_menu(path)
        menu.exec(self._list.viewport().mapToGlobal(pos))

    def list_widget(self) -> QListWidget:
        return self._list

    def _find_item(self, path: str | None) -> QListWidgetItem | None:
        if path is None:
            return None
        for i in range(self._list.count()):
            item = self._list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == path:
                return item
        return None

    def _add_tile(self, path: str, data: bytes | None) -> None:
        if path not in self._paths:
            return
        item = QListWidgetItem(os.path.basename(path))
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setData(FLAG_ROLE, self._flags.get(path))
        item.setData(RATING_ROLE, self._ratings.get(path, 0))
        item.setData(GRADE_ROLE, self._grades.get(path))
        item.setData(OPEN_ROLE, path == self._active_path)
        if path == self._active_path and self._active_icon is not None:
            item.setIcon(self._active_icon)
        elif data:
            pix = QPixmap()
            pix.loadFromData(data)
            item.setIcon(QIcon(pix))
        self._list.addItem(item)
        item.setHidden(not (self._passes(path) or path == self._active_path))
        if path == self._active_path:
            self._list.setCurrentItem(item)
        self._update_count()

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        if self._list.release_modifiers & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier):
            return   # Shift and Ctrl-clicks build the selection; they do not open anything
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.image_selected.emit(path)


def _make_thumbnail_pixmap(pixels: np.ndarray, size: int) -> QPixmap:
    pixels = np.ascontiguousarray(pixels)
    h, w, _ = pixels.shape
    image = QImage(pixels.data, w, h, w * 3, QImage.Format.Format_RGB888)
    pixmap = QPixmap.fromImage(image.copy())
    return pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
