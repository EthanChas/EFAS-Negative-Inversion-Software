"""The Roll Card - what one roll of film has in common - and how it combines with each frame's own details."""

import dataclasses
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from .capture import parse_capture_date
from .models import FORMAT_OPTIONS, MetadataConfig

KNOWN_FILMS: dict[str, tuple[int, str, str]] = {
    "Fomapan 200": (200, "35mm", "B&W Negative"),
    "Kodak Gold 200": (200, "35mm", "ColorNegative"),
    "Ilford Delta 400": (400, "35mm", "B&W Negative"),
}
_BUNDLED_FILMS: dict[str, tuple[int, str, str]] | None = None


def _bundled_films() -> dict[str, tuple[int, str, str]]:
    """The bundled film stock list (assets/gear/film_stocks.json: NegPy's, over a hundred stocks) as {lower-case name: (ISO, format, colour type)}, each stock under its display name
    ("Kodak Ektar 100") and under its maker and name."""
    global _BUNDLED_FILMS
    if _BUNDLED_FILMS is None:
        found: dict[str, tuple[int, str, str]] = {}
        try:
            with open(Path(__file__).resolve().parents[2] / "assets" / "gear" / "film_stocks.json", encoding="utf-8") as handle:
                for stock in json.load(handle):
                    info = (int(stock["iso"]), str(stock.get("format", "")), str(stock.get("colorType", "")))
                    for name in (stock.get("displayName"), f"{stock.get('manufacturer', '')} {stock.get('stockName', '')}"):
                        if name and name.strip():
                            found.setdefault(name.strip().casefold(), info)
        except (OSError, ValueError, KeyError, TypeError):
            found = {}
        _BUNDLED_FILMS = found
    return _BUNDLED_FILMS


def known_film(name: str) -> Optional[tuple[int, str, str]]:
    """(ISO, format, colour type) of a film EFAS knows by name - the three it has canisters for, else any stock in the bundled list (not case-sensitive) - or None."""
    name = (name or "").strip()
    if not name:
        return None
    return KNOWN_FILMS.get(name) or _bundled_films().get(name.casefold())


CANISTER_KEYS = {"Fomapan 200": "fomapan_200", "Kodak Gold 200": "kodak_gold_200", "Ilford Delta 400": "ilford_delta_400"}


@dataclass(frozen=True)
class RollCard:
    name: str = ""
    film: str = ""
    iso: Optional[int] = None
    format: str = ""
    camera: str = ""
    lens: str = ""
    shot_from: str = ""
    shot_to: str = ""
    developed: str = ""
    scanned_with: str = ""
    keep_original_exif: bool = False

    def is_blank(self) -> bool:
        return self == RollCard()

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> "RollCard":
        """Unknown keys are ignored and a wrong-typed value falls back to the default, so a damaged record never blocks a photo."""
        if not isinstance(data, dict):
            return cls()
        defaults = dataclasses.asdict(cls())
        clean: dict[str, Any] = {}
        for key, default in defaults.items():
            value = data.get(key, default)
            if key == "iso":
                clean[key] = int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else None
            elif isinstance(value, type(default)):
                clean[key] = value
        return cls(**clean)


def split_make_model(text: str) -> tuple[str, str]:
    """"Pentax K1000" -> ("Pentax", "K1000"); a single word is taken as the model."""
    parts = text.strip().split(None, 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return "", parts[0] if parts else ""


def _to_date(text: str) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(text.strip()[:10]) if len(text.strip()) >= 10 else None
    except ValueError:
        return None


def frame_date(roll: RollCard, index: Optional[int], total: Optional[int]) -> str:
    """The date this frame was shot, from the roll: shot_from alone dates every frame the same; with shot_to as well (full dates),
    frames are spread evenly from the first to the last day by their position on the roll. "" when the roll has no usable date."""
    start = parse_capture_date(roll.shot_from)
    if start is None:
        return ""
    d0, d1 = _to_date(roll.shot_from), _to_date(roll.shot_to)
    if d0 is not None and d1 is not None and d1 > d0 and index is not None and total and total > 1:
        step = round((d1 - d0).days * (min(max(index, 1), total) - 1) / (total - 1))
        return (d0 + dt.timedelta(days=step)).isoformat()
    return start.xmp_text()


def compose(frame: MetadataConfig, roll: RollCard, index: Optional[int] = None, total: Optional[int] = None) -> MetadataConfig:
    """The photo's effective metadata: what the frame stored, with the roll card's values laid over it (an empty roll field leaves the
    frame's own value alone, so photos saved before the Roll Card existed keep what they had)."""
    if roll.is_blank():
        return frame
    changes: dict[str, Any] = {}
    if roll.camera.strip():
        make, model = split_make_model(roll.camera)
        changes.update(camera_make=make, camera_model=model, camera_id="")
    if roll.lens.strip():
        changes.update(lens_make="", lens_model=roll.lens.strip(), lens_id="", focal_length_mm=None, max_aperture=None)
    if roll.film.strip():
        info = known_film(roll.film)
        changes.update(film=roll.film.strip(), film_stock_id="", film_iso=roll.iso if roll.iso else (info[0] if info else None))
        if info:
            changes["film_color_type"] = info[2]
    elif roll.iso:
        changes["film_iso"] = roll.iso
    if roll.format:
        changes.update(format=roll.format if roll.format in FORMAT_OPTIONS else "Other", format_other="" if roll.format in FORMAT_OPTIONS else roll.format)
    if roll.developed.strip():
        changes["developer"] = roll.developed.strip()
    if roll.scanned_with.strip():
        changes["scanning"] = roll.scanned_with.strip()
    if roll.name.strip():
        changes["capture_roll"] = roll.name.strip()
    if frame.capture_frame is None and index is not None:
        changes["capture_frame"] = index
    if not frame.capture_date:
        date = frame_date(roll, index, total)
        if date:
            changes["capture_date"] = date
    changes["protect_original_metadata"] = roll.keep_original_exif
    return dataclasses.replace(frame, **changes)


def summary(roll: RollCard) -> str:
    """One line for the Roll Card's header: "Fomapan 200 - ISO 200 - 35mm"."""
    parts = [roll.film.strip(), f"ISO {roll.iso}" if roll.iso else "", roll.format]
    return " \u00b7 ".join(p for p in parts if p)
