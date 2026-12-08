"""The maths of the Maps view: Web-Mercator tile coordinates, fitting a box on screen, the scale bar, coordinate text, distances along the Earth and the shapes of a location.

Ported from darktable (src/views/map.c, src/common/gpx.c, src/common/map_locations.c, GPL-3.0) and from the OSM-GPS-Map library it draws with."""
import math

TILE = 256                       # a map tile is 256 x 256 pixels
EARTH_RADIUS = 6371000.0         # metres
MAX_LAT = 85.0511287798          # the Web-Mercator map ends here
MIN_ANGULAR_DELTA_FOR_GEODESIC = 0.09     # degrees (about 10 km): nearer than this a straight line will do
MIN_DISTANCE_FOR_GEODESIC = 100000.0      # metres: a longer line is drawn as a curve of shorter ones

SHAPE_ELLIPSE, SHAPE_RECTANGLE, SHAPE_POLYGON = 0, 1, 2


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def world_size(zoom: int) -> float:
    """The whole world, in pixels, at a zoom level."""
    return TILE * float(2 ** zoom)


def to_pixel(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """(x, y) in the world's pixels at this zoom: x grows east, y grows south."""
    n = world_size(zoom)
    sine = math.sin(math.radians(clamp(lat, -MAX_LAT, MAX_LAT)))
    x = (lon + 180.0) / 360.0 * n
    y = (0.5 - math.log((1.0 + sine) / (1.0 - sine)) / (4.0 * math.pi)) * n
    return x, y


def from_pixel(x: float, y: float, zoom: int) -> tuple[float, float]:
    """(lat, lon) of a world pixel at this zoom."""
    n = world_size(zoom)
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    return lat, lon


def wrap_lon(lon: float) -> float:
    return (lon + 180.0) % 360.0 - 180.0


def zoom_for_box(height: int, width: int, lat1: float, lat2: float, lon1: float, lon2: float, max_zoom: int = 19) -> int:
    """The zoom at which the box fits a view of this size (darktable's latlon2zoom: the box's corners are lat1/lon1 to lat2/lon2). 0..max_zoom."""
    def log2_floor(x: float) -> int:
        return int(math.floor(math.log2(abs(x)))) if x else max_zoom

    lat1_m = math.atanh(math.sin(math.radians(clamp(lat1, -MAX_LAT, MAX_LAT))))
    lat2_m = math.atanh(math.sin(math.radians(clamp(lat2, -MAX_LAT, MAX_LAT))))
    dlon = math.radians(lon2 - lon1)
    dlat = lat2_m - lat1_m
    zoom_lon = log2_floor((2 * width * math.pi) / (TILE * dlon)) if dlon else max_zoom
    zoom_lat = log2_floor((2 * height * math.pi) / (TILE * dlat)) if dlat else max_zoom
    return int(clamp(min(zoom_lon, zoom_lat), 0, max_zoom))


def fit_box(height: int, width: int, lat1: float, lat2: float, lon1: float, lon2: float, max_zoom: int = 19) -> tuple[float, float, int]:
    """(centre lat, centre lon, zoom) that shows the box."""
    return (lat1 + lat2) / 2, (lon1 + lon2) / 2, zoom_for_box(height, width, lat1, lat2, lon1, lon2, max_zoom)


def angle_for_pixels(lat: float, lon: float, zoom: int, pixels: float) -> tuple[float, float]:
    """(degrees of latitude, degrees of longitude) that `pixels` pixels cover at this place: darktable's _view_map_angles."""
    x, y = to_pixel(lat, lon, zoom)
    lat1, lon1 = from_pixel(x + pixels, y + pixels, zoom)
    return lat - lat1, lon1 - lon


def angles_ratio(lat: float, lon: float, zoom: int) -> float:
    """How tall a degree of longitude looks next to a degree of latitude here (darktable's _view_map_get_angles_ratio), so a circle stays round on the screen."""
    x0, y0 = to_pixel(lat, lon, zoom)
    x1, y1 = to_pixel(lat + 2.0, lon + 2.0, zoom)
    dx = int(x1) - int(x0)
    return abs(int(y1) - int(y0)) / dx if dx > 0 else 1.0


def pixels_for_angle(lat: float, lon: float, zoom: int, angle: float) -> float:
    """How many pixels `angle` degrees of longitude span here (darktable's _view_map_angles_to_pixels)."""
    x0, _ = to_pixel(lat, lon, zoom)
    x1, _ = to_pixel(lat + angle, lon + angle, zoom)
    return abs(int(x1) - int(x0))


# ------------------------------------------------------------------------------------------------ text
def latitude_text(lat: float) -> str:
    """N 51° 30' 26.000" (darktable's dt_util_latitude_str)."""
    deg, minutes, seconds = _dms(abs(lat))
    return f"{'S' if lat < 0 else 'N'} {deg:02d}° {minutes:02d}' {seconds:06.3f}\""


def longitude_text(lon: float) -> str:
    deg, minutes, seconds = _dms(abs(lon))
    return f"{'W' if lon < 0 else 'E'} {deg:03d}° {minutes:02d}' {seconds:06.3f}\""


def coordinates_text(lat: float, lon: float) -> str:
    return f"{latitude_text(lat)} {longitude_text(lon)}"


def _dms(value: float) -> tuple[int, int, float]:
    deg = int(value)
    minutes = int((value - deg) * 60)
    seconds = (value - deg - minutes / 60.0) * 3600.0
    if seconds >= 59.9995:      # a rounding that would print 60.000
        seconds, minutes = 0.0, minutes + 1
        if minutes == 60:
            minutes, deg = 0, deg + 1
    return deg, minutes, seconds


EQUATOR_RADIUS = 6378137.0       # metres: what the map's scale is measured with


def metres_per_pixel(lat: float, zoom: int) -> float:
    return math.cos(math.radians(clamp(lat, -MAX_LAT, MAX_LAT))) * 2 * math.pi * EQUATOR_RADIUS / world_size(zoom)


def _round_down(width: float) -> int:
    """The leading digit of a length with zeros after it (the scale bar shows 70, not 73)."""
    if width < 1:
        return 0
    exponent = int(math.log10(width))
    return int(width / 10 ** exponent) * 10 ** exponent


def scale_bars(lat: float, zoom: int, max_pixels: float = 118.0) -> tuple[tuple[float, str], tuple[float, str]]:
    """The two scale bars at the bottom left of the map: ((pixels, '70 m' or '3 km'), (pixels, '200 yd'...)) the metric one over the imperial one, each the longest round length that fits
    in `max_pixels` (the OSM-GPS-Map scale darktable draws)."""
    per_pixel = metres_per_pixel(lat, zoom)
    width = max_pixels * per_pixel
    metric = _round_down(width)
    metric_label = f"{metric} m" if metric < 1000 else f"{metric // 1000} km"
    feet = width / 0.3048
    scale, unit = 0.3048, "ft"
    if feet >= 100:
        feet /= 3.0
        scale *= 3.0
        unit = "yd"
        if feet >= 1760.0:
            feet /= 1760.0
            scale *= 1760.0
            unit = "mi"
    imperial = _round_down(feet)
    return (metric / per_pixel, metric_label), (imperial * scale / per_pixel, f"{imperial} {unit}")


# ------------------------------------------------------------------------------------------------ distances and curves
def geodesic_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """(distance in metres, angle in radians) between two places on the Earth's surface."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat, dlon = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    delta = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))
    return delta * EARTH_RADIUS, delta


def intermediate_point(lat1: float, lon1: float, lat2: float, lon2: float, delta: float, fraction: float) -> tuple[float, float]:
    """The place `fraction` (0..1) of the way along the great circle from the first place to the second (delta: the angle between them)."""
    sin_delta = math.sin(delta)
    if sin_delta == 0:
        return lat1, lon1
    a = math.sin((1 - fraction) * delta) / sin_delta
    b = math.sin(fraction * delta) / sin_delta
    p1, p2, l1, l2 = math.radians(lat1), math.radians(lat2), math.radians(lon1), math.radians(lon2)
    x = a * math.cos(p1) * math.cos(l1) + b * math.cos(p2) * math.cos(l2)
    y = a * math.cos(p1) * math.sin(l1) + b * math.cos(p2) * math.sin(l2)
    z = a * math.sin(p1) + b * math.sin(p2)
    return math.degrees(math.atan2(z, math.sqrt(x * x + y * y))), math.degrees(math.atan2(y, x))


def curve_between(lat1: float, lon1: float, lat2: float, lon2: float) -> list[tuple[float, float]]:
    """The points to draw a track from one place to the next: straight when they are near, along the great circle when far (the map draws straight lines between points)."""
    if abs(lat2 - lat1) <= MIN_ANGULAR_DELTA_FOR_GEODESIC and abs(lon2 - lon1) <= MIN_ANGULAR_DELTA_FOR_GEODESIC:
        return [(lat2, lon2)]
    distance, delta = geodesic_distance(lat1, lon1, lat2, lon2)
    if distance < MIN_DISTANCE_FOR_GEODESIC:
        return [(lat2, lon2)]
    segments = math.ceil(distance / MIN_DISTANCE_FOR_GEODESIC)
    return [intermediate_point(lat1, lon1, lat2, lon2, delta, i / segments) for i in range(1, segments + 1)]


# ------------------------------------------------------------------------------------------------ a location's shape
def point_in_polygon(lat: float, lon: float, points: list[tuple[float, float]]) -> bool:
    """Whether (lat, lon) is inside the polygon (a list of (lat, lon)): darktable's _is_point_in_polygon."""
    inside = False
    if not points:
        return False
    lat1, lon1 = points[0]
    for i in range(len(points)):
        lat2, lon2 = points[i + 1] if i < len(points) - 1 else points[0]
        if (lat1 > lat) != (lat2 > lat):
            slope = (lat2 - lat1) * (lon - lon1) - (lon2 - lon1) * (lat - lat1)
            if (slope > 0) != (lat2 < lat1):
                inside = not inside
        lat1, lon1 = lat2, lon2
    return inside


def in_location(lon: float, lat: float, shape: int, c_lon: float, c_lat: float, delta1: float, delta2: float, polygon: list[list[tuple[float, float]]] | None = None) -> bool:
    """Whether a place is inside a location. delta1 is half its width in degrees of longitude and delta2 half its height in degrees of latitude.
    An ellipse and a rectangle follow darktable's dt_map_location_included; a polygon (a list of outlines, each a list of (lat, lon): a country with islands has several) uses its box first,
    then the outlines."""
    if shape == SHAPE_ELLIPSE:
        return delta1 > 0 and delta2 > 0 and ((c_lon - lon) ** 2 / (delta1 * delta1) + (c_lat - lat) ** 2 / (delta2 * delta2)) <= 1.0
    if shape == SHAPE_RECTANGLE:
        return c_lon - delta1 < lon < c_lon + delta1 and c_lat - delta2 < lat < c_lat + delta2
    if shape == SHAPE_POLYGON:
        if not (c_lon - delta1 <= lon <= c_lon + delta1 and c_lat - delta2 <= lat <= c_lat + delta2):
            return False
        return any(point_in_polygon(lat, lon, ring) for ring in (polygon or []))
    return False


def box_of(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """(min lat, min lon, max lat, max lon) of a list of (lat, lon)."""
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    return min(lats), min(lons), max(lats), max(lons)
