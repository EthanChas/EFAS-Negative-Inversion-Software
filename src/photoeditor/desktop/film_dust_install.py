"""Installing the film dust engine's package on a worker thread (features/filmdust/engine_install.py): the download is 15 to 21 MB and must not hold the window."""

from PyQt6.QtCore import QThread, pyqtSignal

from ..features.filmdust import engine_install


class FilmDustInstall(QThread):
    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, wheel):
        super().__init__()
        self.wheel = wheel
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            engine_install.install(self.wheel, progress=lambda done, total, words: self.progress.emit(done, total, words), cancelled=lambda: self._cancel)
        except engine_install.InstallError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished_ok.emit()
