"""The Scan tab: the scanner, what it is set to, a prescan with a crop, and where the scan is saved. After NegPy's Scan panel (GPL-3.0-or-later, negpy/desktop/view/sidebar/scan*.py), laid out as
EFAS modules; the controller is desktop/scan_controller.py."""

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...features.scanning import registry
from ...features.scanning.params import FILM_TYPES, MAX_N_PASSES, MultiExposureMode
from ...theme.tokens import THEME
from ..scan_controller import ScanController
from .collapsible_panel import CollapsiblePanel


def _row(label: str, widget: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    text = QLabel(label)
    text.setMinimumWidth(1)
    row.addWidget(text)
    row.addWidget(widget, 1)
    return row


def _hint(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "hint")
    label.setWordWrap(True)
    return label


class ScannerPanel(CollapsiblePanel):
    """Scanner: the backend (the driver a scanner is reached through), the scanner, and a Refresh to look again. Where the Plustek driver is not on this computer it offers to install it."""

    install_requested = pyqtSignal()

    def __init__(self, scan: ScanController, parent: QWidget | None = None):
        super().__init__(
            "Scanner",
            help_text=("Which scanner to scan with. The backend is the driver the scanner is reached through (Plustek OpticFilm scanners use pyopticfilm: pip install pyopticfilm, and on "
                       "Windows the scanner must be bound to WinUSB with Zadig, see docs/scanning.md). Refresh looks for scanners that are plugged in and powered."),
            collapsible=True, start_expanded=True, parent=parent,
        )
        self._scan = scan
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._backend = QComboBox()
        for ident, label in registry.backend_choices():
            self._backend.addItem(label, ident)
        self._backend.currentIndexChanged.connect(lambda _i: scan.set_backend(self._backend.currentData()))
        body.addLayout(_row("Backend", self._backend))
        self._device = QComboBox()
        self._device.currentIndexChanged.connect(self._device_chosen)
        body.addLayout(_row("Scanner", self._device))
        self._refresh = QPushButton("Refresh")
        self._refresh.setToolTip("Look for scanners that are plugged in and powered")
        self._refresh.clicked.connect(lambda _c=False: scan.refresh_devices())
        body.addWidget(self._refresh)
        self._install = QPushButton("Install the Plustek Driver...")
        self._install.setToolTip("Downloads the Plustek driver (pyopticfilm, with the USB packages it needs: under 1 MB) from pypi.org into EFAS's own folder. You are told what and from where first.")
        self._install.clicked.connect(self.install_requested)
        self._install.hide()
        body.addWidget(self._install)
        self._status = _hint()
        body.addWidget(self._status)
        scan.devices_changed.connect(self._fill)
        scan.state_changed.connect(self._update)
        scan.progress.connect(self._on_progress)
        self._fill()

    def _on_progress(self, _fraction: float, phase: str) -> None:
        if self._scan.kind == "install":
            self._status.setText(f"{phase}...")

    def _device_chosen(self, _index: int) -> None:
        ident = self._device.currentData()
        if ident and ident != self._scan.device_id:
            self._scan.set_device(ident)

    def _fill(self) -> None:
        for w in (self._backend, self._device):
            w.blockSignals(True)
        self._backend.setCurrentIndex(max(0, self._backend.findData(self._scan.backend_id)))
        self._device.clear()
        for d in self._scan.devices:
            self._device.addItem(f"{d.vendor} {d.model}", d.id)
        chosen = self._scan.device()
        if chosen is not None:
            self._device.setCurrentIndex(max(0, self._device.findData(chosen.id)))
        for w in (self._backend, self._device):
            w.blockSignals(False)
        self._update()

    def _update(self) -> None:
        idle = not self._scan.busy
        for w in (self._backend, self._device, self._refresh):
            w.setEnabled(idle)
        self._device.setEnabled(idle and bool(self._scan.devices))
        missing = self._scan.driver_missing()
        self._install.setVisible(missing)
        self._install.setEnabled(idle)
        text = self._scan.message
        if missing and idle and not self._scan.error and (not text or text.startswith(("Press Refresh", "Cancelled", "Looking up"))):
            text = "The Plustek driver is not installed on this computer. Install it below: you are told what is downloaded, and from where, first."
        self._status.setText(text)


class ScanSetupPanel(CollapsiblePanel):
    """Scan Setup: what is on the film, the resolution and depth, the infrared channel, multi-exposure and passes where the scanner has them, and a prescan to crop the frame."""

    def __init__(self, scan: ScanController, parent: QWidget | None = None):
        super().__init__(
            "Scan Setup",
            help_text=("What is on the film decides whether the infrared channel means anything: dyes are clear to infrared, so a colour negative or a slide can have its dust found in it, "
                       "but silver black-and-white film and Kodachrome block infrared as they block light. The scanner offers only the resolutions it has. Infrared is saved as a fourth channel "
                       "in the TIFF, which the Infrared Dust module uses. Multi-exposure merges a short and a long exposure for the shadows of a dense negative; Passes repeats the scan and stacks "
                       "it to lower the noise (not together with infrared). Preview scans the whole frame quickly so a crop can be drawn on it; only the crop is then scanned."),
            collapsible=True, start_expanded=True, parent=parent,
        )
        self._scan = scan
        self._filling = False
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._film = QComboBox()
        for key, (label, _ir) in FILM_TYPES.items():
            self._film.addItem(label, key)
        self._film.currentIndexChanged.connect(lambda _i: self._changed(film_type=self._film.currentData()))
        body.addLayout(_row("Film", self._film))
        self._dpi = QComboBox()
        self._dpi.currentIndexChanged.connect(lambda _i: self._changed(dpi=self._dpi.currentData() or 3600))
        body.addLayout(_row("Resolution", self._dpi))
        self._depth = QComboBox()
        self._depth.currentIndexChanged.connect(lambda _i: self._changed(depth=self._depth.currentData() or 16))
        body.addLayout(_row("Depth", self._depth))
        self._infrared = QCheckBox("Scan the infrared channel")
        self._infrared.toggled.connect(lambda on: self._changed(infrared=bool(on)))
        body.addWidget(self._infrared)
        self._me = QComboBox()
        for mode, label in ((MultiExposureMode.OFF, "Off"), (MultiExposureMode.ADAPTIVE, "Adaptive"), (MultiExposureMode.FIXED, "Fixed")):
            self._me.addItem(label, mode.value)
        self._me.currentIndexChanged.connect(lambda _i: self._changed(multi_exposure=self._me.currentData()))
        self._me_row = _row("Multi-exposure", self._me)
        body.addLayout(self._me_row)
        self._passes = QSpinBox()
        self._passes.setRange(1, MAX_N_PASSES)
        self._passes.valueChanged.connect(lambda v: self._changed(passes=int(v)))
        self._passes_row = _row("Passes", self._passes)
        body.addLayout(self._passes_row)
        self._preview = QPushButton("Preview and Crop...")
        self._preview.setToolTip("Scan the whole frame quickly, then draw the part to scan")
        body.addWidget(self._preview)
        self._window = _hint()
        body.addWidget(self._window)
        self._clear = QPushButton("Scan the Whole Frame")
        self._clear.clicked.connect(lambda _c=False: scan.window_from_crop(None))
        body.addWidget(self._clear)
        self._notes = _hint()
        body.addWidget(self._notes)
        scan.devices_changed.connect(self._fill)
        scan.state_changed.connect(self._fill)
        self._fill()

    @property
    def preview_button(self) -> QPushButton:
        return self._preview

    def _changed(self, **kw) -> None:
        if not self._filling:
            self._scan.set_options(**kw)

    def _fill(self) -> None:
        self._filling = True
        try:
            caps, opts = self._scan.capabilities(), self._scan.options
            self._film.setCurrentIndex(max(0, self._film.findData(opts["film_type"])))
            self._dpi.clear()
            for d in (caps.supported_dpi if caps else ()):
                self._dpi.addItem(f"{d} dpi", d)
            self._dpi.setCurrentIndex(max(0, self._dpi.findData(min(caps.supported_dpi, key=lambda v: abs(v - opts["dpi"])) if caps and caps.supported_dpi else opts["dpi"])))
            self._depth.clear()
            for d in (caps.supported_depths if caps else ()):
                self._depth.addItem(f"{d} bit", d)
            self._depth.setCurrentIndex(max(0, self._depth.findData(opts["depth"])))
            self._infrared.setChecked(bool(opts["infrared"]))
            self._me.setCurrentIndex(max(0, self._me.findData(opts["multi_exposure"])))
            self._passes.setValue(int(opts["passes"]))
            dpi_now = int(self._dpi.currentData() or opts["dpi"])
            has_me = bool(caps and caps.multi_exposure_at(dpi_now))
            has_passes = bool(caps and caps.multi_pass_at(dpi_now))
            for layout, shown in ((self._me_row, has_me), (self._passes_row, has_passes)):
                for i in range(layout.count()):
                    layout.itemAt(i).widget().setVisible(shown)
            idle = not self._scan.busy and caps is not None
            for w in (self._film, self._dpi, self._depth, self._infrared, self._me, self._passes, self._clear):
                w.setEnabled(idle)
            self._infrared.setEnabled(idle and bool(caps and caps.ir_channel))
            self._preview.setVisible(bool(caps and caps.prescan))
            self._preview.setEnabled(idle and bool(caps and caps.prescan))
            window = opts.get("window")
            self._window.setText("" if not window else f"Crop: {(window[2] - window[0]) * 100:.0f}% by {(window[3] - window[1]) * 100:.0f}% of the frame.")
            self._clear.setVisible(bool(window))
            prepared = self._scan.params()
            self._notes.setText(" ".join(prepared[1]) if prepared else "Refresh to look for scanners first.")
        finally:
            self._filling = False


class ScanOutputPanel(CollapsiblePanel):
    """Scan: where the scan is saved, and the button. The scan is saved as a TIFF; when it is done it can open in the editor."""

    def __init__(self, scan: ScanController, parent: QWidget | None = None):
        super().__init__(
            "Scan",
            help_text=("The scan is saved in this folder as <name><number>.tif (16-bit RGB, with the infrared channel as a fourth channel when the scanner gave one), the number being the next "
                       "one not used. When it is done it can open in the editor, where Infrared Dust uses the infrared channel. A scan of a whole frame at 7200 dpi takes minutes."),
            collapsible=True, start_expanded=True, parent=parent,
        )
        self._scan = scan
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._folder = QLineEdit(scan.folder)
        self._folder.setPlaceholderText("Folder for the scans")
        self._folder.editingFinished.connect(lambda: scan.set_output(folder=self._folder.text()))
        browse = QPushButton("Choose...")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self._folder, 1)
        row.addWidget(browse)
        body.addLayout(row)
        self._prefix = QLineEdit(scan.prefix)
        self._prefix.editingFinished.connect(lambda: scan.set_output(prefix=self._prefix.text()))
        body.addLayout(_row("Name", self._prefix))
        self._open = QCheckBox("Open the scan when it is done")
        self._open.setChecked(scan.open_when_done)
        self._open.toggled.connect(lambda on: scan.set_output(open_when_done=on))
        body.addWidget(self._open)
        self._scan_button = QPushButton("Scan")
        self._scan_button.clicked.connect(self._start)
        body.addWidget(self._scan_button)
        self._cancel = QPushButton("Cancel Scan")
        self._cancel.clicked.connect(lambda _c=False: scan.cancel())
        self._cancel.hide()
        body.addWidget(self._cancel)
        self._bar = QProgressBar()
        self._bar.setRange(0, 1000)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)
        self._bar.hide()
        body.addWidget(self._bar)
        self._status = _hint()
        body.addWidget(self._status)
        scan.progress.connect(self._on_progress)
        scan.state_changed.connect(self._update)
        scan.devices_changed.connect(self._update)
        self._update()

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose the folder to save the scans in", self._folder.text().strip())
        if folder:
            self._folder.setText(folder)
            self._scan.set_output(folder=folder)

    def _start(self) -> None:
        self._scan.set_output(folder=self._folder.text(), prefix=self._prefix.text())
        self._scan.start_scan()

    def _on_progress(self, fraction: float, phase: str) -> None:
        self._bar.setValue(int(max(0.0, min(1.0, fraction)) * 1000))
        if self._scan.busy:
            self._status.setText(f"{phase}...")

    def _update(self) -> None:
        busy = self._scan.busy
        self._bar.setVisible(busy)
        self._cancel.setVisible(busy)
        self._scan_button.setEnabled(not busy and self._scan.device() is not None)
        for w in (self._folder, self._prefix, self._open):
            w.setEnabled(not busy)
        if not busy:
            self._status.setText(self._scan.message if self._scan.message.startswith(("Saved", "Choose", "Cancel", "Preview")) or self._scan.error else "")


