"""The strip of photos along the bottom of the Maps view (darktable's filmstrip in its map view): drag a photo from it onto the map to give it a place, drag a photo from the map back onto
the strip to take its place off. A click picks photos (the ones the Geotagging module works on and the ones the map draws with a white border), a double-click moves the map to a photo."""
import json
import os

from PyQt6.QtCore import QMimeData, QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QDrag, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem, QStyledItemDelegate

from ...theme.tokens import THEME
from ..library_worker import ThumbPool
from .map_widget import MIME

PATH_ROLE = Qt.ItemDataRole.UserRole + 1
CELL = 104
THUMB = 92


class _Delegate(QStyledItemDelegate):
    def __init__(self, strip: "MapFilmstrip"):
        super().__init__(strip)
        self._strip = strip

    def sizeHint(self, option, index) -> QSize:
        return QSize(CELL, CELL)

    def paint(self, painter: QPainter, option, index) -> None:
        path = index.data(PATH_ROLE)
        cell = option.rect.adjusted(3, 3, -3, -3)
        selected = bool(option.state & option.state.State_Selected)
        painter.save()
        painter.fillRect(cell, QColor(THEME.bg_selected) if selected else QColor(THEME.bg_input))
        pix = self._strip.pool.pixmap(path)
        picture = QRect(cell.x() + 4, cell.y() + 4, cell.width() - 8, cell.height() - 8)
        if pix is not None and not pix.isNull():
            scaled = pix.scaled(THUMB, THUMB, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            picture = QRect(cell.x() + (cell.width() - scaled.width()) // 2, cell.y() + (cell.height() - scaled.height()) // 2, scaled.width(), scaled.height())
            painter.drawPixmap(picture.topLeft(), scaled)
        elif path:
            self._strip.pool.request(path)
        if path in self._strip.placed:                      # a small pin on the picture's corner: this photo has a place
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 190))
            painter.drawEllipse(QRect(picture.right() - 14, picture.y() + 3, 12, 12))
            painter.setBrush(QColor(255, 255, 255))
            painter.drawEllipse(QRect(picture.right() - 10, picture.y() + 7, 4, 4))
        if selected:
            painter.setPen(QPen(QColor(THEME.accent_primary), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(cell.adjusted(1, 1, -1, -1))
        painter.restore()


class MapFilmstrip(QListWidget):
    selection_changed = pyqtSignal()
    activated_path = pyqtSignal(str)               # double-click or Enter on a photo
    remove_places = pyqtSignal(list)               # photos dropped here from the map: their paths
    hovered = pyqtSignal(str)                      # the photo under the pointer ("" when none)

    def __init__(self, cache_dir: str | None, parent=None):
        super().__init__(parent)
        self.pool = ThumbPool(cache_dir)
        self.pool.thumb_ready.connect(lambda _p: self.viewport().update())
        self.placed: set[str] = set()
        self._press: str | None = None
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setItemDelegate(_Delegate(self))
        self.setSpacing(0)
        self.setFixedHeight(CELL + 22)
        self.setUniformItemSizes(True)
        self.itemSelectionChanged.connect(self.selection_changed.emit)
        self.itemActivated.connect(lambda item: self.activated_path.emit(item.data(PATH_ROLE)))
        self.setToolTip("The photos of the Workbench's list. Drag one onto the map to give it a place; drag a photo from the map onto this strip to take its place off. "
                        "Double-click a photo to go to it on the map.")

    # ---------------------------------------------------------------- the photos
    def set_rows(self, rows: list[dict], placed: set[str]) -> None:
        """Show these photos (rows of the Workbench), keeping the ones that were picked and are still here picked."""
        keep = set(self.selected_paths())
        self.placed = placed
        self.blockSignals(True)
        self.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(PATH_ROLE, row["path"])
            item.setToolTip(f"{row['name']}.{row['ext']}\n{row.get('taken', '')}")
            item.setSizeHint(QSize(CELL, CELL))
            self.addItem(item)
            if row["path"] in keep:
                item.setSelected(True)
        self.blockSignals(False)
        self.selection_changed.emit()

    def paths(self) -> list[str]:
        return [self.item(i).data(PATH_ROLE) for i in range(self.count())]

    def selected_paths(self) -> list[str]:
        return [item.data(PATH_ROLE) for item in self.selectedItems()]

    def select_paths(self, paths) -> None:
        wanted = set(paths)
        self.blockSignals(True)
        self.clearSelection()
        first = None
        for i in range(self.count()):
            item = self.item(i)
            if item.data(PATH_ROLE) in wanted:
                item.setSelected(True)
                first = first or item
        self.blockSignals(False)
        if first is not None:
            self.scrollToItem(first)
        self.selection_changed.emit()

    def set_placed(self, placed: set[str]) -> None:
        self.placed = placed
        self.viewport().update()

    # ---------------------------------------------------------------- dragging out
    def mousePressEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        self._press = item.data(PATH_ROLE) if item is not None else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        self.hovered.emit(item.data(PATH_ROLE) if item is not None else "")
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.hovered.emit("")
        super().leaveEvent(event)

    def startDrag(self, _actions) -> None:
        """Drag the picked photos (or the one under the pointer when it is not among them) - darktable drags what it would act on."""
        picked = self.selected_paths()
        paths = picked if self._press in picked else ([self._press] if self._press else [])
        if not paths:
            return
        data = QMimeData()
        data.setData(MIME, json.dumps({"keys": paths, "from": "strip"}).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(data)
        pix = self.pool.pixmap(paths[0])
        icon = QPixmap(THUMB + 4, THUMB + 4)
        icon.fill(Qt.GlobalColor.transparent)
        painter = QPainter(icon)
        painter.fillRect(icon.rect(), QColor(255, 255, 255, 230))
        if pix is not None and not pix.isNull():
            scaled = pix.scaled(THUMB, THUMB, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(2 + (THUMB - scaled.width()) // 2, 2 + (THUMB - scaled.height()) // 2, scaled)
        if len(paths) > 1:
            painter.setPen(QColor(0, 0, 0))
            painter.fillRect(2, THUMB - 14, 28, 16, QColor(0, 0, 0, 170))
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(QRect(2, THUMB - 14, 28, 16), Qt.AlignmentFlag.AlignCenter, str(len(paths)))
        painter.end()
        drag.setPixmap(icon)
        drag.setHotSpot(QPoint(0, icon.height()))          # the photo's place is where its bottom left corner is dropped
        drag.exec(Qt.DropAction.MoveAction)

    # ---------------------------------------------------------------- dropping in: a photo taken off the map
    def dragEnterEvent(self, event) -> None:
        if self._from_map(event.mimeData()):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if self._from_map(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        if not self._from_map(event.mimeData()):
            return
        try:
            keys = json.loads(bytes(event.mimeData().data(MIME)).decode("utf-8")).get("keys", [])
        except ValueError:
            return
        event.acceptProposedAction()
        paths = [k for k in keys if isinstance(k, str)]
        if paths:
            self.remove_places.emit(paths)

    @staticmethod
    def _from_map(mime: QMimeData) -> bool:
        if not mime.hasFormat(MIME):
            return False
        try:
            return json.loads(bytes(mime.data(MIME)).decode("utf-8")).get("from") == "map"
        except ValueError:
            return False

    def name_of(self, path: str) -> str:
        return os.path.basename(path)

    def shutdown(self) -> None:
        self.pool.shutdown()
