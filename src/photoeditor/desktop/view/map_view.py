"""The Maps view: a world map with the photos that have a place pinned on it, and the means to give photos a place. After darktable's map view (src/views/map.c, GPL-3.0).

In the middle the map, with a strip of photos under it. Drag a photo from the strip onto the map to give it a place; drag a marker to move its photo (Shift: its whole group); drag a photo from
the map back onto the strip to take its place off. Ctrl+Z and Ctrl+Y undo and redo every move, for as long as you stay in the view. On the left, Image Information; on the right, Find
Location, Locations, Map Settings and Geotagging."""
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ...features.datadir import MAP_TILES_DIR, app_data_dir
from ...features.maps import cluster, geo, gpx as map_gpx, sources, timeshift
from ...features.maps import search as map_search
from ...features.maps import store as map_store
from ...features.maps.undo import Step, UndoStack
from ...features.persistence import edit_store
from ...features.settings import logic as settings
from ...theme.tokens import THEME
from ..map_search_client import NominatimClient
from ..map_tiles import TileStore
from .collapsible_panel import CollapsiblePanel
from .map_filmstrip import MapFilmstrip
from .map_geotag_panel import GeotagPanel
from .map_panels import FindPanel, InfoPanel, LocationsPanel, MapSettingsPanel
from .map_widget import LocationShape, MapWidget


def _nothing(*_args) -> None:
    return None


@dataclass
class MapHost:
    """What the Maps view needs from the program around it."""

    conn: Callable[[], object]                                  # the editor's database
    all_rows: Callable[[], list[dict]]                          # every photo of the library: rows of the Workbench
    shown_rows: Callable[[], list[dict]]                        # the photos of the Workbench's list now
    selected_paths: Callable[[], list[str]]                     # the photos picked in the Workbench
    open_photo: Callable[[str], None] = _nothing
    show_workbench: Callable[[str], None] = _nothing            # go to the Workbench with this search
    set_tags: Callable[[list[str], list[str], list[str]], None] = _nothing    # (photos, tags to add, tags to take off)
    delete_tag: Callable[[str], None] = _nothing
    rename_tag: Callable[[str, str], None] = _nothing
    reload_rows: Callable[[], None] = _nothing                  # read the library again
    places_changed: Callable[[list[str]], None] = _nothing      # photos got another place
    times_changed: Callable[[list[str]], None] = _nothing       # photos got another time
    thumb_cache_dir: str | None = None
    tiles_dir: str = ""
    fetch_tiles: bool = True
    client: object = None                                       # something with search(text, done) and wait_seconds() (Nominatim); made when left out


def _scroll(widget: QWidget, width: int) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(widget)
    area.setFixedWidth(max(width, widget.minimumSizeHint().width() + area.verticalScrollBar().sizeHint().width() + 2))
    return area


