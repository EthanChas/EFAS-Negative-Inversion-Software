"""The warning icon for modules that are on together and are not meant to be (features/modconflicts, desktop/view/conflict_badge.py)."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

from photoeditor.features.modconflicts import logic as L

SRC = str(Path(__file__).resolve().parents[1] / "src")


def keys(**kw):
    return [c.key for c in L.find(L.Snapshot(**kw))]


def test_nothing_is_wrong_with_a_photo_as_it_opens():
    assert L.find(L.Snapshot()) == [] and L.tooltip([]) == ""


def test_one_dust_finder_is_fine_two_are_not():
    assert keys(auto_dust=True) == [] and keys(ai_dust=True) == [] and keys(dust_extra={"dustguard": {}}) == [] and keys(dust_extra={"filmdust": {}}) == []
    both = L.find(L.Snapshot(auto_dust=True, dust_extra={"dustguard": {"threshold": 0.5}}))
    assert [(c.key, c.modules) for c in both] == [("dust", ("Auto Dust Removal", "Dust Guard"))]
    everything = L.find(L.Snapshot(auto_dust=True, ai_dust=True, dust_extra={"dustguard": {}, "filmdust": {}}))[0]
    assert everything.modules == ("Auto Dust Removal", "AI Dust Detection", "Dust Guard", "Film Dust"), "every one that is on is named, in the order of the Correction tab"
    assert "one at a time" in everything.why


def test_infrared_dust_works_alongside_the_others_so_it_is_never_a_clash():
    assert keys(dust_extra={"irdust": {}}) == [] and keys(auto_dust=True, dust_extra={"irdust": {}}) == []
    assert L.find(L.Snapshot(auto_dust=True, ai_dust=True, dust_extra={"irdust": {}}))[0].modules == ("Auto Dust Removal", "AI Dust Detection")


def test_a_scanners_colour_twice_is_a_clash():
    assert keys(lab_response="frontier") == [] and keys(engine="noritsu") == [] and keys(print_stock="frontier") == [], "one of them alone is the point of it"
    noritsu = L.find(L.Snapshot(engine="noritsu", lab_response="frontier"))
    assert [(c.key, c.modules[0], c.modules[1]) for c in noritsu] == [("scanner-look", "Conversion: Noritsu look", "Lab Look > Scanner colour: Frontier")]
    stock = L.find(L.Snapshot(engine="print", print_stock="pakon", lab_response="noritsu"))[0]
    assert stock.modules == ("Print stock: Digital (Pakon)", "Lab Look > Scanner colour: Noritsu")
    assert L.find(L.Snapshot(engine="print", print_stock="frontier", lab_response="pakon"))[0].modules[0] == "Print stock: Digital (Frontier)"
    paper = L.find(L.Snapshot(print_stock="fuji_crystal_hd", lab_response="crystal"))[0]
    assert paper.modules[0].startswith("Print stock: Fujicolor Crystal Archive") and "paper" in paper.why


def test_a_scanner_colour_that_is_off_or_that_cannot_double_is_left_alone():
    assert keys(engine="noritsu", lab_response="none") == [] and keys(engine="noritsu", lab_response="frontier", lab_response_amount=0.0) == [], "none, or an amount of nothing"
    assert keys(engine="standard", print_stock="frontier", lab_response="frontier") == [], "the print stock is only used by the NegPy Conversion"
    assert keys(engine="print", print_stock="kodak_2383", lab_response="frontier") == [] and keys(engine="print", print_stock="", lab_response="crystal") == []
    assert keys(print_stock="fuji_crystal", lab_response="frontier") == [], "another scanner's colour on Crystal Archive paper is a look, not the same thing twice"


def test_the_tip_names_each_clash_and_says_why():
    tip = L.tooltip(L.find(L.Snapshot(auto_dust=True, dust_extra={"filmdust": {}}, engine="noritsu", lab_response="frontier")))
    assert tip.startswith("These modules are on together")
    assert "Auto Dust Removal + Film Dust" in tip and "Conversion: Noritsu look + Lab Look > Scanner colour: Frontier" in tip
    assert tip.count("\n\n") == 2, "one block for each"


def test_the_snapshot_is_read_from_the_editors_state():
    state = SimpleNamespace(dust_auto=True, ai_dust=False, dust_extra={"dustguard": {}}, metering=SimpleNamespace(engine="noritsu", print_stock="frontier"), lab_response="frontier", lab_response_amount=0.5)
    snap = L.snapshot_of(state)
    assert snap == L.Snapshot(auto_dust=True, ai_dust=False, dust_extra={"dustguard": {}}, engine="noritsu", print_stock="frontier", lab_response="frontier", lab_response_amount=0.5)
    assert [c.key for c in L.find(snap)] == ["dust", "scanner-look"]
    assert L.snapshot_of(SimpleNamespace()) == L.Snapshot(), "a state with none of it is a clean one"


_SCRIPT = textwrap.dedent(r"""
    import os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    work = tempfile.mkdtemp()
    import numpy as np, cv2
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False})
    from PyQt6.QtWidgets import QApplication
    img = np.zeros((300, 450, 3), np.uint8); img[:] = (30, 60, 200); img[100:200, 150:300] = (225, 195, 55)
    path = os.path.join(work, "a.png"); cv2.imwrite(path, img[..., ::-1])
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.theme import runtime
    runtime.apply(app)
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.features.lablook import logic as lab
    from photoeditor.features.negative.metering import Metering
    win = aw.AppWindow(); win.resize(1500, 950); win.show(); win.open_folder(work, prefer=path)
    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    pump(2.5)
    c = win.controller; badge = win._conflict_badge
    assert c.state.image_path == path

    # --- a photo with nothing wrong shows no icon
    assert badge.isHidden() and badge.conflicts() == [] and badge.toolTip() == ""

    # --- two dust finders on: a small warning icon at the top right, left of the view buttons, whose tip names both
    c.set_dust(True, 0.66, 4, 0.5); pump(0.5)
    assert badge.isHidden(), "one dust finder is fine"
    c.set_dust_module("dustguard", True); pump(0.8)
    assert badge.isVisible() and not badge.icon().isNull() and badge.icon().pixmap(16, 16).toImage().width() > 0
    assert "Auto Dust Removal + Dust Guard" in badge.toolTip() and "one at a time" in badge.toolTip()
    row = win._view_row
    assert badge.parentWidget() is win._view_buttons["editor"].parentWidget()
    order = [row.itemAt(i).widget() for i in range(row.count())]
    assert order[0] is badge and order[1] is win._view_buttons["slideshow"], "first in the corner, before the view buttons"
    assert badge.geometry().right() < win._view_buttons["slideshow"].geometry().left() and badge.width() <= 24 and badge.height() <= 22, "small, and beside them"
    assert badge.geometry().top() < 40, "at the top of the window"

    # --- put right: it goes away
    c.set_dust_module("dustguard", False); pump(0.8)
    assert badge.isHidden()

    # --- the Noritsu look with the Lab Look's scanner colour on top
    c.set_dust(False, 0.66, 4, 0.5)
    c.set_metering(Metering(engine="noritsu")); pump(0.8)
    assert badge.isHidden()
    c.set_lab_look({**lab.ALL_DEFAULTS, "lab_response": "frontier", "lab_response_amount": 1.0}); pump(1.0)
    assert badge.isVisible() and "Conversion: Noritsu look + Lab Look > Scanner colour: Frontier" in badge.toolTip()
    # both at once: both are listed
    c.set_dust(True, 0.66, 4, 0.5); c.set_dust_module("filmdust", True); pump(0.8)
    assert badge.toolTip().count("\n\n") == 2 and "Auto Dust Removal + Film Dust" in badge.toolTip() and "Noritsu look" in badge.toolTip()
    c.set_dust_module("filmdust", False); c.set_dust(False, 0.66, 4, 0.5)

    # --- it is about the photo in the editor, so it is only there while the editor is
    win.set_view("lighttable"); pump(0.5)
    assert badge.isHidden() and badge.conflicts(), "kept, but not shown in the Workbench"
    win.set_view("editor"); pump(0.5)
    assert badge.isVisible()

    # --- putting the Scanner colour back to None takes the warning away
    c.set_lab_look({**lab.ALL_DEFAULTS, "lab_response": "none"}); pump(0.8)
    assert badge.isHidden()
    print("OK conflicts")
    win.close()
""")


def test_the_icon_shows_while_modules_clash_and_names_them():
    r = subprocess.run([sys.executable, "-c", _SCRIPT], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "OK conflicts" in r.stdout, r.stdout[-2000:] + r.stderr[-3500:]
