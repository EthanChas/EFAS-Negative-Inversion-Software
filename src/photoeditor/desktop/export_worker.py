"""Batch export on a worker thread: for each photo, decode the original at
full resolution, apply its saved edits through the same renderer the editor
uses, and write it with the chosen export options."""

import dataclasses
import hashlib
import json
import os
import re

import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from ..features.aidust import logic as aidust
from ..features.contrasteq import logic as ce_logic
from ..features.altprocess import logic as ap_logic
from ..features.export.logic import ExportOptions, deep_requested, read_exif_bytes, resolve_output_path, save_image, target_size, unique_path
from ..features.flatfield.logic import apply_flatfield, gain_token
from ..features.maps import store as map_store
from ..features.metadata import store as metadata_store
from ..features.metadata.export import embed_into_file
from ..features.metadata.models import MetadataConfig
from ..features.metadata.roll import RollCard, compose
from ..features.lenscorrect import logic as lens_logic
from ..features.metadata.source_exif import read_exif_from_file
from ..features.watermark import variables as wm_variables
from ..features.watermark.marks import Marks
from ..features.browse.logic import list_images_in_folder
from ..features.negative.logic import ProcessMode, detect_process_mode
from ..features.open_image.logic import is_raw, source_encoding
from ..features.open_image.processor import load_image_rgb, make_preview_rgb, to_uint8
from ..features.persistence import edit_store
from ..features.tags.export import embed_keywords
from ..features.retouch.logic import DEFAULT_SCRATCH_SENSITIVITY, DEFAULT_SIZE, DEFAULT_THRESHOLD
from ..features.sharpening.logic import DEFAULT_METHOD
from ..features.tonecurve.logic import DEFAULT_POINTS
from ..features.xmp import logic as xmp
import photoeditor
from ..features.densitometry import base as dens_base
from ..features.densitometry import film_profile
from ..features.densitometry import processor as dens_processor
from ..features.densitometry.linear import from_display_referred
from ..features.export import kinds as export_kinds
from ..features.support import applog
from ..features.export.record import build_record, write_record
from ..features.settings import logic as app_settings
from . import alt_export, curve_engine
from .render import EditParams, Renderer


