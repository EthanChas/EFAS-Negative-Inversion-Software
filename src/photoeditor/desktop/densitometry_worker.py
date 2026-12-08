"""Background thread that decodes the linear scan used for measurement, so opening the scientific panels never freezes the window."""

from PyQt6.QtCore import QThread, pyqtSignal

from ..features.densitometry import analysis, processor
from ..features.densitometry.linear import LinearScan
from ..features.open_image.processor import make_preview_rgb


class LinearScanWorker(QThread):
    done = pyqtSignal(str, object)
    failed = pyqtSignal(str, str)

    def __init__(self, path: str, picture, transfer: str):
        super().__init__()
        self._path = path
        self._picture = picture
        self._transfer = transfer

    def run(self) -> None:
        try:
            scan = processor.linear_scan(self._path, self._picture, self._transfer)
            self.done.emit(self._path, LinearScan(make_preview_rgb(scan.rgb), scan.info))
        except Exception as exc:
            self.failed.emit(self._path, str(exc))


class MeasureWorker(QThread):
    """Measures the picture region of the linear scan (densitometry.analysis.analyse, 0.3 to 0.6 s on a full frame) off the window thread: it used to run there when the scan finished
    decoding, a hitch a few seconds after every photo opened. `key` says what was measured, so a result that is out of date by the time it arrives can be thrown away."""

    done = pyqtSignal(object, object)
    failed = pyqtSignal(object, str)

    def __init__(self, key, region, info, base, clear):
        super().__init__()
        self._key, self._region, self._info, self._base, self._clear = key, region, info, base, clear

    def run(self) -> None:
        try:
            self.done.emit(self._key, analysis.analyse(self._region, self._info, self._base, self._clear))
        except Exception as exc:
            self.failed.emit(self._key, str(exc))
