"""Every rebindable key: what it does, where it is listed, and what it is set to out of the box - no Qt imports."""

from dataclasses import dataclass


@dataclass(frozen=True)
class KeyAction:
    id: str
    label: str
    category: str
    default: str
    kind: str = "key"


ACTIONS: tuple[KeyAction, ...] = (
    KeyAction("prev_photo", "Previous photo", "Culling a roll", "Left"),
    KeyAction("next_photo", "Next photo", "Culling a roll", "Right"),
    KeyAction("first_photo", "First photo of the roll", "Culling a roll", "Home"),
    KeyAction("last_photo", "Last photo of the roll", "Culling a roll", "End"),
    KeyAction("flag_keeper", "Mark keeper", "Culling a roll", "K"),
    KeyAction("flag_rejected", "Mark rejected", "Culling a roll", "R"),
    KeyAction("flag_clear", "Clear the flag", "Culling a roll", "U"),
    KeyAction("quick_tag", "Quick tag (type a few letters, Enter adds the best match)", "Culling a roll", "T"),
    KeyAction("rating_0", "No rating", "Culling a roll", "0"),
    KeyAction("rating_1", "1 star", "Culling a roll", "1"),
    KeyAction("rating_2", "2 stars", "Culling a roll", "2"),
    KeyAction("rating_3", "3 stars", "Culling a roll", "3"),
    KeyAction("rating_4", "4 stars", "Culling a roll", "4"),
    KeyAction("rating_5", "5 stars", "Culling a roll", "5"),
    KeyAction("fit_100", "Toggle fit to window / 100%", "Viewing", "Z"),
    KeyAction("split_view", "Before & after", "Viewing", "\\"),
    KeyAction("grain_focuser", "Grain focuser (a loupe that follows the cursor, with an acutance figure)", "Viewing", "Shift+L"),
    KeyAction("test_strip", "Test strip (exposure x contrast)", "Viewing", "Shift+T"),
    KeyAction("ring_around", "Ring-around (colour cast)", "Viewing", "Shift+F"),
    KeyAction("toggle_panels", "Hide / show the side panels", "Viewing", "Tab"),
    KeyAction("hq", "High quality (full resolution)", "Viewing", "Ctrl+H", "menu"),
    KeyAction("error_marks", "Show or hide error marks", "Viewing", "Alt+E", "menu"),
    KeyAction("peaking", "Focus peaking", "Viewing", "Ctrl+Shift+F", "menu"),
    KeyAction("find", "Find a control or action", "Viewing", "Ctrl+K", "menu"),
    KeyAction("tab_active", "Tool tab: Enabled modules", "Tool tabs", "Ctrl+1", "menu"),
    KeyAction("tab_negative", "Tool tab: Convert", "Tool tabs", "Ctrl+2", "menu"),
    KeyAction("tab_correction", "Tool tab: Frame & Clean", "Tool tabs", "Ctrl+3", "menu"),
    KeyAction("tab_exposure", "Tool tab: Tone", "Tool tabs", "Ctrl+4", "menu"),
    KeyAction("tab_color", "Tool tab: Color", "Tool tabs", "Ctrl+5", "menu"),
    KeyAction("tab_detail", "Tool tab: Detail", "Tool tabs", "Ctrl+6", "menu"),
    KeyAction("tab_watermark", "Tool tab: Finish", "Tool tabs", "Ctrl+7", "menu"),
    KeyAction("tab_metadata", "Tool tab: Roll Card", "Tool tabs", "Ctrl+8", "menu"),
    KeyAction("tab_plugins", "Tool tab: Plugins (when it is shown)", "Tool tabs", "Ctrl+9", "menu"),
    KeyAction("tab_scan", "Tool tab: Scan", "Tool tabs", "Ctrl+0", "menu"),
    KeyAction("tab_quick", "Tool tab: Favorites (your own modules)", "Tool tabs", "Ctrl+Shift+Q", "menu"),
    KeyAction("shortcuts_help", "Keyboard shortcuts", "Viewing", "?"),
    KeyAction("shortcuts_menu", "Keyboard shortcuts (menu key)", "Viewing", "F1", "menu"),
    KeyAction("workbench", "Workbench (the library grid)", "Views", "W"),
    KeyAction("editor", "Back to the editor", "Views", "D"),
    KeyAction("undo", "Undo", "Editing", "Ctrl+Z", "menu"),
    KeyAction("redo", "Redo", "Editing", "Ctrl+Y", "menu"),
    KeyAction("redo_alt", "Redo (second key)", "Editing", "Ctrl+Shift+Z", "menu"),
    KeyAction("rotate_left", "Rotate left", "Editing", "["),
    KeyAction("rotate_right", "Rotate right", "Editing", "]"),
    KeyAction("flip_h", "Flip horizontally", "Editing", "Shift+["),
    KeyAction("flip_v", "Flip vertically", "Editing", "Shift+]"),
    KeyAction("auto_crop", "Auto crop & straighten", "Editing", "Ctrl+Shift+A", "menu"),
    KeyAction("gradient_crop", "Gradient border crop & rotate", "Editing", "Ctrl+Shift+G", "menu"),
    KeyAction("reset_edits", "Reset all edits on this photo", "Editing", "Ctrl+Shift+R", "menu"),
    KeyAction("copy_settings", "Copy this photo's settings (darktable's Ctrl+C)", "Editing", "Ctrl+C", "menu"),
    KeyAction("copy_settings_alt", "Copy this photo's settings (second key)", "Editing", "Ctrl+Shift+C", "menu"),
    KeyAction("paste_settings", "Paste settings (darktable's Ctrl+V)", "Editing", "Ctrl+V", "menu"),
    KeyAction("paste_settings_alt", "Paste settings (second key)", "Editing", "Ctrl+Shift+V", "menu"),
    KeyAction("open_folder", "Open a folder", "Files", "Ctrl+Shift+O", "menu"),
    KeyAction("quick_export", "Quick export", "Files", "Ctrl+E", "menu"),
)
BY_ID = {a.id: a for a in ACTIONS}
DEFAULT_BINDINGS: dict[str, str] = {a.id: a.default for a in ACTIONS}
RATING_IDS = tuple(f"rating_{n}" for n in range(6))
FIXED_KEYS: tuple[tuple[str, str, str], ...] = (
    ("Viewing", "Middle click", "Zoom to 100% on the spot you click, and back to fit (drag with the middle button to move the picture)"),
    ("Viewing", "Esc", "Throw away what is half drawn, then put the current brush or tool down (the crop, a dropper, the mask tool...)"),
    ("Views", "Arrows", "Move through the grid"),
    ("Views", "Enter", "Open the photo in the editor"),
    ("Views", "Ctrl+wheel", "Thumbnail size"),
    ("Files", "Drag and drop", "Drop a folder or photos on the window"),
    ("Maps", "Ctrl+Z / Ctrl+Y", "Undo / redo a photo moved on the map (the Edit menu's keys)"),
    ("Maps", "Ctrl+F", "Show or hide the strip of photos under the map"),
    ("Maps", "Ctrl+S", "Filtered images: only the Workbench's list on the map"),
    ("Maps", "Shift+S", "Go through the ways a marker is drawn: thumbnails, count, none"),
    ("Maps", "Arrows, Ctrl+arrows", "Move the map 10, or 100, pixels"),
    ("Maps", "Shift+drag a marker", "Move the whole group of photos under it"),
    ("Maps", "Wheel", "Zoom the map; over a marker, the next photo of its group; inside a location, its size"),
)


