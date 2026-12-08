"""The Maps view's logic (features/maps): the map maths, grouping photos on the map, GPX tracks, times and time zones, searching for a place, and what is saved."""
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import piexif
import pytest
from PIL import Image

from photoeditor.features.library import index as lib_index
from photoeditor.features.library import query as lib_query
from photoeditor.features.maps import cluster, geo, gpx, search, sources, timeshift
from photoeditor.features.maps import store as map_store
from photoeditor.features.maps.undo import Step, UndoStack
from photoeditor.features.metadata.models import MetadataConfig
from photoeditor.features.persistence import edit_store
from photoeditor.features.settings import logic as S


# ================================================================================================ geo
def test_world_pixels_and_back():
    assert geo.to_pixel(0, 0, 1) == pytest.approx((256, 256))
    assert geo.to_pixel(0, -180, 0)[0] == pytest.approx(0)
    for lat, lon, zoom in ((51.5, -0.12, 10), (-33.9, 18.4, 15), (0.0, 179.9, 3), (80.0, -120.0, 6)):
        x, y = geo.to_pixel(lat, lon, zoom)
        back = geo.from_pixel(x, y, zoom)
        assert back == pytest.approx((lat, lon), abs=1e-9)
    assert geo.to_pixel(89.9, 0, 2)[1] == geo.to_pixel(geo.MAX_LAT, 0, 2)[1], "the map ends at 85 degrees"


def test_distances_and_curves():
    metres, delta = geo.geodesic_distance(51.5074, -0.1278, 48.8566, 2.3522)     # London to Paris
    assert metres / 1000 == pytest.approx(343.6, abs=0.5)
    assert delta == pytest.approx(metres / geo.EARTH_RADIUS)
    mid = geo.intermediate_point(51.5074, -0.1278, 48.8566, 2.3522, delta, 0.5)
    assert geo.geodesic_distance(51.5074, -0.1278, *mid)[0] == pytest.approx(metres / 2, rel=1e-6)
    assert geo.curve_between(0, 0, 0.01, 0.01) == [(0.01, 0.01)], "a short step is a straight line"
    long_line = geo.curve_between(51.5, -0.1, 40.7, -74.0)
    assert len(long_line) > 10 and long_line[-1] == pytest.approx((40.7, -74.0), abs=1e-6)


def test_fitting_a_box_on_the_screen():
    assert geo.zoom_for_box(600, 800, -60, 60, -180, 180) == 1
    city = geo.zoom_for_box(600, 800, 51.4, 51.6, -0.3, 0.1)
    assert city == 11
    lat, lon, zoom = geo.fit_box(600, 800, 51.4, 51.6, -0.3, 0.1)
    assert (lat, lon, zoom) == (pytest.approx(51.5), pytest.approx(-0.1), 11)
    assert geo.zoom_for_box(600, 800, 51.5, 51.5, 0.0, 0.0, max_zoom=17) == 17, "a single place is as close as the map goes"


def test_scale_bars_round_down_to_a_leading_digit():
    (metric_px, metric), (imperial_px, imperial) = geo.scale_bars(51.5, 10)
    assert metric == "10 km" and imperial == "6 mi"
    assert 0 < metric_px <= 118 and 0 < imperial_px <= 118
    assert geo.scale_bars(-33.9, 16)[0][1] == "200 m" and geo.scale_bars(-33.9, 16)[1][1] == "200 yd"
    assert geo.scale_bars(60, 19)[1][1].endswith(" ft")


def test_coordinates_read_as_degrees_minutes_seconds():
    assert geo.latitude_text(-33.9249) == "S 33° 55' 29.640\""
    assert geo.longitude_text(18.4241) == "E 018° 25' 26.760\""
    assert geo.coordinates_text(0, -0.5) == "N 00° 00' 00.000\" W 000° 30' 00.000\""
    assert "60.000" not in geo.latitude_text(10.99999999), "seconds never round up to 60"


def test_the_pixel_size_of_an_angle_keeps_a_circle_round():
    dlat, dlon = geo.angle_for_pixels(51.5, 0.0, 12, 128)
    assert dlat > 0 and dlon > 0
    ratio = geo.angles_ratio(51.5, 0.0, 12)
    assert ratio == pytest.approx(1 / math.cos(math.radians(52.5)), rel=0.01), "measured over two degrees north, so at the middle of them: a degree of longitude looks shorter than one of latitude"
    assert geo.pixels_for_angle(51.5, 0.0, 12, dlon) == pytest.approx(128, abs=2)