class MapView(QWidget):
    places_changed = pyqtSignal(list)

    def __init__(self, host: MapHost, parent: QWidget | None = None):
        super().__init__(parent)
        self._host = host
        self._undo = UndoStack()
        self._places: dict[str, map_store.Geo] = {}
        self._rows: dict[str, dict] = {}
        self._shown: set[str] = set()
        self._times: dict[str, str] = {}
        self._locations: list[map_store.Location] = []
        self._main: map_store.Location | None = None
        self._found: map_search.Place | None = None
        self._gpx: map_gpx.Gpx | None = None
        self._matching: dict[str, datetime] = {}
        self._strip_filter: tuple[str, set[str]] | None = None
        self._active = False
        self._retag = QTimer(self)
        self._retag.setSingleShot(True)
        self._retag.setInterval(300)
        self._retag.timeout.connect(self._retag_main)

        self._store = TileStore(host.tiles_dir or os.path.join(app_data_dir(), MAP_TILES_DIR), self)
        self._store.fetching = False                  # the network is used only while the view is on screen
        self._map = MapWidget(self._store)
        self._strip = MapFilmstrip(host.thumb_cache_dir)
        self._info = InfoPanel()
        self._find = FindPanel(host.client or NominatimClient(self))
        self._locs = LocationsPanel()
        self._settings = MapSettingsPanel()
        self._geotag = GeotagPanel()
        self._view_timer = QTimer(self)             # (the map says "changed" a lot while it is moved: the markers are worked out once it has settled, as darktable does after 100 ms)
        self._view_timer.setSingleShot(True)
        self._view_timer.setInterval(100)
        self._view_timer.timeout.connect(self._view_settled)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self._save_view)
        self._build()
        self._wire()
        self._apply_settings()

    # ---------------------------------------------------------------- building
    def _build(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(THEME.space_md, THEME.space_md, 2, THEME.space_md)
        column.setSpacing(THEME.space_sm)
        self._collection = CollapsiblePanel("Collection", help_text="The map shows the photos of the Workbench's list when 'Filtered images' is on in Map Settings, else every photo in the library "
                                                                    "that has a place. The strip under the map shows the Workbench's list. Change the list in the Workbench.", start_expanded=True)
        self._collection_text = QLabel("")
        self._collection_text.setWordWrap(True)
        self._collection.body().addWidget(self._collection_text)
        choose = QPushButton("Choose in Workbench")
        choose.setToolTip("Go to the Workbench to change the list of photos.")
        choose.clicked.connect(lambda: self._host.show_workbench(""))
        self._collection.body().addWidget(choose)
        column.addWidget(self._collection)
        column.addWidget(self._info)
        column.addStretch(1)
        outer.addWidget(_scroll(left, 275))
        middle = QVBoxLayout()
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(0)
        middle.addWidget(self._map, 1)
        self._status = QLabel("")
        self._status.setWordWrap(True)
        self._status.setStyleSheet(f"color: {THEME.text_secondary}; padding: 2px 6px;")
        self._status.hide()
        middle.addWidget(self._status)
        self._note = QWidget()
        note_row = QHBoxLayout(self._note)
        note_row.setContentsMargins(6, 2, 6, 2)
        self._note_text = QLabel("")
        note_row.addWidget(self._note_text, 1)
        back = QPushButton("Back to the Workbench's list")
        back.clicked.connect(lambda: self._set_strip_filter(None))
        note_row.addWidget(back)
        self._note.hide()
        middle.addWidget(self._note)
        middle.addWidget(self._strip)
        outer.addLayout(middle, 1)
        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(2, THEME.space_md, THEME.space_md, THEME.space_md)
        column.setSpacing(THEME.space_sm)
        for panel in (self._find, self._locs, self._settings, self._geotag):
            column.addWidget(panel)
        column.addStretch(1)
        outer.addWidget(_scroll(right, 315))

    def _wire(self) -> None:
        m = self._map
        m.view_changed.connect(self._on_view_changed)
        m.images_dropped.connect(self._dropped)
        m.marker_opened.connect(lambda key: self._host.open_photo(key))
        m.marker_hovered.connect(self._hovered)
        m.marker_leafed.connect(lambda _old, new: self._hovered(new))
        m.location_edited.connect(self._location_edited)
        m.location_picked.connect(self._location_picked)
        m.pointer_moved.connect(lambda lat, lon: m.toast(geo.coordinates_text(lat, lon)))
        m.set_thumbnails(self._thumbnail)
        self._strip.pool.thumb_ready.connect(lambda _p: m.update())
        self._strip.selection_changed.connect(self._selection_changed)
        self._strip.activated_path.connect(self._center_on_photo)
        self._strip.remove_places.connect(lambda paths: self._set_places({p: None for p in paths}, f"take the place off {len(paths)} photo{'s' if len(paths) != 1 else ''}"))
        self._strip.hovered.connect(self._hovered)
        self._store.offline_changed.connect(self._offline_changed)
        self._settings.changed.connect(self._setting_changed)
        self._find.place_chosen.connect(self._find_chosen)
        lp = self._locs
        lp.selected.connect(self._location_selected)
        lp.new_requested.connect(self._location_new)
        lp.renamed.connect(self._location_renamed)
        lp.deleted.connect(self._location_deleted)
        lp.update_filmstrip.connect(self._location_to_strip)
        lp.goto_collection.connect(self._location_to_workbench)
        lp.show_all_changed.connect(lambda _on: self._update_other_locations())
        gt = self._geotag
        gt.changed.connect(self._recount)       # (a typed time, offset or time zone: the counts are worked out again; only another choice of photos reads their times afresh)
        gt.apply_offset.connect(self._apply_offset)
        gt.apply_datetime.connect(self._apply_datetime)
        gt.apply_gpx.connect(self._apply_gpx)
        gt.gpx_chosen.connect(self.load_gpx)
        gt.tracks_toggled.connect(self._tracks_changed)
        gt.preview_toggled.connect(lambda _on: self._recount())
        gt.select_matching.connect(self._select_matching)
        gt.view_tracks.connect(self._fit_tracks)

    # ---------------------------------------------------------------- the view coming and going
    def enter(self) -> None:
        """The Maps view is on screen: read what is there, get the map going and look at the photos that are picked (or the list)."""
        self._active = True
        self._undo.clear()
        self._store.fetching = self._host.fetch_tiles
        self.reload()
        QTimer.singleShot(50, self._display_selected)

    def leave(self) -> None:
        """No more network while out of the view, no undo for what was done, and the chosen location is let go (darktable does all three)."""
        self._active = False
        self._store.fetching = False
        self._store.clear_queue()
        self._undo.clear()
        self._save_view()
        self._main = None
        self._locs.select("")
        self._map.set_main_location(None)

    def shutdown(self) -> None:
        self._store.shutdown()
        self._strip.shutdown()

    def reload(self, recenter: bool = False) -> None:
        """Read the photos, their places, the corrected times and the locations again (recenter: and go to the photos, as when the list changes in darktable)."""
        conn = self._host.conn()
        rows = self._host.all_rows()
        self._rows = {r["path"]: r for r in rows}
        self._places = map_store.positions(conn, rows)
        self._times = map_store.saved_times(conn)
        self._shown = {r["path"] for r in self._host.shown_rows()}
        self._locations = map_store.list_locations(conn)
        self._refresh_strip()
        self._refresh_locations()
        self._schedule_markers()
        if recenter and self._active and self._main is None:        # (not while a location is chosen: darktable leaves the map where it is then)
            self._display_selected()

    def _refresh_strip(self) -> None:
        shown = self._host.shown_rows()
        if self._strip_filter is not None:
            wanted = self._strip_filter[1]
            shown = [r for r in self._rows.values() if r["path"] in wanted]
        self._strip.set_rows(shown, set(self._places))
        with_place = sum(1 for r in shown if r["path"] in self._places)
        self._collection_text.setText(f"{len(shown):,} photo{'s' if len(shown) != 1 else ''} in the list, {with_place:,} with a place. "
                                      f"{len(self._places):,} photo{'s' if len(self._places) != 1 else ''} in the library {'has' if len(self._places) == 1 else 'have'} a place.")

    def _display_selected(self) -> None:
        """Go to the picked photos; failing that the photos of the list; failing that, where the map was left (darktable's _view_map_display_selected)."""
        if not self._active:
            return
        if self._center_on_paths(self._strip.selected_paths()) or self._center_on_paths(self._strip.paths()):
            return
        self._map.set_view(settings.get("map_lat"), settings.get("map_lon"), settings.get("map_zoom"))

    def _center_on_paths(self, paths: list[str]) -> bool:
        places = [self._places[p] for p in paths if p in self._places]
        if not places:
            return False
        south, north = min(g.lat for g in places), max(g.lat for g in places)
        west, east = min(g.lon for g in places), max(g.lon for g in places)
        self._map.fit_box(south, west, north, east)
        # now the zoom is set a marker's width gives some room (the photo's picture is drawn up and to the right of its place)
        dlat, dlon = self._map.pixels_to_angles((south + north) / 2, (west + east) / 2, cluster.THUMB_SIZE)
        self._map.fit_box(geo.clamp(south - 0.2 * dlat, -90, 90), geo.clamp(west - 0.2 * dlon, -180, 180), geo.clamp(north + 1.0 * dlat, -90, 90), geo.clamp(east + 1.0 * dlon, -180, 180))
        return True

    def _center_on_photo(self, path: str) -> None:
        place = self._places.get(path)
        if place is not None:
            self._map.set_view(place.lat, place.lon)

    # ---------------------------------------------------------------- settings
    def _apply_settings(self) -> None:
        source = sources.by_name(settings.get("map_source"))
        self._map.set_source(source)
        self._map.set_osd(settings.get("map_show_osd"))
        self._map.set_mode(settings.get("map_thumbnails"))
        self._map.set_view(settings.get("map_lat"), settings.get("map_lon"), settings.get("map_zoom"))

    def _setting_changed(self, key: str) -> None:
        if key == "map_source":
            self._map.set_source(sources.by_name(settings.get("map_source")))
        elif key == "map_show_osd":
            self._map.set_osd(settings.get("map_show_osd"))
        elif key == "map_thumbnails":
            self._map.set_mode(settings.get("map_thumbnails"))
            self._schedule_markers()
        elif key == "map_max_outline":
            return
        else:
            self._schedule_markers()

    def _thumbnail(self, path: str):
        pix = self._strip.pool.pixmap(path)
        if pix is None:
            self._strip.pool.request(path)
        return pix

    def _offline_changed(self, offline: bool) -> None:
        self._status.setText("The map pictures could not be loaded (is the internet on?). The parts of the map you have looked at before still show." if offline else "")
        self._status.setVisible(offline)

    # ---------------------------------------------------------------- the markers
    def _on_view_changed(self) -> None:
        self._view_timer.start()
        self._save_timer.start()
        self._store.clear_queue()
        self._update_other_locations()

    def _view_settled(self) -> None:
        self._update_markers()

    def _schedule_markers(self) -> None:
        self._view_timer.start()

    def _compute_markers(self) -> list[cluster.Marker]:
        """The markers for the part of the map in view (darktable's _view_map_changed_callback_delayed)."""
        north, south, west, east = self._map.bbox()
        filtered = settings.get("map_filter_images")
        items = [(path, g.lat, g.lon) for path, g in self._places.items()
                 if south <= g.lat <= north and west <= g.lon <= east and (not filtered or path in self._shown)]
        items.sort(key=lambda it: it[0])
        markers = cluster.markers_for(items, (north, south, west, east), self._map.zoom(), settings.get("map_group_factor"), settings.get("map_min_group"),
                                      set(self._strip.selected_paths()))
        if settings.get("map_thumbnails") == "thumbnails":
            markers = markers[:settings.get("map_max_images")]
        return markers

    def _update_markers(self) -> None:
        self._map.set_markers(self._compute_markers())
        self._update_other_locations()

    def _save_view(self) -> None:
        lat, lon = self._map.centre()
        settings.save({"map_lat": lat, "map_lon": lon, "map_zoom": self._map.zoom()})

    # ---------------------------------------------------------------- pointing at photos
    def _hovered(self, path: str) -> None:
        path = path or (self._strip.selected_paths()[0] if self._strip.selected_paths() else "")
        self._info.show_photo(self._rows.get(path), self._places.get(path), self._taken_text(path))

    def _selection_changed(self) -> None:
        self._update_markers()
        self._hovered("")
        self._geotag_changed()

    def selected(self) -> list[str]:
        return self._strip.selected_paths()

    # ---------------------------------------------------------------- giving photos places
    def _dropped(self, keys: list[str], lat: float, lon: float) -> None:
        keys = [k for k in keys if k in self._rows]
        if keys:
            self._set_places({k: map_store.Geo(lat, lon) for k in keys}, f"move {len(keys)} photo{'s' if len(keys) != 1 else ''} on the map")

    def _set_places(self, places: dict[str, map_store.Geo | None], label: str) -> None:
        """Give photos a place (a Geo) or take theirs off (None) and remember it for Undo (darktable's dt_image_set_locations)."""
        if not places:
            return
        conn = self._host.conn()
        paths = list(places)
        before = map_store.snapshot(conn, paths)
        map_store.set_places(conn, places)
        after = map_store.snapshot(conn, paths)
        if before != after:
            self._undo.push(Step("places", label, before, after))
        self._after_places(paths)

    def _after_places(self, paths: list[str]) -> None:
        conn = self._host.conn()
        saved = map_store.saved_places(conn)
        keyed = {map_store.norm(p): g for p, g in saved.items()}
        for path in paths:
            key = map_store.norm(path)
            if key in keyed:
                place = keyed[key]
            else:
                place = None      # (only a place given on the map counts: a camera's own GPS is discarded)
            if place is None:
                self._places.pop(path, None)
            else:
                self._places[path] = place
        self._strip.set_placed(set(self._places))
        self._retag_photos(paths)
        self._update_markers()
        self._hovered("")
        self._recount()
        self._host.places_changed(paths)
        self.places_changed.emit(paths)

    # ---------------------------------------------------------------- undo and redo
    def undo(self) -> bool:
        step = self._undo.undo()
        if step is None:
            self._map.toast("nothing to undo")
            return False
        self._put_back(step.kind, step.before)
        self._map.toast(f"undone: {step.label}")
        return True

    def redo(self) -> bool:
        step = self._undo.redo()
        if step is None:
            self._map.toast("nothing to redo")
            return False
        self._put_back(step.kind, step.after)
        self._map.toast(f"redone: {step.label}")
        return True

    def can_undo(self) -> bool:
        return self._undo.can_undo()

    def can_redo(self) -> bool:
        return self._undo.can_redo()

    def _put_back(self, kind: str, state: dict) -> None:
        conn = self._host.conn()
        if kind == "places":
            map_store.restore(conn, state)
            self._after_places(list(state))
        else:
            map_store.set_times(conn, state)
            self._times = map_store.saved_times(conn)
            self._host.times_changed(list(state))
            self._geotag_changed()
            self._hovered("")

    # ---------------------------------------------------------------- locations
    def _refresh_locations(self, select: str = "") -> None:
        counts = edit_store.dictionary_counts(self._host.conn())
        self._locs.refresh(self._locations, {loc.name: counts.get(loc.tag, 0) for loc in self._locations}, select or (self._main.name if self._main else ""))

    def _shape_of(self, loc: map_store.Location) -> LocationShape:
        return LocationShape(loc.name, loc.shape, loc.lat, loc.lon, loc.delta1, loc.delta2, loc.ratio, loc.rings)

    def _location_selected(self, name: str) -> None:
        loc = next((l for l in self._locations if l.name == name), None) if name else None
        self._main = loc
        if loc is None:
            self._map.set_main_location(None)
            self._update_other_locations()
            return
        north, south, west, east = self._map.bbox()
        if loc.shape == geo.SHAPE_POLYGON and loc.rings:
            lat0, lon0, lat1, lon1 = geo.box_of([p for ring in loc.rings for p in ring])
            self._map.fit_box(lat0, lon0, lat1, lon1)
        elif not (south <= loc.lat <= north and west <= loc.lon <= east):       # a location out of sight is brought into it
            self._map.set_view(loc.lat, loc.lon)
        self._map.set_main_location(self._shape_of(loc))
        self._update_other_locations()

    def _location_picked(self, name: str) -> None:
        self._locs.select(name)
        self._location_selected(name)

    def _location_new(self, parent: str) -> None:
        conn = self._host.conn()
        base = map_store.unique_name(conn, (parent + map_store.SEP if parent else "") + "new location")
        shape = self._locs.shape()
        lat, lon = self._map.centre()
        if shape == geo.SHAPE_POLYGON and self._found is not None and self._found.rings:
            lat0, lon0, lat1, lon1 = geo.box_of([p for ring in self._found.rings for p in ring])
            loc = map_store.Location(base, geo.SHAPE_POLYGON, (lon0 + lon1) / 2, (lat0 + lat1) / 2, (lon1 - lon0) / 2, (lat1 - lat0) / 2, 1.0, self._found.rings)
            self._map.fit_box(lat0, lon0, lat1, lon1)
        else:
            dlat, dlon = self._map.pixels_to_angles(lat, lon, cluster.THUMB_SIZE)       # starts as big as a photo on the map
            ratio = geo.angles_ratio(lat, lon, self._map.zoom())
            loc = map_store.Location(base, shape if shape != geo.SHAPE_POLYGON else geo.SHAPE_ELLIPSE, lon, lat, dlon, dlon / ratio, ratio)
        map_store.save_location(conn, loc)
        self._locations = map_store.list_locations(conn)
        self._main = next(l for l in self._locations if l.name == loc.name)
        self._refresh_locations(self._main.name)
        self._map.set_main_location(self._shape_of(self._main))
        self._retag_location(self._main)
        self._locs.start_rename(self._main.name)

    def _location_edited(self) -> None:
        """The chosen location was moved or resized on the map: it is kept, and the photos inside it are tagged again a moment after the last change."""
        shape = self._map.main_location()
        if shape is None or self._main is None:
            return
        self._main.lat, self._main.lon, self._main.delta1, self._main.delta2, self._main.ratio = shape.lat, shape.lon, shape.delta1, shape.delta2, shape.ratio
        map_store.save_location(self._host.conn(), self._main)
        self._retag.start()

    def _retag_main(self) -> None:
        if self._main is not None:
            self._retag_location(self._main)
            self._refresh_locations()

    def _location_renamed(self, old: str, new: str) -> None:
        conn = self._host.conn()
        moves = map_store.rename_location(conn, old, new)
        if not moves:
            self._map.toast(f"location name '{new}' already exists")
        else:
            self._host.rename_tag(map_store.location_tag(old), map_store.location_tag(new))
            self._locations = map_store.list_locations(conn)
            if self._main is not None and (self._main.name == old or self._main.name.startswith(old + map_store.SEP)):
                renamed = new + self._main.name[len(old):]
                self._main = next((l for l in self._locations if l.name == renamed), None)
                self._map.set_main_location(self._shape_of(self._main) if self._main is not None else None)
        self._refresh_locations(self._main.name if self._main else "")

    def _location_deleted(self, name: str) -> None:
        conn = self._host.conn()
        gone = map_store.delete_location(conn, name, with_children=True)
        for each in gone:
            self._host.delete_tag(map_store.location_tag(each))
        self._locations = map_store.list_locations(conn)
        if self._main is not None and self._main.name in gone:
            self._main = None
            self._map.set_main_location(None)
        self._refresh_locations()
        self._update_other_locations()

    def _update_other_locations(self) -> None:
        if not self._locs.show_all():
            self._map.set_other_locations([])
            return
        north, south, west, east = self._map.bbox()
        visible = [l for l in self._locations if l.lat + l.delta2 > south and l.lat - l.delta2 < north and l.lon + l.delta1 > west and l.lon - l.delta1 < east]
        self._map.set_other_locations([self._shape_of(l) for l in visible])

    def photos_in_location(self, loc: map_store.Location) -> list[str]:
        return map_store.photos_in(loc, self._places)

    def _retag_location(self, loc: map_store.Location) -> None:
        """The photos inside a location carry its tag, and no others do (darktable's dt_map_location_update_images)."""
        conn = self._host.conn()
        inside = set(self.photos_in_location(loc))
        have = set(edit_store.tag_paths(conn, loc.tag))
        if inside - have:
            self._host.set_tags(sorted(inside - have), [loc.tag], [])
        if have - inside:
            self._host.set_tags(sorted(have - inside), [], [loc.tag])

    def _retag_photos(self, paths: list[str]) -> None:
        """Some photos moved: each is tagged with the locations it is now in and not with the others (darktable's dt_map_location_update_locations)."""
        if not self._locations:
            return
        conn = self._host.conn()
        for loc in self._locations:
            inside = {p for p in paths if p in self._places and loc.contains(self._places[p])}
            have = set(edit_store.tag_paths(conn, loc.tag)) & set(paths)
            if inside - have:
                self._host.set_tags(sorted(inside - have), [loc.tag], [])
            if have - inside:
                self._host.set_tags(sorted(have - inside), [], [loc.tag])
        self._refresh_locations()

    def _location_to_strip(self, name: str) -> None:
        loc = next((l for l in self._locations if l.name == name), None)
        paths = set(self.photos_in_location(loc)) if loc is not None else set()
        for other in self._locations:       # a group: the photos of the locations inside it too
            if other.name.startswith(name + map_store.SEP):
                paths |= set(self.photos_in_location(other))
        self._set_strip_filter((name, paths))

    def _set_strip_filter(self, state: tuple[str, set[str]] | None) -> None:
        self._strip_filter = state
        self._note.setVisible(state is not None)
        if state is not None:
            self._note_text.setText(f"The strip shows the {len(state[1]):,} photo{'s' if len(state[1]) != 1 else ''} in {state[0]}.")
        self._refresh_strip()

    def _location_to_workbench(self, name: str) -> None:
        self._host.show_workbench(f'tag:"{map_store.location_tag(name)}"')

    # ---------------------------------------------------------------- Find Location
    def _find_chosen(self, place: map_search.Place) -> None:
        """Go to a place that was found: its outline if that is not too big to draw, else a pin."""
        self._found = place
        outline = map_search.outline_fits(place, settings.get("map_max_outline"))
        self._map.set_outline(place.rings if outline else [])
        self._map.set_pin(None if outline else (place.lat, place.lon))
        self._locs.set_polygon_available(outline)
        south, west, north, east = place.box
        self._map.fit_box(south, west, north, east)

    # ---------------------------------------------------------------- Geotagging: times
    def _taken_text(self, path: str) -> str:
        row = self._rows.get(path)
        if not path or row is None:
            return ""
        return self._times.get(map_store.norm(path)) or row.get("taken", "")

    def _taken_of(self, path: str) -> datetime | None:
        return timeshift.parse_time(self._taken_text(path))

    def _picked(self) -> list[str]:
        return [p for p in self._strip.selected_paths() if p in self._rows]

    def _geotag_changed(self) -> None:
        picked = self._picked()
        first = next((t for t in (self._taken_of(p) for p in picked) if t is not None), None)
        self._geotag.show_times(first, len(picked))
        self._recount()

    def _set_times(self, times: dict[str, datetime], label: str) -> None:
        conn = self._host.conn()
        paths = list(times)
        before = map_store.snapshot_times(conn, paths)
        map_store.set_times(conn, {p: timeshift.store_time(t) for p, t in times.items()})
        after = map_store.snapshot_times(conn, paths)
        if before != after:
            self._undo.push(Step("times", label, before, after))
        self._times = map_store.saved_times(conn)
        self._host.times_changed(paths)

    def _apply_offset(self) -> None:
        delta = self._geotag.offset()
        picked = self._picked()
        times = {p: t + delta for p in picked if (t := self._taken_of(p)) is not None}
        if not times or not delta:
            return
        self._set_times(times, f"apply an offset to {len(times)} photo{'s' if len(times) != 1 else ''}")
        self._geotag.clear_offset()
        self._geotag_changed()

    def _apply_datetime(self) -> None:
        new = self._geotag.new_time()
        picked = self._picked()
        if new is None or not picked:
            return
        self._set_times({p: new for p in picked}, f"set the date/time of {len(picked)} photo{'s' if len(picked) != 1 else ''}")
        self._geotag.clear_offset()
        self._geotag_changed()

    # ---------------------------------------------------------------- Geotagging: the GPX file
    def load_gpx(self, path: str) -> bool:
        try:
            self._gpx = map_gpx.load(path)
        except map_gpx.GpxError as err:
            self._map.toast(str(err))
            return False
        self._geotag.show_file(path)
        self._geotag.set_tracks(self._gpx.segments, [0] * len(self._gpx.segments), self._geotag.timezone())
        self._geotag.set_shown_tracks(list(range(len(self._gpx.segments))))
        self._fit_tracks()
        self._recount()
        return True

    def _shown_segments(self) -> list[map_gpx.Segment]:
        if self._gpx is None:
            return []
        return [self._gpx.segments[i] for i in self._geotag.shown_tracks() if i < len(self._gpx.segments)]

    def _tracks_changed(self) -> None:
        self._map.set_tracks([map_gpx.segment_points(self._gpx, seg.id) for seg in self._shown_segments()] if self._gpx else [])
        self._recount()

    def _fit_tracks(self) -> None:
        points = [(p.lat, p.lon) for seg in self._shown_segments() for p in self._gpx.points if p.seg == seg.id] if self._gpx else []
        if points:
            south, west, north, east = geo.box_of(points)
            self._map.fit_box(south, west, north, east)

    def _recount(self) -> None:
        """Work out which picked photos fall on which track, with the offset and the time zone as they are now."""
        picked = self._picked()
        self._matching = {}
        if self._gpx is None or not self._gpx.segments:
            self._geotag.set_matching(0, len(picked))
            self._map.set_extra_markers([])
            return
        zone, offset = self._geotag.timezone(), self._geotag.offset()
        owners, utc = [], []
        for path in picked:
            taken = self._taken_of(path)
            if taken is not None:
                owners.append(path)
                utc.append(timeshift.to_utc(taken, zone, offset))
        counts, which = map_gpx.count_per_segment(self._gpx, utc)
        self._geotag.set_counts(counts)
        shown = set(self._geotag.shown_tracks())
        self._matching = {owners[i]: utc[i] for i in range(len(owners)) if which[i] in shown}
        self._geotag.set_matching(len(self._matching), len(picked))
        self._map.set_extra_markers(self._preview_markers() if self._geotag.preview() else [])

    def _gpx_places(self) -> dict[str, map_store.Geo]:
        """Where the track puts each matching photo."""
        out: dict[str, map_store.Geo] = {}
        for path, when in self._matching.items():
            found, spot = map_gpx.location_at(self._gpx, when)
            if found and spot is not None:
                out[path] = map_store.Geo(spot[0], spot[1], spot[2])
        return out

    def _preview_markers(self) -> list[cluster.Marker]:
        groups: dict[tuple[float, float], list[str]] = {}
        for path, g in sorted(self._gpx_places().items(), key=lambda kv: self._matching[kv[0]]):
            groups.setdefault((round(g.lat, 7), round(g.lon, 7)), []).append(path)
        return [cluster.Marker(paths[0], lat, lon, -1, len(paths), True, False, paths) for (lat, lon), paths in groups.items()]

    def _select_matching(self) -> None:
        self._strip.select_paths(list(self._matching))

    def _apply_gpx(self) -> None:
        """Give the matching photos the places the track had, after moving their times by the offset when there is one (two steps for Undo, as darktable's)."""
        if self._gpx is None or not self._matching:
            return
        places = self._gpx_places()
        offset = self._geotag.offset()
        if offset:
            times = {p: t + offset for p in self._matching if (t := self._taken_of(p)) is not None}
            self._set_times(times, f"apply an offset to {len(times)} photo{'s' if len(times) != 1 else ''}")
            self._geotag.clear_offset()
        count = len(places)
        self._set_places(places, f"apply a GPX track to {count} photo{'s' if count != 1 else ''}")
        self._map.toast(f"applied matched GPX location onto {count} image{'s' if count != 1 else ''}")
        self._geotag_changed()

    # ---------------------------------------------------------------- keys
    def keyPressEvent(self, event) -> None:
        mods, key = event.modifiers(), event.key()
        ctrl, shift = bool(mods & Qt.KeyboardModifier.ControlModifier), bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if ctrl and key == Qt.Key.Key_Z and not shift:
            self.undo()
        elif ctrl and (key == Qt.Key.Key_Y or (key == Qt.Key.Key_Z and shift)):
            self.redo()
        elif ctrl and key == Qt.Key.Key_F:
            self.toggle_filmstrip()
        elif ctrl and key == Qt.Key.Key_S:
            self._settings.toggle_filtered()
        elif shift and not ctrl and key == Qt.Key.Key_S:
            self._settings.cycle_thumbnails()
        else:
            return super().keyPressEvent(event)
        event.accept()

    def toggle_filmstrip(self) -> None:
        on = not self._strip.isVisible()
        self._strip.setVisible(on)
        settings.save({"map_filmstrip": on})

    # ---------------------------------------------------------------- for tests and the window
    @property
    def map_widget(self) -> MapWidget:
        return self._map

    @property
    def strip(self) -> MapFilmstrip:
        return self._strip

    @property
    def geotag(self) -> GeotagPanel:
        return self._geotag

    @property
    def locations_panel(self) -> LocationsPanel:
        return self._locs

    @property
    def find_panel(self) -> FindPanel:
        return self._find

    @property
    def settings_panel(self) -> MapSettingsPanel:
        return self._settings

    @property
    def info_panel(self) -> InfoPanel:
        return self._info

    def place_of(self, path: str) -> map_store.Geo | None:
        return self._places.get(path)

    def locations(self) -> list[map_store.Location]:
        return list(self._locations)
