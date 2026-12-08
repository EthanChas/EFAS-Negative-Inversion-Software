"""What the Maps view keeps: the places photos have been given, the named locations, and corrected photo times. All in the editor's database (features/persistence/edit_store.py makes the
tables); a photo's place follows it when the file is moved, copied or renamed, as everything else saved for a photo does.

A photo's place is the one saved here, and only that: the GPS place a digital camera wrote into the file is discarded (the camera records where the scan was made, not where the frame was
shot), so a photo with no saved place has none. A saved place with no latitude is a place taken off on purpose."""
import math
import os
import sqlite3
from dataclasses import dataclass, field

from . import geo

LOCATION_ROOT = "Locations"        # a location is also a tag, "Locations/<name>", on the photos inside it (darktable: "darktable|locations|<name>")
SEP = "/"


def norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


@dataclass(frozen=True)
class Geo:
    lat: float
    lon: float
    ele: float | None = None

    @property
    def row(self) -> tuple[float, float, float | None]:
        return self.lat, self.lon, self.ele


def valid(lat, lon) -> bool:
    return lat is not None and lon is not None and math.isfinite(lat) and math.isfinite(lon) and -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


# ------------------------------------------------------------------------------------------------ the places of photos
def saved_places(conn: sqlite3.Connection) -> dict[str, Geo | None]:
    """{path: its saved place, or None when the place was taken off}."""
    out: dict[str, Geo | None] = {}
    for path, lat, lon, ele in conn.execute("SELECT path, lat, lon, ele FROM geotags"):
        out[path] = Geo(lat, lon, ele) if valid(lat, lon) else None
    return out


def snapshot(conn: sqlite3.Connection, paths: list[str]) -> dict[str, tuple | None]:
    """What is saved for these photos right now - (lat, lon, ele), with None for a place taken off - and None for a photo with nothing saved: to put it back for Undo."""
    out: dict[str, tuple | None] = {p: None for p in paths}
    for i in range(0, len(paths), 500):
        chunk = paths[i:i + 500]
        for path, lat, lon, ele in conn.execute(f"SELECT path, lat, lon, ele FROM geotags WHERE path IN ({','.join('?' * len(chunk))})", chunk):
            out[path] = (lat, lon, ele)
    return out


def restore(conn: sqlite3.Connection, shot: dict[str, tuple | None]) -> None:
    """Put back what snapshot() took: a photo that had nothing saved has nothing again."""
    for path, row in shot.items():
        if row is None:
            conn.execute("DELETE FROM geotags WHERE path = ?", (path,))
        else:
            conn.execute("INSERT OR REPLACE INTO geotags (path, lat, lon, ele) VALUES (?, ?, ?, ?)", (path, *row))
    conn.commit()


def set_places(conn: sqlite3.Connection, places: dict[str, Geo | None]) -> None:
    """Give photos a place (a Geo) or take theirs off (None)."""
    for path, place in places.items():
        if place is None:
            conn.execute("INSERT OR REPLACE INTO geotags (path, lat, lon, ele) VALUES (?, NULL, NULL, NULL)", (path,))
        else:
            conn.execute("INSERT OR REPLACE INTO geotags (path, lat, lon, ele) VALUES (?, ?, ?, ?)", (path, place.lat, place.lon, place.ele))
    conn.commit()


def forget_places(conn: sqlite3.Connection, paths: list[str]) -> None:
    """Back to no place (the places given on the map are forgotten)."""
    conn.executemany("DELETE FROM geotags WHERE path = ?", [(p,) for p in paths])
    conn.commit()


def positions(conn: sqlite3.Connection, records: list[dict]) -> dict[str, Geo]:
    """{path: place} for the photos that have one: the place saved for it on the map, never one a camera wrote into the file. `records` are library index records with 'path'."""
    saved = {norm(p): g for p, g in saved_places(conn).items()}
    out: dict[str, Geo] = {}
    for rec in records:
        key = norm(rec["path"])
        if key in saved:
            if saved[key] is not None:
                out[rec["path"]] = saved[key]
    return out


def with_saved_place(conn: sqlite3.Connection, path: str, config):
    """A photo's export details with the place saved for it on the map, when the details have no place of their own (a place typed in the Metadata tab wins). So the place a photo was given on
    the map goes into its exports, as darktable's does."""
    import dataclasses

    if not path or (config.gps_latitude is not None and config.gps_longitude is not None):
        return config
    for candidate in dict.fromkeys((path, os.path.normpath(path))):
        row = conn.execute("SELECT lat, lon FROM geotags WHERE path = ?", (candidate,)).fetchone()
        if row is not None:
            if valid(row[0], row[1]):
                return dataclasses.replace(config, gps_latitude=float(row[0]), gps_longitude=float(row[1]))
            return config
    return config


# ------------------------------------------------------------------------------------------------ corrected times
def saved_times(conn: sqlite3.Connection) -> dict[str, str]:
    """{normalised path: 'YYYY-MM-DD HH:MM:SS'} for photos whose time was corrected."""
    return {norm(p): t for p, t in conn.execute("SELECT path, taken FROM photo_times")}