def test_location_shapes():
    assert geo.in_location(0.5, 0.0, geo.SHAPE_ELLIPSE, 0.0, 0.0, 1.0, 1.0)
    assert not geo.in_location(0.9, 0.9, geo.SHAPE_ELLIPSE, 0.0, 0.0, 1.0, 1.0), "the corner of the box is outside the ellipse"
    assert geo.in_location(0.9, 0.9, geo.SHAPE_RECTANGLE, 0.0, 0.0, 1.0, 1.0)
    assert not geo.in_location(1.0, 0.0, geo.SHAPE_RECTANGLE, 0.0, 0.0, 1.0, 1.0), "the edge itself is outside, as darktable's"
    assert not geo.in_location(0.0, 0.0, geo.SHAPE_ELLIPSE, 0.0, 0.0, 0.0, 0.0), "an ellipse with no size holds nothing"
    square = [(0, 0), (0, 10), (10, 10), (10, 0)]
    hole_free = [[(20, 20), (20, 30), (30, 30), (30, 20)]]
    assert geo.point_in_polygon(5, 5, square) and not geo.point_in_polygon(15, 5, square) and not geo.point_in_polygon(5, 5, [])
    rings = [square, *hole_free]
    assert geo.in_location(5, 5, geo.SHAPE_POLYGON, 15, 15, 15, 15, rings) and geo.in_location(25, 25, geo.SHAPE_POLYGON, 15, 15, 15, 15, rings), "an island is inside too"
    assert not geo.in_location(15, 15, geo.SHAPE_POLYGON, 15, 15, 15, 15, rings)
    assert geo.box_of(square) == (0, 0, 10, 10)


# ================================================================================================ grouping
def test_the_grouping_distance_follows_the_zoom():
    assert cluster.epsilon_for(10, 25) == pytest.approx(0.00076720640, rel=1e-6)
    assert cluster.epsilon_for(11, 25) == pytest.approx(cluster.epsilon_for(10, 25) / 2, rel=1e-3)
    assert cluster.epsilon_for(10, 50) == pytest.approx(2 * cluster.epsilon_for(10, 25), rel=1e-9)


def test_photos_close_together_are_one_marker_with_a_count():
    box = (60.0, 40.0, -5.0, 15.0)
    items = [("a", 51.5, -0.1), ("b", 51.5001, -0.1001), ("c", 51.5002, -0.1), ("d", 48.85, 2.35), ("e", 48.85, 2.35), ("f", 10.0, 10.0)]
    markers = {m.key: m for m in cluster.markers_for(items, box, 6, 25, 1, {"d"})}
    assert set(markers) == {"a", "d", "f"}
    assert markers["a"].count == 3 and markers["a"].members == ["a", "b", "c"] and not markers["a"].same_loc, "three places that differ: the count is yellow"
    assert markers["d"].count == 2 and markers["d"].same_loc and markers["d"].selected, "two photos at one exact place: white; one of them is selected"
    assert markers["f"].count == 1 and markers["f"].same_loc and not markers["f"].selected
    assert markers["a"].lat == pytest.approx(51.50010, abs=1e-4), "a group sits at the average of its places"


def test_the_group_size_changes_with_the_zoom_and_the_minimum():
    box = (60.0, 40.0, -5.0, 15.0)
    items = [("a", 51.5, -0.1), ("b", 51.5001, -0.1001), ("c", 51.5002, -0.1)]
    assert len(cluster.markers_for(items, box, 6, 25, 1)) == 1
    far_in = (51.6, 51.4, -0.2, 0.0)
    assert len(cluster.markers_for(items, far_in, 20, 25, 1)) == 3, "zoomed right in they are three markers"
    assert [m.count for m in cluster.markers_for([("a", 51.5, -0.1), ("d", 10.0, 10.0)], box, 6, 25, 3)] == [1, 1], "a lone photo is a marker of its own however many make a group"
    assert cluster.markers_for([], box, 6, 25, 1) == []


def test_leafing_through_a_group():
    marker = cluster.Marker("a", 0, 0, 0, 3, True, False, ["a", "b", "c"])
    assert cluster.step_member(marker, True) == "b"
    marker.key = "c"
    assert cluster.step_member(marker, True) == "a", "it goes round"
    assert cluster.step_member(marker, False) == "b"
    assert cluster.step_member(cluster.Marker("z", 0, 0, 0, 1, True, False, ["z"]), True) == "z"