class CropLabel(QWidget):
    """A picture with a crop drawn on it by dragging; the crop is kept as fractions of the picture."""

    crop_changed = pyqtSignal(object)      # (x1, y1, x2, y2) or None

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._image: QImage | None = None
        self._crop: tuple[float, float, float, float] | None = None
        self._start: QPointF | None = None
        self.setMinimumSize(320, 220)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_picture(self, rgb8: np.ndarray) -> None:
        h, w = rgb8.shape[:2]
        data = np.ascontiguousarray(rgb8[..., :3])
        self._image = QImage(data.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.update()

    def set_crop(self, crop: tuple[float, float, float, float] | None) -> None:
        self._crop = crop
        self.update()

    def crop(self) -> tuple[float, float, float, float] | None:
        return self._crop

    def _rect(self) -> QRectF:
        if self._image is None:
            return QRectF()
        scale = min(self.width() / self._image.width(), self.height() / self._image.height())
        w, h = self._image.width() * scale, self._image.height() * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def _to_fraction(self, p: QPointF) -> QPointF:
        r = self._rect()
        return QPointF(min(max((p.x() - r.x()) / max(r.width(), 1.0), 0.0), 1.0), min(max((p.y() - r.y()) / max(r.height(), 1.0), 0.0), 1.0))

    def mousePressEvent(self, event) -> None:
        if self._image is not None and event.button() == Qt.MouseButton.LeftButton:
            self._start = self._to_fraction(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._start is not None:
            a, b = self._start, self._to_fraction(event.position())
            self._crop = (min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y()))
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._start is not None:
            self._start = None
            if self._crop is not None and (self._crop[2] - self._crop[0] < 0.02 or self._crop[3] - self._crop[1] < 0.02):
                self._crop = None
            self.crop_changed.emit(self._crop)
            self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(THEME.bg_app))
        if self._image is None:
            return
        r = self._rect()
        p.drawImage(r, self._image)
        if self._crop is not None:
            x1, y1, x2, y2 = self._crop
            box = QRectF(r.x() + x1 * r.width(), r.y() + y1 * r.height(), (x2 - x1) * r.width(), (y2 - y1) * r.height())
            dim = QColor(0, 0, 0, 140)
            for part in (QRectF(r.x(), r.y(), r.width(), box.y() - r.y()), QRectF(r.x(), box.bottom(), r.width(), r.bottom() - box.bottom()),
                         QRectF(r.x(), box.y(), box.x() - r.x(), box.height()), QRectF(box.right(), box.y(), r.right() - box.right(), box.height())):
                p.fillRect(part, dim)
            p.setPen(QPen(QColor(255, 255, 255), 1.5))
            p.drawRect(box)