def default_edit_state(negative_inverted: bool) -> dict:
    """What a photo that was never edited looks like when opened (see
    AppController._open_file_impl): neutral everywhere, but a detected
    negative is inverted automatically."""
    return {
        "exposure_ev": 0.0,
        "tone_curve_points": list(DEFAULT_POINTS),
        "tone_curve_red": list(DEFAULT_POINTS),
        "tone_curve_green": list(DEFAULT_POINTS),
        "tone_curve_blue": list(DEFAULT_POINTS),
        "negative_inverted": negative_inverted,
        "rotation_quarter_turns": 0,
        "flip_h": False,
        "flip_v": False,
        "crop_rect": None,
        "saturation": 0.0,
        "temperature": 0.0,
        "tint": 0.0,
        "shadows": 0.0,
        "highlights": 0.0,
        "sharpen_amount": 0.0,
        "sharpen_radius": 1.0,
        "sharpen_masking": 0.0,
        "sharpen_method": DEFAULT_METHOD,
        "dust_auto": False,
        "dust_threshold": DEFAULT_THRESHOLD,
        "dust_size": DEFAULT_SIZE,
        "scratch_lines": [],
        "scratch_sensitivity": DEFAULT_SCRATCH_SENSITIVITY,
        "heal_strokes": [],
        "clone_strokes": [],
        "dust_excluded": [],
        "error_marks": [],
        "modules_off": [],
        "masks": {},
        "blends": {},
        "retouch": {},
        "instances": {},
        "ai_dust": False,
        "ai_threshold": 0.3,
        "ai_grow": 1,
        "marks": {},
        "film_type": "auto",
        "invert_r": 0.0,
        "invert_g": 0.0,
        "invert_b": 0.0,
        "contrast": 0.0,
        "fine_rotation": 0.0,
        "distortion": 0.0,
        "keystone_v": 0.0,
        "keystone_h": 0.0,
        "chroma_denoise": 0.0,
        "local_contrast": 0.0,
        "print_snap": 0.0,
        "print_toe": 0.0,
        "print_toe_width": 2.5,
        "print_shoulder": 0.0,
        "print_shoulder_width": 2.5,
        "lab_fade": 0.0,
        "lab_glow": 0.0,
        "lab_by_shadows": 0.0,
        "lab_by_mids": 0.0,
        "lab_by_highs": 0.0,
        "lab_gm_shadows": 0.0,
        "lab_gm_mids": 0.0,
        "lab_gm_highs": 0.0,
        "lab_response": "none",
        "lab_response_amount": 1.0,
        "vibrance": 0.0,
        "mix_hue_red": 0.0,
        "mix_sat_red": 0.0,
        "mix_lum_red": 0.0,
        "mix_hue_orange": 0.0,
        "mix_sat_orange": 0.0,
        "mix_lum_orange": 0.0,
        "mix_hue_yellow": 0.0,
        "mix_sat_yellow": 0.0,
        "mix_lum_yellow": 0.0,
        "mix_hue_green": 0.0,
        "mix_sat_green": 0.0,
        "mix_lum_green": 0.0,
        "mix_hue_aqua": 0.0,
        "mix_sat_aqua": 0.0,
        "mix_lum_aqua": 0.0,
        "mix_hue_blue": 0.0,
        "mix_sat_blue": 0.0,
        "mix_lum_blue": 0.0,
        "mix_hue_purple": 0.0,
        "mix_sat_purple": 0.0,
        "mix_lum_purple": 0.0,
        "mix_hue_magenta": 0.0,
        "mix_sat_magenta": 0.0,
        "mix_lum_magenta": 0.0,
        "tone_hue_shadows": 0.0,
        "tone_amt_shadows": 0.0,
        "tone_hue_mids": 0.0,
        "tone_amt_mids": 0.0,
        "tone_hue_highs": 0.0,
        "tone_amt_highs": 0.0,
        "edge_holder": 0.0,
        "edge_bleed": 0.0,
        "edge_dodge": 0.0,
        "edge_reach": 0.08,
        "edge_mask": 0.0,
        "edge_feather": 0.5,
        "edge_mask_color": "black",
        "edge_mask_meter": True,
        "ec_tint": 0.0,
        "ec_warmth": 0.0,
        "ec_light": 0.0,
        "ec_size": 0.5,
        "ec_shape": 0.0,
        "hal_amount": 0.0,
        "hal_radius": 0.4,
        "hal_threshold": 0.7,
        "hal_warmth": 0.8,
        "carrier_width": 0.0,
        "carrier_rough": 0.25,
        "carrier_corner": 0.25,
        "carrier_flare": 0.5,
        "gs_amount": 0.0,
        "gs_size": 1.2,
        "gs_midtones": 0.5,
        "dif_iterations": 1.0,
        "dif_radius_center": 0.0,
        "dif_radius": 8.0,
        "dif_first": 0.0,
        "dif_second": 0.0,
        "dif_third": 0.0,
        "dif_fourth": 0.0,
        "dif_aniso_first": 0.0,
        "dif_aniso_second": 0.0,
        "dif_aniso_third": 0.0,
        "dif_aniso_fourth": 0.0,
        "dif_sharpness": 0.0,
        "dif_regularization": 0.0,
        "dif_variance_threshold": 0.0,
        "dif_threshold": 0.0,
        "teq_band0": 0.0,
        "teq_band1": 0.0,
        "teq_band2": 0.0,
        "teq_band3": 0.0,
        "teq_band4": 0.0,
        "teq_band5": 0.0,
        "teq_band6": 0.0,
        "teq_band7": 0.0,
        "teq_band8": 0.0,
        "teq_smoothing": 0.0,
        "teq_exposure_boost": 0.0,
        "teq_contrast_boost": 0.0,
        "teq_method": 4.0,
        "teq_details": 4.0,
        "teq_iterations": 1.0,
        "teq_blending": 5.0,
        "teq_feathering": 1.0,
        "teq_quantization": 0.0,
        "cbr_shadows_Y": 0.0,
        "cbr_shadows_C": 0.0,
        "cbr_shadows_H": 0.0,
        "cbr_midtones_Y": 0.0,
        "cbr_midtones_C": 0.0,
        "cbr_midtones_H": 0.0,
        "cbr_highlights_Y": 0.0,
        "cbr_highlights_C": 0.0,
        "cbr_highlights_H": 0.0,
        "cbr_global_Y": 0.0,
        "cbr_global_C": 0.0,
        "cbr_global_H": 0.0,
        "cbr_shadows_weight": 1.0,
        "cbr_white_fulcrum": 0.0,
        "cbr_highlights_weight": 1.0,
        "cbr_chroma_shadows": 0.0,
        "cbr_chroma_highlights": 0.0,
        "cbr_chroma_global": 0.0,
        "cbr_chroma_midtones": 0.0,
        "cbr_saturation_global": 0.0,
        "cbr_saturation_highlights": 0.0,
        "cbr_saturation_midtones": 0.0,
        "cbr_saturation_shadows": 0.0,
        "cbr_hue_angle": 0.0,
        "cbr_brilliance_global": 0.0,
        "cbr_brilliance_highlights": 0.0,
        "cbr_brilliance_midtones": 0.0,
        "cbr_brilliance_shadows": 0.0,
        "cbr_mask_grey_fulcrum": 0.1845,
        "cbr_vibrance": 0.0,
        "cbr_grey_fulcrum": 0.1845,
        "cbr_contrast": 0.0,
        "cbr_formula": 1.0,
        **ce_logic.DEFAULTS,
        **ap_logic.DEFAULTS,
        "vignette": 0.0,
        "vignette_size": 0.5,
        "border": 0.0,
        "border_color": "white",
        "metering": {"engine": "print"},
        "wm_film": "off",
        "wm_texture": "plastic",
        "wm_size": "medium",
        "wm_position": "bottom_right",
        "wm_info": False,
        "wm_camera": "",
        "wm_lens": "",
        "metadata": {},
    }


