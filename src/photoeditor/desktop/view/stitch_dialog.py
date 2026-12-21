"""Stitch several overlapping tiles of one big negative into one picture: a 120 or 4x5 frame scanned in sections, or a long strip. The tiles can be given in any order."""

import os

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QAbstractItemView, QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QVBoxLayout

from ...features.open_image.logic import file_dialog_filter
from ...features.stitching import job
from ...features.stitching.logic import MAX_TILES
from ..stitch_worker import StitchWorker


class StitchDialog(QDialog):
    """Nothing is changed in the tiles: the stitched picture is a new 16-bit TIFF, saved with a small record of how it was joined."""

    open_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Stitch Scans")
        self.resize(700, 560)
        self._worker = None
        self._output_touched = False
        self._result_path = ""
        col = QVBoxLayout(self)
        intro = QLabel("Join overlapping scans or photos of one big negative into a single picture. Give every tile, in any order: EFAS finds how they fit by their detail. "
                       "Neighbouring tiles should overlap by about a fifth and be shot with the same exposure and focus, the camera moved parallel to the film.")
        intro.setWordWrap(True)
        col.addWidget(intro)
        self.tiles = QListWidget()
        self.tiles.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        col.addWidget(self.tiles, 1)
        row = QHBoxLayout()
        add = QPushButton("Add Tiles...")
        add.clicked.connect(self._add_tiles)
        remove = QPushButton("Remove Selected")
        remove.clicked.connect(self._remove_selected)
        row.addWidget(add)
        row.addWidget(remove)
        row.addStretch(1)
        col.addLayout(row)
        self.even = QCheckBox("Even out the brightness between tiles")
        self.even.setChecked(True)
        self.even.setToolTip("Gives each tile a small brightness correction (kept close to 1) so the seams do not show a step where the light changed between shots")
        col.addWidget(self.even)
        out = QHBoxLayout()
        out.addWidget(QLabel("Save as"))
        self.output = QLineEdit()
        self.output.textEdited.connect(lambda _t: setattr(self, "_output_touched", True))
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._pick_output)
        out.addWidget(self.output, 1)
        out.addWidget(browse)
        col.addLayout(out)
        self.status = QPlainTextEdit()
        self.status.setReadOnly(True)
        self.status.setMaximumHeight(130)
        col.addWidget(self.status)
        buttons = QHBoxLayout()
        self.stitch_button = QPushButton("Stitch")
        self.stitch_button.setDefault(True)
        self.stitch_button.clicked.connect(self._start)
        self.open_button = QPushButton("Open Stitched Picture")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self._open_result)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(self.stitch_button)
        buttons.addWidget(self.open_button)
        buttons.addWidget(close)
        col.addLayout(buttons)

    def _add_tiles(self) -> None:
        files, _f = QFileDialog.getOpenFileNames(self, "Choose the tiles of one picture", "", file_dialog_filter())
        self.add_paths(files)

    def add_paths(self, files: list[str]) -> None:
        have = set(self.paths())
        for f in files:
            if f not in have:
                self.tiles.addItem(f)
                have.add(f)
        self._paths_changed()

    def _remove_selected(self) -> None:
        for item in self.tiles.selectedItems():
            self.tiles.takeItem(self.tiles.row(item))
        self._paths_changed()

    def paths(self) -> list[str]:
        return [self.tiles.item(r).text() for r in range(self.tiles.count())]

    def _pick_output(self) -> None:
        f, _f = QFileDialog.getSaveFileName(self, "Save stitched picture", self.output.text(), "TIFF (*.tif)")
        if f:
            self.output.setText(f if f.lower().endswith((".tif", ".tiff")) else f + ".tif")
            self._output_touched = True

    def _paths_changed(self) -> None:
        paths = self.paths()
        if paths and not self._output_touched:
            self.output.setText(job.suggested_output(paths[0]))
        self.status.setPlainText(f"{len(paths)} tiles." if paths else "")

    def _start(self) -> None:
        paths = self.paths()
        out = self.output.text().strip()
        if len(paths) < 2:
            self.status.setPlainText("Add at least two tiles.")
            return
        if len(paths) > MAX_TILES:
            self.status.setPlainText(f"At most {MAX_TILES} tiles can be joined at once.")
            return
        if not out:
            self.status.setPlainText("Choose where to save the stitched picture.")
            return
        if os.path.exists(out) and not job.is_stitched_scan(out):
            self.status.setPlainText("A file with that name already exists and was not made by stitching. Choose another name so it is not overwritten.")
            return
        self.stitch_button.setEnabled(False)
        self.open_button.setEnabled(False)
        self.status.setPlainText("Working...")
        self._worker = StitchWorker(paths, out, self.even.isChecked())
        self._worker.progress.connect(lambda i, n, msg: self.status.setPlainText(f"{msg} ({i + 1} of {n})"))
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_done(self, info: dict) -> None:
        self._result_path = info["path"]
        self.status.setPlainText(info["summary"] + f"\n\nSaved to {info['path']}")
        self.stitch_button.setEnabled(True)
        self.open_button.setEnabled(True)

    def _on_failed(self, message: str) -> None:
        self.status.setPlainText(message)
        self.stitch_button.setEnabled(True)

    def _open_result(self) -> None:
        if self._result_path:
            self.open_requested.emit(self._result_path)
            self.accept()

    def wait(self, msecs: int = 60000) -> None:
        if self._worker is not None:
            self._worker.wait(msecs)

    def done(self, code: int) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(60000)
        super().done(code)
