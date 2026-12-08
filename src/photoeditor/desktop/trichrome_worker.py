"""Background thread for combining three filtered frames into one colour picture, so the window stays responsive while three full-size photos are rendered."""

import os

from PyQt6.QtCore import QThread, pyqtSignal

from ..features.persistence import edit_store
from ..features.trichrome import logic
from .export_worker import render_full_resolution


def run(paths: list[str], db_path: str, out_path: str, align: bool, balance: bool, progress=None) -> dict:
    """Render each frame with its own saved edits (so a black-and-white negative is converted first), combine them and write the TIFF.
    Returns {'path', 'summary'}; raises logic.TrichromeError with a plain message when the frames cannot be combined."""
    if len(paths) != 3 or not all(paths):
        raise logic.TrichromeError("Choose the red-filter, green-filter and blue-filter frames.")
    if len({os.path.normcase(os.path.abspath(p)) for p in paths}) != 3:
        raise logic.TrichromeError("Each of the three frames has to be a different photo.")
    if os.path.normcase(os.path.abspath(out_path)) in {os.path.normcase(os.path.abspath(p)) for p in paths}:
        raise logic.TrichromeError("The combined picture cannot overwrite one of the three frames.")
    conn = edit_store.connect(db_path)
    try:
        frames = []
        for i, path in enumerate(paths):
            if progress:
                progress(i, 5, f"Rendering {os.path.basename(path)}")
            try:
                frames.append(render_full_resolution(path, conn, None, True)[0])
            except Exception as exc:
                raise logic.TrichromeError(f"{os.path.basename(path)} could not be read ({exc}).") from exc
    finally:
        conn.close()
    if progress:
        progress(3, 5, "Aligning and combining")
    result = logic.combine(*frames, align=align, balance=balance)
    if progress:
        progress(4, 5, "Saving")
    logic.write_tiff(result.rgb16, out_path)
    return {"path": out_path, "summary": logic.summarise(result), "result": result}


class TrichromeWorker(QThread):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, paths: list[str], db_path: str, out_path: str, align: bool, balance: bool):
        super().__init__()
        self._args = (paths, db_path, out_path, align, balance)

    def run(self) -> None:
        try:
            self.done.emit(run(*self._args, progress=self.progress.emit))
        except logic.TrichromeError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
