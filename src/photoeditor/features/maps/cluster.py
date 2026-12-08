"""Grouping the photos that sit near each other on the map into one marker with a count.

A port of darktable's grouping (src/views/map.c: _dbscan and the code that turns clusters into markers; the DBSCAN starting point is by Gagarine Yaikhom, MIT). The photos are put in square bins
two thirds of the grouping distance wide, bins that touch are joined into groups, and a lone photo is a group of one."""
import math
from dataclasses import dataclass, field

UNCLASSIFIED = -1
NOISE = -2
EXPAND_LIMIT = 250
THUMB_SIZE = 128      # a marker's picture is at most 128 pixels; the grouping distance is measured in these
_R_KM = 6371          # the Earth's radius for the grouping distance


def epsilon_for(zoom: int, epsilon_factor: float, thumb_size: int = THUMB_SIZE) -> float:
    """The grouping distance, in radians: about a marker's width at a factor of 100. At zoom 0 a pixel is 156412 m and each zoom level halves that."""
    return thumb_size * ((156412000 >> max(0, int(zoom))) * epsilon_factor * 0.01 * 0.000001 / _R_KM)


@dataclass
class Marker:
    """One marker on the map: a photo that stands for its group."""

    key: str                          # the photo shown on the marker
    lat: float
    lon: float
    group: int
    count: int = 1
    same_loc: bool = True             # whether every photo in the group has exactly the same place (the count is white; otherwise yellow)
    selected: bool = False            # a photo in the group is selected (a white border)
    members: list[str] = field(default_factory=list)       # every photo in the group, in the order they were found


class _Bins:
    def __init__(self, points: list[list[float]], bbox: tuple[float, float, float, float], epsilon: float, minpts: int):
        self.points = points                              # [x (lon, radians), y (lat, radians), cluster id]
        self.epsilon = epsilon
        self.minpts = minpts
        lat_north = math.radians(bbox[0])
        lat_south = math.floor(math.radians(bbox[1]) / epsilon) * epsilon
        lon_east = math.radians(bbox[3])
        lon_west = math.floor(math.radians(bbox[2]) / epsilon) * epsilon
        self.n_lat = int(math.ceil((lat_north - lat_south) / epsilon)) + 1
        self.n_lon = int(math.ceil((lon_east - lon_west) / epsilon)) + 1
        self.bins: dict[int, dict[int, list[int]]] = {}
        for i, p in enumerate(points):
            lon_bin = int((min(max(p[0], lon_west), lon_east) - lon_west) / epsilon)
            lat_bin = int((min(max(p[1], lat_south), lat_north) - lat_south) / epsilon)
            self.bins.setdefault(lon_bin, {}).setdefault(lat_bin, []).insert(0, i)      # (a bin's list starts with the last photo put in it)

    def count(self, lon: int, lat: int) -> int:
        return len(self.bins.get(lon, {}).get(lat, ()))

    def head_id(self, lon: int, lat: int) -> int:
        members = self.bins[lon][lat]
        return int(self.points[members[0]][2])

    def not_clustered(self, lon: int, lat: int) -> bool:
        return self.count(lon, lat) > 0 and self.head_id(lon, lat) < 0

    def expand(self, lon: int, lat: int, ident: int, iteration: int) -> None:
        """Give this bin (and, going outwards, the bins that touch it) to the cluster `ident`: -1 only joins the bins next to a cluster."""
        if iteration >= 0:
            for i in self.bins.get(lon, {}).get(lat, ()):
                self.points[i][2] = ident
        if iteration == 0:
            return
        if iteration == -1:
            iteration = 1
        if lon > 0 and (lon - 1) in self.bins:
            for lat2 in range(lat - 1 if lat > 0 else lat, min(self.n_lat, lat + 2) - 1):       # (darktable's loop reaches the bin below and this one, not the one above)
                if self.not_clustered(lon - 1, lat2):
                    self.expand(lon - 1, lat2, ident, iteration - 1)
        if lat > 0 and self.not_clustered(lon, lat - 1):
            self.expand(lon, lat - 1, ident, iteration - 1)
        if lat + 1 < self.n_lat and self.not_clustered(lon, lat + 1):
            self.expand(lon, lat + 1, ident, iteration - 1)
        if lon + 1 < self.n_lon and (lon + 1) in self.bins:
            for lat2 in range(lat - 1 if lat > 0 else lat, min(self.n_lat, lat + 2) - 1):
                if self.not_clustered(lon + 1, lat2):
                    self.expand(lon + 1, lat2, ident, iteration - 1)

    def identical_positions(self, lon: int, lat: int) -> bool:
        members = self.bins[lon][lat]
        if len(members) < 2:
            return False
        first = self.points[members[0]]
        return all(self.points[i][0] == first[0] and self.points[i][1] == first[1] for i in members[1:])

    def can_form_cluster(self, lon: int, lat: int) -> bool:
        total = self.count(lon, lat)
        for dlon in (-1, 0, 1):
            for dlat in (-1, 0, 1):
                if dlon == 0 and dlat == 0:
                    continue
                a, b = lon + dlon, lat + dlat
                if a < 0 or b < 0 or a >= self.n_lon or b >= self.n_lat or a not in self.bins:
                    continue
                if self.not_clustered(a, b):
                    total += self.count(a, b)
        return total >= self.minpts