# ================================================================================================ GPX
GPX = """<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Walk</name>
<trkseg><trkpt lat="50.0" lon="10.0"><ele>100</ele><time>2026-01-01T10:00:00Z</time></trkpt>
<trkpt lat="50.1" lon="10.1"><ele>200</ele><time>2026-01-01T10:10:00Z</time></trkpt></trkseg>
<name>Ride</name><trkseg><trkpt lat="51" lon="11"><time>2026-01-01T12:00:00+02:00</time></trkpt>
<trkpt lat="51.2" lon="11.2"><time>2026-01-01T12:30:00+02:00</time></trkpt><trkpt lat="9" lon="9"/></trkseg></trk></gpx>"""


def _utc(h, m=0, s=0):
    return datetime(2026, 1, 1, h, m, s, tzinfo=timezone.utc)


def test_a_gpx_file_is_read_by_tracks_and_segments():
    g = gpx.parse(GPX)
    assert [(s.id, s.name, s.count) for s in g.segments] == [(0, "Walk", 2), (1, "Ride", 2)], "a point with no time is left out"
    assert g.segments[1].start == _utc(10) and g.segments[1].end == _utc(10, 30), "times with a zone are turned to UTC"
    assert len(g.points) == 4 and [p.time for p in g.points] == sorted(p.time for p in g.points)
    assert gpx.parse(b"\xef\xbb\xbf" + GPX.encode()).segments, "a byte order mark is skipped"
    for bad in ("", "not xml at all, not xml", "<html><body>hello world</body></html>", '<gpx><trk><trkseg><trkpt lat="x" lon="1"><time>2026-01-01T10:00:00Z</time></trkpt></trkseg></trk></gpx>',
                '<gpx><trk><trkseg><trkpt lat="1" lon="1"><time>yesterday</time></trkpt></trkseg></trk></gpx>'):
        with pytest.raises(gpx.GpxError):
            gpx.parse(bad)
    with pytest.raises(gpx.GpxError):
        gpx.load(os.path.join(os.path.dirname(__file__), "no-such-file.gpx"))


def test_where_a_track_was_at_a_time():
    g = gpx.parse(GPX)
    found, spot = gpx.location_at(g, _utc(10, 5))        # between the Walk's two points... and the Ride's first one, which has the same minute as the Walk's first
    assert found
    walk = gpx.parse(GPX.split("<name>Ride</name>")[0] + "</trk></gpx>")
    found, spot = gpx.location_at(walk, _utc(10, 5))
    assert found and spot == pytest.approx((50.05, 10.05, 150.0), abs=1e-3), "half way in time is half way along"
    assert gpx.location_at(walk, _utc(10, 0)) == (False, (50.0, 10.0, 100.0)), "the first instant is not inside (darktable's rule); the nearest end is given"
    assert gpx.location_at(walk, _utc(9)) == (False, (50.0, 10.0, 100.0))
    found, spot = gpx.location_at(walk, _utc(11))
    assert not found and spot[:2] == (50.1, 10.1), "after the end: the last point"
    assert gpx.location_at(walk, _utc(10, 10))[0], "the last instant is inside"
    assert gpx.location_at(gpx.Gpx(), _utc(10)) == (False, None)
    far = gpx.parse('<gpx><trk><trkseg><trkpt lat="51.5" lon="-0.1"><time>2026-01-01T10:00:00Z</time></trkpt><trkpt lat="40.7" lon="-74.0"><time>2026-01-01T18:00:00Z</time></trkpt></trkseg></trk></gpx>')
    found, (lat, lon, ele) = gpx.location_at(far, _utc(14))
    assert found and ele is None and 45 < lat < 55 and -50 < lon < -20, "a flight is followed along the great circle"


def test_counting_photos_on_each_track():
    g = gpx.parse(GPX.split("<name>Ride</name>")[0] + """<trkseg><trkpt lat="51" lon="11"><time>2026-01-01T12:00:00Z</time></trkpt><trkpt lat="51.2" lon="11.2"><time>2026-01-01T12:30:00Z</time></trkpt></trkseg></trk></gpx>""")
    times = [_utc(10, 5), _utc(11, 0), _utc(12, 10), _utc(9), _utc(13)]
    counts, which = gpx.count_per_segment(g, times)
    assert counts == [2, 1] and which == [0, 0, 1, -1, -1], "a time in the gap between two tracks belongs to the earlier one"
    assert gpx.segment_points(g, 1) == [(51.0, 11.0), (51.2, 11.2)]


