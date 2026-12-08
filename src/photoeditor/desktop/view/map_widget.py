"""The map: tiles, the markers of photos, locations, tracks and a found place drawn over them, and the mouse, the keys and drag and drop that move around it.

Behaves as darktable's map view does (src/views/map.c, GPL-3.0), drawn with the OSM-GPS-Map controls it uses: left-drag pans, the wheel zooms with the point under the pointer kept near
it, a double-click on empty map zooms in there and on a marker opens the photo, the wheel over a marker leafs through its group, dragging a marker (Shift for its whole group) moves the
photo, a location is dragged inside its shape and resized by the wheel inside it (Shift: width, Ctrl: height)."""
import json
import math
from dataclasses import dataclass, field

from PyQt6.QtCore import QMimeData, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QDrag, QFont, QFontMetrics, QImage, QKeyEvent, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QWidget

from ...features.maps import cluster, geo
from ...features.maps.sources import MapSource
from ..map_tiles import TileStore

MIME = "application/x-efas-map-photos"
THUMB = cluster.THUMB_SIZE        # a marker's picture is at most this many pixels wide or tall
BORDER = 2
PIN = 13                          # the pin under a marker, pointing at its place
CROSS = 16                        # a location's cross, and the smallest a location is drawn
MAX_SHAPE = 1024
DRAG_START = 8                    # pixels the pointer has to move before a drag starts
OSD_X, OSD_Y, DPAD_R = 10, 10, 30
FRAME = QColor(0, 0, 0, 0xAA)
FRAME_SELECTED = QColor(255, 255, 255, 0xEE)
FRAME_GPX = QColor(255, 0, 0, 0x99)
COUNT_BG = QColor(0, 0, 0, 150)
COUNT_SAME = QColor(255, 255, 255)
COUNT_DIFF = QColor(255, 204, 0)
SHAPE_HIGH = QColor(255, 255, 255)
SHAPE_LOW = QColor(0, 0, 0, 200)
SHAPE_DEF = QColor(255, 170, 0)
PIN_OUTER = QColor(0, 0, 0xAA, 0xAA)
PIN_INNER = QColor(255, 255, 255, 0xEE)
TRACK = QColor(40, 110, 230)


@dataclass
class LocationShape:
    """A location as the map draws it."""

    name: str
    shape: int
    lat: float
    lon: float
    delta1: float
    delta2: float
    ratio: float = 1.0
    rings: list = field(default_factory=list)

    def contains(self, lat: float, lon: float) -> bool:
        return geo.in_location(lon, lat, self.shape, self.lon, self.lat, self.delta1, self.delta2, self.rings)


