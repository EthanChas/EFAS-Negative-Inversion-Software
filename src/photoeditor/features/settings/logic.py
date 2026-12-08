"""The app's preferences, kept in one small JSON file in the app data folder - no Qt imports, so the decoding and backup code can read them too."""

import json
import os
from typing import Any

from ...theme.tokens import ACCENTS, TEXT_SCALE_RANGE
from ..datadir import SETTINGS_FILE, app_data_dir

HISTOGRAM_STYLES = ("chunky", "smooth", "bars")     # how the histogram is drawn; the first is the default

DEMOSAIC_CHOICES: dict[str, tuple[str, str, str]] = {
    "linear": ("Fast (linear)", "LINEAR", "Quickest and softest - fine for a quick look."),
    "ppg": ("Balanced (PPG)", "PPG", "Fast, with decent edges."),
    "vng": ("Smooth (VNG)", "VNG", "Gentle on noise and grain, a little soft."),
    "ahd": ("Standard (AHD)", "AHD", "The usual all-rounder."),
    "dcb": ("Clean edges (DCB)", "DCB", "Fewer colour fringes on fine edges."),
    "dht": ("Fine detail (DHT)", "DHT", "Sharp detail, kind to grain."),
    "aahd": ("Fine detail (AAHD)", "AAHD", "AHD with fewer maze-like artefacts in fine texture."),
}
BACKUP_KEEP_RANGE = (1, 365)
DEFAULTS: dict[str, Any] = {
    "raw_demosaic": "ahd",
    "raw_auto_bright": True,
    "raw_linear": False,
    "auto_advance": True,
    "backup_auto": True,
    "check_updates": True,
    "advanced_mode": False,
    "scan_quality": True,
    "startup_screen": True,
    "startup_sound": True,
    "hover_modules": False,
    "histogram_mini": True,           # the little histogram icon beside the White Balance panel's "?": on, shutting that panel turns it into a small histogram on the picture
    "hq_prewarm": True,               # after a photo opens and things go quiet, the full-size (HQ) render is run once in the background so the HQ button is quick
    "scan_tab": True,                 # the Scan tab on the tool rail (off: it is not shown)
    "tabs_expand_on_hover": True,     # the tool rail widens to show the tabs' names while the mouse is over it (off: icons only)
    "workbench_library": True,
    "hq_always": False,
    "collapse_on_tab_change": True,
    "film_reference_online": False,
    "crop_roll_same_size": True,
    "error_marks_visible": True,
    "histogram_log": False,
    "histogram_split": False,
    "histogram_curve": False,
    "histogram_open": True,       # the histogram panel is open (False: shut to its title bar)
    "histogram_style": "chunky",
    "hover_preview": True,
    "slideshow_interval": 5.0,
    "slideshow_transition": "fade",
    "slideshow_source": "shown",
    "slideshow_shuffle": False,
    "slideshow_loop": True,
    "slideshow_captions": True,
    "slideshow_edits": True,
    "slideshow_progress": True,
    "slideshow_music": "off",
    "slideshow_volume": 50,
    "slideshow_video_size": "1920x1080",
    "slideshow_video_fps": 30,
    "ffmpeg_path": "",
    "hotstack_folders": [],
    "welcome_done": False,    # the first-run window (which program do you come from?) has been shown (desktop/view/welcome_dialog.py)
    "quick_modules": [],       # the keys of the modules on the Favorites tab, in the person's order (features/quicktab/logic.py)
    "map_source": "OpenStreetMap I",   # the Maps view (features/maps): the map pictures it draws, by name (features/maps/sources.py)
    "map_show_osd": True,      # the zoom, arrows, scale, coordinates and credit drawn on the map
    "map_filter_images": False,   # only the photos of the Workbench's list are on the map (off: every photo in the library that has a place)
    "map_max_images": 100,     # the most markers drawn at once
    "map_group_factor": 25,    # how big an area photos are grouped in (100: about a marker's size)
    "map_min_group": 1,        # how many photos have to be at one place to make a group
    "map_thumbnails": "thumbnails",   # what a marker shows: thumbnails (the picture and a count), count (the count, the picture when the pointer is over it) or none
    "map_max_outline": 10000,  # the most points of a found place's outline that are drawn
    "map_lat": 20.0,           # where the map was left (the centre and the zoom)
    "map_lon": 0.0,
    "map_zoom": 2,
    "map_location_shape": 0,   # the shape a new location gets: 0 circle, 1 rectangle
    "map_timezone": "UTC",     # the camera's time zone, for matching photos to a GPX track
    "map_filmstrip": True,     # the strip of photos along the bottom of the Maps view (Ctrl+F)
    "folded_sections": {},     # which sections inside the modules the person closed (True) or opened (False), by "module/Title"
    "scan_backend": "",       # the scanner backend the Scan tab last used (features/scanning/registry.py); "" is the first
    "scan_device": "",        # the scanner (its id) the Scan tab last used
    "scan_options": {},       # what the Scan tab is set to (features/scanning/options.py)
    "scan_folder": "",        # where the Scan tab saves its scans
    "scan_prefix": "scan_",
    "scan_open": True,        # open a scan in the editor when it is done
    "tether_camera": "practice",
    "tether_sdk_dir": "",
    "tether_folder": "",
    "tether_prefix": "scan_",
    "tether_settle": 1.5,
    "tether_show": True,
    "ai_mask_model": "",      # the AI model for the object mask that is used (features/aimask/models.py); "" is the first one installed
    "gpu_enabled": True,
    "classroom_last": "",
    "preset_sort": "made",
    "gpu_limit": 100,
    "live_open_editor": True,
    "live_date_folder": "",   # where Finish Session puts its DD-MM-YYYY folders ("" = inside the hotstack folder)
    "live_clear_folder": False,   # Finish Session also puts away the older photos lying loose in the hotstack folder
    "live_session": [],
    "live_aside": [],
    "flatfield_method": "improved",
    "plugins_enabled": {},
    "theme": "modern",
    "theme_accent": ACCENTS[0][0],
    "theme_text_scale": 100,
    "module_colours": False,
    "module_colour_choices": {},
    "scan_transfer": "srgb",
    "backup_keep": 14,
    "backup_dir": "",
    "keybinds": {},
}

