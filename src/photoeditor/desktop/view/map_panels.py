"""The modules beside the map: Image Information, Find Location, Locations and Map Settings - darktable's map view modules of those names (src/libs/map_locations.c,
src/libs/map_settings.c, GPL-3.0), in EFAS's panels."""
from PyQt6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPushButton, QSizePolicy, QSpinBox,
    QTreeWidget, QTreeWidgetItem,
)

from ...features.maps import geo, sources
from ...features.maps import store as map_store
from ...features.settings import logic as settings
from ...theme.tokens import THEME
from .collapsible_panel import CollapsiblePanel


class ElidedLabel(QLabel):
    """A one-line label that shortens its text in the middle to fit (a long folder path must not widen a narrow panel); the whole text is in its tool tip and is what text() gives."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(40)

    def setText(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._elide()

    def text(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide()

    def _elide(self) -> None:
        super().setText(QFontMetrics(self.font()).elidedText(self._full, Qt.TextElideMode.ElideMiddle, max(10, self.width())))


def _label(text: str, muted: bool = False) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    if muted:
        label.setStyleSheet(f"color: {THEME.text_secondary};")
    return label


# ================================================================================================ Image Information
class InfoPanel(CollapsiblePanel):
    """What is known about the photo under the pointer (or the one picked): its name, time, camera and place."""

    FIELDS = (("Name", "name"), ("Folder", "folder"), ("Date/time", "taken"), ("Camera", "camera"), ("Lens", "lens"), ("Latitude", "lat"), ("Longitude", "lon"), ("Elevation", "ele"))

    def __init__(self):
        super().__init__("Image Information", help_text="The photo under the pointer on the map or in the strip, else the first photo picked.", start_expanded=True)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(THEME.space_md)
        self._values: dict[str, QLabel] = {}
        for i, (title, key) in enumerate(self.FIELDS):
            name = QLabel(title)
            name.setStyleSheet(f"color: {THEME.text_secondary};")
            value = ElidedLabel()
            grid.addWidget(name, i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value, i, 1)
            self._values[key] = value
        grid.setColumnStretch(1, 1)
        self.body().addLayout(grid)

    def show_photo(self, row: dict | None, place: map_store.Geo | None, taken: str = "") -> None:
        values = dict.fromkeys(self._values, "")
        if row is not None:
            values.update(name=f"{row.get('name', '')}.{row.get('ext', '')}", folder=row.get("folder", ""), taken=taken or row.get("taken", ""), camera=row.get("camera", ""), lens=row.get("lens", ""))
        if place is not None:
            values.update(lat=geo.latitude_text(place.lat), lon=geo.longitude_text(place.lon), ele=f"{place.ele:.1f} m" if place.ele is not None else "")
        for key, label in self._values.items():
            label.setText(values[key])


# ================================================================================================ Find Location
class FindPanel(CollapsiblePanel):
    """Type a place and press Enter: a list of places comes back, and a click on one goes there on the map (its outline if it is an area, else a pin). Needs the internet."""

    place_chosen = pyqtSignal(object)         # a features.maps.search.Place

    def __init__(self, client):
        super().__init__("Find Location", help_text="Looks a place up with OpenStreetMap's Nominatim service (internet needed). Type a name or an address and press Enter, then click a result: "
                                                    "the map goes there and shows its outline or a pin. An outline can become a location in the Locations module.", start_expanded=True)
        self._client = client
        self._places: list = []
        self._edit = QLineEdit()
        self._edit.setPlaceholderText("find a location")
        self._edit.setToolTip("Type a place name or address and press Enter. The search needs the internet.")
        self._edit.returnPressed.connect(self.search)
        self.body().addWidget(self._edit)
        self._list = QListWidget()
        self._list.setMinimumHeight(70)
        self._list.setMaximumHeight(150)
        self._list.setWordWrap(True)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.setToolTip("The places found. Click one to go there.")
        self._list.itemClicked.connect(self._chosen)
        self._list.itemActivated.connect(self._chosen)
        self.body().addWidget(self._list)
        self._status = _label("", muted=True)
        self.body().addWidget(self._status)
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.timeout.connect(self.search)

    def search(self) -> None:
        text = self._edit.text().strip()
        if not text:
            return
        wait = self._client.wait_seconds()
        if wait > 0:                         # Nominatim allows one search a second: this one goes when the second is over
            self._again.start(int(wait * 1000) + 50)
            return
        self._status.setText("Searching...")
        if not self._client.search(text, self._answer):
            self._status.setText("Wait a moment, then search again.")

    def _answer(self, places: list, error: str) -> None:
        self._list.clear()
        self._places = places
        for place in places:
            item = QListWidgetItem(place.name + ("  (outline)" if place.rings else ""))
            item.setToolTip(place.name)
            self._list.addItem(item)
        self._status.setText(error or ("" if places else "Nothing found."))

    def _chosen(self, item: QListWidgetItem) -> None:
        row = self._list.row(item)
        if 0 <= row < len(self._places):
            self.place_chosen.emit(self._places[row])

    def results(self) -> list:
        return list(self._places)

    def set_text(self, text: str) -> None:
        self._edit.setText(text)


# ================================================================================================ Locations
SHAPE_TIPS = {geo.SHAPE_ELLIPSE: "circle", geo.SHAPE_RECTANGLE: "rectangle", geo.SHAPE_POLYGON: "polygon (the outline chosen in Find Location)"}


def shape_icon(shape: int) -> QIcon:
    """A small drawing of a location's shape (a circle, a rectangle, or an outline), in the text colour."""
    pix = QPixmap(20, 20)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor(THEME.text_primary), 1.7))
    if shape == geo.SHAPE_ELLIPSE:
        painter.drawEllipse(QRectF(3, 3, 14, 14))
    elif shape == geo.SHAPE_RECTANGLE:
        painter.drawRect(QRectF(3, 5, 14, 10))
    else:
        painter.drawPolygon(QPolygonF([QPointF(4, 6), QPointF(11, 3), QPointF(17, 8), QPointF(15, 16), QPointF(7, 17), QPointF(3, 12)]))
    painter.end()
    return QIcon(pix)


