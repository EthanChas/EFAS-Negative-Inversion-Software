"""Finish Session keeps the edits of the photos it files, under the spelling the Library finds them by.

A Library folder added through a dialog is spelled with forward slashes (E:/Photos/Film), and a scan of it spells a photo "E:/Photos/Film\\Hotstack\\22-11-2026\\a.png" - the index, the Workbench
and the folder views all look a photo's edits up by that exact string. Filing used to save them under the hotstack folder's own spelling, so the filed photos showed without their edits."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from photoeditor.features.livefolder import filing as F

SRC = str(Path(__file__).resolve().parents[1] / "src")


def test_a_path_is_spelled_the_way_the_librarys_scan_spells_it(tmp_path):
    root = str(tmp_path / "Film").replace("\\", "/")
    os.makedirs(os.path.join(root, "Hotstack", "22-11-2026"))
    photo = os.path.join(str(tmp_path), "Film", "Hotstack", "22-11-2026", "a.png")
    open(photo, "wb").write(b"x")
    from photoeditor.features.library.index import scan_files

    scanned = [p for p, _s, _m in scan_files([root])]
    assert scanned == [F.spelled_like_library(photo, [root])], "exactly what the scan produces"
    assert F.spelled_like_library(photo, [root]) != photo or os.sep != "\\"
    assert F.spelled_like_library(photo, [str(tmp_path / "Other")]) == photo, "under no Library folder: as it is"
    deeper = root + "/Hotstack"
    assert F.spelled_like_library(photo, [root, deeper]) == [p for p, _s, _m in scan_files([deeper])][0], "the nearest Library folder wins"


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    from datetime import datetime
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp()
    film = os.path.join(work, "Film"); shoot = os.path.join(film, "Hotstack"); day = os.path.join(shoot, "2026_10_16"); other = os.path.join(work, "other")
    os.makedirs(day); os.makedirs(other)
    film_forward = film.replace("\\", "/")                  # the Library folder as a dialog gave it
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    def frame(path, seed):
        cv2.imwrite(path, np.random.default_rng(seed).integers(30, 220, (60, 90, 3), dtype=np.uint8)); return path
    cv2.imwrite(os.path.join(other, "x.png"), np.zeros((20, 20, 3), np.uint8))
    from PyQt6.QtWidgets import QApplication, QMessageBox
    app = QApplication([])
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.library import query as Q
    from photoeditor.features.library.index import scan_files
    from photoeditor.features.persistence import edit_store as E
    win = aw.AppWindow(); win.show(); win.open_folder(other)
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    def until(cond, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            app.processEvents()
            if cond(): return True
            time.sleep(0.01)
        return False
    pump(1.0)
    live, c, db, lt = win._live, win.controller, win.controller._db, win._lighttable
    live._interval = 60
    got = []; live.arrived.connect(got.append)
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    win.set_view("lighttable"); pump(0.5); until(lambda: win._index_worker is None)
    lt.library_panel._tree.add_root(film_forward)          # the Library folder, spelled as a dialog spells it
    lt._live_editor_action.setChecked(False)
    win._on_hotstack_requested(shoot, True); pump(0.3); until(lambda: win._index_worker is None)
    def arrive(path, seed):
        n = len(got); p = frame(path, seed); assert until(lambda: len(got) > n); return p
    a = arrive(os.path.join(day, "a.png"), 1); b = arrive(os.path.join(day, "b.png"), 2); cc = arrive(os.path.join(day, "c.png"), 3)
    norm = Q.norm
    def edit_exposure(path, ev):
        win.open_in_editor(path); assert until(lambda: norm(c.state.image_path or "") == norm(path)); pump(0.8)
        c.set_exposure_ev(ev); pump(1.2)
    edit_exposure(a, 1.5); win.set_view("lighttable"); pump(0.5)      # saved when it was left
    edit_exposure(b, -1.0)                                             # still open in the editor
    win.finish_live_session(); pump(2.0)

    today = datetime.now().strftime("%d-%m-%Y")
    scanned = {os.path.basename(p): p for p, _s, _m in scan_files([film_forward]) if today in p}     # how the Library's scan spells the filed photos
    assert sorted(scanned) == ["a.png", "b.png", "c.png"], scanned
    for name, ev in (("a.png", 1.5), ("b.png", -1.0)):
        st = E.load_edit_state(db, scanned[name])
        assert st is not None and abs(st["exposure_ev"] - ev) < 1e-6, (name, scanned[name], [r[0] for r in db.execute("SELECT path FROM edits")])
    assert E.load_edit_state(db, scanned["c.png"]) is None, "an untouched photo has nothing saved"
    assert [r[0] for r in db.execute("SELECT path FROM edits WHERE path LIKE ?", ("%" + today + "%",))].__len__() == 2, "one row each, not a second under another spelling"
    idx_paths = {r[0] for r in c.library_index_paths()} if hasattr(c, "library_index_paths") else None
    # the photo that was open comes back open with its edit, and the Workbench's own path for a saved one opens with it
    assert abs(c.state.exposure_ev + 1.0) < 1e-6
    win.open_in_editor(scanned["a.png"]); assert until(lambda: norm(c.state.image_path or "") == norm(scanned["a.png"])); pump(0.8)
    assert abs(c.state.exposure_ev - 1.5) < 1e-6, c.state.exposure_ev
    print("OK finish-session edits")
    os._exit(0)
""")


def test_finish_session_saves_the_edits_where_the_librarys_scan_looks_for_them():
    r = subprocess.run([sys.executable, "-u", "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "OK finish-session edits" in r.stdout, r.stdout[-2000:] + r.stderr[-3500:]
