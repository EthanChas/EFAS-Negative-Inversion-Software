"""Find location: looking a place up by name with OpenStreetMap's Nominatim service, as darktable's Find location does.

Nominatim's rules (operations.osmfoundation.org/policies/nominatim) are kept: a search is sent only when the person presses Enter, at most once a second, and says what program is asking."""
import json
import re
from dataclasses import dataclass, field
from urllib.parse import quote

URL = "https://nominatim.openstreetmap.org/search?q={q}&format=jsonv2&limit={limit}&polygon_text=1"
LIMIT = 10
MIN_GAP_SECONDS = 1.0       # Nominatim allows one search a second


def user_agent(version: str) -> str:
    return f"EFAS-Negative-Inversion-Software/{version} (+https://github.com/EthanChas/EFAS-Negative-Inversion-Software)"


def query_url(text: str, limit: int = LIMIT) -> str:
    return URL.format(q=quote(text.strip(), safe=""), limit=int(limit))


@dataclass
class Place:
    name: str
    lat: float
    lon: float
    box: tuple[float, float, float, float]            # (south, west, north, east)
    rings: list[list[tuple[float, float]]] = field(default_factory=list)       # the outline when the place is an area: each ring a list of (lat, lon)

    @property
    def points(self) -> int:
        return sum(len(r) for r in self.rings)


_PAIR = re.compile(r"(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s+(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)")


def _outer_rings(text: str, polygon_depth: int) -> list[str]:
    """The text of the first ring of each polygon, where a polygon opens at this bracket depth."""
    rings, depth, first, start = [], 0, True, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
            if depth == polygon_depth:
                first = True
            elif depth == polygon_depth + 1:
                start = i + 1
        elif ch == ")":
            if depth == polygon_depth + 1 and first:
                rings.append(text[start:i])
                first = False
            depth -= 1
    return rings


def parse_wkt(text: str) -> list[list[tuple[float, float]]]:
    """The outer rings of a WKT POLYGON or MULTIPOLYGON as lists of (lat, lon) (WKT writes longitude first); holes and any other kind of shape give nothing."""
    text = (text or "").strip()
    upper = text.upper()
    if upper.startswith("MULTIPOLYGON"):
        bodies = _outer_rings(text, 2)
    elif upper.startswith("POLYGON"):
        bodies = _outer_rings(text, 1)
    else:
        return []
    rings = []
    for body in bodies:
        ring = [(float(lat), float(lon)) for lon, lat in _PAIR.findall(body)]
        if len(ring) >= 3:
            rings.append(ring)
    return rings


def parse_results(body: str | bytes) -> list[Place]:
    """The places in a Nominatim answer (jsonv2). An answer that is not one gives nothing."""
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    places = []
    for item in data:
        try:
            lat, lon = float(item["lat"]), float(item["lon"])
            box = item.get("boundingbox") or []
            south, north, west, east = (float(v) for v in box[:4]) if len(box) >= 4 else (lat, lat, lon, lon)
            places.append(Place(str(item.get("display_name") or item.get("name") or ""), lat, lon, (south, west, north, east), parse_wkt(item.get("geotext") or "")))
        except (KeyError, TypeError, ValueError):
            continue
    return places


def outline_fits(place: Place, max_points: int) -> bool:
    """Whether the place's outline is drawn: darktable's 'max polygon points' is the most it will draw (a country's has 50 000 to 150 000), over it the place is a pin."""
    return bool(place.rings) and place.points <= max_points