class LocationsPanel(CollapsiblePanel):
    """Named areas on the map, as a tree (a '/' or '|' in a name makes levels). A click shows one on the map, Ctrl+click renames it, a right-click has more. Photos inside an area are tagged
    "Locations/<name>"."""

    selected = pyqtSignal(str)               # a location was clicked ("" when it was unclicked)
    new_requested = pyqtSignal(str)          # the parent's name ("" for a top-level location)
    renamed = pyqtSignal(str, str)
    deleted = pyqtSignal(str)
    update_filmstrip = pyqtSignal(str)
    goto_collection = pyqtSignal(str)
    show_all_changed = pyqtSignal(bool)
    shape_changed = pyqtSignal(int)

    def __init__(self):
        super().__init__("Locations", help_text="Named areas on the map. Click one to show it on the map; on the map the wheel inside its shape resizes it (Shift: width, Ctrl: height) and a drag moves it. "
                                                 "Ctrl+click a name to rename it; a '|' or '/' in the name makes levels; clearing a name removes it. Photos inside a location are tagged "
                                                 "Locations/<name>. Right-click for more.", start_expanded=True)
        self._polygon_ok = False
        self._shape = settings.get("map_location_shape")
        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        self._tree.setMinimumHeight(90)
        self._tree.setMaximumHeight(200)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._menu)
        self._tree.itemClicked.connect(self._clicked)
        self._tree.itemChanged.connect(self._edited)
        self._tree.setToolTip("User locations. Click to show or hide a location on the map:\n - the wheel inside its shape resizes it\n - Shift or Ctrl with the wheel changes its width or height\n"
                              " - click inside the shape and drag to move it\n - Ctrl+click a photo to move it from inside the location\nCtrl+click a name to rename it (a | makes levels, "
                              "clearing the name removes the group).\nRight-click for more.")
        self.body().addWidget(self._tree)
        row = QHBoxLayout()
        self._shape_btn = QPushButton()
        self._shape_btn.setFixedWidth(34)
        self._shape_btn.clicked.connect(self._cycle_shape)
        row.addWidget(self._shape_btn)
        self._new = QPushButton("New Location")
        self._new.setToolTip("Add a new location at the centre of the map.")
        self._new.clicked.connect(self._new_clicked)
        row.addWidget(self._new, 1)
        self._all = QCheckBox("Show all")
        self._all.setToolTip("Show all the locations that are on the visible map.")
        self._all.toggled.connect(self.show_all_changed.emit)
        row.addWidget(self._all)
        self.body().addLayout(row)
        self._draw_shape_button()
        self._building = False
        self._editing = ""
        self._was_current = ""

    # ---------------------------------------------------------------- the shape
    def shape(self) -> int:
        return self._shape

    def set_polygon_available(self, ok: bool) -> None:
        """A place with an outline is chosen in Find Location: the polygon shape can be used."""
        self._polygon_ok = ok
        if not ok and self._shape == geo.SHAPE_POLYGON:
            self._shape = geo.SHAPE_ELLIPSE
        self._draw_shape_button()

    def _draw_shape_button(self) -> None:
        self._shape_btn.setIcon(shape_icon(self._shape))
        self._shape_btn.setIconSize(QSize(20, 20))
        self._shape_btn.setToolTip(f"The shape of a new location: {SHAPE_TIPS[self._shape]}. Click to change (circle, rectangle, and polygon once an outline is chosen in Find Location).")

    def _cycle_shape(self) -> None:
        order = [geo.SHAPE_ELLIPSE, geo.SHAPE_RECTANGLE] + ([geo.SHAPE_POLYGON] if self._polygon_ok else [])
        self._shape = order[(order.index(self._shape) + 1) % len(order)] if self._shape in order else geo.SHAPE_ELLIPSE
        if self._shape != geo.SHAPE_POLYGON:
            settings.save({"map_location_shape": self._shape})
        self._draw_shape_button()
        self.shape_changed.emit(self._shape)

    # ---------------------------------------------------------------- the list
    def refresh(self, locations: list[map_store.Location], counts: dict[str, int], select: str = "") -> None:
        """Fill the tree: a level that is only a parent of locations is in italics, a location with photos in it shows how many."""
        self._building = True
        self._tree.clear()
        known = {loc.name for loc in locations}
        nodes: dict[str, QTreeWidgetItem] = {}
        names = sorted({n for loc in locations for n in self._levels(loc.name)}, key=lambda n: [p.casefold() for p in n.split(map_store.SEP)])
        for name in names:
            parts = name.split(map_store.SEP)
            parent = nodes.get(map_store.SEP.join(parts[:-1]))
            item = QTreeWidgetItem(parent or self._tree)
            is_location = name in known
            count = counts.get(name, 0)
            item.setData(0, Qt.ItemDataRole.UserRole, name)
            item.setData(0, Qt.ItemDataRole.UserRole + 1, is_location)
            item.setText(0, parts[-1] + (f" ({count})" if count else ""))
            font = QFont(item.font(0))
            font.setItalic(not is_location)
            item.setFont(0, font)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            nodes[name] = item
        self._tree.expandAll()
        self._building = False
        if select and select in nodes:
            self._tree.setCurrentItem(nodes[select])
            self._was_current = select
        else:
            self._tree.clearSelection()
            self._was_current = ""
        self._sync_new_button()

    @staticmethod
    def _levels(name: str) -> list[str]:
        parts = name.split(map_store.SEP)
        return [map_store.SEP.join(parts[: i + 1]) for i in range(len(parts))]

    def current(self) -> str:
        item = self._tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None and item.isSelected() else ""

    def select(self, name: str) -> None:
        self._building = True
        for item in self._tree.findItems("*", Qt.MatchFlag.MatchWildcard | Qt.MatchFlag.MatchRecursive):
            if item.data(0, Qt.ItemDataRole.UserRole) == name:
                self._tree.setCurrentItem(item)
                break
        else:
            self._tree.clearSelection()
        self._building = False
        self._was_current = name if self._tree.currentItem() is not None and self._tree.currentItem().isSelected() else ""
        self._sync_new_button()

    def _sync_new_button(self) -> None:
        self._new.setText("New Sub-location" if self.current() else "New Location")

    def show_all(self) -> bool:
        return self._all.isChecked()

    def set_show_all(self, on: bool) -> None:
        self._all.setChecked(on)

    # ---------------------------------------------------------------- the mouse and the editing
    def _clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        name = item.data(0, Qt.ItemDataRole.UserRole)
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
            if self._editing:
                return
            self._edit_item(item)
            return
        if self._was_current == name:                     # a click on the chosen location lets it go
            self._tree.clearSelection()
            self._tree.setCurrentItem(None)
            self._was_current = ""
            self.selected.emit("")
        else:
            self._was_current = name
            self.selected.emit(name if item.data(0, Qt.ItemDataRole.UserRole + 1) else "")
        self._sync_new_button()

    def _edit_item(self, item: QTreeWidgetItem) -> None:
        name = item.data(0, Qt.ItemDataRole.UserRole)
        self._editing = name
        self._building = True
        item.setText(0, name.split(map_store.SEP)[-1])
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        self._building = False
        self._tree.editItem(item, 0)

    def _edited(self, item: QTreeWidgetItem, _column: int) -> None:
        if self._building or not self._editing:
            return
        old, self._editing = self._editing, ""
        parts = old.split(map_store.SEP)
        typed = item.text(0).strip()
        if not typed:
            self.deleted.emit(old)
        else:
            new = map_store.clean_name(map_store.SEP.join(parts[:-1] + [typed.replace("|", map_store.SEP)]))
            if new and new != old:
                self.renamed.emit(old, new)

    def _new_clicked(self) -> None:
        self.new_requested.emit(self.current())

    def start_rename(self, name: str) -> None:
        for item in self._tree.findItems("*", Qt.MatchFlag.MatchWildcard | Qt.MatchFlag.MatchRecursive):
            if item.data(0, Qt.ItemDataRole.UserRole) == name:
                self._tree.setCurrentItem(item)
                self._edit_item(item)
                return

    def _menu(self, pos: QPoint) -> None:
        item = self._tree.itemAt(pos)
        if item is None:
            return
        name = item.data(0, Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        menu.addAction("edit location", lambda: self._edit_item(item))
        menu.addAction("delete location", lambda: self.deleted.emit(name))
        menu.addAction("update filmstrip", lambda: self.update_filmstrip.emit(name))
        menu.addAction("go to collection (Workbench)", lambda: self.goto_collection.emit(name))
        menu.exec(self._tree.viewport().mapToGlobal(pos))


# ================================================================================================ Map Settings
class MapSettingsPanel(CollapsiblePanel):
    """The map's source and how photos are drawn on it (darktable's map settings). Every change is kept and takes effect at once."""

    changed = pyqtSignal(str)                # the setting that changed

    THUMBS = (("thumbnails", "thumbnails"), ("count", "count"), ("none", "none"))

    def __init__(self):
        super().__init__("Map Settings", help_text="Which map to draw and how the photos are drawn on it. Some map sources may not work. "
                                                    "Ctrl+S turns 'filtered images' on and off, Shift+S goes through the thumbnail display choices.", start_expanded=False)
        self._source = QComboBox()
        self._source.addItems(sources.names())
        self._source.setToolTip("Select the source of the map. Some entries might not work.")
        self._source.setCurrentText(settings.get("map_source"))
        self._source.currentTextChanged.connect(lambda text: self._save("map_source", text))
        self.body().addWidget(_label("Map source"))
        self.body().addWidget(self._source)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        self._outline = self._spin(grid, 0, "Max polygon points", "map_max_outline", 0, 1000000, "The most points of a place's outline that Find Location will draw: a country's outline has "
                                   "50,000 to 150,000. Past this a place is shown as a pin. 10000 is the default.")
        self._osd = self._check(grid, 1, "Show OSD", "map_show_osd", "Show the arrows, zoom buttons, scale, coordinates and credit on the map.")
        self._filtered = self._check(grid, 2, "Filtered images", "map_filter_images", "Show only the photos of the Workbench's list on the map. Off: every photo in the library that has a place. (Ctrl+S)")
        self._max = self._spin(grid, 3, "Max images", "map_max_images", 1, 10000, "The most markers drawn on the map at once.")
        self._factor = self._spin(grid, 4, "Group size factor", "map_group_factor", 1, 400, "How big an area photos are grouped in: the larger, the more photos join one marker.")
        self._min = self._spin(grid, 5, "Min images per group", "map_min_group", 1, 100, "How many photos have to be at one place to make a group.")
        self.body().addLayout(grid)
        self.body().addWidget(_label("Thumbnail display"))
        self._thumbs = QComboBox()
        for text, data in self.THUMBS:
            self._thumbs.addItem(text, data)
        self._thumbs.setCurrentIndex(max(0, self._thumbs.findData(settings.get("map_thumbnails"))))
        self._thumbs.setToolTip("What a marker shows: the photo's thumbnail with a count, only the count (the thumbnail when the pointer is over it), or nothing. (Shift+S)")
        self._thumbs.currentIndexChanged.connect(lambda _i: self._save("map_thumbnails", self._thumbs.currentData()))
        self.body().addWidget(self._thumbs)
        self.enable_reset_button("Put the map settings back to what they were at the start").clicked.connect(lambda _c=False: self.reset())

    def _spin(self, grid: QGridLayout, row: int, title: str, key: str, low: int, high: int, tip: str) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(settings.get(key))
        spin.setToolTip(tip)
        spin.valueChanged.connect(lambda value, k=key: self._save(k, value))
        label = QLabel(title)
        label.setToolTip(tip)
        grid.addWidget(label, row, 0)
        grid.addWidget(spin, row, 1)
        return spin

    def _check(self, grid: QGridLayout, row: int, title: str, key: str, tip: str) -> QCheckBox:
        box = QCheckBox(title)
        box.setChecked(settings.get(key))
        box.setToolTip(tip)
        box.toggled.connect(lambda on, k=key: self._save(k, on))
        grid.addWidget(box, row, 0, 1, 2)
        return box

    def _save(self, key: str, value) -> None:
        settings.save({key: value})
        self.changed.emit(key)

    def reset(self) -> None:
        for key, widget in (("map_max_outline", self._outline), ("map_max_images", self._max), ("map_group_factor", self._factor), ("map_min_group", self._min)):
            widget.setValue(settings.DEFAULTS[key])
        self._osd.setChecked(settings.DEFAULTS["map_show_osd"])
        self._filtered.setChecked(settings.DEFAULTS["map_filter_images"])
        self._thumbs.setCurrentIndex(self._thumbs.findData(settings.DEFAULTS["map_thumbnails"]))
        self._source.setCurrentText(settings.DEFAULTS["map_source"])

    def toggle_filtered(self) -> None:
        self._filtered.setChecked(not self._filtered.isChecked())

    def cycle_thumbnails(self) -> None:
        self._thumbs.setCurrentIndex((self._thumbs.currentIndex() + 1) % self._thumbs.count())

    def set_source_name(self, name: str) -> None:
        self._source.setCurrentText(name)