def saved_or_default_state(path: str, conn, preview) -> dict:
    """A photo's edit state as the editor would open it: the database row, else the sidecar, else a neutral start. preview is the picture a sidecar's crop is measured on."""
    saved = edit_store.load_edit_state(conn, path)
    if saved is None:
        sidecar = xmp.read_sidecar(path)
        if sidecar is not None:
            sidecar["crop_rect"] = xmp.crop_from_fractions(
                sidecar.pop("crop_fractions"), preview.shape[:2], sidecar["rotation_quarter_turns"]
            )
            saved = sidecar
    if saved is None:
        saved = default_edit_state(detect_process_mode(preview) != ProcessMode.E6)
    return saved


def _edits_for(path: str, conn, preview, state: dict | None = None) -> tuple:
    """-> (EditParams, flatfield) for a photo: its saved edits (or `state`, a virtual copy's), with the roll's camera/lens
    and measured film base laid in. preview is the picture the saved crop rectangle is measured on."""
    saved = state if state is not None else saved_or_default_state(path, conn, preview)
    roll = load_roll(path, conn)
    base = edit_store.effective_film_base(conn, path)
    extra: dict = {}
    marks = Marks.from_dict(saved.get("marks"))
    if marks.has_logo() or marks.has_text():   # only a photo with a watermark needs its variables ($(CAMERA), $(EXIF.YEAR)...): the roll is listed for its frame number
        extra["wm_vars"] = tuple(sorted(wm_variables.build(path, load_metadata(path, conn, None, saved), app_version=photoeditor.__version__, source_exif=read_exif_from_file(path)).items()))
    if saved.get("lens_corr"):   # a photo with lens corrections on needs its camera, lens, focal length and aperture, from its own EXIF
        extra["lens_shot"] = lens_logic.shot_from_exif(read_exif_from_file(path)).as_tuple()
    params = EditParams.from_dict(
        {**saved, "roll_camera": roll.camera.strip(), "roll_lens": roll.lens.strip(), "film_base": base, "source_raw": is_raw(path), "source_encoding": source_encoding(path), **extra}
    )
    flatfield = None
    row = edit_store.effective_flatfield(conn, path)
    if row is not None:
        flatfield = (gain_token(row["gain"]), row["gain"])
    return params, flatfield