# ================================================================================================ times
def test_offsets_and_times_read_and_write_alike():
    assert timeshift.parse_offset("-01 02:03:04") == -timedelta(days=1, hours=2, minutes=3, seconds=4)
    assert timeshift.parse_offset("00:05:00") == timedelta(minutes=5), "the days may be left out"
    assert timeshift.parse_offset("1 00:00:00.500") == timedelta(days=1, milliseconds=500)
    assert timeshift.parse_offset("soon") is None and timeshift.parse_offset("") is None
    assert timeshift.show_offset(timedelta(days=3, minutes=1, seconds=5)) == "03 00:01:05"
    assert timeshift.show_offset(-timedelta(hours=1)) == "-00 01:00:00"
    assert timeshift.offset_valid(timedelta(days=9999)) and not timeshift.offset_valid(timedelta(days=10000))
    assert timeshift.parse_time("2026:01:02 03:04:05") == datetime(2026, 1, 2, 3, 4, 5) and timeshift.parse_time("2026-01-02 03:04:05.250").microsecond == 250000
    assert timeshift.parse_time("2026:13:02 03:04:05") is None and timeshift.parse_time("") is None
    assert timeshift.show_time(datetime(2026, 1, 2, 3, 4, 5, 250000), True) == "2026:01:02 03:04:05.250"
    assert timeshift.store_time(datetime(2026, 1, 2, 3, 4, 5)) == "2026-01-02 03:04:05"


def test_a_cameras_clock_becomes_utc_through_its_zone_and_the_offset():
    taken = datetime(2026, 1, 1, 12, 5)
    assert timeshift.to_utc(taken, "UTC") == _utc(12, 5)
    assert timeshift.to_utc(taken, "Africa/Johannesburg") == _utc(10, 5), "a camera set to South African time"
    assert timeshift.to_utc(taken, "Africa/Johannesburg", timedelta(minutes=-5)) == _utc(10, 0)
    assert timeshift.to_utc(taken, "Not/AZone") == _utc(12, 5), "an unknown zone is UTC"
    assert timeshift.zone_ok("Europe/Berlin") and timeshift.zone_ok("UTC") and not timeshift.zone_ok("Europe/Nowhere") and not timeshift.zone_ok("")
    assert timeshift.zones()[0] == "UTC" and "America/New_York" in timeshift.zones()
    assert timeshift.utc_label("Africa/Johannesburg", _utc(12)) == "UTC+02:00" and timeshift.utc_label("America/New_York", datetime(2026, 1, 1, tzinfo=timezone.utc)) == "UTC-05:00"
    assert timeshift.local_text(_utc(10, 5), "Africa/Johannesburg") == "2026:01:01 12:05:00" and timeshift.utc_text(_utc(10, 5), False) == "10:05:00"


# ================================================================================================ finding a place
def test_nominatim_answers_are_read():
    body = ('[{"display_name": "Cape Town, South Africa", "lat": "-33.92", "lon": "18.42", "boundingbox": ["-34.3", "-33.4", "18.2", "19.0"], '
            '"geotext": "POLYGON((18.3 -34.0,18.5 -34.0,18.5 -33.8,18.3 -33.8,18.3 -34.0))"}, {"display_name": "Cape Town Airport", "lat": "-33.97", "lon": "18.60"}, {"junk": 1}]')
    places = search.parse_results(body)
    assert [p.name for p in places] == ["Cape Town, South Africa", "Cape Town Airport"]
    assert places[0].box == (-34.3, 18.2, -33.4, 19.0) and places[0].rings[0][0] == (-34.0, 18.3) and places[0].points == 5
    assert places[1].box == (-33.97, 18.6, -33.97, 18.6) and places[1].rings == []
    assert search.parse_results("not json") == [] and search.parse_results("{}") == [] and search.parse_results(None) == []
    assert search.outline_fits(places[0], 10) and not search.outline_fits(places[0], 4) and not search.outline_fits(places[1], 10000)


def test_wkt_outlines():
    multi = "MULTIPOLYGON(((0 0,10 0,10 10,0 10,0 0),(2 2,3 2,3 3,2 2)),((20 20,30 20,30 30,20 20)))"
    rings = search.parse_wkt(multi)
    assert [len(r) for r in rings] == [5, 4], "a hole is left out, each island is kept"
    assert rings[1][0] == (20.0, 20.0) and search.parse_wkt("POLYGON((1 2,3 4,5 6,1 2),(1 1,2 2,3 1,1 1))") == [[(2.0, 1.0), (4.0, 3.0), (6.0, 5.0), (2.0, 1.0)]]
    assert search.parse_wkt("POINT(1 2)") == [] and search.parse_wkt("") == [] and search.parse_wkt("POLYGON((1 2,3 4))") == []


