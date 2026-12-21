"""Background thread for stitching tiles, so the window stays responsive while several large pictures are read and joined."""

from PyQt6.QtCore import QThread, pyqtSignal

from ..features.stitching import job, logic


class StitchWorker(QThread):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, paths: list[str], out_path: str, even_exposure: bool):
        super().__init__()
        self._args = (paths, out_path, even_exposure)

    def run(self) -> None:
        try:
            self.done.emit(job.run(*self._args, progress=self.progress.emit))
        except logic.StitchError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
