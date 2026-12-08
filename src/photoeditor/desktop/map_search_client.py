"""Asking OpenStreetMap's Nominatim for a place by name (Find Location). One search at a time, at most one a second, saying what program is asking (see features/maps/search.py)."""
import time

from PyQt6.QtCore import QObject, QUrl
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .. import __version__
from ..features.maps import search


class NominatimClient(QObject):
    def __init__(self, parent: QObject | None = None, manager: QNetworkAccessManager | None = None):
        super().__init__(parent)
        self._manager = manager or QNetworkAccessManager(self)
        self._reply: QNetworkReply | None = None
        self._last = 0.0

    def wait_seconds(self) -> float:
        """How long until another search may be sent."""
        return max(0.0, search.MIN_GAP_SECONDS - (time.monotonic() - self._last))

    def search(self, text: str, done) -> bool:
        """Look `text` up; `done(places, error)` is called with the places found or an error text. Returns False (and does nothing) when it is too soon after the last search."""
        if not text.strip():
            return False
        if self.wait_seconds() > 0 or self._reply is not None:
            return False
        self._last = time.monotonic()
        request = QNetworkRequest(QUrl(search.query_url(text)))
        request.setRawHeader(b"User-Agent", search.user_agent(__version__).encode("ascii", "ignore"))
        request.setRawHeader(b"Accept-Language", b"en")
        reply = self._manager.get(request)
        self._reply = reply

        def finished() -> None:
            self._reply = None
            if reply.error() != QNetworkReply.NetworkError.NoError:
                message = reply.errorString()
                reply.deleteLater()
                done([], f"The search could not be made: {message}")
                return
            body = bytes(reply.readAll())
            reply.deleteLater()
            done(search.parse_results(body), "")

        reply.finished.connect(finished)
        return True