class MapWidget(QWidget):
    view_changed = pyqtSignal()                  # the centre, the zoom or the size changed
    images_dropped = pyqtSignal(list, float, float)       # photos were dropped here: their keys, and the latitude and longitude of the drop
    marker_opened = pyqtSignal(str)              # double-click on a marker: the photo to open
    marker_hovered = pyqtSignal(str)             # the photo under the pointer ("" when none)
    marker_leafed = pyqtSignal(str, str)         # the wheel moved a marker on to another photo of its group: (the group's first photo, the one shown now)
    location_edited = pyqtSignal()               # the chosen location was moved or resized
    location_picked = pyqtSignal(str)            # another location's shape was clicked
    pointer_moved = pyqtSignal(float, float)     # latitude and longitude under the pointer

    def __init__(self, store: TileStore, parent: QWidget | None = None):
        super().__init__(parent)
        self._store = store
        store.tile_loaded.connect(self.update)
        self._source: MapSource | None = None
        self._lat, self._lon, self._zoom = 20.0, 0.0, 2
        self._markers: list[cluster.Marker] = []
        self._extra: list[cluster.Marker] = []        # the photos a GPX track would place (red frames)
        self._mode = "thumbnails"
        self._thumbs = lambda key: None               # key -> QPixmap | None
        self._main: LocationShape | None = None
        self._others: list[LocationShape] = []
        self._tracks: list[list[tuple[float, float]]] = []
        self._pin: tuple[float, float] | None = None
        self._outline: list[list[tuple[float, float]]] = []
        self._osd = True
        self._hover = ""
        self._hidden: set[str] = set()
        self._press: dict | None = None
        self._pan: QPoint | None = None
        self._loc_drag: dict | None = None
        self._drag_offset = (0, 0)
        self._wheel = 0
        self._toast = ""
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(1500)
        self._toast_timer.timeout.connect(self._toast_off)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(240, 200)
        if store.source is not None:
            self._source = store.source

    # ---------------------------------------------------------------- what to draw
    def set_source(self, source: MapSource) -> None:
        self._source = source
        self._store.set_source(source)
        if self._zoom > source.max_zoom:
            self._zoom = source.max_zoom
        self.view_changed.emit()
        self.update()

    def source(self) -> MapSource | None:
        return self._source

    def max_zoom(self) -> int:
        return self._source.max_zoom if self._source else 19

    def set_thumbnails(self, provider) -> None:
        self._thumbs = provider
        self.update()

    def set_markers(self, markers: list[cluster.Marker]) -> None:
        self._markers = markers
        self._hidden.clear()
        self.update()

    def markers(self) -> list[cluster.Marker]:
        return self._markers

    def set_extra_markers(self, markers: list[cluster.Marker]) -> None:
        self._extra = markers
        self.update()

    def set_mode(self, mode: str) -> None:
        if mode != self._mode:
            self._mode = mode
            self.update()

    def set_osd(self, on: bool) -> None:
        self._osd = on
        self.update()

    def set_main_location(self, loc: LocationShape | None) -> None:
        self._main = loc
        self.update()

    def main_location(self) -> LocationShape | None:
        return self._main

    def set_other_locations(self, others: list[LocationShape]) -> None:
        self._others = others
        self.update()

    def set_tracks(self, tracks: list[list[tuple[float, float]]]) -> None:
        self._tracks = tracks
        self.update()

    def set_pin(self, place: tuple[float, float] | None) -> None:
        self._pin = place
        self.update()

    def set_outline(self, rings: list[list[tuple[float, float]]]) -> None:
        self._outline = rings
        self.update()

    def toast(self, text: str) -> None:
        self._toast = text
        self._toast_timer.start()
        self.update()

    def _toast_off(self) -> None:
        self._toast = ""
        self.update()

    # ---------------------------------------------------------------- the view
    def centre(self) -> tuple[float, float]:
        return self._lat, self._lon

    def zoom(self) -> int:
        return self._zoom

    def set_view(self, lat: float, lon: float, zoom: int | None = None) -> None:
        """Centre the map on a place (and at a zoom level)."""
        if zoom is not None:
            self._zoom = int(max(0, min(self.max_zoom(), zoom)))
        self._lat = geo.clamp(lat, -geo.MAX_LAT, geo.MAX_LAT)
        self._lon = geo.wrap_lon(lon)
        self.view_changed.emit()
        self.update()

    def fit_box(self, south: float, west: float, north: float, east: float) -> None:
        """Zoom and centre so the box is in view (darktable's zoom-fit: the box's corners are given south-west and north-east)."""
        lat, lon, zoom = geo.fit_box(self.height(), self.width(), south, north, west, east, self.max_zoom())
        self.set_view(lat, lon, zoom)

    def scroll(self, dx: float, dy: float) -> None:
        x, y = geo.to_pixel(self._lat, self._lon, self._zoom)
        lat, lon = geo.from_pixel(x + dx, y + dy, self._zoom)
        self.set_view(lat, lon)

    def zoom_to(self, zoom: int) -> None:
        self.set_view(self._lat, self._lon, zoom)

    def to_screen(self, lat: float, lon: float) -> tuple[float, float]:
        """Where a place is in the widget (the copy of the world nearest the centre when the map is small enough to repeat)."""
        cx, cy = geo.to_pixel(self._lat, self._lon, self._zoom)
        x, y = geo.to_pixel(lat, lon, self._zoom)
        n = geo.world_size(self._zoom)
        dx = (x - cx + n / 2) % n - n / 2
        return self.width() / 2 + dx, self.height() / 2 + (y - cy)

    def to_geo(self, sx: float, sy: float) -> tuple[float, float]:
        cx, cy = geo.to_pixel(self._lat, self._lon, self._zoom)
        lat, lon = geo.from_pixel(cx + sx - self.width() / 2, cy + sy - self.height() / 2, self._zoom)
        return geo.clamp(lat, -geo.MAX_LAT, geo.MAX_LAT), geo.wrap_lon(lon)

    def bbox(self) -> tuple[float, float, float, float]:
        """The part of the world in view: (north, south, west, east) in degrees, clamped to the world."""
        north, west = self.to_geo(0, 0)
        south, east = self.to_geo(self.width(), self.height())
        if east <= west:       # the view crosses the date line (or shows the world more than once): take it all
            west, east = -180.0, 180.0
        return (geo.clamp(north, -90, 90), geo.clamp(south, -90, 90), geo.clamp(west, -180, 180), geo.clamp(east, -180, 180))

    def pixels_to_angles(self, lat: float, lon: float, pixels: float) -> tuple[float, float]:
        return geo.angle_for_pixels(lat, lon, self._zoom, pixels)

    # ---------------------------------------------------------------- markers
    def _count_text(self, marker: cluster.Marker) -> str:
        return str(min(marker.count, 99999))

    def _font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setBold(True)
        return font

    def _shown_key(self, marker: cluster.Marker) -> str | None:
        """The photo a marker shows: its own, or the next of its group when its own is being dragged."""
        if marker.key not in self._hidden:
            return marker.key
        return next((k for k in marker.members if k not in self._hidden), None)

    def _shows_thumbnail(self, marker: cluster.Marker) -> bool:
        return self._mode == "thumbnails" or (self._mode == "count" and marker.key == self._hover)

    def marker_size(self, marker: cluster.Marker) -> tuple[int, int]:
        """The size of what a marker shows (the picture, or the count), without its border."""
        if self._shows_thumbnail(marker):
            pix = self._thumbs(self._shown_key(marker) or marker.key)
            if pix is None or pix.isNull():
                return 96, 64
            w, h = pix.width(), pix.height()
            scale = THUMB / max(w, h, 1)        # the long side is 128 pixels, whatever the thumbnail's own size
            return max(1, int(w * scale)), max(1, int(h * scale))
        metrics = QFontMetrics(self._font())
        text = self._count_text(marker)
        return metrics.horizontalAdvance(text) + 4, metrics.height() + 2

    def _marker_origin(self, marker: cluster.Marker) -> tuple[float, float]:
        return self.to_screen(marker.lat, marker.lon)

    def marker_at(self, pos: QPointF) -> cluster.Marker | None:
        if self._mode == "none":
            return None
        for marker in self._markers:
            if self._shown_key(marker) is None:
                continue
            sx, sy = self._marker_origin(marker)
            w, h = self.marker_size(marker)
            sy -= PIN
            if sx <= pos.x() <= sx + w and sy - h <= pos.y() <= sy:
                return marker
        return None

    def _paint_marker(self, p: QPainter, marker: cluster.Marker, frame: QColor, show_count: bool = True) -> None:
        key = self._shown_key(marker)
        if key is None:
            return
        sx, sy = self._marker_origin(marker)
        w, h = self.marker_size(marker)
        top = sy - PIN - h - 2 * BORDER
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(frame)
        p.drawRect(QRectF(sx, top, w + 2 * BORDER, h + 2 * BORDER))
        p.drawPolygon(QPolygonF([QPointF(sx, sy), QPointF(sx, sy - PIN), QPointF(sx + 9, sy - PIN)]))
        inner = QRectF(sx + BORDER, top + BORDER, w, h)
        if self._shows_thumbnail(marker):
            pix = self._thumbs(key)
            if pix is not None and not pix.isNull():
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                p.drawPixmap(inner, pix, QRectF(0, 0, pix.width(), pix.height()))
            else:
                p.fillRect(inner, QColor(70, 70, 70))
        if show_count:
            p.setFont(self._font())
            text = self._count_text(marker)
            metrics = QFontMetrics(self._font())
            if self._shows_thumbnail(marker):
                box = QRectF(sx + BORDER, top + BORDER + h - (metrics.height() + 2), metrics.horizontalAdvance(text) + 4, metrics.height() + 2)
                p.fillRect(box, COUNT_BG)
            else:
                box = inner
            p.setPen(COUNT_SAME if marker.same_loc else COUNT_DIFF)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    # ---------------------------------------------------------------- locations
    def _shape_pixels(self, loc: LocationShape) -> tuple[float, float, bool]:
        """(half width, half height in pixels, whether the size had to be limited)."""
        px_lon = geo.pixels_for_angle(loc.lat, loc.lon, self._zoom, loc.delta1)
        px_lat = px_lon * loc.delta2 * loc.ratio / loc.delta1 if loc.delta1 else px_lon
        dlon = geo.clamp(px_lon, CROSS, MAX_SHAPE)
        dlat = geo.clamp(px_lat, CROSS, MAX_SHAPE)
        return dlon, dlat, (dlon != px_lon or dlat != px_lat)

    def _paint_location(self, p: QPainter, loc: LocationShape, main: bool) -> None:
        cx, cy = self.to_screen(loc.lat, loc.lon)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if loc.shape == geo.SHAPE_POLYGON:
            high = SHAPE_HIGH if main else QColor(255, 255, 255, 140)
            for ring in loc.rings:
                path = self._ring_path(ring)
                p.setPen(QPen(SHAPE_LOW, 3 if main else 2))
                p.drawPath(path)
                p.setPen(QPen(high, 2 if main else 1))
                p.setBrush(QColor(255, 255, 255, 28 if main else 12))
                p.drawPath(path)
            return
        dlon, dlat, limited = self._shape_pixels(loc)
        high = (SHAPE_DEF if limited else SHAPE_HIGH) if main else QColor(255, 255, 255, 150)
        d = 2 if main else 1
        for colour, grow, shift in ((SHAPE_LOW, d, d), (high, 0, 0)):
            p.setPen(QPen(colour, d))
            if loc.shape == geo.SHAPE_ELLIPSE:
                p.drawEllipse(QPointF(cx + shift, cy + shift), dlon - grow * 2, dlat - grow * 2)
            else:
                p.drawRect(QRectF(cx - dlon + grow + shift, cy - dlat + grow + shift, 2 * dlon - 2 * grow, 2 * dlat - 2 * grow))
            p.drawLine(QPointF(cx + shift, cy - CROSS), QPointF(cx + shift, cy + CROSS))
            p.drawLine(QPointF(cx - CROSS, cy + shift), QPointF(cx + CROSS, cy + shift))

    def _ring_path(self, ring) -> QPainterPath:
        path = QPainterPath()
        origin_x = None
        for i, (lat, lon) in enumerate(ring):
            x, y = self.to_screen(lat, lon)
            if origin_x is None:
                origin_x = x
            n = geo.world_size(self._zoom)
            x = origin_x + ((x - origin_x + n / 2) % n - n / 2)       # keep the outline in one piece across the date line
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        path.closeSubpath()
        return path

    def location_hit(self, loc: LocationShape, pos: QPointF) -> bool:
        lat, lon = self.to_geo(pos.x(), pos.y())
        return loc.contains(lat, lon)

    # ---------------------------------------------------------------- painting
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(38, 38, 38))
        if self._source is not None:
            self._paint_tiles(p)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for loc in self._others:
            if self._main is None or loc.name != self._main.name:
                self._paint_location(p, loc, False)
        if self._main is not None:
            self._paint_location(p, self._main, True)
        for ring in self._outline:
            path = self._ring_path(ring)
            p.setPen(QPen(QColor(0, 0, 0, 200), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            p.setPen(QPen(QColor(255, 140, 0), 2))
            p.setBrush(QColor(255, 140, 0, 36))
            p.drawPath(path)
        for points in self._tracks:
            self._paint_track(p, points)
        if self._mode != "none":
            for marker in self._markers:
                self._paint_marker(p, marker, FRAME_SELECTED if marker.selected else FRAME)
            for marker in self._extra:
                self._paint_marker(p, marker, FRAME_GPX, show_count=marker.count > 1)
        if self._pin is not None:
            self._paint_pin(p, *self._pin)
        if self._osd:
            self._paint_osd(p)
        else:
            self._paint_credit(p)
        if self._toast:
            self._paint_toast(p)
        p.end()

    def _paint_tiles(self, p: QPainter) -> None:
        z, n = self._zoom, 2 ** self._zoom
        cx, cy = geo.to_pixel(self._lat, self._lon, z)
        left, top = cx - self.width() / 2, cy - self.height() / 2
        tx0, tx1 = math.floor(left / geo.TILE), math.floor((left + self.width() - 1) / geo.TILE)
        ty0, ty1 = max(0, math.floor(top / geo.TILE)), min(n - 1, math.floor((top + self.height() - 1) / geo.TILE))
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                wrapped = tx % n
                dest = QPointF(tx * geo.TILE - left, ty * geo.TILE - top)
                pix = self._store.pixmap(z, wrapped, ty)
                if pix is not None:
                    p.drawPixmap(dest, pix)
                else:
                    self._paint_coarser(p, z, wrapped, ty, dest)

    def _paint_coarser(self, p: QPainter, z: int, x: int, y: int, dest: QPointF) -> None:
        """A tile that has not come yet: the part of a coarser tile that covers it, enlarged (OSM-GPS-Map does the same), else a plain square."""
        for up in (1, 2, 3, 4):
            if z - up < 0:
                break
            parent = self._store.peek(z - up, x >> up, y >> up)
            if parent is not None:
                span = geo.TILE >> up
                sx, sy = (x - ((x >> up) << up)) * span, (y - ((y >> up) << up)) * span
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                p.drawPixmap(QRectF(dest.x(), dest.y(), geo.TILE, geo.TILE), parent, QRectF(sx, sy, span, span))
                return
        p.fillRect(QRectF(dest.x(), dest.y(), geo.TILE, geo.TILE), QColor(46, 46, 46))
        p.setPen(QPen(QColor(60, 60, 60), 1))
        p.drawRect(QRectF(dest.x(), dest.y(), geo.TILE - 1, geo.TILE - 1))

    def _paint_track(self, p: QPainter, points: list[tuple[float, float]]) -> None:
        if len(points) < 2:
            return
        path = QPainterPath()
        origin_x = None
        n = geo.world_size(self._zoom)
        for i, (lat, lon) in enumerate(points):
            x, y = self.to_screen(lat, lon)
            if origin_x is None:
                origin_x = x
            x = origin_x + ((x - origin_x + n / 2) % n - n / 2)
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 200), 5, cap=Qt.PenCapStyle.RoundCap, join=Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(TRACK, 3, cap=Qt.PenCapStyle.RoundCap, join=Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)

    def _paint_pin(self, p: QPainter, lat: float, lon: float) -> None:
        """The pin on a found place: darktable's 72 pixel place pin, its point on the place."""
        x, y = self.to_screen(lat, lon)
        size = 72.0
        left, top = x - size / 2, y - size
        body = QPainterPath()
        radius = 0.333 * size - 2
        rect = QRectF(left + 0.5 * size - radius, top + 0.333 * size - radius, 2 * radius, 2 * radius)
        body.arcMoveTo(rect, 210)
        body.arcTo(rect, 210, -240)
        body.lineTo(left + 0.5 * size, top + size - 2)
        body.closeSubpath()
        p.setBrush(PIN_OUTER)
        p.setPen(QPen(QColor(0, 0, 0), 1))
        p.drawPath(body)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(PIN_INNER)
        p.drawEllipse(QPointF(left + 0.5 * size, top + 0.333 * size), 0.17 * size, 0.17 * size)

    # ---------------------------------------------------------------- the on-screen controls
    def _outlined(self, p: QPainter, x: float, y: float, text: str, align=Qt.AlignmentFlag.AlignLeft) -> None:
        font = self._font()
        path = QPainterPath()
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(text)
        px = x - width / 2 if align == Qt.AlignmentFlag.AlignHCenter else x - width if align == Qt.AlignmentFlag.AlignRight else x
        path.addText(px, y, font, text)
        p.setPen(QPen(QColor(255, 255, 255), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0))
        p.drawPath(path)

    def _paint_credit(self, p: QPainter) -> None:
        if self._source is not None:
            self._outlined(p, self.width() / 2, self.height() - 8, self._source.credit, Qt.AlignmentFlag.AlignHCenter)

    def _paint_osd(self, p: QPainter) -> None:
        r, shadow = DPAD_R, max(DPAD_R // 8, 4)
        grey, black = QColor(204, 204, 204), QColor(0, 0, 0)
        # the arrows
        cx, cy = OSD_X + r, OSD_Y + r
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 80))
        p.drawEllipse(QPointF(cx + shadow, cy + shadow), r, r)
        p.setPen(QPen(black, 1.5))
        p.setBrush(grey)
        p.drawEllipse(QPointF(cx, cy), r, r)
        tip, length = 4 * r // 5, r // 4
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(black)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            base = tip - length
            tipx, tipy = cx + dx * tip, cy + dy * tip
            ax, ay = cx + dx * base, cy + dy * base
            px, py = -dy * length, dx * length
            p.drawPolygon(QPolygonF([QPointF(tipx, tipy), QPointF(ax + px, ay + py), QPointF(ax - px, ay - py)]))
        # the zoom buttons
        zx, zy, zw, zh = OSD_X, OSD_Y + 2 * r + r // 4, 2 * r, r
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 80))
        p.drawRoundedRect(QRectF(zx + shadow, zy + shadow, zw, zh), zh / 2, zh / 2)
        p.setPen(QPen(black, 1.5))
        p.setBrush(grey)
        p.drawRoundedRect(QRectF(zx, zy, zw, zh), zh / 2, zh / 2)
        p.setPen(QPen(black, 2.5))
        third = zh / 6
        p.drawLine(QPointF(zx + zh / 2 - third, zy + zh / 2), QPointF(zx + zh / 2 + third, zy + zh / 2))
        px = zx + zw - zh / 2
        p.drawLine(QPointF(px - third, zy + zh / 2), QPointF(px + third, zy + zh / 2))
        p.drawLine(QPointF(px, zy + zh / 2 - third), QPointF(px, zy + zh / 2 + third))
        # the scale, bottom left: the metric bar's ticks above its line and the imperial bar's below
        (metric_px, metric_text), (imperial_px, imperial_text) = geo.scale_bars(self._lat, self._zoom)
        base_y = self.height() - 10 - 30 + 15
        x0 = OSD_X + 2
        for colour, width in ((QColor(255, 255, 255), 4), (black, 2)):
            p.setPen(QPen(colour, width, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x0, base_y - 8), QPointF(x0, base_y))
            p.drawLine(QPointF(x0, base_y), QPointF(x0 + metric_px, base_y))
            p.drawLine(QPointF(x0 + metric_px, base_y), QPointF(x0 + metric_px, base_y - 8))
            p.drawLine(QPointF(x0, base_y), QPointF(x0, base_y + 8))
            p.drawLine(QPointF(x0, base_y), QPointF(x0 + imperial_px, base_y))
            p.drawLine(QPointF(x0 + imperial_px, base_y), QPointF(x0 + imperial_px, base_y + 8))
        self._outlined(p, OSD_X + 6, base_y - 3, metric_text)
        self._outlined(p, OSD_X + 6, base_y + 8 + 12, imperial_text)
        # the coordinates of the centre, bottom right
        right = self.width() - 10
        self._outlined(p, right, self.height() - 10 - 31 + 14, _osd_latitude(self._lat), Qt.AlignmentFlag.AlignRight)
        self._outlined(p, right, self.height() - 10 - 31 + 29, _osd_longitude(self._lon), Qt.AlignmentFlag.AlignRight)
        self._paint_credit(p)

    def _osd_press(self, pos: QPointF) -> bool:
        """A click on the arrows or the zoom buttons. The arrows move the map 5 pixels a click, as OSM-GPS-Map's do."""
        r = DPAD_R
        x, y = pos.x() - OSD_X, pos.y() - OSD_Y
        if (x - r) ** 2 + (y - r) ** 2 < r * r:
            x, y = x - r, y - r
            if y < 0 and abs(x) < abs(y):
                self.scroll(0, -5)
            elif y > 0 and abs(x) < abs(y):
                self.scroll(0, 5)
            elif x < 0 and abs(y) < abs(x):
                self.scroll(-5, 0)
            elif x > 0 and abs(y) < abs(x):
                self.scroll(5, 0)
            else:
                return False
            return True
        zy = y - (2 * r + r // 4)
        zw, zh = 2 * r, r
        if 0 < x < zw and 0 < zy < zh:
            half = zh // 2
            if (x - half) ** 2 + (zy - half) ** 2 < half * half:
                self.zoom_to(self._zoom - 1)
                return True
            if (x - (zw - half)) ** 2 + (zy - half) ** 2 < half * half:
                self.zoom_to(self._zoom + 1)
                return True
        return False

    def _paint_toast(self, p: QPainter) -> None:
        font = QFont(self.font())
        font.setPixelSize(13)
        p.setFont(font)
        metrics = QFontMetrics(font)
        w, h = metrics.horizontalAdvance(self._toast) + 24, metrics.height() + 12
        box = QRectF((self.width() - w) / 2, self.height() - 80 - h, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 20, 20, 215))
        p.drawRoundedRect(box, 6, 6)
        p.setPen(QColor(240, 240, 240))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self._toast)

    # ---------------------------------------------------------------- the mouse
    def mousePressEvent(self, event) -> None:
        self.setFocus()
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        pos = event.position()
        if self._osd and self._osd_press(pos):
            return
        mods = event.modifiers()
        ctrl, shift = bool(mods & Qt.KeyboardModifier.ControlModifier), bool(mods & Qt.KeyboardModifier.ShiftModifier)
        self._press, self._loc_drag, self._pan = None, None, None
        if self._main is not None and self._main.shape != geo.SHAPE_POLYGON and not ctrl and self.location_hit(self._main, pos):
            if not shift:
                self._loc_drag = {"start": event.globalPosition().toPoint(), "moved": False}
                return
        if not ctrl:
            for other in self._others:
                if (self._main is None or other.name != self._main.name) and other.shape != geo.SHAPE_POLYGON and self.location_hit(other, pos):
                    self.location_picked.emit(other.name)
                    return
        marker = self.marker_at(pos)
        if marker is not None:
            sx, sy = self._marker_origin(marker)
            self._press = {"marker": marker, "start": event.globalPosition().toPoint(), "offset": (int(pos.x() - sx), int(pos.y() - sy)), "group": shift}
            return
        self._pan = event.position().toPoint()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        lat, lon = self.to_geo(pos.x(), pos.y())
        self.pointer_moved.emit(lat, lon)
        buttons = event.buttons()
        if self._loc_drag is not None and buttons & Qt.MouseButton.LeftButton:
            if not self._loc_drag["moved"] and (event.globalPosition().toPoint() - self._loc_drag["start"]).manhattanLength() > DRAG_START:
                self._loc_drag["moved"] = True
            if self._loc_drag["moved"] and self._main is not None:
                ratio_before = self._main.ratio
                self._main.lat, self._main.lon = lat, lon
                self._main.ratio = geo.angles_ratio(lat, lon, self._zoom)
                self._main.delta2 = self._main.delta2 * ratio_before / self._main.ratio     # a circle stays round as it is carried north or south
                self.update()
            return
        if self._press is not None and buttons & Qt.MouseButton.LeftButton:
            if (event.globalPosition().toPoint() - self._press["start"]).manhattanLength() > DRAG_START:
                self._start_photo_drag()
            return
        if self._pan is not None and buttons & Qt.MouseButton.LeftButton:
            now = event.position().toPoint()
            delta = self._pan - now
            self._pan = now
            self.scroll(delta.x(), delta.y())
            return
        marker = self.marker_at(pos)
        key = (self._shown_key(marker) or "") if marker is not None else ""
        if key != self._hover:
            old = self._hover
            self._hover = marker.key if marker is not None else ""
            if self._mode == "count" or old:
                self.update()
            self.marker_hovered.emit(key)
        self.toast(self._pointer_text(lat, lon))

    def _pointer_text(self, lat: float, lon: float) -> str:
        return geo.coordinates_text(lat, lon)

    def mouseReleaseEvent(self, event) -> None:
        if self._loc_drag is not None and self._loc_drag["moved"]:
            self.location_edited.emit()
        self._press, self._loc_drag = None, None
        if self._pan is not None:
            self._pan = None
            self.unsetCursor()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mouseDoubleClickEvent(event)
        pos = event.position()
        if self._osd and self._osd_press(pos):
            return
        marker = self.marker_at(pos)
        if marker is not None:
            self._press = None
            self.marker_opened.emit(self._shown_key(marker) or marker.key)
            return
        lat, lon = self.to_geo(pos.x(), pos.y())
        self.set_view(lat, lon, self._zoom + 1)

    def leaveEvent(self, event) -> None:
        if self._hover:
            self._hover = ""
            self.marker_hovered.emit("")
            self.update()
        super().leaveEvent(event)

    def wheelEvent(self, event) -> None:
        self._wheel += event.angleDelta().y()
        steps = int(self._wheel / 120)
        if steps == 0:
            return
        self._wheel -= steps * 120
        forward = steps < 0                  # a turn of the wheel towards you (scroll down) is "next"
        pos = event.position()
        marker = self.marker_at(pos)
        if marker is not None:            # over a marker the wheel leafs through its group; it never zooms there (darktable's _display_next_image)
            nxt = cluster.step_member(marker, forward)
            if nxt != marker.key:
                original = marker.key
                marker.key = nxt
                self.marker_leafed.emit(original, nxt)
                self.update()
            return
        lat, lon = self.to_geo(pos.x(), pos.y())
        mods = event.modifiers()
        if self._main is not None and self._main.shape != geo.SHAPE_POLYGON and self._main.contains(lat, lon):
            factor = 1.1 if forward else 1 / 1.1
            if mods & Qt.KeyboardModifier.ShiftModifier:
                self._main.delta1 *= factor
            elif mods & Qt.KeyboardModifier.ControlModifier:
                self._main.delta2 *= factor
            else:
                self._main.delta1 *= factor
                self._main.delta2 *= factor
            self.update()
            self.location_edited.emit()
            return
        self.toast(self._pointer_text(lat, lon))
        self._zoom_around(pos, steps > 0)

    def _zoom_around(self, pos: QPointF, zoom_in: bool) -> None:
        """Zoom a step keeping the map near the pointer: the new centre is half way from the old one to the pointer (zooming in) or the pointer mirrored through the centre (out)."""
        zoom = self._zoom + (1 if zoom_in else -1)
        if zoom < 0 or zoom > self.max_zoom():
            return
        cx, cy = self.width() / 2, self.height() / 2
        nx, ny = ((cx + pos.x()) / 2, (cy + pos.y()) / 2) if zoom_in else (2 * cx - pos.x(), 2 * cy - pos.y())
        lat, lon = self.to_geo(nx, ny)
        self.set_view(lat, lon, zoom)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.view_changed.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = 100 if event.modifiers() & Qt.KeyboardModifier.ControlModifier else 10
        moves = {Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0), Qt.Key.Key_Up: (0, -step), Qt.Key.Key_Down: (0, step)}
        if event.key() in moves:
            self.scroll(*moves[event.key()])
            event.accept()
            return
        super().keyPressEvent(event)

    # ---------------------------------------------------------------- dragging photos
    def marker_pixmap(self, marker: cluster.Marker) -> QPixmap:
        """The marker drawn on its own, for the picture that follows the pointer while it is dragged."""
        w, h = self.marker_size(marker)
        image = QImage(w + 2 * BORDER, h + 2 * BORDER + PIN, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        # drawn as if its place were the bottom left corner of the picture
        sx, sy = self._marker_origin(marker)
        painter.translate(-sx, -(sy - (h + 2 * BORDER + PIN)))
        self._paint_marker(painter, marker, FRAME_SELECTED)
        painter.end()
        return QPixmap.fromImage(image)

    def _start_photo_drag(self) -> None:
        press, self._press = self._press, None
        marker: cluster.Marker = press["marker"]
        shown = self._shown_key(marker) or marker.key
        keys = [shown] + ([k for k in marker.members if k != shown] if press["group"] and marker.count > 1 else [])
        self._drag_offset = press["offset"]
        data = QMimeData()
        data.setData(MIME, json.dumps({"keys": keys, "from": "map"}).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(data)
        pixmap = self.marker_pixmap(marker)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(press["offset"][0], pixmap.height() + press["offset"][1]))
        self._hidden = set(keys)
        self.update()
        result = drag.exec(Qt.DropAction.MoveAction)
        if result == Qt.DropAction.IgnoreAction:        # dropped nowhere: the markers come back (darktable redraws them)
            self._hidden.clear()
            self.update()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasFormat(MIME):
            pos = event.position()
            lat, lon = self.to_geo(pos.x(), pos.y())
            self.toast(self._pointer_text(lat, lon))
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        if not event.mimeData().hasFormat(MIME):
            return
        try:
            payload = json.loads(bytes(event.mimeData().data(MIME)).decode("utf-8"))
        except ValueError:
            return
        keys = [k for k in payload.get("keys", []) if isinstance(k, str)]
        offset = self._drag_offset if event.source() is self else (0, 0)
        pos = event.position()
        lat, lon = self.to_geo(pos.x() - offset[0], pos.y() - offset[1])
        self._drag_offset = (0, 0)
        self._hidden.clear()
        event.acceptProposedAction()
        if keys:
            self.images_dropped.emit(keys, lat, lon)


def _osd_latitude(lat: float) -> str:
    deg, minutes, seconds = geo._dms(abs(lat))
    return f"{'S' if lat < 0 else 'N'} {deg}°{minutes:02d}'{int(seconds):02d}\""


def _osd_longitude(lon: float) -> str:
    deg, minutes, seconds = geo._dms(abs(lon))
    return f"{'W' if lon < 0 else 'E'} {deg}°{minutes:02d}'{int(seconds):02d}\""
