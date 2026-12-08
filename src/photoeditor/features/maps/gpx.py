"""GPX tracks: reading a file and finding where a track was at a time.

Ported from darktable (src/common/gpx.c, GPL-3.0). Only tracks are read (a <trk> with <trkseg>s of <trkpt lat lon> with <time> and <ele>), as darktable does; routes and waypoints are not."""
import math
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import geo


class GpxError(ValueError):
    """The file is not a GPX file EFAS can read."""


@dataclass
class TrackPoint:
    lat: float
    lon: float
    ele: float | None
    time: datetime              # UTC
    seg: int


@dataclass
class Segment:
    """One <trkseg>: what the track list shows."""

    id: int
    name: str
    start: datetime
    end: datetime
    count: int


@dataclass
class Gpx:
    path: str = ""
    points: list[TrackPoint] = field(default_factory=list)       # every point of every track, by time
    segments: list[Segment] = field(default_factory=list)        # by start time


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_time(text: str) -> datetime:
    """An ISO 8601 time as a UTC time (a time with no zone is taken as UTC, as GPX says)."""
    value = text.strip()
    if value.endswith(("Z", "z")):
        value = value[:-1] + "+00:00"
    try:
        when = datetime.fromisoformat(value)
    except ValueError as err:
        raise GpxError(f"failed to parse GPX file: time '{text}'") from err
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when.astimezone(timezone.utc)


def parse(text: str | bytes, path: str = "") -> Gpx:
    """Read GPX text. Raises GpxError when it is not a GPX file or a track point has no usable place."""
    if isinstance(text, str):
        text = text.encode("utf-8")
    if text.startswith(b"\xef\xbb\xbf"):
        text = text[3:]
    if len(text) < 10:
        raise GpxError("failed to parse GPX file")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as err:
        raise GpxError("failed to parse GPX file") from err
    if _local(root.tag) != "gpx":
        raise GpxError("failed to parse GPX file")
    gpx = Gpx(path=path)
    seg_id = 0
    for trk in (e for e in root.iter() if _local(e.tag) == "trk"):
        pending_name = ""
        for child in trk:
            name = _local(child.tag)
            if name == "name":
                pending_name = (child.text or "").strip()
            elif name == "trkseg":
                points: list[TrackPoint] = []
                for pt in (e for e in child if _local(e.tag) == "trkpt"):
                    try:
                        lat, lon = float(pt.attrib["lat"]), float(pt.attrib["lon"])
                    except (KeyError, ValueError) as err:
                        raise GpxError("failed to parse GPX file: a track point has no place") from err
                    if not (math.isfinite(lat) and math.isfinite(lon)):
                        raise GpxError("failed to parse GPX file: a track point has no place")
                    when, ele = None, None
                    for sub in pt:
                        if _local(sub.tag) == "time" and sub.text:
                            when = parse_time(sub.text)
                        elif _local(sub.tag) == "ele" and sub.text:
                            try:
                                ele = float(sub.text)
                            except ValueError:
                                ele = None
                    if when is not None:        # (a point with no time cannot be matched to a photo)
                        points.append(TrackPoint(lat, lon, ele, when, seg_id))
                if points:
                    gpx.points.extend(points)
                    times = [p.time for p in points]
                    gpx.segments.append(Segment(seg_id, pending_name, min(times), max(times), len(points)))
                pending_name = ""
                seg_id += 1
    gpx.points.sort(key=lambda p: p.time)
    gpx.segments.sort(key=lambda s: s.start)
    return gpx


def load(path: str) -> Gpx:
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as err:
        raise GpxError(f"failed to read {os.path.basename(path)}") from err
    return parse(data, path)


def location_at(gpx: Gpx, when: datetime) -> tuple[bool, tuple[float, float, float | None] | None]:
    """(found, (lat, lon, elevation)) for a UTC time. Found is False when the time is before the first point or after the last: the nearest end is given then (darktable does the same, and
    applies a location only when found). A time between two points is placed by interpolation (along the great circle when they are far apart)."""
    pts = gpx.points
    if len(pts) < 2:
        return False, None
    for i, tp in enumerate(pts):
        last = i == len(pts) - 1
        if (last and when >= tp.time) or when <= tp.time:
            return False, (tp.lat, tp.lon, tp.ele)
        nxt = pts[i + 1]
        if when <= nxt.time:
            span = (nxt.time - tp.time) / timedelta(microseconds=1)
            done = (when - tp.time) / timedelta(microseconds=1)
            if span == 0 or done == 0:
                return True, (tp.lat, tp.lon, tp.ele)
            f = done / span
            if abs(nxt.lat - tp.lat) < geo.MIN_ANGULAR_DELTA_FOR_GEODESIC and abs(nxt.lon - tp.lon) < geo.MIN_ANGULAR_DELTA_FOR_GEODESIC:
                lat, lon = tp.lat + (nxt.lat - tp.lat) * f, tp.lon + (nxt.lon - tp.lon) * f
            else:
                _d, delta = geo.geodesic_distance(tp.lat, tp.lon, nxt.lat, nxt.lon)
                lat, lon = geo.intermediate_point(tp.lat, tp.lon, nxt.lat, nxt.lon, delta, f)
            ele = None if tp.ele is None or nxt.ele is None else tp.ele + (nxt.ele - tp.ele) * f
            return True, (lat, lon, ele)
    return False, None


def segment_points(gpx: Gpx, seg_id: int) -> list[tuple[float, float]]:
    """The places along one segment, in time order, with the long jumps between them curved to follow the Earth, for drawing."""
    pts = [(p.lat, p.lon) for p in gpx.points if p.seg == seg_id]
    out: list[tuple[float, float]] = pts[:1]
    for a, b in zip(pts, pts[1:]):
        out.extend(geo.curve_between(a[0], a[1], b[0], b[1]))
    return out


def count_per_segment(gpx: Gpx, times: list[datetime]) -> tuple[list[int], list[int]]:
    """(how many of the UTC `times` fall in each segment of gpx.segments, and for each time the index of its segment or -1). A time between two segments belongs to the earlier one:
    darktable's _count_images_per_track."""
    counts = [0] * len(gpx.segments)
    which = [-1] * len(times)
    for s, seg in enumerate(gpx.segments):
        nxt = gpx.segments[s + 1] if s + 1 < len(gpx.segments) else None
        for i, when in enumerate(times):
            if which[i] != -1:
                continue
            if (seg.start <= when <= seg.end) or (nxt is not None and seg.end <= when <= nxt.start):
                counts[s] += 1
                which[i] = s
    return counts, which