_cache: tuple[tuple[int, int], dict[str, Any]] | None = None


def settings_path() -> str:
    return os.path.join(app_data_dir(), SETTINGS_FILE)


def _clean(data: Any) -> dict[str, Any]:
    """Unknown keys are dropped and a wrong-typed value falls back to its default, so a damaged file never stops the app."""
    out = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    if not isinstance(data, dict):
        return out
    if data.get("histogram_style") in HISTOGRAM_STYLES:
        out["histogram_style"] = data["histogram_style"]
    if data.get("raw_demosaic") in DEMOSAIC_CHOICES:
        out["raw_demosaic"] = data["raw_demosaic"]
    for key in ("raw_auto_bright", "raw_linear", "auto_advance", "backup_auto", "check_updates", "advanced_mode", "scan_quality", "startup_screen", "startup_sound", "hover_modules", "hq_prewarm", "scan_tab", "tabs_expand_on_hover", "module_colours", "workbench_library", "hq_always", "collapse_on_tab_change", "film_reference_online", "crop_roll_same_size", "hover_preview", "error_marks_visible", "histogram_log", "histogram_mini", "histogram_split", "histogram_curve", "histogram_open"):
        if isinstance(data.get(key), bool):
            out[key] = data[key]
    for key in ("slideshow_shuffle", "slideshow_loop", "slideshow_captions", "slideshow_edits", "slideshow_progress", "live_open_editor", "live_clear_folder", "gpu_enabled"):
        if isinstance(data.get(key), bool):
            out[key] = data[key]
    if isinstance(data.get("scan_backend"), str):
        out["scan_backend"] = data["scan_backend"].strip()[:40]
    if isinstance(data.get("scan_device"), str):
        out["scan_device"] = data["scan_device"].strip()[:120]
    if isinstance(data.get("scan_options"), dict):
        from ..scanning import options as scan_options

        out["scan_options"] = scan_options.clean(data["scan_options"])
    if isinstance(data.get("scan_folder"), str):
        out["scan_folder"] = data["scan_folder"].strip()[:500]
    if isinstance(data.get("scan_prefix"), str) and data["scan_prefix"].strip():
        out["scan_prefix"] = data["scan_prefix"].strip()[:40]
    if isinstance(data.get("scan_open"), bool):
        out["scan_open"] = data["scan_open"]
    if data.get("tether_camera") in ("practice", "canon"):   # the camera the tether window last used
        out["tether_camera"] = data["tether_camera"]
    for key in ("tether_sdk_dir", "tether_folder", "live_date_folder"):   # the folder of Canon's own SDK, where tethered pictures are saved, where Finish Session puts its day folders
        if isinstance(data.get(key), str):
            out[key] = data[key].strip()[:500]
    if isinstance(data.get("welcome_done"), bool):
        out["welcome_done"] = data["welcome_done"]
    if isinstance(data.get("quick_modules"), list):
        from ..quicktab import logic as quick_logic

        out["quick_modules"] = quick_logic.clean(data["quick_modules"])
    from ..maps import sources as map_sources
    if data.get("map_source") in map_sources.names():
        out["map_source"] = data["map_source"]
    for key in ("map_show_osd", "map_filter_images", "map_filmstrip"):
        if isinstance(data.get(key), bool):
            out[key] = data[key]
    for key, low, high in (("map_max_images", 1, 10000), ("map_group_factor", 1, 400), ("map_min_group", 1, 100), ("map_max_outline", 0, 1000000), ("map_zoom", 0, 19)):
        if isinstance(data.get(key), int) and not isinstance(data.get(key), bool):
            out[key] = max(low, min(high, data[key]))
    if data.get("map_thumbnails") in ("thumbnails", "count", "none"):
        out["map_thumbnails"] = data["map_thumbnails"]
    if data.get("map_location_shape") in (0, 1) and not isinstance(data.get("map_location_shape"), bool):
        out["map_location_shape"] = data["map_location_shape"]
    for key, low, high in (("map_lat", -90.0, 90.0), ("map_lon", -180.0, 180.0)):
        if isinstance(data.get(key), (int, float)) and not isinstance(data.get(key), bool):
            out[key] = float(max(low, min(high, data[key])))
    if isinstance(data.get("map_timezone"), str) and 0 < len(data["map_timezone"]) <= 60:
        out["map_timezone"] = data["map_timezone"]
    if isinstance(data.get("folded_sections"), dict):
        out["folded_sections"] = {str(k)[:120]: v for k, v in list(data["folded_sections"].items())[:400] if isinstance(v, bool)}
    if isinstance(data.get("tether_prefix"), str) and data["tether_prefix"].strip():
        out["tether_prefix"] = data["tether_prefix"].strip()[:40]
    settle = data.get("tether_settle")   # seconds to wait after the shutter button, for the rig to stop shaking
    if isinstance(settle, (int, float)) and not isinstance(settle, bool):
        out["tether_settle"] = float(min(max(settle, 0.0), 10.0))
    if isinstance(data.get("tether_show"), bool):
        out["tether_show"] = data["tether_show"]
    if isinstance(data.get("ai_mask_model"), str):
        out["ai_mask_model"] = data["ai_mask_model"].strip()[:120]
    if data.get("preset_sort") in ("made", "az", "za"):   # how the presets inside each folder are ordered: the order made, A to Z, Z to A
        out["preset_sort"] = data["preset_sort"]
    if isinstance(data.get("classroom_last"), str):   # the Classroom lesson that was open
        out["classroom_last"] = data["classroom_last"].strip()[:80]
    limit = data.get("gpu_limit")   # the share of the graphics card's time (per cent) the picture work may take
    if isinstance(limit, int) and not isinstance(limit, bool):
        out["gpu_limit"] = max(10, min(100, limit))
    seconds = data.get("slideshow_interval")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
        out["slideshow_interval"] = float(min(max(seconds, 1.0), 120.0))
    if data.get("slideshow_transition") in ("cut", "fade"):
        out["slideshow_transition"] = data["slideshow_transition"]
    if isinstance(data.get("slideshow_music"), str) and 0 < len(data["slideshow_music"]) <= 300:
        out["slideshow_music"] = data["slideshow_music"]   # "off", "builtin:<id>" or "user:<file name>"; the slideshow checks it names something that exists
    volume = data.get("slideshow_volume")
    if isinstance(volume, int) and not isinstance(volume, bool):
        out["slideshow_volume"] = max(0, min(100, volume))
    if data.get("flatfield_method") in ("efas", "negpy", "improved"):
        out["flatfield_method"] = data["flatfield_method"]
    if data.get("slideshow_video_size") in ("1280x720", "1920x1080", "2560x1440", "3840x2160"):
        out["slideshow_video_size"] = data["slideshow_video_size"]
    if data.get("slideshow_video_fps") in (24, 25, 30):
        out["slideshow_video_fps"] = data["slideshow_video_fps"]
    if isinstance(data.get("ffmpeg_path"), str):
        out["ffmpeg_path"] = data["ffmpeg_path"].strip()
    for key in ("live_session", "live_aside", "hotstack_folders"):   # the photos of a live session that is not finished (paths), the retaken ones set aside, the folders marked hotstack
        if isinstance(data.get(key), list):
            out[key] = [p for p in data[key] if isinstance(p, str) and 0 < len(p) <= 500][:5000]
    if data.get("slideshow_source") in ("shown", "selected", "folder"):
        out["slideshow_source"] = data["slideshow_source"]
    if isinstance(data.get("theme"), str) and 0 < len(data["theme"]) <= 120:
        out["theme"] = data["theme"]  # a built-in theme's id, or "user:<file>" for one the user imported (a missing one falls back to Default when applied)
    if data.get("theme_accent") in [name for name, _c in ACCENTS]:
        out["theme_accent"] = data["theme_accent"]
    scale = data.get("theme_text_scale")
    if isinstance(scale, int) and not isinstance(scale, bool):
        out["theme_text_scale"] = max(TEXT_SCALE_RANGE[0], min(TEXT_SCALE_RANGE[1], scale))
    if data.get("scan_transfer") in ("linear", "srgb", "gamma2.2"):
        out["scan_transfer"] = data["scan_transfer"]
    keep = data.get("backup_keep")
    if isinstance(keep, int) and not isinstance(keep, bool):
        out["backup_keep"] = max(BACKUP_KEEP_RANGE[0], min(BACKUP_KEEP_RANGE[1], keep))
    if isinstance(data.get("backup_dir"), str):
        out["backup_dir"] = data["backup_dir"].strip()
    if isinstance(data.get("module_colour_choices"), dict):
        out["module_colour_choices"] = {str(k): v for k, v in data["module_colour_choices"].items() if isinstance(v, str)}
    if isinstance(data.get("plugins_enabled"), dict):
        out["plugins_enabled"] = {str(k): v for k, v in data["plugins_enabled"].items() if isinstance(v, bool)}
    if isinstance(data.get("keybinds"), dict):
        out["keybinds"] = {str(k): v for k, v in data["keybinds"].items() if isinstance(v, str)}
    return out


def _read_raw() -> dict[str, Any] | None:
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def has(key: str) -> bool:
    """True when the settings file itself says something about `key` (as opposed to the default applying)."""
    raw = _read_raw()
    return raw is not None and key in raw


def load() -> dict[str, Any]:
    """All the settings (defaults filled in)."""
    global _cache
    path = settings_path()
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return _clean(None)
    if _cache is not None and _cache[0] == stamp:
        return _clean(_cache[1])
    raw = _read_raw()
    data = _clean(raw)
    _cache = (stamp, data)
    return _clean(data)


def save(values: dict[str, Any]) -> None:
    """Write `values` over the saved settings (a key left out keeps its saved value)."""
    merged = load()
    merged.update(values)
    os.makedirs(app_data_dir(), exist_ok=True)
    tmp = settings_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_clean(merged), f, indent=2)
    os.replace(tmp, settings_path())
    global _cache
    _cache = None


def get(key: str) -> Any:
    return load()[key]