def _curve_source(path: str, conn, full, params, flatfield):
    """For a photo saved with the curve-informed inversion: the positive made from its linear scan with the white reference used on screen, the edits
    applied as to a positive, and no flat-field (its gain acts on the negative). A photo using the standard method passes through untouched. If the curve
    method is saved but cannot be applied, this raises, so the export fails for that photo with the reason instead of silently using another method."""
    found = curve_engine.setup_for_photo(conn, path, curve_engine.data_dir_of(conn))
    if found is None:
        return full, params, flatfield
    setup, row = found
    if len(row["white"]) < 6:
        raise curve_engine.CurveEngineUnavailable("The curve-informed inversion was saved without its white reference and print black point (an earlier version saved the white alone). Open the photo once, then export again.")
    del full
    return curve_engine.full_positive(path, setup, row["white"]), dataclasses.replace(params, negative_inverted=False), None


def render_alternate(path: str, conn, kind: str, state: dict | None = None):
    """-> (16-bit picture, notes) for the flat, linear and density exports: the conversion alone, in the editor's framing and crop."""
    notes: list[str] = []
    if kind == "density":
        return _render_density(path, conn, notes, state), notes
    full = load_image_rgb(path)
    preview = make_preview_rgb(full)
    params, flatfield = _edits_for(path, conn, to_uint8(preview), state)
    scanned = full
    full, params, flatfield = _curve_source(path, conn, full, params, flatfield)
    positive = full is not scanned
    if full.dtype == np.uint8 and not positive:
        notes.append("The source is an 8-bit file, so this output has 8-bit precision.")
    if flatfield is not None and not positive:
        full = apply_flatfield(full, flatfield[1])  # at the scan's own depth, so a 16-bit scan stays 16-bit
    flat = alt_export.flat16(full, params, preview.shape[1], already_positive=positive)
    if kind == "linear":
        notes.append("Linear light assumes the conversion's output is sRGB-encoded." + (" The values are the reconstructed relative exposure." if positive else ""))
        return export_kinds.to_linear16(flat), notes
    return flat, notes