def test_a_search_says_who_is_asking_and_encodes_the_place():
    url = search.query_url("Cape Town & more")
    assert url.startswith("https://nominatim.openstreetmap.org/search?q=Cape%20Town%20%26%20more&format=jsonv2&limit=10&polygon_text=1")
    assert "EFAS-Negative-Inversion-Software/1.2.3" in search.user_agent("1.2.3")


def test_map_sources():
    assert sources.names()[0] == "OpenStreetMap I" and sources.DEFAULT == "OpenStreetMap I" and sources.by_name("nothing").name == "OpenStreetMap I"
    assert sources.by_name("OpenStreetMap I").tile_url(3, 4, 2) == "https://tile.openstreetmap.org/3/4/2.png"
    topo = sources.by_name("OpenTopoMap")
    assert {topo.tile_url(5, x, 0)[8] for x in range(3)} == {"a", "b", "c"}, "its three servers share the load"
    assert sources.by_name("Maps-For-Free").tile_url(3, 4, 2).endswith("z3/row2/3_4-2.jpg")
    assert all(s.credit for s in sources.SOURCES) and "OpenCycleMap" not in sources.names() and not any("google" in s.url for s in sources.SOURCES)


# ================================================================================================ what is saved
@pytest.fixture()
def db(tmp_path):
    conn = edit_store.connect(str(tmp_path / "edits.db"))
    yield conn
    conn.close()


def test_a_photos_place_is_only_the_saved_one_never_the_files(db):
    records = [{"path": "/p/a.jpg", "lat": 1.0, "lon": 2.0, "ele": 3.0}, {"path": "/p/b.jpg", "lat": None, "lon": None}, {"path": "/p/c.jpg", "lat": 5.0, "lon": 6.0}]
    assert map_store.positions(db, records) == {}, "a camera's own GPS (here in the records) is discarded: no place until one is given on the map"
    map_store.set_places(db, {"/p/b.jpg": map_store.Geo(10.0, 20.0), "/p/a.jpg": map_store.Geo(11.0, 21.0, 5.0), "/p/c.jpg": None})
    places = map_store.positions(db, records)
    assert places == {"/p/a.jpg": map_store.Geo(11.0, 21.0, 5.0), "/p/b.jpg": map_store.Geo(10.0, 20.0)}, "a place taken off stays off"
    map_store.forget_places(db, ["/p/c.jpg"])
    assert "/p/c.jpg" not in map_store.positions(db, records), "forgotten: back to no place, not to the file's"
    assert not map_store.valid(95.0, 0.0) and not map_store.valid(float("nan"), 0.0) and not map_store.valid(None, 0.0) and map_store.valid(-90.0, 180.0)


def test_undo_puts_back_what_was_there(db):
    map_store.set_places(db, {"/p/a.jpg": map_store.Geo(1.0, 2.0)})
    before = map_store.snapshot(db, ["/p/a.jpg", "/p/b.jpg"])
    assert before == {"/p/a.jpg": (1.0, 2.0, None), "/p/b.jpg": None}
    map_store.set_places(db, {"/p/a.jpg": None, "/p/b.jpg": map_store.Geo(3.0, 4.0)})
    assert map_store.snapshot(db, ["/p/a.jpg", "/p/b.jpg"]) == {"/p/a.jpg": (None, None, None), "/p/b.jpg": (3.0, 4.0, None)}
    map_store.restore(db, before)
    assert map_store.snapshot(db, ["/p/a.jpg", "/p/b.jpg"]) == before, "a photo that had nothing saved has nothing saved again"
    assert db.execute("SELECT COUNT(*) FROM geotags WHERE path = '/p/b.jpg'").fetchone()[0] == 0


def test_places_and_times_follow_a_photo_that_moves_or_is_copied(db):
    map_store.set_places(db, {"/old/a.jpg": map_store.Geo(1.0, 2.0)})
    map_store.set_times(db, {"/old/a.jpg": "2026-01-01 10:00:00"})
    edit_store.copy_photo_records(db, "/old/a.jpg", "/old/a (copy).jpg")
    assert map_store.snapshot(db, ["/old/a (copy).jpg"])["/old/a (copy).jpg"] == (1.0, 2.0, None)
    edit_store.move_photo_records(db, "/old/a.jpg", "/new/a.jpg")
    assert map_store.snapshot(db, ["/new/a.jpg", "/old/a.jpg"]) == {"/new/a.jpg": (1.0, 2.0, None), "/old/a.jpg": None}
    assert map_store.snapshot_times(db, ["/new/a.jpg"]) == {"/new/a.jpg": "2026-01-01 10:00:00"}


