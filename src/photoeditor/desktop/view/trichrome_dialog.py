"""Combine three black-and-white frames shot (or scanned) through a red, a green and a blue filter into one colour picture."""

import os

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ...features.open_image.logic import file_dialog_filter
from ...features.trichrome import logic
from ...theme.tokens import THEME
from ..trichrome_worker import TrichromeWorker

_ROWS = ("Red-filter frame", "Green-filter frame", "Blue-filter frame")


class TrichromeDialog(QDialog):
    """The three frames are read as the photos are edited in EFAS (a black-and-white negative is converted first, then each frame supplies one colour channel).
    Nothing is changed in the three frames: the combined picture is a new 16-bit TIFF."""

    open_requested = pyqtSignal(str)

    def __init__(self, db_path: str, paths: list[str] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Combine Photos into Colour (Trichrome)")
        self.resize(720, 460)
        self._db_path = db_path
        self._worker = None
        self._output_touched = False
        self._result_path = ""
        col = QVBoxLayout(self)
        col.setSpacing(THEME.space_md)
        intro = QLabel("Three black-and-white photos of the same scene, each taken through a red, a green or a blue filter, become the red, green and blue channels of one colour "
                       "picture. Each frame is used as you have edited it here (a black-and-white negative is inverted first), so give the three the same crop and turn, or none.")
        intro.setWordWrap(True)
        col.addWidget(intro)
        self.edits: list[QLineEdit] = []
        for i, name in enumerate(_ROWS):
            row = QHBoxLayout()
            label = QLabel(name)
            label.setMinimumWidth(120)
            edit = QLineEdit()
            edit.setPlaceholderText("Choose a photo")
            if paths and i < len(paths):
                edit.setText(paths[i])
            edit.textChanged.connect(self._paths_changed)
            btn = QPushButton("Browse...")
            btn.clicked.connect(lambda _=False, e=edit: self._pick(e))
            row.addWidget(label)
            row.addWidget(edit, 1)
            row.addWidget(btn)
            col.addLayout(row)
            self.edits.append(edit)
        swap = QHBoxLayout()
        self.swap_button = QPushButton("Reverse the order (blue, green, red)")
        self.swap_button.setToolTip("Swap the red and blue frames: for when the frames were picked in the order blue, green, red.")
        self.swap_button.clicked.connect(self._reverse)
        swap.addWidget(self.swap_button)
        swap.addStretch(1)
        col.addLayout(swap)
        self.align = QCheckBox("Line the frames up (a filter change moves the camera a little)")
        self.align.setChecked(True)
        self.balance = QCheckBox("Balance the three colours (make the average colour of the picture neutral)")
        col.addWidget(self.align)
        col.addWidget(self.balance)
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
        self.status.setMaximumHeight(120)
        col.addWidget(self.status)
        buttons = QHBoxLayout()
        self.combine_button = QPushButton("Combine")
        self.combine_button.setDefault(True)
        self.combine_button.clicked.connect(self._start)
        self.open_button = QPushButton("Open the Colour Picture")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self._open_result)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(self.combine_button)
        buttons.addWidget(self.open_button)
        buttons.addWidget(close)
        col.addLayout(buttons)
        self._paths_changed()

    def paths(self) -> list[str]:
        return [e.text().strip() for e in self.edits]

    def _pick(self, edit: QLineEdit) -> None:
        f, _f = QFileDialog.getOpenFileName(self, "Choose a frame", os.path.dirname(edit.text()) if edit.text() else "", file_dialog_filter())
        if f:
            edit.setText(f)

    def _pick_output(self) -> None:
        f, _f = QFileDialog.getSaveFileName(self, "Save the colour picture", self.output.text(), "TIFF (*.tif)")
        if f:
            self.output.setText(f if f.lower().endswith((".tif", ".tiff")) else f + ".tif")
            self._output_touched = True

    def _reverse(self) -> None:
        a, c = self.edits[0], self.edits[2]
        first, last = a.text(), c.text()
        a.setText(last)
        c.setText(first)

    def _paths_changed(self) -> None:
        first = next((p for p in self.paths() if p), "")
        if first and not self._output_touched:
            self.output.setText(logic.suggested_output(first))

    def _start(self) -> None:
        out = self.output.text().strip()
        if not out:
            self.status.setPlainText("Choose where to save the colour picture.")
            return
        if os.path.exists(out):
            self.status.setPlainText("A file with that name already exists. Choose another name so it is not overwritten.")
            return
        if not all(os.path.isfile(p) for p in self.paths()):
            self.status.setPlainText("Choose the three frames first (one of the files was not found).")
            return
        self.combine_button.setEnabled(False)
        self.open_button.setEnabled(False)
        self.status.setPlainText("Working...")
        self._worker = TrichromeWorker(self.paths(), self._db_path, out, self.align.isChecked(), self.balance.isChecked())
        self._worker.progress.connect(lambda i, n, msg: self.status.setPlainText(f"{msg} (step {i + 1} of {n})"))
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_done(self, info: dict) -> None:
        self._result_path = info["path"]
        self.status.setPlainText(info["summary"] + f"\n\nSaved to {info['path']}")
        self.combine_button.setEnabled(True)
        self.open_button.setEnabled(True)

    def _on_failed(self, message: str) -> None:
        self.status.setPlainText(message)
        self.combine_button.setEnabled(True)

    def _open_result(self) -> None:
        if self._result_path:
            self.open_requested.emit(self._result_path)
            self.accept()

    def wait(self, msecs: int = 120000) -> None:
        if self._worker is not None:
            self._worker.wait(msecs)

    def done(self, code: int) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(120000)
        super().done(code)