def _render_density(path: str, conn, notes: list[str], state: dict | None = None) -> np.ndarray:
    """Density above the film base at the original resolution, from the linear scan; the film base is the roll's sampled one or, failing that, an estimate."""
    scan = dens_processor.decode_linear(path)
    if scan is None:
        scan = from_display_referred(load_image_rgb(path, standard=True), app_settings.get("scan_transfer"))
        notes.append("The source is not a RAW file, so its encoding is assumed and the density is approximate.")
    folder = edit_store.folder_key(path)
    ref = edit_store.get_linear_ref(conn, folder, "base")
    if ref is not None:
        v_base = ref[0]
    else:
        h, w = scan.rgb.shape[:2]
        v_base = dens_base.estimate_base(scan.rgb[h // 8:h - h // 8:4, w // 8:w - w // 8:4], scan.info.floor()).v
        notes.append("No film base was sampled for this roll, so the density is measured from an estimated film base.")
    display = load_image_rgb(path)
    preview8 = to_uint8(make_preview_rgb(display))
    del display
    params, _ff = _edits_for(path, conn, preview8, state)
    return alt_export.density16(scan, v_base, params, preview8.shape[1])


def conversion_record(path: str, conn, dest: str, options, kind: str, notes: list[str], state: dict | None = None, version: str = "") -> dict:
    """What produced `dest`, from the database and the files (see features/export/record.py)."""
    data_dir = curve_engine.data_dir_of(conn)
    folder = edit_store.folder_key(path)
    inv = edit_store.get_inversion(conn, path)
    profile = None
    if inv and inv["engine"] == "curve":
        try:
            p = film_profile.ProfileStore(film_profile.profiles_dir(data_dir)).load(inv["profile_id"])
            profile = {"id": p.id, "name": p.name, "kind": p.kind, "film_stock": p.film_stock, "process": p.process,
                       "sha256": hashlib.sha256(json.dumps(p.to_dict(), sort_keys=True).encode("utf-8")).hexdigest()}
        except film_profile.ProfileError:
            profile = {"id": inv["profile_id"], "error": "the profile could not be read"}
    base = edit_store.get_linear_ref(conn, folder, "base")
    clear = edit_store.get_linear_ref(conn, folder, "clear")
    film_base = {"display_rgb": edit_store.effective_film_base(conn, path), "own_to_this_photo": edit_store.get_photo_film_base(conn, path) is not None, "linear": list(base[0]) if base else None, "clear_light_linear": list(clear[0]) if clear else None}
    scan = None
    if is_raw(path):
        try:
            import rawpy

            with rawpy.imread(path) as raw:
                scan = {"black_level_per_channel": list(raw.black_level_per_channel), "white_level": raw.white_level, "camera_white_level_per_channel": raw.camera_white_level_per_channel}
        except Exception:
            scan = None
    if version:
        notes = [*notes, f"This is the virtual copy '{version}' of the photo."]
    return build_record(photoeditor.__version__, path, dest, kind, options.to_dict(), state if state is not None else edit_store.load_edit_state(conn, path), inv, film_base, profile, scan, notes)


def _film_dust_for(renderer, params, path: str, full) -> None:
    """A photo with Film Dust on is given the engine's mask: from the cache when the photo was looked at in the editor, else by running the engine on it now (minutes for a big scan)."""
    from ..features.dustmodules import logic as dustmods
    from ..features.filmdust import logic as filmdust

    if dustmods.entry(params.dust_extra, "filmdust") is None or not filmdust.available():
        return

    def lookup(token, inverted, mono, polarity, sensitivity):
        found = filmdust.analysis_of(path, full, inverted, mono, polarity, sensitivity)
        return None if found is None else found.mask

    renderer.film_dust_lookup = lookup


def _ir_dust_for(renderer, params, path: str, full) -> None:
    """A photo with Infrared Dust on is given the mask of its own infrared channel (read from the file, so a photo that is not open is cleaned too)."""
    from ..features.dustmodules import logic as dustmods
    from ..features.irdust import logic as irdust

    if dustmods.entry(params.dust_extra, "irdust") is None:
        return
    plane = irdust.load_infrared(path)
    if plane is None:
        return
    grey = irdust.grey_of(full)
    seen: dict = {}

    def lookup(token, threshold, grow):
        if (threshold, grow) not in seen:
            seen[(threshold, grow)] = irdust.analyse(plane, grey, threshold, grow)[0].mask
        return seen[(threshold, grow)]

    renderer.ir_dust_lookup = lookup


def render_full_resolution(path: str, conn, state: dict | None = None, deep: bool = False) -> "tuple":
    """-> (pixels at the original resolution with the photo's saved edits (or the given virtual copy's) applied, EXIF bytes or None). With deep=True the
    pixels are 16-bit when the photo allows it (see Renderer.render)."""
    full = load_image_rgb(path)
    preview = make_preview_rgb(full)
    params, flatfield = _edits_for(path, conn, to_uint8(preview), state)
    full, params, flatfield = _curve_source(path, conn, full, params, flatfield)
    renderer = Renderer()
    if params.ai_dust:
        renderer.ai_prob_lookup = lambda token, inverted, mono: aidust.probability(path, full, inverted, mono)
    if params.metering.nor_roll_range:
        renderer.roll_range_lookup = lambda token: edit_store.get_roll_range(conn, edit_store.folder_key(path))
    _film_dust_for(renderer, params, path, full)
    _ir_dust_for(renderer, params, path, full)
    image, _pre, _stats, _overlay = renderer.render(
        full, params, path, preview.shape[1], live=None, want_stats=False, overlay=False, flatfield=flatfield, deep=deep
    )
    return image, (None if is_raw(path) else read_exif_bytes(path))


def render_edited_thumbnail(path: str, conn, max_dim: int = 800):
    """The photo with its saved edits applied, at most max_dim on the long side - for the contact sheet, which needs a small picture of
    every frame, not full resolution."""
    full = load_image_rgb(path)
    preview = make_preview_rgb(full)
    params, flatfield = _edits_for(path, conn, to_uint8(preview))
    scanned = full
    full, params, flatfield = _curve_source(path, conn, full, params, flatfield)
    if full is not scanned:
        preview = make_preview_rgb(full)
    small = make_preview_rgb(preview, max_dim)
    image, _pre, _stats, _overlay = Renderer().render(
        small, params, path, preview.shape[1], live=None, want_stats=False, overlay=False, flatfield=flatfield
    )
    return image


def render_slide(path: str, conn, max_dim: int, edited: bool = True):
    """A photo for the slideshow: with its saved edits applied (or, with edited=False, as the scan is), at most max_dim on the long side, as 8-bit RGB. Unlike
    render_edited_thumbnail it is not held to the 1600-pixel editing preview, so a slide can fill a big screen."""
    full = load_image_rgb(path)
    if not edited:
        return to_uint8(make_preview_rgb(full, max_dim))
    preview = make_preview_rgb(full)   # the picture a saved crop rectangle is measured on
    params, flatfield = _edits_for(path, conn, to_uint8(preview))
    scanned = full
    full, params, flatfield = _curve_source(path, conn, full, params, flatfield)
    if full is not scanned:
        preview = make_preview_rgb(full)
    small = make_preview_rgb(full, max_dim)
    renderer = Renderer()
    if params.ai_dust:
        renderer.ai_prob_lookup = lambda token, inverted, mono: aidust.probability(path, full, inverted, mono)
    if params.metering.nor_roll_range:
        renderer.roll_range_lookup = lambda token: edit_store.get_roll_range(conn, edit_store.folder_key(path))
    _film_dust_for(renderer, params, path, full)
    _ir_dust_for(renderer, params, path, full)
    image, _pre, _stats, _overlay = renderer.render(small, params, path, preview.shape[1], live=None, want_stats=False, overlay=False, flatfield=flatfield)
    return to_uint8(image)


def load_roll(path: str, conn) -> RollCard:
    return RollCard.from_dict(edit_store.get_folder_roll(conn, edit_store.folder_key(path)))


def load_metadata(path: str, conn, folder_cache: dict | None = None, state: dict | None = None) -> MetadataConfig:
    """What this photo's export carries: its own saved details (database row, else sidecar) with its folder's Roll Card laid over
    them, and its place on the roll (the folder's filmstrip order) as the frame number. folder_cache keeps one listing per folder
    across a batch."""
    saved = state if state is not None else edit_store.load_edit_state(conn, path)
    if saved is None:
        saved = xmp.read_sidecar(path)
    frame = metadata_store.from_dict(saved.get("metadata") if saved else None)
    roll = load_roll(path, conn)
    if roll.is_blank():
        return map_store.with_saved_place(conn, path, frame)
    folder = os.path.dirname(path)
    images = (folder_cache if folder_cache is not None else {}).get(folder)
    if images is None:
        images = list_images_in_folder(folder)
        if folder_cache is not None:
            folder_cache[folder] = images
    norm = os.path.normcase(os.path.abspath(path))
    index = next((i + 1 for i, p in enumerate(images) if os.path.normcase(os.path.abspath(p)) == norm), None)
    return map_store.with_saved_place(conn, path, compose(frame, roll, index, len(images)))


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def _version_suffix(options, label: str):
    """The options for exporting a virtual copy: its name is added to the file name, after any suffix the preset already adds."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", label).strip() or "copy"
    return dataclasses.replace(options, suffix=(options.suffix or export_kinds.SUFFIX.get(options.output_kind, "")) + "_" + safe)


def _units(path: str, conn, jobs: list) -> list:
    """What to render for one photo: [(label, state or None, jobs)]. The version being edited comes first with every job; each other version
    (only when a job asks for virtual copies) follows with just those jobs."""
    units = [("", None, list(jobs))]
    wanting = [(n, o) for n, o in jobs if o.include_versions]
    if wanting:
        for name, _created in edit_store.stored_versions(conn, path):
            state = edit_store.get_version_state(conn, path, name)
            if state is not None:
                units.append((name, state, [(f"{n} ({name})", _version_suffix(o, name)) for n, o in wanting]))
    return units


def export_photos(paths: list[str], jobs: list, db_path: str, progress=None, cancelled=None) -> dict:
    """Render and write every photo for every job (see ExportWorker). `progress(done, total, text)` and `cancelled()` are optional; returns the summary
    {"done": [paths written], "skipped": [...], "failed": [(path, reason)], "cancelled": bool}. A job with include_versions also writes the photo's virtual copies."""
    def report(*args):
        if progress is not None:
            progress(*args)

    summary = {"done": [], "skipped": [], "failed": [], "cancelled": False}
    conn = edit_store.connect(db_path)
    try:
        photos = len(paths)
        folder_cache: dict = {}
        plan = [(i, path, _units(path, conn, jobs)) for i, path in enumerate(paths)]
        sources = {_key(p) for p in paths}
        written: set[str] = set()
        total = sum(1 + len(u_jobs) for _i, _p, units in plan for _l, _s, u_jobs in units)
        done = 0
        for i, path, units in plan:
            if cancelled is not None and cancelled():
                summary["cancelled"] = True
                break
            for label, state, unit_jobs in units:
                try:
                    pixels = exif = None
                    if any(o.output_kind == "standard" for _n, o in unit_jobs):
                        pixels, exif = render_full_resolution(path, conn, state, any(deep_requested(o) for _n, o in unit_jobs))
                    alternates: dict = {}
                    metadata = load_metadata(path, conn, folder_cache, state)
                    done += 1
                    report(done, total, f"{os.path.basename(path)}{' (' + label + ')' if label else ''} ({i + 1} of {photos})")
                    for name, options in unit_jobs:
                        try:
                            kind = options.output_kind
                            notes: list[str] = []
                            if kind == "standard":
                                data = pixels
                                if deep_requested(options) and pixels.dtype != np.uint16:
                                    summary.setdefault("notes", []).append((path, "16-bit was asked for, but this photo has a step that works at 8 bits only switched on (sharpening, edge colour, vignette, border or watermark) or an 8-bit source, so it was saved as 8-bit"))
                            else:
                                if kind not in alternates:
                                    alternates[kind] = render_alternate(path, conn, kind, state)
                                data, notes = alternates[kind]
                            h, w = data.shape[:2]
                            dest = resolve_output_path(
                                path, i + 1, target_size(w, h, options), options, name, roll=metadata.capture_roll, frame=metadata.capture_frame
                            )
                            if dest is not None and (_key(dest) in sources or _key(dest) in written):
                                dest = unique_path(dest)
                            if dest is None:
                                summary["skipped"].append(path)
                            else:
                                if kind == "standard":
                                    save_image(data, dest, options, exif)
                                    try:
                                        embed_into_file(dest, metadata, path, options.copy_exif, int(options.dpi))
                                    except Exception as exc:
                                        summary["failed"].append((path, f"{name}: metadata not written ({type(exc).__name__}: {exc})"))
                                    embed_keywords(dest, edit_store.get_tags(conn, [path]).get(path, []))
                                else:
                                    out = export_kinds.resize16(data, target_size(w, h, options), options.resample)
                                    export_kinds.write_tiff16(out, dest, options.tiff_compression, int(options.dpi))
                                if options.write_record:
                                    write_record(dest, conversion_record(path, conn, dest, options, kind, notes, state, label))
                                written.add(_key(dest))
                                summary["done"].append(dest)
                        except Exception as exc:
                            summary["failed"].append((path, f"{name}: {type(exc).__name__}: {exc}"))
                        done += 1
                        report(done, total, f"{os.path.basename(path)}{' (' + label + ')' if label else ''} ({i + 1} of {photos})")
                except Exception as exc:
                    summary["failed"].append((path, f"{label + ': ' if label else ''}{type(exc).__name__}: {exc}"))
                    done += 1
    finally:
        conn.close()
    for failed_path, why in summary["failed"]:
        applog.logger().warning("Export failed for %s: %s", os.path.basename(failed_path), why)
    return summary


class ExportWorker(QThread):
    """jobs is a list of (preset name, ExportOptions): each photo is rendered once, then written once per job."""

    progress = pyqtSignal(int, int, str)
    finished_all = pyqtSignal(object)

    def __init__(self, paths: list[str], jobs: list, db_path: str):
        super().__init__()
        self._paths = list(paths)
        self._jobs = list(jobs)
        self._db_path = db_path
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        self.finished_all.emit(export_photos(self._paths, self._jobs, self._db_path, self.progress.emit, lambda: self._cancel))