def test_corrected_times(db):
    map_store.set_times(db, {"/p/a.jpg": "2026-01-01 10:00:00", "/p/b.jpg": "2026-01-02 10:00:00"})
    assert map_store.saved_times(db) == {map_store.norm("/p/a.jpg"): "2026-01-01 10:00:00", map_store.norm("/p/b.jpg"): "2026-01-02 10:00:00"}
    before = map_store.snapshot_times(db, ["/p/a.jpg", "/p/c.jpg"])
    map_store.set_times(db, {"/p/a.jpg": "2027-01-01 00:00:00", "/p/c.jpg": "2027-01-01 00:00:00"})
    map_store.set_times(db, before)
    assert map_store.snapshot_times(db, ["/p/a.jpg", "/p/c.jpg"]) == before


def test_the_workbench_shows_a_corrected_time(db):
    rec = {"path": "/p/a.jpg", "folder": "/p", "name": "a", "ext": "jpg", "taken": "2026-01-01 09:00:00", "taken_exif": 0, "camera": "", "lens": "", "iso": 0, "make": ""}
    map_store.set_times(db, {"/p/a.jpg": "2026-01-01 10:30:00"})
    meta = lib_query.load_meta(db, [rec])
    row = lib_query.build_rows([rec], meta)[0]
    assert row["taken"] == "2026-01-01 10:30:00" and row["taken_exif"] == 1 and row["day"] == "2026-01-01"


def test_locations_are_kept_renamed_and_deleted_with_what_is_inside(db):
    a = map_store.Location("Trip", geo.SHAPE_ELLIPSE, 10.0, 20.0, 1.0, 2.0, 1.1)
    b = map_store.Location("Trip/Beach", geo.SHAPE_RECTANGLE, 10.5, 20.5, 0.1, 0.1)
    poly = map_store.Location("Park", geo.SHAPE_POLYGON, 5.0, 5.0, 5.0, 5.0, 1.0, [[(0, 0), (0, 10), (10, 10), (10, 0)]])
    for loc in (b, a, poly):
        map_store.save_location(db, loc)
    names = [loc.name for loc in map_store.list_locations(db)]
    assert names == ["Park", "Trip", "Trip/Beach"], "a sub-location comes straight after its parent"
    got = map_store.get_location(db, "trip")
    assert got.shape == geo.SHAPE_ELLIPSE and got.delta2 == 2.0 and got.ratio == 1.1 and got.tag == "Locations/Trip"
    assert map_store.get_location(db, "Park").rings == [[(0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0)]]
    assert map_store.clean_name(" a | b /  c ||") == "a/b/c" and map_store.clean_name("|") == "" and map_store.location_tag("A|B") == "Locations/A/B"
    assert map_store.unique_name(db, "Trip") == "Trip 1" and map_store.unique_name(db, "Elsewhere") == "Elsewhere"
    assert map_store.rename_location(db, "Trip", "Holidays/Trip") == [("Trip", "Holidays/Trip"), ("Trip/Beach", "Holidays/Trip/Beach")]
    assert map_store.rename_location(db, "Park", "Holidays/trip") == [], "a name that is taken is not used (names ignore case)"
    assert map_store.rename_location(db, "Park", "") == [] and map_store.rename_location(db, "Park", "Park") == []
    assert map_store.delete_location(db, "Holidays/Trip") == ["Holidays/Trip", "Holidays/Trip/Beach"]
    assert [loc.name for loc in map_store.list_locations(db)] == ["Park"]
    places = {"/in.jpg": map_store.Geo(5.0, 5.0), "/out.jpg": map_store.Geo(50.0, 5.0)}
    assert map_store.photos_in(map_store.get_location(db, "Park"), places) == ["/in.jpg"]


def test_a_saved_place_goes_into_the_export_details_unless_they_have_their_own(db):
    map_store.set_places(db, {"/p/a.jpg": map_store.Geo(-33.9, 18.4), "/p/removed.jpg": None})
    plain = MetadataConfig()
    placed = map_store.with_saved_place(db, "/p/a.jpg", plain)
    assert (placed.gps_latitude, placed.gps_longitude) == (-33.9, 18.4)
    typed = MetadataConfig(gps_latitude=1.0, gps_longitude=2.0)
    assert map_store.with_saved_place(db, "/p/a.jpg", typed) is typed, "a place typed in the Metadata tab wins"
    assert map_store.with_saved_place(db, "/p/removed.jpg", plain) is plain and map_store.with_saved_place(db, "/p/none.jpg", plain) is plain and map_store.with_saved_place(db, "", plain) is plain


