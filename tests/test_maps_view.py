"""The Maps view in the running window: the page and its map, markers and groups, the mouse and the keys, dragging photos on and off the map, undo and redo, locations, Find Location, and
putting photos on a GPX track. Each script runs in its own process against a fake map server (no internet), real photos with GPS in their files and the real main window."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")

_PRELUDE = textwrap.dedent(r"""
    import http.server, io, json, os, sys, tempfile, threading, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PHOTOEDITOR_DATA_DIR"] = tempfile.mkdtemp(); os.environ["PHOTOEDITOR_AUDIO"] = "off"
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    work = tempfile.mkdtemp()
    import numpy as np, piexif
    from PIL import Image, ImageDraw
    from datetime import datetime, timedelta, timezone

    class Handler(http.server.BaseHTTPRequestHandler):
        hits = 0
        def log_message(self, *a): pass
        def do_GET(self):
            try:
                z, x, y = (int(v) for v in self.path.strip("/").replace(".png", "").split("/"))
            except ValueError:
                self.send_response(404); self.end_headers(); return
            Handler.hits += 1
            img = Image.new("RGB", (256, 256), (205 + (x * 7) % 40, 220 + (y * 5) % 30, 195)); ImageDraw.Draw(img).rectangle([0, 0, 255, 255], outline=(125, 145, 125))
            buf = io.BytesIO(); img.save(buf, "PNG"); data = buf.getvalue()
            self.send_response(200); self.send_header("Content-Type", "image/png"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    PORT = server.server_address[1]

    def dms(v):
        v = abs(v); d = int(v); m = int((v - d) * 60); s = (v - d - m / 60) * 3600
        return ((d, 1), (m, 1), (int(round(s * 1000)), 1000))

    def make(name, colour, taken, gps=None):
        arr = np.zeros((300, 450, 3), np.uint8); arr[:] = colour; arr[100:200, 150:300] = (255 - colour[0], 255 - colour[1], 255 - colour[2])
        exif = {"0th": {}, "Exif": {piexif.ExifIFD.DateTimeOriginal: taken.encode()}, "GPS": {}, "1st": {}, "Interop": {}}
        if gps:
            exif["GPS"] = {piexif.GPSIFD.GPSLatitudeRef: b"N" if gps[0] >= 0 else b"S", piexif.GPSIFD.GPSLatitude: dms(gps[0]),
                           piexif.GPSIFD.GPSLongitudeRef: b"E" if gps[1] >= 0 else b"W", piexif.GPSIFD.GPSLongitude: dms(gps[1])}
        path = os.path.join(work, name)
        Image.fromarray(arr).save(path, "JPEG", exif=piexif.dump(exif))
        return path

    A = make("a.jpg", (30, 60, 200), "2026:01:01 10:05:00", (51.5, -0.12))
    B = make("b.jpg", (200, 60, 30), "2026:01:01 10:06:00", (51.5001, -0.1201))
    C = make("c.jpg", (40, 190, 60), "2026:01:01 10:07:00", (48.85, 2.35))
    D = make("d.jpg", (220, 200, 40), "2026:01:01 10:07:00")
    E = make("e.jpg", (120, 120, 120), "2026:01:01 10:09:00")
    F = make("f.jpg", (60, 160, 160), "2026:01:01 10:40:00")
    ALL = [A, B, C, D, E, F]
    name = lambda p: os.path.basename(p)

    from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt
    from PyQt6.QtGui import QDropEvent, QKeyEvent, QMouseEvent, QWheelEvent
    from PyQt6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from photoeditor.theme import runtime
    runtime.apply(app)
    from photoeditor.features.settings import logic as S
    S.save({"scan_quality": False, "advanced_mode": False})
    from photoeditor.features.maps import geo, store as map_store
    from photoeditor.features.maps.sources import MapSource
    from photoeditor.features.persistence import edit_store
    from photoeditor.desktop.view import app_window as aw
    from photoeditor.desktop.view.map_widget import MIME, LocationShape

    def pump(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)
    def wait_for(cond, seconds=25):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            if cond(): return True
            time.sleep(0.02)
        return False

    def _mouse(w, kind, pos, button, buttons, mods=Qt.KeyboardModifier.NoModifier):
        local = QPointF(float(pos[0]), float(pos[1]))
        app.sendEvent(w, QMouseEvent(kind, local, QPointF(w.mapToGlobal(QPoint(int(pos[0]), int(pos[1])))), button, buttons, mods))
    LEFT, NONE = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    def press(w, pos, mods=Qt.KeyboardModifier.NoModifier): _mouse(w, QEvent.Type.MouseButtonPress, pos, LEFT, LEFT, mods)
    def drag_to(w, pos, mods=Qt.KeyboardModifier.NoModifier): _mouse(w, QEvent.Type.MouseMove, pos, NONE, LEFT, mods)
    def release(w, pos, mods=Qt.KeyboardModifier.NoModifier): _mouse(w, QEvent.Type.MouseButtonRelease, pos, LEFT, NONE, mods)
    def hover(w, pos): _mouse(w, QEvent.Type.MouseMove, pos, NONE, NONE)
    def dbl(w, pos): _mouse(w, QEvent.Type.MouseButtonDblClick, pos, LEFT, LEFT)
    def click(w, pos, mods=Qt.KeyboardModifier.NoModifier): press(w, pos, mods); release(w, pos, mods)
    def wheel(w, pos, delta, mods=Qt.KeyboardModifier.NoModifier):
        app.sendEvent(w, QWheelEvent(QPointF(float(pos[0]), float(pos[1])), QPointF(w.mapToGlobal(QPoint(int(pos[0]), int(pos[1])))), QPoint(0, 0), QPoint(0, delta), NONE, mods, Qt.ScrollPhase.NoScrollPhase, False))
    _keep = []
    def drop(w, pos, payload):
        mime = QMimeData(); mime.setData(MIME, json.dumps(payload).encode("utf-8")); _keep.append(mime)
        ev = QDropEvent(QPointF(float(pos[0]), float(pos[1])), Qt.DropAction.MoveAction, mime, LEFT, Qt.KeyboardModifier.NoModifier)
        ev.ignore()
        w.dropEvent(ev)      # (Qt delivers a drop only after a real drag: the widget's own handler is what is tested)
        return ev
    def key(w, k, mods=Qt.KeyboardModifier.NoModifier):
        for t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease): app.sendEvent(w, QKeyEvent(t, k, mods))

    win = aw.AppWindow(); win.resize(1500, 950); win.show(); win.open_folder(work, prefer=A)
    pump(1.5)
    maps = win._maps; mw = maps.map_widget
    fake = MapSource("fake", "Fake", f"http://127.0.0.1:{PORT}/{{z}}/{{x}}/{{y}}.png", 19, "(c) fake maps")
    mw.set_source(fake)
    win._view_buttons["maps"].click()
    pump(1.5)
    assert maps._places == {}, "a digital camera's own GPS (A, B and C have it in their files) is discarded: nothing is on the map until a place is given"
    assert "0 with a place" in maps._collection_text.text(), maps._collection_text.text()
    map_store.set_places(win.controller._db, {A: map_store.Geo(51.5, -0.12), B: map_store.Geo(51.5001, -0.1201), C: map_store.Geo(48.85, 2.35)})       # (places given on the map)
    maps.reload()
    assert wait_for(lambda: len(maps._places) == 3), maps._places
    pump(1.0)
    def marker_for(path):
        return next(m for m in mw.markers() if path in m.members)
    def body_point(m):
        sx, sy = mw._marker_origin(m); w, h = mw.marker_size(m)
        return (sx + min(6, w / 2), sy - 13 - min(6, h / 2))
    def tip_point(m):
        return mw._marker_origin(m)
