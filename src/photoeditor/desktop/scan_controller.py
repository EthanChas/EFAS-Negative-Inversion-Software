"""The Scan tab's brain: which scanner, what it is set to, and the jobs (finding scanners, a prescan, a scan) that run off the window's thread. After NegPy's scan worker and Scan panel
(GPL-3.0-or-later, negpy/desktop/workers/scan_worker.py); only the single-frame scan, the prescan and the scanner list are here, not its roll, strip or batch scanning."""

import threading
from typing import Callable

import numpy as np
from PyQt6.QtCore import QObject, QThread, pyqtSignal

from ..features.scanning import options as scan_options
from ..features.scanning import driver_install, registry, writer
from ..features.scanning.base import ScannerCapabilities, ScannerDevice, ScannerUnavailable, TransientScanError
from ..features.scanning.params import ScanParams, crop_to_scan_window
from ..features.settings import logic as app_settings

RETRIES = 2


class _Job(QThread):
    """One piece of scanner work on its own thread: `fn(progress, cancel)` -> a value, or an exception that is reported as a sentence."""

    progress = pyqtSignal(float, str)
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn: Callable[[Callable[..., None], threading.Event], object]):
        super().__init__()
        self._fn = fn
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            value = self._fn(lambda fraction, phase="Scanning": self.progress.emit(float(fraction), str(phase)), self.cancel_event)
        except ScannerUnavailable as exc:
            self.failed.emit(str(exc))
            return
        except writer.WriteError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:
            text = str(exc) or type(exc).__name__
            self.failed.emit("Cancelled." if self.cancel_event.is_set() else text)
            return
        self.done.emit(value)


