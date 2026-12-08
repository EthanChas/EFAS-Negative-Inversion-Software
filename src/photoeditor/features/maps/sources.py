"""Where the Maps view gets its map pictures (tiles) from: the sources darktable's map settings offer that still work.

darktable lists more (OpenCycleMap, two Google maps, three Bing maps, OpenStreetMap II, OSMC Trails). OpenCycleMap now draws "API Key Required" over every tile, Google's and Bing's tile
servers are not for use from other programs, and the other two are gone, so they are left out. Every map is © its own makers: the credit is drawn in the corner of the map."""
from dataclasses import dataclass


@dataclass(frozen=True)
class MapSource:
    id: str
    name: str
    url: str                  # {z} {x} {y}; {s} is one of the servers in `servers`
    max_zoom: int
    credit: str
    servers: tuple[str, ...] = ("",)
    kind: str = "png"

    def tile_url(self, zoom: int, x: int, y: int) -> str:
        server = self.servers[(x + y) % len(self.servers)]
        return self.url.format(z=zoom, x=x, y=y, s=server)


SOURCES: tuple[MapSource, ...] = (
    MapSource("osm", "OpenStreetMap I", "https://tile.openstreetmap.org/{z}/{x}/{y}.png", 19, "© OpenStreetMap contributors"),
    MapSource("topo", "OpenTopoMap", "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", 17, "© OpenTopoMap (CC-BY-SA)", ("a", "b", "c")),
    MapSource("transport", "Public Transport", "https://tile.memomaps.de/tilegen/{z}/{x}/{y}.png", 18, "Maps © ÖPNVKarte, Data © OpenStreetMap contributors"),
    MapSource("relief", "Maps-For-Free", "https://maps-for-free.com/layer/relief/z{z}/row{y}/{z}_{x}-{y}.jpg", 11, "Maps © Maps-For-Free", kind="jpg"),
)
DEFAULT = SOURCES[0].name


def by_name(name: str) -> MapSource:
    """The source with this name (the first one when there is none: darktable keeps OpenStreetMap as the fallback)."""
    return next((s for s in SOURCES if s.name == name), SOURCES[0])


def names() -> list[str]:
    return [s.name for s in SOURCES]