""")


def _run(body: str, timeout: int = 900) -> None:
    script = _PRELUDE + textwrap.dedent(body)
    r = subprocess.run([sys.executable, "-c", script], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0 and "OK maps" in r.stdout, r.stdout[-2500:] + r.stderr[-4000:]


def test_the_maps_page_markers_groups_settings_and_the_mouse():
    _run(r"""
    # --- the page is a real page: Maps beside the others, the places given to photos on the map, the strip under it, nothing of "Soon"
    assert win.view_name() == "maps" and win._view_buttons["maps"].isChecked() and not win._view_buttons["editor"].isChecked()
    assert win._view_stack.currentWidget() is maps and "coming soon" not in win._view_buttons["maps"].toolTip().lower()
    assert [name(p) for p in maps.strip.paths()] == [name(p) for p in ALL]
    assert {name(p) for p in maps._places} == {"a.jpg", "b.jpg", "c.jpg"}, "the places given on the map"
    north, south, west, east = mw.bbox()
    assert all(south <= g.lat <= north and west <= g.lon <= east for g in maps._places.values()), "the map went to where the photos are"
    assert "6 photos in the list, 3 with a place" in maps._collection_text.text()
    assert mw.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert Handler.hits > 0 and os.path.isdir(os.path.join(os.environ["PHOTOEDITOR_DATA_DIR"], "map-tiles", "fake")), "tiles were fetched and kept on disk"

    # --- photos near each other are one marker with a count: white when they share a place, yellow when not
    mw.set_view(50.2, 1.0, 6); pump(0.6)
    counts = sorted((m.count, m.same_loc) for m in mw.markers())
    assert counts == [(1, True), (2, False)], counts
    group = marker_for(A)
    assert group.members == [A, B] and marker_for(C).count == 1
    mw.set_view(51.5, -0.12, 19); pump(0.6)
    assert sorted(m.count for m in mw.markers()) == [1, 1], "zoomed right in they come apart"
    mw.set_view(50.2, 1.0, 6); pump(0.6)

    # --- the wheel over a marker leafs through its group and never zooms
    group = marker_for(A); zoom = mw.zoom(); shown = group.key
    wheel(mw, body_point(group), -120)
    assert group.key != shown and group.key in (A, B) and mw.zoom() == zoom, "next photo of the group"
    wheel(mw, body_point(group), 120); assert group.key == shown, "and back"

    # --- hovering a marker shows that photo's details; the pointer leaving clears them
    hover(mw, body_point(group)); pump(0.1)
    assert maps.info_panel._values["name"].text() == "a.jpg" and "N 51" in maps.info_panel._values["lat"].text()
    assert maps.info_panel._values["taken"].text() == "2026-01-01 10:05:00"
    hover(mw, (5, 400)); pump(0.1)
    assert maps.info_panel._values["name"].text() == ""

    # --- thumbnails, count, none (Shift+S goes round them); the markers are not there to hit when none
    assert maps.settings_panel._thumbs.currentData() == "thumbnails" and mw.marker_at(QPointF(*body_point(group))) is not None
    key(maps, Qt.Key.Key_S, Qt.KeyboardModifier.ShiftModifier)
    assert maps.settings_panel._thumbs.currentData() == "count" and S.get("map_thumbnails") == "count"
    group = marker_for(A); w, h = mw.marker_size(group)
    assert h < 30, "only the count"
    hover(mw, body_point(group)); pump(0.1)
    assert mw.marker_size(group)[1] > 30, "the thumbnail is shown while the pointer is over it"
    hover(mw, (5, 400))
    key(maps, Qt.Key.Key_S, Qt.KeyboardModifier.ShiftModifier)
    assert S.get("map_thumbnails") == "none" and mw.marker_at(QPointF(*body_point(group))) is None
    key(maps, Qt.Key.Key_S, Qt.KeyboardModifier.ShiftModifier)
    assert S.get("map_thumbnails") == "thumbnails"

    # --- the settings take effect and are kept: max images, the group size, the group minimum
    maps.settings_panel._max.setValue(1); pump(0.5)
    assert len(mw.markers()) == 1
    maps.settings_panel._max.setValue(100); pump(0.5)
    maps.settings_panel._min.setValue(3); pump(0.5)
    assert sorted((m.count, m.same_loc) for m in mw.markers()) == [(1, True), (2, False)], ("darktable counts the photo a group is built round out of the minimum: two in one square still group at 3", [(m.members, m.count) for m in mw.markers()])
    maps.settings_panel._min.setValue(1)
    mw.set_view(51.5, -0.12, 14); pump(0.6)
    assert sorted(m.count for m in mw.markers()) == [2], "a and b are eleven metres apart: one marker at the usual group size"
    maps.settings_panel._factor.setValue(1); pump(0.5)
    assert sorted(m.count for m in mw.markers()) == [1, 1], "and two at the smallest"
    maps.settings_panel._factor.setValue(25); pump(0.5)
    assert S.get("map_group_factor") == 25 and sorted(m.count for m in mw.markers()) == [2]
    mw.set_view(50.2, 1.0, 6); pump(0.5)
    maps.settings_panel._osd.setChecked(False); pump(0.2)
    assert S.get("map_show_osd") is False and mw._osd is False
    maps.settings_panel._osd.setChecked(True)
    maps.settings_panel._source.setCurrentText("OpenTopoMap"); pump(0.2)
    assert mw.source().name == "OpenTopoMap" and S.get("map_source") == "OpenTopoMap"
    mw.set_source(fake); S.save({"map_source": "OpenStreetMap I"})
    maps.settings_panel.reset(); pump(0.3)
    assert S.get("map_max_images") == 100 and S.get("map_source") == "OpenStreetMap I"
    mw.set_source(fake)

    # --- only the list's photos: with Filtered images on the map shows the Workbench's list
    win.set_view("lighttable"); pump(0.5)
    win._lighttable.set_search("name:a"); assert wait_for(lambda: win._lighttable.row_count() >= 1 and len(win._lighttable.shown_rows()) == 1, 10)
    win.set_view("maps"); pump(0.8); mw.set_source(fake)
    mw.set_view(50.2, 1.0, 6); pump(0.6)
    assert [name(p) for p in maps.strip.paths()] == ["a.jpg"], "the strip shows the Workbench's list"
    assert sorted(m.count for m in mw.markers()) == [1, 2], "but the map still shows every photo with a place"
    key(maps, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier); pump(0.5)
    assert S.get("map_filter_images") is True
    assert [m.members for m in mw.markers()] == [[A]], "only the photo of the list"
    key(maps, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier); pump(0.5)
    assert S.get("map_filter_images") is False
    win.set_view("lighttable"); win._lighttable.set_search(""); pump(0.6); win.set_view("maps"); pump(0.8); mw.set_source(fake)

    # --- the map: drag pans, the wheel zooms near the pointer, a double-click zooms in there, the arrows and +/- buttons, the keys
    mw.set_view(30.0, 20.0, 5); pump(0.3)
    lat0, lon0 = mw.centre()
    press(mw, (500, 400)); drag_to(mw, (440, 400)); release(mw, (440, 400))
    assert mw.centre()[1] > lon0 and abs(mw.centre()[0] - lat0) < 0.5, "dragging left moves the map east"
    mw.set_view(30.0, 20.0, 5)
    wheel(mw, (700, 150), 120)
    assert mw.zoom() == 6
    cx, cy = mw.width() / 2, mw.height() / 2
    assert mw.centre()[1] > 20.0, "zooming in towards the right of the centre moves the centre that way"
    wheel(mw, (700, 150), -120); assert mw.zoom() == 5
    mw.set_view(30.0, 20.0, 5)
    dbl(mw, (700, 300)); assert mw.zoom() == 6 and mw.centre()[1] > 20.0
    mw.set_view(30.0, 20.0, 5)
    click(mw, (10 + 45, 10 + 60 + 7 + 15)); assert mw.zoom() == 6, "the + button"
    click(mw, (10 + 15, 10 + 60 + 7 + 15)); assert mw.zoom() == 5, "the - button"
    before = geo.to_pixel(*mw.centre(), 5)
    click(mw, (10 + 30 + 20, 10 + 30)); after = geo.to_pixel(*mw.centre(), 5)
    assert after[0] - before[0] == 5 or abs(after[0] - before[0] - 5) < 0.01, "the right arrow moves the map five pixels"
    before = geo.to_pixel(*mw.centre(), 5)
    key(mw, Qt.Key.Key_Down); after = geo.to_pixel(*mw.centre(), 5); assert abs(after[1] - before[1] - 10) < 0.01
    key(mw, Qt.Key.Key_Left, Qt.KeyboardModifier.ControlModifier); after2 = geo.to_pixel(*mw.centre(), 5); assert abs(after2[0] - after[0] + 100) < 0.01
    mw.set_view(0, 0, 19); mw.zoom_to(25); assert mw.zoom() == mw.max_zoom() == 19
    mw.zoom_to(-4); assert mw.zoom() == 0
    mw.set_view(20, 0, 3)

    # --- the view is kept for the next time; a double-click on a marker opens its photo
    maps._save_view(); assert S.get("map_zoom") == 3 and abs(S.get("map_lat") - 20) < 1e-6
    mw.set_view(50.2, 1.0, 6); pump(0.6)
    marker = marker_for(C)
    dbl(mw, body_point(marker)); pump(1.5)
    assert win.view_name() == "editor" and win.controller.state.image_path == C, (win.view_name(), win.controller.state.image_path)
    win.set_view("maps"); pump(0.5)
    print("OK maps")
    win.close()
    """)


def test_dragging_photos_on_and_off_the_map_undo_and_redo():
    _run(r"""
    drop_at = (450, 300)
    # --- a photo dragged from the strip onto the map is given the place under where its bottom left corner is dropped
    mw.set_view(50.2, 1.0, 6); pump(0.5)
    ev = drop(mw, drop_at, {"keys": [D], "from": "strip"}); assert ev.isAccepted()
    lat, lon = mw.to_geo(*drop_at)
    got = maps.place_of(D); assert got is not None and abs(got.lat - lat) < 1e-9 and abs(got.lon - lon) < 1e-9 and got.ele is None
    assert D in maps.strip.placed and len(maps._places) == 4
    pump(0.3); assert marker_for(D).count == 1 and sum(m.count for m in mw.markers()) == 4
    # a drop of several moves them all to one place
    drop(mw, (300, 250), {"keys": [E, F], "from": "strip"})
    assert maps.place_of(E) == maps.place_of(F) and maps.place_of(E).lat != got.lat
    pump(0.3); assert any(m.count == 2 and m.same_loc and set(m.members) == {E, F} for m in mw.markers()), "two photos at one place: a white 2"
    # something that is not photos of this library is ignored
    n = len(maps._places); drop(mw, (100, 100), {"keys": ["/not/in/the/library.jpg"], "from": "strip"}); assert len(maps._places) == n

    # --- a marker dragged from the map: the group (Shift) or the one photo; the drop on the strip takes the place off, and only from the map
    ev = drop(maps.strip, (50, 50), {"keys": [D], "from": "strip"}); assert not ev.isAccepted() and maps.place_of(D) is not None, "a drag from the strip itself does nothing"
    ev = drop(maps.strip, (50, 50), {"keys": [D], "from": "map"}); assert ev.isAccepted()
    assert maps.place_of(D) is None and D not in maps.strip.placed, "the place is off"
    assert maps.can_undo() and len(maps._undo) == 3, "three moves were made"

    # --- undo and redo: Ctrl+Z / Ctrl+Y (the Edit menu's, routed to the map), as many as were made, each saying what it did
    assert win._undo_action.isEnabled() and win._redo_action.isEnabled()
    win._undo_action.trigger()                                # the last move was taking D's place off: it is put back
    assert maps.place_of(D) is not None and abs(maps.place_of(D).lat - lat) < 1e-9
    win._undo_action.trigger()                                # E and F go
    assert maps.place_of(E) is None and maps.place_of(F) is None and maps.place_of(D) is not None
    win._undo_action.trigger()
    assert maps.place_of(D) is None and len(maps._places) == 3 and not maps.can_undo()
    win._undo_action.trigger()                                # nothing left: it says so and changes nothing
    assert len(maps._places) == 3
    win._redo_action.trigger(); assert maps.place_of(D) is not None
    win._redo_action.trigger(); assert maps.place_of(E) is not None
    key(maps, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier); assert maps.place_of(E) is None
    key(maps, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier); assert maps.place_of(E) is not None
    # a new move ends the redo line
    maps.undo(); drop(mw, (350, 350), {"keys": [D], "from": "strip"}); assert not maps.can_redo()

    # --- a place can be taken off the map, and it stays off; undo brings it back
    drop(maps.strip, (50, 50), {"keys": [A], "from": "map"}); pump(0.3)
    assert maps.place_of(A) is None and A in {r["path"] for r in maps._host.all_rows()}
    maps.reload(); assert maps.place_of(A) is None, "taken off for good, and the file's GPS block is never used to bring it back"
    maps.undo(); assert maps.place_of(A) is not None
    maps.reload(); assert abs(maps.place_of(A).lat - 51.5) < 1e-4

    # --- the places are saved in the database and go into exports (not the file itself)
    conn = win.controller._db
    assert map_store.snapshot(conn, [D])[D] is not None
    win.open_in_editor(D); pump(1.5)
    assert win.view_name() == "editor"
    cfg = win.controller.effective_metadata()
    assert cfg.gps_latitude is not None and abs(cfg.gps_latitude - maps.place_of(D).lat) < 1e-9, "the editor's details for the open photo carry the place"

    # --- leaving the view forgets the undo, and the Edit menu is the editor's again
    win.set_view("maps"); pump(0.5); assert not maps.can_undo(), "entering starts with nothing to undo"
    drop(mw, (300, 300), {"keys": [F], "from": "strip"}); assert maps.can_undo()
    win.set_view("lighttable"); pump(0.3)
    assert not maps.can_undo() and not maps.can_redo()
    win.set_view("maps"); pump(0.3); win.set_view("editor"); pump(0.3)
    assert win._undo_action.isEnabled() == win.controller.can_undo()

    # --- a drag that starts on a marker hides it, and cancelling brings it back
    win.set_view("maps"); pump(0.8); mw.set_source(fake); mw.set_view(50.2, 1.0, 6); pump(0.6)
    from photoeditor.desktop.view import map_filmstrip as strip_module, map_widget as widget_module

    class FakeDrag:                  # (Qt cannot run a real drag in a window nobody is moving a mouse over: this records what the code hands it)
        last = None
        result = Qt.DropAction.IgnoreAction

        def __init__(self, source):
            FakeDrag.last = self; self.source = source; self.mime = None; self.pixmap = None; self.spot = None; self.hidden_during = None
        def setMimeData(self, mime): self.mime = mime
        def setPixmap(self, pixmap): self.pixmap = pixmap
        def setHotSpot(self, spot): self.spot = spot
        def exec(self, _action):
            self.hidden_during = set(mw._hidden)
            return FakeDrag.result
    widget_module.QDrag = FakeDrag; strip_module.QDrag = FakeDrag
    def carried(): return json.loads(bytes(FakeDrag.last.mime.data(MIME)).decode("utf-8"))

    # --- a marker dragged: only the photo shown; Shift takes its whole group; the pointer has to move first
    mw.set_view(50.2, 1.0, 6); pump(0.6)
    m = marker_for(A); x, y = body_point(m); FakeDrag.last = None
    press(mw, (x, y)); drag_to(mw, (x + 3, y)); assert FakeDrag.last is None, "a few pixels are not a drag"
    drag_to(mw, (x + 30, y + 20))
    assert carried() == {"keys": [A], "from": "map"} and FakeDrag.last.hidden_during == {A}, "it is hidden while it is carried"
    assert mw._hidden == set(), "dropped nowhere: the marker comes back"
    assert (FakeDrag.last.spot.x(), FakeDrag.last.spot.y()) == (6, FakeDrag.last.pixmap.height() - 19), "the hotspot is where the marker was grabbed: 6 across, 19 above its pin"
    assert not FakeDrag.last.pixmap.isNull() and FakeDrag.last.pixmap.height() > 13
    release(mw, (x + 30, y + 20))
    press(mw, (x, y), Qt.KeyboardModifier.ShiftModifier); drag_to(mw, (x + 30, y + 20), Qt.KeyboardModifier.ShiftModifier)
    assert carried()["keys"] == [A, B] and FakeDrag.last.hidden_during == {A, B}, "Shift: the whole group, the shown photo first"
    release(mw, (x + 30, y + 20))
    FakeDrag.result = Qt.DropAction.MoveAction
    press(mw, (x, y)); drag_to(mw, (x + 30, y + 20)); release(mw, (x + 30, y + 20))
    assert mw._hidden == {A}, "dropped on the map or the strip: it stays out of the way until the markers are worked out again"
    maps._update_markers(); assert mw._hidden == set()
    FakeDrag.result = Qt.DropAction.IgnoreAction

    # --- a photo dragged from the strip: the picked photos if it is one of them, else only it
    maps.strip.select_paths([D, E]); pump(0.2)
    def press_strip(path):
        item = next(maps.strip.item(i) for i in range(maps.strip.count()) if maps.strip.item(i).data(strip_module.PATH_ROLE) == path)
        c = maps.strip.visualItemRect(item).center()
        maps.strip.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(c), QPointF(c), LEFT, LEFT, Qt.KeyboardModifier.NoModifier))
    press_strip(D); maps.strip.startDrag(Qt.DropAction.MoveAction)
    assert sorted(carried()["keys"]) == sorted([D, E]) and carried()["from"] == "strip", "a picked photo drags all the picked ones"
    assert FakeDrag.last.spot.x() == 0 and FakeDrag.last.spot.y() == FakeDrag.last.pixmap.height(), "its bottom left corner is the place"
    press_strip(A); maps.strip.startDrag(Qt.DropAction.MoveAction)
    assert carried()["keys"] == [A], "a photo that is not picked drags alone"
    m = marker_for(C); mw._press = {"marker": m, "start": QPoint(0, 0), "offset": (4, -4), "group": False}
    mw._hidden = {C}; mw.update(); assert mw._shown_key(m) is None
    mw._hidden.clear(); assert mw._shown_key(m) == C
    group = marker_for(A); mw._hidden = {A}; assert mw._shown_key(group) == B, "a group shows its next photo while one of them is being dragged"
    mw._hidden.clear()
    pix = mw.marker_pixmap(group); assert not pix.isNull() and pix.width() > 50
    print("OK maps")
    win.close()
    """)


def test_locations_and_find_location():
    _run(r"""
    from photoeditor.features.maps.search import Place
    from photoeditor.features.maps import search as map_search
    conn = win.controller._db
    lp = maps.locations_panel
    mw.set_view(51.5, -0.12, 14); pump(0.6)

    # --- New Location: a circle as big as a photo on the map, in the middle, named "new location", with the photos inside it tagged
    assert lp._new.text() == "New Location"
    lp._new.click(); pump(0.4)
    locs = map_store.list_locations(conn); assert [l.name for l in locs] == ["new location"] and locs[0].shape == geo.SHAPE_ELLIPSE
    loc = locs[0]
    assert abs(loc.lat - 51.5) < 1e-4 and abs(loc.lon + 0.12) < 1e-4 and loc.delta1 > 0 and loc.delta2 > 0
    shape = mw.main_location(); assert shape is not None and shape.name == "new location"
    radius_px = geo.pixels_for_angle(loc.lat, loc.lon, 14, loc.delta1); assert 120 <= radius_px <= 136, radius_px
    assert set(edit_store.tag_paths(conn, "Locations/new location")) == {A, B}, "the photos inside are tagged"
    assert lp.current() == "new location" and lp._new.text() == "New Sub-location"

    # --- the wheel inside the shape resizes it (Shift: width, Ctrl: height); a drag inside moves it; neither zooms the map
    centre = mw.to_screen(loc.lat, loc.lon); zoom = mw.zoom()
    d1, d2 = shape.delta1, shape.delta2
    wheel(mw, centre, -120); assert mw.zoom() == zoom and abs(shape.delta1 / d1 - 1.1) < 1e-9 and abs(shape.delta2 / d2 - 1.1) < 1e-9, "down: bigger"
    wheel(mw, centre, 120); assert abs(shape.delta1 / d1 - 1) < 1e-9
    wheel(mw, centre, -120, Qt.KeyboardModifier.ShiftModifier); assert abs(shape.delta1 / d1 - 1.1) < 1e-9 and abs(shape.delta2 / d2 - 1) < 1e-9, "Shift: width"
    wheel(mw, centre, -120, Qt.KeyboardModifier.ControlModifier); assert abs(shape.delta2 / d2 - 1.1) < 1e-9, "Ctrl: height"
    pump(0.5); saved = map_store.get_location(conn, "new location"); assert abs(saved.delta1 / d1 - 1.1) < 1e-6, "kept"
    start = (centre[0] + 20, centre[1] + 10)
    press(mw, start); drag_to(mw, (start[0] + 3, start[1])); assert mw.main_location().lat == loc.lat, "a few pixels do not start a drag"
    end = (start[0] + 250, start[1] + 150)
    drag_to(mw, end); release(mw, end); pump(0.8)
    moved = map_store.get_location(conn, "new location"); assert moved.lon > loc.lon and moved.lat < loc.lat
    centre2 = mw.to_screen(moved.lat, moved.lon); assert abs(centre2[0] - end[0]) < 2 and abs(centre2[1] - end[1]) < 2, "it follows the pointer"
    assert edit_store.tag_paths(conn, "Locations/new location") == [], "carried away from the photos, it no longer tags them"
    # put it back round the photos
    lat_a, lon_a = maps.place_of(A).lat, maps.place_of(A).lon
    mw.main_location().lat, mw.main_location().lon = lat_a, lon_a; mw.location_edited.emit(); pump(0.8)
    assert set(edit_store.tag_paths(conn, "Locations/new location")) == {A, B}, "tagged again once it was round them"

    # --- Ctrl gives a photo priority over the shape: a Ctrl+press on a marker inside it picks the marker, not the shape
    mw.set_view(lat_a, lon_a, 14); pump(0.5)
    m = marker_for(A)
    press(mw, body_point(m), Qt.KeyboardModifier.ControlModifier); assert mw._press is not None and mw._loc_drag is None; release(mw, body_point(m)); mw._press = None
    press(mw, mw.to_screen(lat_a, lon_a)); assert mw._loc_drag is not None; release(mw, mw.to_screen(lat_a, lon_a)); mw._loc_drag = None

    # --- a photo moved on the map is tagged with the locations it is in and not the others
    drop(mw, mw.to_screen(lat_a, lon_a), {"keys": [D], "from": "strip"}); pump(0.3)
    assert D in edit_store.tag_paths(conn, "Locations/new location")
    drop(maps.strip, (50, 50), {"keys": [D], "from": "map"}); pump(0.3)
    assert D not in edit_store.tag_paths(conn, "Locations/new location"), "its place is off, so is its tag"
    maps.undo(); pump(0.3); assert D in edit_store.tag_paths(conn, "Locations/new location"), "undo tags it again"
    maps.undo(); pump(0.3)

    # --- a new sub-location, a rename that makes levels, show all, the strip, go to the collection
    lp._new.click(); pump(0.4)
    assert [l.name for l in map_store.list_locations(conn)] == ["new location", "new location/new location"]
    maps._location_renamed("new location", "Trip/Beach"); pump(0.3)
    assert [l.name for l in map_store.list_locations(conn)] == ["Trip/Beach", "Trip/Beach/new location"], "a sub-location moves with its parent"
    assert set(edit_store.tag_paths(conn, "Locations/Trip/Beach")) == {A, B}, "the tags were renamed with it"
    maps._location_renamed("Trip/Beach/new location", "trip/beach"); assert [l.name for l in map_store.list_locations(conn)] == ["Trip/Beach", "Trip/Beach/new location"], "a name that exists is refused"
    assert mw.main_location() is not None and mw.main_location().name == "Trip/Beach/new location", "the chosen sub-location is drawn under its new name"
    lp.set_show_all(True); pump(0.3)
    assert len(mw._others) >= 1, "show all"
    lp.set_show_all(False); pump(0.2); assert mw._others == []
    maps._location_to_strip("Trip/Beach"); pump(0.3)
    assert set(maps.strip.paths()) == {A, B} and maps._note.isVisible(), "the strip shows the photos in the location, and says so"
    maps._set_strip_filter(None); pump(0.3); assert len(maps.strip.paths()) == 6 and not maps._note.isVisible()
    maps._location_to_workbench("Trip/Beach"); pump(0.4)
    assert win.view_name() == "lighttable" and win._lighttable._search.text() == 'tag:"Locations/Trip/Beach"'
    win._lighttable.set_search(""); pump(0.4); win.set_view("maps"); pump(0.8); mw.set_source(fake)
    assert lp.current() == "", "no location is chosen again after leaving the view"
    assert [l.name for l in maps.locations()] == ["Trip/Beach", "Trip/Beach/new location"]

    # --- choosing and unchoosing in the list; a location out of sight is brought into view; deleting a group removes what is inside it and the tags
    top = lp._tree.topLevelItem(0); assert top.text(0) == "Trip" and top.childCount() == 1 and not top.data(0, Qt.ItemDataRole.UserRole + 1), "'Trip' is only a level"
    beach = top.child(0); assert beach.text(0).startswith("Beach (2)"), "a location shows how many photos are inside it"
    lp._clicked(beach, 0); assert mw.main_location() is not None and mw.main_location().name == "Trip/Beach"
    lp._clicked(beach, 0); assert mw.main_location() is None, "a second click on it lets it go"
    lp._clicked(top, 0); assert mw.main_location() is None, "a level that is not a location draws nothing"
    lp._clicked(beach, 0); assert mw.main_location().name == "Trip/Beach"
    mw.set_view(-30.0, 120.0, 8); pump(0.4)
    maps._location_selected("Trip/Beach"); north, south, west, east = mw.bbox()
    assert south <= saved.lat <= north and west <= saved.lon <= east, "brought into view"
    maps._location_deleted("Trip"); pump(0.4)
    assert map_store.list_locations(conn) == [] and mw.main_location() is None
    assert edit_store.tag_paths(conn, "Locations/Trip/Beach") == [] and edit_store.tag_paths(conn, "Locations/Trip") == []

    # --- a rectangle; polygons only once an outline is chosen in Find Location
    assert lp.shape() == geo.SHAPE_ELLIPSE; lp._cycle_shape(); assert lp.shape() == geo.SHAPE_RECTANGLE and S.get("map_location_shape") == 1
    lp._cycle_shape(); assert lp.shape() == geo.SHAPE_ELLIPSE, "no polygon yet"
    lp._cycle_shape()
    mw.set_view(lat_a, lon_a, 14); lp._new.click(); pump(0.3)
    rect = map_store.list_locations(conn)[0]; assert rect.shape == geo.SHAPE_RECTANGLE and set(map_store.photos_in(rect, maps._places)) >= {A, B}
    maps._location_deleted(rect.name)

    class FakeClient:
        def __init__(self): self.asked = []; self.gap = 0.0
        def wait_seconds(self): return self.gap
        def search(self, text, done):
            self.asked.append(text)
            square = [(51.4, -0.3), (51.4, 0.1), (51.6, 0.1), (51.6, -0.3)]
            done([Place("London, England", 51.5, -0.1, (51.4, -0.3, 51.6, 0.1), [square]), Place("Big Place", 10.0, 10.0, (0.0, 0.0, 20.0, 20.0), [[(float(i % 90), float(i % 170)) for i in range(60)]]),
                  Place("A Pin", 48.85, 2.35, (48.8, 2.3, 48.9, 2.4))], "")
            return True
    fc = FakeClient(); maps.find_panel._client = fc
    maps.find_panel.set_text("london"); maps.find_panel.search()
    assert fc.asked == ["london"] and maps.find_panel._list.count() == 3
    assert maps.find_panel._list.item(0).text().endswith("(outline)") and not maps.find_panel._list.item(2).text().endswith("(outline)")
    maps.find_panel._chosen(maps.find_panel._list.item(0)); pump(0.4)
    assert mw._outline and mw._pin is None, "an area: its outline"
    north, south, west, east = mw.bbox(); assert south <= 51.4 and north >= 51.6 and west <= -0.3 and east >= 0.1, "the map shows all of it"
    maps.find_panel._chosen(maps.find_panel._list.item(2)); assert mw._pin == (48.85, 2.35) and mw._outline == [], "a point: a pin"
    S.save({"map_max_outline": 10}); maps.find_panel._chosen(maps.find_panel._list.item(1)); assert mw._outline == [] and mw._pin == (10.0, 10.0), "an outline of 60 points over a limit of 10 is a pin"
    maps.find_panel._chosen(maps.find_panel._list.item(0)); assert mw._outline and mw._pin is None, "a square of 4 is under it"
    S.save({"map_max_outline": 10000}); maps.find_panel._chosen(maps.find_panel._list.item(1)); assert mw._outline and mw._pin is None
    maps.find_panel._chosen(maps.find_panel._list.item(0)); assert mw._outline
    fc.gap = 5.0; maps.find_panel.search(); assert maps.find_panel._again.isActive() and fc.asked == ["london"], "one search a second at most"
    maps.find_panel._again.stop(); fc.gap = 0.0

    # --- a polygon location from the outline that was found
    assert lp._polygon_ok
    order = []
    for _ in range(3):
        lp._cycle_shape(); order.append(lp.shape())
    assert order == [geo.SHAPE_POLYGON, geo.SHAPE_ELLIPSE, geo.SHAPE_RECTANGLE], order
    lp._cycle_shape(); assert lp.shape() == geo.SHAPE_POLYGON
    lp._new.click(); pump(0.4)
    poly = map_store.list_locations(conn)[0]
    assert poly.shape == geo.SHAPE_POLYGON and poly.rings and abs(poly.lat - 51.5) < 1e-6 and abs(poly.delta1 - 0.2) < 1e-6
    assert set(edit_store.tag_paths(conn, poly.tag)) == {A, B}, "the photos inside the outline"
    assert mw.main_location().shape == geo.SHAPE_POLYGON
    centre = mw.to_screen(51.5, -0.1); press(mw, centre); assert mw._loc_drag is None, "a polygon is not dragged"; release(mw, centre)
    z0 = mw.zoom(); wheel(mw, centre, -120); assert mw.zoom() == z0 - 1, "the wheel over a polygon zooms the map (only circles and rectangles are resized)"
    maps.find_panel._chosen(maps.find_panel._list.item(2)); assert not lp._polygon_ok and lp.shape() != geo.SHAPE_POLYGON, "no outline chosen: no polygon shape"
    print("OK maps")
    win.close()
    """)


def test_putting_photos_on_a_gpx_track_with_times_offsets_and_zones():
    _run(r"""
    import tempfile as _t
    conn = win.controller._db
    gp = maps.geotag
    # a track from 10:00 to 10:20 UTC, walking north-east
    pts = "".join(f'<trkpt lat="{50 + i * 0.01}" lon="{10 + i * 0.01}"><ele>{100 + i}</ele><time>2026-01-01T10:{i * 2:02d}:00Z</time></trkpt>' for i in range(11))
    gpx_path = os.path.join(work, "walk.gpx"); open(gpx_path, "w").write(f'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Walk</name><trkseg>{pts}</trkseg></trk></gpx>')
    maps.strip.select_paths([D, E, F]); pump(0.4)
    assert [name(p) for p in maps._picked()] == ["d.jpg", "e.jpg", "f.jpg"]
    # the module shows the first picked photo's time; the offset starts at nothing
    assert gp._old.value() == datetime(2026, 1, 1, 10, 7) and gp._new.value() == datetime(2026, 1, 1, 10, 7) and gp.offset() == timedelta(0) and not gp.locked()

    # --- load the file: its tracks are listed, shown, and the map goes to them; matches are counted for the picked photos
    assert not maps.load_gpx(os.path.join(work, "missing.gpx")) and not maps.load_gpx(os.path.join(work, "d.jpg")), "not a GPX file: nothing changes"
    assert maps.load_gpx(gpx_path)
    assert gp._tree.topLevelItemCount() == 1 and gp.shown_tracks() == [0] and gp._file.text() == "walk.gpx"
    assert gp._tree.topLevelItem(0).text(1) == "11" and gp._tree.topLevelItem(0).text(2) == "2", "11 points, 2 matching photos (f is half an hour later)"
    assert gp._count.text() == "2/3" and set(maps._matching) == {D, E}
    north, south, west, east = mw.bbox(); assert south <= 50.0 and north >= 50.1 and west <= 10.0 and east >= 10.1
    assert len(mw._tracks) == 1 and len(mw._tracks[0]) == 11
    assert [m.members for m in mw._extra] == [[D], [E]], "a red-framed marker for each photo, where the track had it"
    assert gp._apply.isEnabled() and gp._apply.text() == "Apply Geo-location" and gp._select.isEnabled() and gp._preview.isEnabled()
    tip = gp._tree.topLevelItem(0).toolTip(0); assert "LT" in tip and "UTC" in tip and "Walk" in tip
    # the preview and the track can be hidden
    gp._preview.setChecked(False); assert mw._extra == []
    gp._preview.setChecked(True); assert len(mw._extra) == 2
    gp.set_shown_tracks([]); assert mw._tracks == [] and gp._count.text() == "0/3" and not gp._apply.isEnabled(); gp.set_shown_tracks([0]); assert gp._count.text() == "2/3"
    gp._all_tracks.click(); assert gp.shown_tracks() == []; gp._all_tracks.click(); assert gp.shown_tracks() == [0]

    # --- the time zone and the offset move the matches: a camera set to South African time says 12:07 for 10:07 UTC
    gp.set_timezone("Africa/Johannesburg"); pump(0.2)
    assert gp.timezone() == "Africa/Johannesburg" and S.get("map_timezone") == "Africa/Johannesburg" and gp._count.text() == "0/3", "the photos' times are two hours too early now"
    gp.set_timezone("Not/AZone"); assert gp.timezone() == "Africa/Johannesburg", "not a zone: it stays"
    gp.set_offset(timedelta(hours=2)); gp.changed.emit(); pump(0.2)
    assert gp._count.text() == "2/3" and gp._apply.text() == "Apply Offset and Geo-location" and "Ctrl+Z twice" in gp._apply.toolTip()

    # --- apply: the offset moves the times first, then the track gives the places (two steps for Undo)
    gp._apply.click(); pump(0.5)
    assert maps.place_of(D) is not None and maps.place_of(E) is not None and maps.place_of(F) is None
    d_place = maps.place_of(D); assert abs(d_place.lat - (50 + 0.01 * 3.5)) < 1e-6 and abs(d_place.lon - (10 + 0.01 * 3.5)) < 1e-6 and abs(d_place.ele - 103.5) < 1e-6, "7 minutes in: between points 3 and 4"
    assert maps._taken_text(D) == "2026-01-01 12:07:00" and maps._taken_text(E) == "2026-01-01 12:09:00" and gp.offset() == timedelta(0), "the offset was applied to the photos' times"
    assert len(maps._undo) == 2
    maps.undo(); assert maps.place_of(D) is None and maps._taken_text(D) == "2026-01-01 12:07:00", "first the places go"
    maps.undo(); assert maps._taken_text(D) == "2026-01-01 10:07:00" and maps._taken_text(E) == "2026-01-01 10:09:00", "then the times come back"
    maps.redo(); maps.redo(); assert maps.place_of(D) is not None and maps._taken_text(D) == "2026-01-01 12:07:00"
    # the Workbench shows the corrected times
    win.set_view("lighttable"); pump(0.6)
    assert {r["name"]: r["taken"] for r in win._lighttable.all_rows()}["d"] == "2026-01-01 12:07:00"
    win.set_view("maps"); pump(0.6); mw.set_source(fake)

    # --- select the matching photos; apply a date/time; lock an offset for the next set of photos
    maps.strip.select_paths([D, E, F]); pump(0.3)
    gp.set_timezone("UTC")
    assert gp._count.text() == "0/3", "their times are two hours past the track now"
    gp.set_offset(timedelta(hours=-2)); gp.changed.emit(); pump(0.2); assert gp._count.text() == "2/3"
    gp._lock.setChecked(True)             # (picking other photos resets an offset that is not locked)
    gp._select.click(); pump(0.3); assert sorted(name(p) for p in maps.strip.selected_paths()) == ["d.jpg", "e.jpg"], "select the matching photos"
    assert gp.offset() == timedelta(hours=-2) and gp._apply_offset.isEnabled() and gp._apply_datetime.isEnabled()
    gp._apply_offset.click(); pump(0.3)
    assert maps._taken_text(D) == "2026-01-01 10:07:00" and maps._taken_text(E) == "2026-01-01 10:09:00", "the offset moved the times back"
    assert gp.offset() == timedelta(hours=-2), "locked: it stays to be used on the next photos"
    maps.strip.select_paths([F]); pump(0.3)
    assert gp._old.value() == datetime(2026, 1, 1, 10, 40) and gp._new.value() == datetime(2026, 1, 1, 8, 40) and gp.offset() == timedelta(hours=-2), "the next photo shows its time with the locked offset"
    gp._lock.setChecked(False); maps.strip.select_paths([D]); pump(0.3); assert gp.offset() == timedelta(0), "unlocked: the next photo starts from nothing"
    gp._new.set_value(datetime(2030, 5, 6, 7, 8, 9)); gp._time_typed(); assert gp.offset() == datetime(2030, 5, 6, 7, 8, 9) - datetime(2026, 1, 1, 10, 7), "the offset is the difference"
    maps.strip.select_paths([D, E]); gp._new.set_value(datetime(2030, 5, 6, 7, 8, 9)); gp._apply_datetime.click(); pump(0.3)
    assert maps._taken_text(D) == maps._taken_text(E) == "2030-05-06 07:08:09", "both photos got that date and time"
    maps.undo(); assert maps._taken_text(D) == "2026-01-01 10:07:00"

    # --- the times can be typed or scrolled; an overflow carries into the next cell
    fields = gp._new; fields.set_value(datetime(2026, 12, 31, 23, 59, 59))
    wheel(fields._cells[5], (3, 3), 120); assert fields.value() == datetime(2027, 1, 1, 0, 0, 0), "a second more: the new year"
    wheel(fields._cells[1], (3, 3), -120); assert fields.value() == datetime(2026, 12, 1, 0, 0, 0)
    fields.set_value(datetime(2024, 2, 29, 12, 0, 0)); wheel(fields._cells[0], (3, 3), 120); assert fields.value() == datetime(2025, 2, 28, 12, 0, 0), "29 February in a year with none"
    fields._cells[2].setText("15"); fields._cells[2].editingFinished.emit(); assert fields.value() == datetime(2025, 2, 15, 12, 0, 0)
    fields._cells[2].setText("99"); fields._cells[2].editingFinished.emit(); assert fields.value() == datetime(2025, 2, 15, 12, 0, 0), "not a date: it goes back"
    off = gp._offset; off.set_value(timedelta(0)); wheel(off._cells[3], (3, 3), 120); assert off.value() == timedelta(seconds=1)
    wheel(off._cells[1], (3, 3), -120); assert off.value() == timedelta(seconds=1) - timedelta(hours=1)
    off.set_value(timedelta(days=10000)); assert not off.valid() and gp.offset() == timedelta(0), "an offset that is too big is not used"

    # --- the undo steps are gone on leaving, the places stay; the saved place and the corrected time are in the database
    win.set_view("editor"); pump(0.3); assert not maps.can_undo()
    assert map_store.snapshot(conn, [D])[D] is not None and map_store.snapshot_times(conn, [E])[E] is not None

    # --- a track with several segments: the time between two belongs to the earlier one
    two = ('<?xml version="1.0"?><gpx><trk><trkseg>' + "".join(f'<trkpt lat="{50 + i * 0.01}" lon="10"><time>2026-01-01T10:{i * 2:02d}:00Z</time></trkpt>' for i in range(3))
           + '</trkseg><trkseg>' + "".join(f'<trkpt lat="{51 + i * 0.01}" lon="10"><time>2026-01-01T10:{30 + i * 2:02d}:00Z</time></trkpt>' for i in range(3)) + '</trkseg></trk></gpx>')
    two_path = os.path.join(work, "two.gpx"); open(two_path, "w").write(two)
    win.set_view("maps"); pump(0.6); mw.set_source(fake)
    maps.strip.select_paths([D, E, F]); pump(0.3); gp.set_timezone("UTC"); gp.set_offset(timedelta(0)); gp._lock.setChecked(False)
    maps.reload(); maps.strip.select_paths([D, E, F]); pump(0.3)
    assert maps.load_gpx(two_path) and gp._tree.topLevelItemCount() == 2 and gp.shown_tracks() == [0, 1]
    assert [gp._tree.topLevelItem(i).text(2) for i in range(2)] == ["2", "0"], "d (10:07) and e (10:09) fall in the gap after the first track, so they belong to it; f is after the second"
    assert gp._count.text() == "2/3"
    print("OK maps")
    win.close()
    """)


def test_map_pictures_are_kept_on_disk_and_work_without_the_internet(tmp_path):
    script = textwrap.dedent(r"""
        import http.server, io, os, sys, tempfile, threading, time
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PIL import Image
        from PyQt6.QtWidgets import QApplication
        app = QApplication([])
        from photoeditor.desktop.map_tiles import TileStore
        from photoeditor.features.maps.sources import MapSource
        class H(http.server.BaseHTTPRequestHandler):
            seen = []
            agents = []
            def log_message(self, *a): pass
            def do_GET(self):
                H.seen.append(self.path); H.agents.append(self.headers.get("User-Agent", ""))
                if "/9/" in self.path: self.send_response(404); self.end_headers(); return
                buf = io.BytesIO(); Image.new("RGB", (256, 256), (10, 120, 30)).save(buf, "PNG"); d = buf.getvalue()
                self.send_response(200); self.send_header("Content-Type", "image/png"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        src = MapSource("t", "T", f"http://127.0.0.1:{srv.server_address[1]}/{{z}}/{{x}}/{{y}}.png", 19, "c")
        cache = tempfile.mkdtemp()
        def pump(s):
            end = time.time() + s
            while time.time() < end: app.processEvents(); time.sleep(0.01)
        store = TileStore(cache); store.set_source(src); store.fetching = True
        assert store.pixmap(3, 1, 1) is None, "not here yet: asked for"
        pump(1.0)
        assert store.pixmap(3, 1, 1) is not None and os.path.isfile(os.path.join(cache, "t", "3", "1", "1.png"))
        assert H.seen == ["/3/1/1.png"] and "EFAS-Negative-Inversion-Software/" in H.agents[0], "and it said who was asking"
        for x in range(8): store.pixmap(4, x, 0)
        pump(1.5); assert len(H.seen) == 9
        # a second store, with the network off, reads the tile from disk
        again = TileStore(cache); again.set_source(src); again.fetching = False
        assert again.pixmap(3, 1, 1) is not None and again.pixmap(3, 2, 2) is None and len(H.seen) == 9
        # an old tile is shown at once and fetched again
        path = os.path.join(cache, "t", "3", "1", "1.png"); old = time.time() - 40 * 24 * 3600; os.utime(path, (old, old))
        third = TileStore(cache); third.set_source(src); third.fetching = True
        assert third.pixmap(3, 1, 1) is not None; pump(1.0); assert H.seen.count("/3/1/1.png") == 2 and time.time() - os.path.getmtime(path) < 60
        # a tile that cannot be had: offline is said once, and the tile is not asked for again at once
        events = []; third.offline_changed.connect(events.append)
        assert third.pixmap(9, 0, 0) is None; pump(1.0); assert third.offline and events == [True]
        n = len(H.seen); third.pixmap(9, 0, 0); pump(0.5); assert len(H.seen) == n, "it waits before trying again"
        third.pixmap(3, 5, 5); pump(1.0); assert not third.offline and events == [True, False]
        # a peek never fetches; another map starts with nothing in memory
        assert third.peek(3, 7, 7) is None and len(H.seen) == n + 1
        third.set_source(MapSource("u", "U", src.url, 19, "c")); assert third.peek(3, 1, 1) is None
        print("OK maps", flush=True)
        os._exit(0)
    """)
    r = subprocess.run([sys.executable, "-c", script], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "OK maps" in r.stdout, r.stdout[-2000:] + r.stderr[-3000:]