class PrescanDialog(QDialog):
    """Preview and Crop: the whole frame scanned quickly, a crop drawn on it, and Apply (keep the crop) or Scan (scan the crop now)."""

    def __init__(self, scan: ScanController, parent: QWidget | None = None):
        super().__init__(parent)
        self._scan = scan
        self.scan_now = False
        self.setWindowTitle("Preview and Crop")
        self.resize(760, 560)
        root = QVBoxLayout(self)
        self._status = _hint("Previewing the whole frame...")
        root.addWidget(self._status)
        self._label = CropLabel()
        root.addWidget(self._label, 1)
        buttons = QHBoxLayout()
        self._again = QPushButton("Preview Again")
        self._again.clicked.connect(self._run)
        self._clear = QPushButton("Clear Crop")
        self._clear.clicked.connect(lambda _c=False: self._label.set_crop(None))
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self._apply = QPushButton("Apply Crop")
        self._apply.clicked.connect(self.accept)
        self._go = QPushButton("Scan")
        self._go.clicked.connect(self._scan_now)
        for w in (self._again, self._clear):
            buttons.addWidget(w)
        buttons.addStretch(1)
        for w in (cancel, self._apply, self._go):
            buttons.addWidget(w)
        root.addLayout(buttons)
        for w in (self._apply, self._go, self._clear):
            w.setEnabled(False)
        scan.prescan_ready.connect(self._ready)
        scan.state_changed.connect(self._state)
        self._label.set_crop(scan.crop_from_window())
        self._run()

    def _run(self) -> None:
        self._status.setText("Previewing the whole frame...")
        if not self._scan.start_prescan():
            self._status.setText(self._scan.message)

    def _ready(self, picture) -> None:
        self._label.set_picture(picture)
        self._status.setText("Drag on the picture to draw the part to scan.")
        for w in (self._apply, self._go, self._clear):
            w.setEnabled(True)

    def _state(self) -> None:
        if self._scan.error:
            self._status.setText(self._scan.error)
        self._again.setEnabled(not self._scan.busy)

    def crop(self) -> tuple[float, float, float, float] | None:
        return self._label.crop()

    def _scan_now(self) -> None:
        self.scan_now = True
        self.accept()

    def done(self, code: int) -> None:
        try:
            self._scan.prescan_ready.disconnect(self._ready)
            self._scan.state_changed.disconnect(self._state)
        except (TypeError, RuntimeError):
            pass
        if self._scan.busy:
            self._scan.cancel()
        super().done(code)