def bindings(overrides: dict[str, str] | None) -> dict[str, str]:
    """The key sequence of every action: the saved override where there is one, the default otherwise."""
    out = dict(DEFAULT_BINDINGS)
    for key, seq in (overrides or {}).items():
        if key in BY_ID and isinstance(seq, str):
            out[key] = seq.strip()
    return out


def overrides_from(current: dict[str, str]) -> dict[str, str]:
    """Only what differs from the defaults - that is all that is saved, so a key added later still gets its default."""
    return {k: v for k, v in current.items() if k in BY_ID and v != DEFAULT_BINDINGS[k]}


def conflicts(current: dict[str, str]) -> dict[str, list[str]]:
    """{sequence: [action ids]} for every sequence two or more actions share (case-insensitive; unbound actions never clash)."""
    seen: dict[str, list[str]] = {}
    for action_id, seq in current.items():
        if seq:
            seen.setdefault(seq.casefold(), []).append(action_id)
    return {s: ids for s, ids in seen.items() if len(ids) > 1}


def menu_key_problem(action_id: str, seq: str) -> str:
    """Why `seq` cannot be this action's key, or "" when it can."""
    action = BY_ID[action_id]
    if action.kind != "menu" or not seq:
        return ""
    parts = [p.strip().casefold() for p in seq.replace("++", "+plus").split("+")]
    last = parts[-1]
    if any(m in parts[:-1] for m in ("ctrl", "alt", "meta")) or (last.startswith("f") and last[1:].isdigit()):
        return ""
    return "needs Ctrl or Alt (or an F key), because it works while typing too"