def test_a_saved_place_ends_up_in_the_exported_file(db):
    import io

    from photoeditor.features.metadata import writer

    map_store.set_places(db, {"/p/a.jpg": map_store.Geo(-33.9249, 18.4241)})
    config = map_store.with_saved_place(db, "/p/a.jpg", MetadataConfig())
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (9, 9, 9)).save(buf, "JPEG")
    out = writer.embed_metadata(buf.getvalue(), config, None)
    assert _exif_place(out) == pytest.approx((-33.9249, 18.4241), abs=1e-5), "the file's EXIF GPS"
    assert b"GPSLatitude" in out, "and its XMP"


def test_the_export_worker_adds_the_saved_place(db, tmp_path):
    from photoeditor.desktop import export_worker

    path = str(tmp_path / "a.jpg")
    map_store.set_places(db, {path: map_store.Geo(10.0, 20.0)})
    config = export_worker.load_metadata(path, db, state={})
    assert (config.gps_latitude, config.gps_longitude) == (10.0, 20.0)


def test_undo_and_redo_steps():
    stack = UndoStack()
    assert stack.undo() is None and stack.redo() is None and not stack.can_undo()
    one, two = Step("places", "one", {}, {"a": 1}), Step("times", "two", {}, {})
    stack.push(one); stack.push(two)
    assert len(stack) == 2 and stack.undo() is two and stack.can_redo()
    assert stack.redo() is two and stack.undo() is two and stack.undo() is one
    stack.push(Step("places", "three", {}, {}))
    assert not stack.can_redo(), "a new step ends the redo line"
    stack.clear()
    assert not stack.can_undo() and len(stack) == 0


# ================================================================================================ a camera's own GPS is discarded
def _exif_place(jpeg_bytes):
    """(latitude, longitude) in a JPEG's EXIF GPS block, or None."""
    import io
    gps = Image.open(io.BytesIO(jpeg_bytes)).getexif().get_ifd(0x8825)
    if not gps or gps.get(2) is None or gps.get(4) is None:
        return None
    def num(v):
        return float(v[0]) / float(v[1]) if isinstance(v, tuple) else float(v)

    def deg(dms, ref):
        v = num(dms[0]) + num(dms[1]) / 60.0 + num(dms[2]) / 3600.0
        ref = ref.decode() if isinstance(ref, bytes) else str(ref)
        return -v if ref in ("S", "W") else v
    return deg(gps[2], gps[1]), deg(gps[4], gps[3])


def _jpeg_with_gps(path, lat, lon, ele=None, below=False):
    def dms(v):
        v = abs(v)
        d = int(v); m = int((v - d) * 60); s = (v - d - m / 60) * 3600
        return ((d, 1), (m, 1), (int(round(s * 1000)), 1000))

    gps = {piexif.GPSIFD.GPSLatitudeRef: b"N" if lat >= 0 else b"S", piexif.GPSIFD.GPSLatitude: dms(lat),
           piexif.GPSIFD.GPSLongitudeRef: b"E" if lon >= 0 else b"W", piexif.GPSIFD.GPSLongitude: dms(lon)}
    if ele is not None:
        gps[piexif.GPSIFD.GPSAltitude] = (int(ele * 10), 10)
        gps[piexif.GPSIFD.GPSAltitudeRef] = 1 if below else 0
    Image.new("RGB", (40, 30), (200, 100, 50)).save(path, "JPEG", exif=piexif.dump({"0th": {}, "Exif": {}, "GPS": gps, "1st": {}, "Interop": {}}))


