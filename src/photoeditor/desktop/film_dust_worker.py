"""Film Dust analysis of one photo on a worker thread: the engine takes about 6 seconds per megapixel, far too long for the window's own thread. Progress and the words for what it is doing
are reported as it goes; the result is cached on disk (features/filmdust/logic.py) and cancelling stops the engine at its next slice."""

from PyQt6.QtCore import QThread, pyqtSignal

from ..features.filmdust import logic as film


class FilmDustWorker(QThread):
    progress = pyqtSignal(float, str)
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(object, str)

    def __init__(self, path: str, raw, inverted: bool, mono: bool, polarity: str, sensitivity: float):
        super().__init__()
        self.path, self.raw, self.inverted, self.mono, self.polarity, self.sensitivity = path, raw, inverted, mono, polarity, sensitivity
        self.analysis = None
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            self.analysis = film.analysis_of(self.path, self.raw, self.inverted, self.mono, self.polarity, self.sensitivity,
                                             progress=lambda fraction, words: self.progress.emit(fraction, words), cancelled=lambda: self._cancel)
        except Exception as exc:
            self.failed.emit(self, f"{type(exc).__name__}: {exc}")
            return
        if self.analysis is not None and not self._cancel:
            self.finished_ok.emit(self)