def preview_u8(rgb: np.ndarray) -> np.ndarray:
    """A prescan as an 8-bit picture to look at: each channel stretched between its 0.5 and 99.5 percentile (a negative's orange base would otherwise fill the screen)."""
    a = np.asarray(rgb)
    a = a.astype(np.float32)
    if a.ndim == 2:
        a = a[..., None].repeat(3, axis=2)
    a = a[..., :3]
    sub = a[:: max(1, a.shape[0] // 400), :: max(1, a.shape[1] // 600)]
    lo = np.percentile(sub, 0.5, axis=(0, 1))
    hi = np.percentile(sub, 99.5, axis=(0, 1))
    out = np.clip((a - lo) / np.maximum(hi - lo, 1e-6), 0.0, 1.0) * 255.0 + 0.5
    return np.ascontiguousarray(out.astype(np.uint8))


class ScanController(QObject):
    devices_changed = pyqtSignal()
    state_changed = pyqtSignal()                # what the panels show changed (busy, the message, a setting)
    progress = pyqtSignal(float, str)
    prescan_ready = pyqtSignal(object)          # an 8-bit picture
    scan_finished = pyqtSignal(str)             # the path of the file that was saved
    driver_plan_ready = pyqtSignal(object)      # the files the Plustek driver needs, as found on pypi.org (a list of Wheel), or a sentence when they could not be
    failed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.backend_id = app_settings.get("scan_backend") or registry.default_backend_id()
        if self.backend_id not in dict(registry.backend_choices()):
            self.backend_id = registry.default_backend_id()
        self.device_id: str = app_settings.get("scan_device") or ""
        self.options: dict = scan_options.clean(app_settings.get("scan_options"))
        self.folder: str = app_settings.get("scan_folder") or ""
        self.prefix: str = app_settings.get("scan_prefix") or "scan_"
        self.open_when_done: bool = bool(app_settings.get("scan_open"))
        self.devices: list[ScannerDevice] = []
        self.message = "Press Refresh to look for scanners."
        self.error = ""
        self.last_path = ""
        self._job: _Job | None = None
        self._kind = ""

    # ------------------------------------------------------------ what is chosen
    @property
    def busy(self) -> bool:
        """A job has been started and its result not yet dealt with (the thread can end a moment before the window handles its signal, and the controller is not idle until it has)."""
        return self._job is not None

    def device(self) -> ScannerDevice | None:
        return next((d for d in self.devices if d.id == self.device_id), None) or (self.devices[0] if self.devices else None)

    def capabilities(self) -> ScannerCapabilities | None:
        d = self.device()
        return d.capabilities if d is not None else None

    def params(self) -> tuple[ScanParams, list[str]] | None:
        caps = self.capabilities()
        return scan_options.params_for(self.options, caps) if caps is not None else None

    def _save(self) -> None:
        app_settings.save({"scan_backend": self.backend_id, "scan_device": self.device_id, "scan_options": self.options, "scan_folder": self.folder,
                           "scan_prefix": self.prefix, "scan_open": self.open_when_done})

    def set_backend(self, backend_id: str) -> None:
        if backend_id == self.backend_id or backend_id not in dict(registry.backend_choices()):
            return
        self.backend_id, self.devices, self.device_id = backend_id, [], ""
        self.message, self.error = "Press Refresh to look for scanners.", ""
        self._save()
        self.devices_changed.emit()
        self.state_changed.emit()

    def set_device(self, device_id: str) -> None:
        self.device_id = device_id
        self._save()
        self.state_changed.emit()

    def set_options(self, **changes) -> None:
        self.options = scan_options.clean({**self.options, **changes})
        self._save()
        self.state_changed.emit()

    def set_output(self, folder: str | None = None, prefix: str | None = None, open_when_done: bool | None = None) -> None:
        if folder is not None:
            self.folder = folder.strip()
        if prefix is not None:
            self.prefix = prefix.strip() or "scan_"
        if open_when_done is not None:
            self.open_when_done = bool(open_when_done)
        self._save()
        self.state_changed.emit()

    # ------------------------------------------------------------ jobs
    def _start(self, kind: str, fn, on_done) -> bool:
        if self.busy:
            return False
        job = _Job(fn)
        job.progress.connect(self.progress)
        job.done.connect(lambda value, j=job: self._finished(j, on_done, value))
        job.failed.connect(lambda text, j=job: self._failed(j, text))
        self._job, self._kind, self.error = job, kind, ""
        job.start()
        self.state_changed.emit()
        return True

    def _finished(self, job: _Job, on_done, value) -> None:
        if self._job is job:
            self._job = None
        on_done(value)
        self.state_changed.emit()

    def _failed(self, job: _Job, text: str) -> None:
        if self._job is job:
            self._job = None
        self.error = "" if text == "Cancelled." else text
        self.message = "Cancelled." if text == "Cancelled." else text
        if text != "Cancelled.":
            self.failed.emit(text)
        self.state_changed.emit()

    # ------------------------------------------------------------ the Plustek driver
    def driver_missing(self) -> bool:
        return registry.driver_missing(self.backend_id)

    def find_driver_plan(self) -> bool:
        """Ask pypi.org which files the Plustek driver needs on this computer; driver_plan_ready says (nothing is downloaded until start_driver_install)."""
        self.message = "Looking up the Plustek driver on pypi.org..."

        def work(_progress, _cancel):
            return driver_install.find_plan()

        def done(plan):
            self.message = ""
            self.driver_plan_ready.emit(plan)

        return self._start("lookup", work, done)

    def start_driver_install(self, plan) -> bool:
        """Download the files in `plan`, check them and unpack them into EFAS's folder; the scanners are looked for again when it is done."""
        self.message = "Installing the Plustek driver..."

        def work(progress, cancel):
            driver_install.install(plan, progress=lambda done, total, words: progress(done / max(1, total), words), cancelled=cancel.is_set)

        def done(_value):
            self.message = "The Plustek driver is installed."
            self.devices_changed.emit()
            self.refresh_devices()

        return self._start("install", work, done)

    @property
    def kind(self) -> str:
        """What the running job is: devices, prescan, scan, lookup or install (\"\" when none)."""
        return self._kind if self.busy else ""

    def refresh_devices(self) -> bool:
        backend_id = self.backend_id
        self.message = "Looking for scanners..."

        def work(_progress, _cancel):
            return registry.create_backend(backend_id).list_devices()

        def done(devices):
            self.devices = list(devices)
            self.message = f"{len(self.devices)} scanner{'' if len(self.devices) == 1 else 's'} found." if self.devices else (
                "No scanner was found. Check that it is plugged in and powered, and that its driver is the one this backend needs (docs/scanning.md).")
            if self.devices and not any(d.id == self.device_id for d in self.devices):
                self.device_id = self.devices[0].id
                self._save()
            self.devices_changed.emit()

        return self._start("devices", work, done)

    def _retrying(self, run):
        for attempt in range(RETRIES + 1):
            try:
                return run()
            except TransientScanError:
                if attempt == RETRIES:
                    raise

    def start_prescan(self) -> bool:
        device, caps = self.device(), self.capabilities()
        if device is None or caps is None or not caps.prescan:
            return False
        film = self.options["film_type"]
        depth = 8 if 8 in caps.supported_depths else max(caps.supported_depths or (16,))
        dpi = caps.prescan_dpi or min(caps.supported_dpi)
        params = ScanParams(dpi=dpi, depth=depth, capture_ir=False, autofocus=False, film_type=film)
        backend_id, device_id = self.backend_id, device.id
        self.message = "Previewing the whole frame..."

        def work(progress, cancel):
            result = self._retrying(lambda: registry.create_backend(backend_id).scan(device_id, params, progress, cancel))
            return preview_u8(result.rgb)

        def done(picture):
            self.message = "Preview done."
            self.prescan_ready.emit(picture)

        return self._start("prescan", work, done)

    def window_from_crop(self, crop: tuple[float, float, float, float] | None) -> None:
        """The crop drawn on the preview (0..1 of the picture shown) as the scan's window, kept in the options; None for the whole frame."""
        caps = self.capabilities()
        if crop is None:
            self.set_options(window=None)
            return
        mirror = bool(caps.prescan_mirror_x) if caps is not None else False
        self.set_options(window=list(crop_to_scan_window(crop, mirror_x=mirror)))

    def crop_from_window(self) -> tuple[float, float, float, float] | None:
        """The kept window as a crop on the preview (the same mapping back: it is its own inverse)."""
        window = self.options.get("window")
        if not window:
            return None
        caps = self.capabilities()
        return crop_to_scan_window(tuple(window), mirror_x=bool(caps.prescan_mirror_x) if caps is not None else False)

    def start_scan(self) -> bool:
        device = self.device()
        prepared = self.params()
        if device is None or prepared is None:
            self.message = "Choose a scanner first (Refresh)."
            self.state_changed.emit()
            return False
        if not self.folder:
            self.message = "Choose a folder to save the scan in."
            self.state_changed.emit()
            return False
        params, _said = prepared
        backend_id, device_id, folder, prefix = self.backend_id, device.id, self.folder, self.prefix
        note = scan_options_note(self.options, params)
        self.message = "Scanning..."

        def work(progress, cancel):
            result = self._retrying(lambda: registry.create_backend(backend_id).scan(device_id, params, progress, cancel))
            progress(0.97, "Saving")
            return writer.write_scan(result, folder, prefix, note)

        def done(path):
            self.last_path = path
            self.message = f"Saved {path}"
            self.scan_finished.emit(path)

        return self._start("scan", work, done)

    def cancel(self) -> None:
        if self.busy:
            self._job.cancel()
            self.message = "Cancelling..."
            self.state_changed.emit()

    def shutdown(self) -> None:
        if self._job is not None:
            self._job.cancel()
            self._job.wait(10000)


def scan_options_note(options: dict, params: ScanParams) -> str:
    from ..features.scanning.params import FILM_TYPES

    parts = [FILM_TYPES.get(options.get("film_type", ""), ("", True))[0] or str(options.get("film_type", ""))]
    if params.multi_exposure_mode.value != "off":
        parts.append(f"multi-exposure ({params.multi_exposure_mode.value})")
    if params.n_passes > 1:
        parts.append(f"{params.n_passes} passes")
    if params.window is not None:
        parts.append("cropped")
    return ", ".join(p for p in parts if p)