def test_a_cameras_gps_is_discarded_everywhere(tmp_path):
    import io

    from photoeditor.features.export.logic import read_exif_bytes
    from photoeditor.features.metadata import writer
    from photoeditor.features.metadata.exif_read import extract_scan_from_exif
    from photoeditor.features.metadata.payload import build_metadata_payload

    placed, plain = str(tmp_path / "placed.jpg"), str(tmp_path / "plain.jpg")
    _jpeg_with_gps(placed, 10.0, 20.0, 12.5)
    Image.new("RGB", (10, 10)).save(plain, "JPEG")
    assert _exif_place(open(placed, "rb").read()) == pytest.approx((10.0, 20.0), abs=1e-4), "the test file does carry a camera place"
    # the library index does not read it, and drops what an older index took from the files
    index = lib_index.LibraryIndex(str(tmp_path / "index.db"))
    try:
        rec = lib_index.read_record(placed)
        assert (rec["lat"], rec["lon"], rec["ele"], rec["gps_read"]) == (None, None, None, 1)
        index.refresh([str(tmp_path)])
        index.conn.execute("UPDATE images SET lat = 10.0, lon = 20.0, ele = 3.0, gps_read = 0")
        index.conn.commit()
    finally:
        index.close()
    again = lib_index.connect(str(tmp_path / "index.db"))
    try:
        assert again.execute("SELECT COUNT(*) FROM images WHERE lat IS NOT NULL OR lon IS NOT NULL OR ele IS NOT NULL OR gps_read = 0").fetchone()[0] == 0, "older places are discarded"
    finally:
        again.close()
    # the metadata does not read it, show it, or carry it into an export
    source = piexif.load(placed)
    assert not hasattr(extract_scan_from_exif(source), "gps_latitude")
    shown = build_metadata_payload(MetadataConfig(), None, source).to_preview_sections()
    assert not any("place" in label.lower() or "coordinates" in label.lower() for _title, rows in shown for label, _v in rows), shown
    out = writer.embed_metadata(open(placed, "rb").read(), MetadataConfig(), None)
    assert _exif_place(out) is None, "an export keeps no GPS the camera wrote"
    chosen = writer.embed_metadata(open(placed, "rb").read(), MetadataConfig(gps_latitude=-33.9, gps_longitude=18.4), None)
    assert _exif_place(chosen) == pytest.approx((-33.9, 18.4), abs=1e-3), "a place chosen in the app is still written"
    carried = read_exif_bytes(placed)
    exif = Image.Exif()
    if carried:
        exif.load(carried)
    assert not exif.get_ifd(0x8825), "the EXIF carried over from a standard-format source has no GPS block"


def test_an_older_index_file_gets_the_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE images (path TEXT PRIMARY KEY, folder TEXT NOT NULL, name TEXT NOT NULL, ext TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, taken TEXT NOT NULL, "
                 "taken_exif INTEGER NOT NULL, make TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', camera TEXT NOT NULL DEFAULT '', lens TEXT NOT NULL DEFAULT '', "
                 "iso INTEGER NOT NULL DEFAULT 0, focal REAL NOT NULL DEFAULT 0, aperture REAL NOT NULL DEFAULT 0, shutter TEXT NOT NULL DEFAULT '', width INTEGER NOT NULL DEFAULT 0, "
                 "height INTEGER NOT NULL DEFAULT 0)")
    conn.execute("INSERT INTO images (path, folder, name, ext, size, mtime_ns, taken, taken_exif) VALUES ('/x/a.jpg', '/x', 'a', 'jpg', 1, 1, '2026-01-01 00:00:00', 0)")
    conn.commit()
    conn.close()
    index = lib_index.LibraryIndex(path)
    try:
        assert index.all()[0]["lat"] is None and index.conn.execute("SELECT gps_read FROM images").fetchone()[0] == 1, "the new columns exist, and no place is ever kept"
    finally:
        index.close()


# ================================================================================================ settings
def test_the_map_settings_have_darktables_defaults_and_mend_themselves(monkeypatch, tmp_path):
    monkeypatch.setenv("PHOTOEDITOR_DATA_DIR", str(tmp_path))
    assert S.get("map_source") == "OpenStreetMap I" and S.get("map_show_osd") is True and S.get("map_filter_images") is False
    assert (S.get("map_max_images"), S.get("map_group_factor"), S.get("map_min_group"), S.get("map_thumbnails"), S.get("map_max_outline")) == (100, 25, 1, "thumbnails", 10000)
    S.save({"map_source": "OpenTopoMap", "map_max_images": 99999, "map_group_factor": 0, "map_thumbnails": "count", "map_lat": 123.0, "map_timezone": "Europe/Berlin", "map_location_shape": 1})
    assert S.get("map_source") == "OpenTopoMap" and S.get("map_max_images") == 10000 and S.get("map_group_factor") == 1 and S.get("map_thumbnails") == "count"
    assert S.get("map_lat") == 90.0 and S.get("map_timezone") == "Europe/Berlin" and S.get("map_location_shape") == 1
    S.save({"map_source": "Nowhere", "map_thumbnails": "everything", "map_show_osd": "yes", "map_location_shape": 7, "map_zoom": True})
    assert S.get("map_source") == "OpenStreetMap I" and S.get("map_thumbnails") == "thumbnails" and S.get("map_show_osd") is True and S.get("map_location_shape") == 0 and S.get("map_zoom") == 2
