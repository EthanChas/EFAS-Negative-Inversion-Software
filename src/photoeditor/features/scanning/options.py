"""What the Scan tab is set to, and turning it into a scan the chosen device can do. No Qt imports.

The tab keeps a small dict of the person's choices (kept in the settings); `params_for` turns it into a ScanParams for a device, bringing each choice to what the device offers (the nearest
resolution it has, a depth it supports, infrared only where the device has it and the film lets infrared through) and saying what it changed."""

from .base import ScannerCapabilities
from .params import (
    DEFAULT_N_PASSES,
    FILM_TYPES,
    MAX_N_PASSES,
    MIN_N_PASSES,
    MultiExposureMode,
    ScanParams,
    clamp_scan_area,
    film_passes_infrared,
)

DEFAULTS = {"film_type": "negative", "dpi": 3600, "depth": 16, "infrared": True, "multi_exposure": "off", "passes": 1, "window": None}


def clean(raw) -> dict:
    """The choices as they are kept: each in range, a bad one given its default."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    if raw.get("film_type") in FILM_TYPES:
        out["film_type"] = raw["film_type"]
    for key, low, high in (("dpi", 75, 9600), ("passes", MIN_N_PASSES, MAX_N_PASSES)):
        try:
            out[key] = int(min(max(int(raw.get(key, DEFAULTS[key])), low), high))
        except (TypeError, ValueError):
            pass
    if raw.get("depth") in (8, 16):
        out["depth"] = raw["depth"]
    out["infrared"] = raw.get("infrared") is not False
    if raw.get("multi_exposure") in [m.value for m in MultiExposureMode]:
        out["multi_exposure"] = raw["multi_exposure"]
    window = raw.get("window")
    if isinstance(window, (list, tuple)) and len(window) == 4:
        try:
            out["window"] = [round(v, 5) for v in clamp_scan_area(tuple(float(v) for v in window))]
        except (TypeError, ValueError):
            pass
    return out


def nearest(values: tuple[int, ...], wanted: int) -> int:
    return min(values, key=lambda v: abs(v - wanted)) if values else wanted


def params_for(options: dict, caps: ScannerCapabilities) -> tuple[ScanParams, list[str]]:
    """-> (the scan for this device, what was changed to fit it as sentences)."""
    o = clean(options)
    said: list[str] = []
    dpi = nearest(caps.supported_dpi, o["dpi"]) if caps.supported_dpi else o["dpi"]
    if dpi != o["dpi"]:
        said.append(f"{o['dpi']} dpi is not one of this scanner's resolutions: {dpi} dpi is used.")
    depth = o["depth"] if o["depth"] in caps.supported_depths or not caps.supported_depths else max(caps.supported_depths)
    if depth != o["depth"]:
        said.append(f"This scanner does not do {o['depth']} bits: {depth} is used.")
    ir = bool(o["infrared"]) and caps.ir_channel
    if o["infrared"] and not caps.ir_channel:
        said.append("This scanner has no infrared channel.")
    if ir and not film_passes_infrared(o["film_type"]):
        ir = False
        said.append(f"{FILM_TYPES[o['film_type']][0]} stops infrared as it stops light, so the infrared channel is not scanned.")
    mode = MultiExposureMode(o["multi_exposure"]) if caps.multi_exposure_at(dpi) else MultiExposureMode.OFF
    if o["multi_exposure"] != "off" and mode == MultiExposureMode.OFF:
        said.append("Multi-exposure is not available at this resolution on this scanner.")
    passes = o["passes"] if caps.multi_pass_at(dpi) else MIN_N_PASSES
    if ir and passes > 1:
        passes = MIN_N_PASSES
        said.append("Infrared and several passes cannot be combined yet: one pass is used.")
    window = tuple(o["window"]) if o["window"] else None
    return ScanParams(dpi=dpi, depth=depth, capture_ir=ir, multi_exposure_mode=mode, n_passes=passes, window=window, autofocus=False, film_type=o["film_type"]), said


__all__ = ["DEFAULTS", "DEFAULT_N_PASSES", "clean", "nearest", "params_for"]
