"""The two extra dust modules (Dust Guard, Film Dust): which of them are on for a photo and how each is set. numpy-free, no Qt.

A photo's `dust_extra` is a small dict with an entry for each module that is switched on and nothing for one that is off: {"dustguard": {"threshold", "size", "lines"}, "filmdust":
{"polarity", "sensitivity"}}. It is kept with the photo like the lens corrections are, so the history, versions, snapshots and exports carry it. The renderer is given `spec(...)`: the same
thing as a tuple it can use as a cache key."""

from ..dustguard import logic as guard
from ..filmdust import logic as film
from ..irdust import logic as infrared

KEYS = ("dustguard", "filmdust", "irdust")
TITLES = {"dustguard": "Dust Guard", "filmdust": "Film Dust", "irdust": "Infrared Dust"}


def clean(raw) -> dict:
    """Only the modules that are on, each with its settings brought into range. {} for none."""
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    if isinstance(raw.get("dustguard"), dict):
        out["dustguard"] = guard.clean(raw["dustguard"])
    if isinstance(raw.get("filmdust"), dict):
        out["filmdust"] = film.clean(raw["filmdust"])
    if isinstance(raw.get("irdust"), dict):
        out["irdust"] = infrared.clean(raw["irdust"])
    return out


def spec(raw) -> tuple:
    """The renderer's description: (("dustguard", threshold, size, lines), ("filmdust", polarity, sensitivity)), the modules that are on, in this order. () for none."""
    d = clean(raw)
    out = []
    if "dustguard" in d:
        g = d["dustguard"]
        out.append(("dustguard", g["threshold"], g["size"], g["lines"]))
    if "filmdust" in d:
        f = d["filmdust"]
        out.append(("filmdust", f["polarity"], f["sensitivity"]))
    if "irdust" in d:
        i = d["irdust"]
        out.append(("irdust", i["threshold"], i["grow"]))
    return tuple(out)


def entry(spec_tuple: tuple, key: str):
    """The renderer's entry for a module, or None when it is off."""
    return next((e for e in spec_tuple if e and e[0] == key), None)