def snapshot_times(conn: sqlite3.Connection, paths: list[str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {p: None for p in paths}
    for i in range(0, len(paths), 500):
        chunk = paths[i:i + 500]
        for path, taken in conn.execute(f"SELECT path, taken FROM photo_times WHERE path IN ({','.join('?' * len(chunk))})", chunk):
            out[path] = taken
    return out


def set_times(conn: sqlite3.Connection, times: dict[str, str | None]) -> None:
    """Correct photos' times (None puts the time in the file back)."""
    for path, taken in times.items():
        if taken is None:
            conn.execute("DELETE FROM photo_times WHERE path = ?", (path,))
        else:
            conn.execute("INSERT OR REPLACE INTO photo_times (path, taken) VALUES (?, ?)", (path, taken))
    conn.commit()


# ------------------------------------------------------------------------------------------------ locations
@dataclass
class Location:
    """A named area on the map: an ellipse or rectangle (centre, half width in degrees of longitude, half height in degrees of latitude), or a polygon (a place's outline)."""

    name: str
    shape: int = geo.SHAPE_ELLIPSE
    lon: float = 0.0
    lat: float = 0.0
    delta1: float = 0.0
    delta2: float = 0.0
    ratio: float = 1.0           # how tall a degree of longitude looks next to one of latitude where the location was put, so a circle was round there
    rings: list[list[tuple[float, float]]] = field(default_factory=list)

    def contains(self, place: Geo) -> bool:
        return geo.in_location(place.lon, place.lat, self.shape, self.lon, self.lat, self.delta1, self.delta2, self.rings)

    @property
    def tag(self) -> str:
        return location_tag(self.name)


def clean_name(text: str) -> str:
    """A location name: levels split by '/' (darktable splits at '|', which is taken the same way), blanks trimmed, empty levels dropped."""
    parts = [" ".join(p.split()) for p in str(text).replace("|", SEP).split(SEP)]
    return SEP.join(p for p in parts if p)


def location_tag(name: str) -> str:
    return f"{LOCATION_ROOT}{SEP}{clean_name(name)}"


def _row_to_location(row) -> Location:
    import json

    name, shape, lon, lat, delta1, delta2, ratio, polygon = row
    rings = []
    if polygon:
        try:
            rings = [[(float(a), float(b)) for a, b in ring] for ring in json.loads(polygon)]
        except (TypeError, ValueError):
            rings = []
    return Location(name, int(shape), float(lon), float(lat), float(delta1), float(delta2), float(ratio), rings)


def list_locations(conn: sqlite3.Connection) -> list[Location]:
    """Every location, the levels of a name kept together (a sub-location comes straight after its parent)."""
    rows = conn.execute("SELECT name, shape, lon, lat, delta1, delta2, ratio, polygon FROM map_locations").fetchall()
    return sorted((_row_to_location(r) for r in rows), key=lambda loc: [p.casefold() for p in loc.name.split(SEP)])


def get_location(conn: sqlite3.Connection, name: str) -> Location | None:
    row = conn.execute("SELECT name, shape, lon, lat, delta1, delta2, ratio, polygon FROM map_locations WHERE name = ?", (clean_name(name),)).fetchone()
    return _row_to_location(row) if row else None


def location_exists(conn: sqlite3.Connection, name: str) -> bool:
    return get_location(conn, name) is not None


def save_location(conn: sqlite3.Connection, loc: Location) -> None:
    import json

    polygon = json.dumps([[list(p) for p in ring] for ring in loc.rings]) if loc.shape == geo.SHAPE_POLYGON else ""
    conn.execute("INSERT OR REPLACE INTO map_locations (name, shape, lon, lat, delta1, delta2, ratio, polygon) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (clean_name(loc.name), int(loc.shape), loc.lon, loc.lat, loc.delta1, loc.delta2, loc.ratio, polygon))
    conn.commit()


def delete_location(conn: sqlite3.Connection, name: str, with_children: bool = True) -> list[str]:
    """Delete a location (and, by default, the ones inside it). Returns the names deleted."""
    name = clean_name(name)
    gone = [loc.name for loc in list_locations(conn) if loc.name == name or (with_children and loc.name.startswith(name + SEP))]
    conn.executemany("DELETE FROM map_locations WHERE name = ?", [(n,) for n in gone])
    conn.commit()
    return gone


def rename_location(conn: sqlite3.Connection, old: str, new: str) -> list[tuple[str, str]]:
    """Rename a location and everything inside it ('Trip' to 'Holidays/Trip' moves 'Trip/Beach' to 'Holidays/Trip/Beach'). Returns the (old, new) names; nothing changes when a name is
    already taken or empty."""
    old, new = clean_name(old), clean_name(new)
    if not old or not new or old == new:
        return []
    moves = [(loc.name, new + loc.name[len(old):]) for loc in list_locations(conn) if loc.name == old or loc.name.startswith(old + SEP)]
    taken = {loc.name.casefold() for loc in list_locations(conn)} - {m[0].casefold() for m in moves}
    if any(target.casefold() in taken for _o, target in moves):
        return []
    for source, target in moves:
        conn.execute("UPDATE map_locations SET name = ? WHERE name = ?", (target, source))
    conn.commit()
    return moves


def unique_name(conn: sqlite3.Connection, base: str) -> str:
    """'new location', then 'new location 1', 'new location 2'... the first that is not used."""
    base = clean_name(base)
    if not location_exists(conn, base):
        return base
    i = 1
    while location_exists(conn, f"{base} {i}"):
        i += 1
    return f"{base} {i}"


def photos_in(loc: Location, places: dict[str, Geo]) -> list[str]:
    """The photos whose place is inside the location."""
    return [path for path, place in places.items() if loc.contains(place)]
