"""The map pictures (tiles) the Maps view draws: kept in memory, kept on disk (so a map that has been looked at works again without the internet, as darktable's map does) and fetched from
the map's server when they are missing.

OpenStreetMap's tile rules are kept: two downloads at a time at most, a User-Agent that says what program is asking, tiles kept on disk and fetched again only when they are a month old."""
import os
import time
from collections import OrderedDict

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .. import __version__
from ..features.maps import search as map_search
from ..features.maps.sources import MapSource

MAX_DOWNLOADS = 2
KEEP_IN_MEMORY = 600
STALE_SECONDS = 30 * 24 * 3600     # a tile on disk older than this is fetched again (the old one is shown meanwhile)
RETRY_SECONDS = 30                 # a tile that could not be fetched is tried again after this


class TileStore(QObject):
    """Tiles of one map at a time. pixmap() answers at once (None when the tile is not here yet and has been asked for); tile_loaded says something new can be drawn."""

    tile_loaded = pyqtSignal()
    offline_changed = pyqtSignal(bool)       # True when the last tile asked for could not be fetched

    def __init__(self, cache_dir: str, parent: QObject | None = None, manager: QNetworkAccessManager | None = None):
        super().__init__(parent)
        self._cache_dir = cache_dir
        self._source: MapSource | None = None
        self._memory: OrderedDict[tuple, QPixmap] = OrderedDict()
        self._queue: list[tuple[int, int, int]] = []
        self._active: dict[tuple[int, int, int], QNetworkReply] = {}
        self._failed: dict[tuple, float] = {}
        self._stale: set[tuple] = set()
        self._manager = manager or QNetworkAccessManager(self)
        self.offline = False
        self.fetching = True               # tests turn the network off
        self._notify = QTimer(self)
        self._notify.setSingleShot(True)
        self._notify.setInterval(30)
        self._notify.timeout.connect(self.tile_loaded.emit)

    # ---------------------------------------------------------------- the map in use
    def set_source(self, source: MapSource) -> None:
        if self._source is not None and source.id == self._source.id:
            self._source = source
            return
        self.clear_queue()
        self._source = source
        self._memory.clear()
        self._failed.clear()
        self._stale.clear()

    @property
    def source(self) -> MapSource | None:
        return self._source

    def path_for(self, z: int, x: int, y: int) -> str:
        assert self._source is not None
        return os.path.join(self._cache_dir, self._source.id, str(z), str(x), f"{y}.{self._source.kind}")

    # ---------------------------------------------------------------- asking for tiles
    def peek(self, z: int, x: int, y: int) -> QPixmap | None:
        """The tile if it is in memory (nothing is read or fetched): for drawing a coarser tile in place of one that has not come yet."""
        if self._source is None:
            return None
        key = (self._source.id, z, x, y)
        pix = self._memory.get(key)
        if pix is not None:
            self._memory.move_to_end(key)
        return pix

    def pixmap(self, z: int, x: int, y: int) -> QPixmap | None:
        """The tile (z, x, y): from memory, else from disk, else asked for from the server (and None for now)."""
        if self._source is None:
            return None
        key = (self._source.id, z, x, y)
        pix = self._memory.get(key)
        if pix is not None:
            self._memory.move_to_end(key)
            return pix
        path = self.path_for(z, x, y)
        try:
            age = time.time() - os.path.getmtime(path)
        except OSError:
            age = None
        if age is not None:
            pix = QPixmap(path)
            if not pix.isNull():
                self._remember(key, pix)
                if age > STALE_SECONDS and key not in self._stale:      # old: shown now, fetched again quietly
                    self._stale.add(key)
                    self._enqueue((z, x, y))
                return pix
        self._enqueue((z, x, y))
        return None

    def _remember(self, key: tuple, pix: QPixmap) -> None:
        self._memory[key] = pix
        while len(self._memory) > KEEP_IN_MEMORY:
            self._memory.popitem(last=False)

    # ---------------------------------------------------------------- the network
    def _enqueue(self, tile: tuple[int, int, int]) -> None:
        if not self.fetching or self._source is None:
            return
        key = (self._source.id, *tile)
        if tile in self._active or tile in self._queue:
            return
        if time.time() - self._failed.get(key, 0.0) < RETRY_SECONDS:
            return
        self._queue.append(tile)
        self._pump()

    def clear_queue(self) -> None:
        """Forget the tiles that were asked for and have not started (the view moved on). Downloads under way finish."""
        self._queue.clear()

    def _pump(self) -> None:
        while self._queue and len(self._active) < MAX_DOWNLOADS and self._source is not None:
            tile = self._queue.pop()                 # the newest request first: it is what is on screen now
            z, x, y = tile
            request = QNetworkRequest(QUrl(self._source.tile_url(z, x, y)))
            request.setRawHeader(b"User-Agent", map_search.user_agent(__version__).encode("ascii", "ignore"))
            request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
            reply = self._manager.get(request)
            self._active[tile] = reply
            source_id = self._source.id
            reply.finished.connect(lambda t=tile, r=reply, s=source_id: self._done(t, r, s))

    def _done(self, tile: tuple[int, int, int], reply: QNetworkReply, source_id: str) -> None:
        self._active.pop(tile, None)
        data = bytes(reply.readAll()) if reply.error() == QNetworkReply.NetworkError.NoError else b""
        ok = bool(data)
        reply.deleteLater()
        if self._source is not None and self._source.id == source_id:
            key = (source_id, *tile)
            pix = QPixmap()
            if ok and pix.loadFromData(data):
                self._remember(key, pix)
                self._stale.discard(key)
                self._failed.pop(key, None)
                self._write(tile, data)
                self._set_offline(False)
                self._notify.start()
            else:
                self._failed[key] = time.time()
                self._set_offline(True)
        self._pump()

    def _write(self, tile: tuple[int, int, int], data: bytes) -> None:
        path = self.path_for(*tile)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".part", "wb") as handle:
                handle.write(data)
            os.replace(path + ".part", path)
        except OSError:
            pass

    def _set_offline(self, offline: bool) -> None:
        if offline != self.offline:
            self.offline = offline
            self.offline_changed.emit(offline)

    def busy(self) -> bool:
        return bool(self._queue or self._active)

    def shutdown(self) -> None:
        self._queue.clear()
        for reply in list(self._active.values()):
            reply.abort()