def dbscan(positions: list[tuple[float, float]], bbox: tuple[float, float, float, float], epsilon: float, minpts: int) -> tuple[list[int], int]:
    """Group places. `positions` are (lat, lon) in degrees; `bbox` is the visible box (north, south, west, east) in degrees; epsilon is the grouping distance in radians.
    Returns (a cluster number per place - NOISE for a place no group took in - and how many clusters there are)."""
    if not positions or epsilon <= 0:
        return [UNCLASSIFIED] * len(positions), 0
    points = [[math.radians(lon), math.radians(lat), UNCLASSIFIED] for lat, lon in positions]
    bins = _Bins(points, bbox, epsilon * 0.66, minpts - 1 if minpts > 1 else minpts)
    cluster = 0
    lon_keys = sorted(bins.bins)
    for lon in lon_keys:                                 # a bin with enough photos is a cluster of its own
        for lat in range(bins.n_lat):
            if bins.count(lon, lat) >= bins.minpts:
                bins.expand(lon, lat, cluster, EXPAND_LIMIT)
                cluster += 1
    for lon in lon_keys:                                 # a handful of bins together can be one
        for lat in range(bins.n_lat):
            if bins.can_form_cluster(lon, lat):
                bins.expand(lon, lat, cluster, EXPAND_LIMIT)
                cluster += 1
    for _ in range(20):                                  # clusters grow into the bins beside them
        for lon in lon_keys:
            for lat in range(bins.n_lat):
                if bins.count(lon, lat) > 0 and bins.head_id(lon, lat) >= 0:
                    bins.expand(lon, lat, bins.head_id(lon, lat), -1)
    for lon in lon_keys:                                 # what is left: photos at one exact place make a group, the others are lone photos
        for lat in range(bins.n_lat):
            if bins.count(lon, lat) > 1 and bins.head_id(lon, lat) == UNCLASSIFIED and bins.identical_positions(lon, lat):
                bins.expand(lon, lat, cluster, 0)
                cluster += 1
            elif bins.count(lon, lat) > 0 and bins.head_id(lon, lat) == UNCLASSIFIED:
                bins.expand(lon, lat, NOISE, 0)
    return [int(p[2]) for p in points], cluster


def markers_for(items: list[tuple[str, float, float]], bbox: tuple[float, float, float, float], zoom: int, epsilon_factor: float, min_images: int,
                selected: set[str] | frozenset[str] = frozenset()) -> list[Marker]:
    """The markers for photos at places: `items` are (photo, lat, lon); `bbox` is the visible box (north, south, west, east). A group's marker sits at the average of its places."""
    if not items:
        return []
    ids, _count = dbscan([(lat, lon) for _k, lat, lon in items], bbox, epsilon_for(zoom, epsilon_factor), int(min_images))
    buckets: dict[int, list[int]] = {}
    for i, ident in enumerate(ids):
        if ident >= 0:
            buckets.setdefault(ident, []).append(i)
    markers: list[Marker] = []
    seen: set[int] = set()
    for i, (key, lat, lon) in enumerate(items):
        ident = ids[i]
        if ident < 0:                                # NOISE (or never classified): a lone photo
            markers.append(Marker(key, lat, lon, ident, 1, True, key in selected, [key]))
        elif ident not in seen:
            seen.add(ident)
            members = [items[j] for j in buckets[ident]]
            lats = [math.radians(m[1]) for m in members]
            lons = [math.radians(m[2]) for m in members]
            same = all(m[1] == lat and m[2] == lon for m in members)
            markers.append(Marker(key, math.degrees(sum(lats)) / len(members), math.degrees(sum(lons)) / len(members), ident, len(members), same,
                                  any(m[0] in selected for m in members), [m[0] for m in members]))
    return markers


def step_member(marker: Marker, forward: bool) -> str:
    """The photo that comes next (or before) the one shown on a marker, in its group: the mouse wheel over a marker leafs through them."""
    if len(marker.members) < 2 or marker.key not in marker.members:
        return marker.key
    at = marker.members.index(marker.key)
    return marker.members[(at + (1 if forward else -1)) % len(marker.members)]
