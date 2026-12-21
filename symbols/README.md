# Symbols

Every symbol the editor draws itself, rendered by `tools/export_symbols.py` (run it again after changing an icon).
The PNGs in this folder are enlarged 8x for viewing; `native/` holds them at their real on-screen size.

| File | Drawn in | What it is | Native size |
|---|---|---|---|
| `photo.png` | `desktop/view/icons.py` | Title bar / window icon: a picture frame with a sun and a mountain | 14x14 |
| `tab_exposure_sun.png` | `desktop/view/icons.py` | WB Correction tab: a sun | 16x16 |
| `tab_negative.png` | `desktop/view/icons.py` | Negative tab: a light swatch with a dark inset, the inverted tones of a negative | 16x16 |
| `tab_correction.png` | `desktop/view/icons.py` | Correction tab: two slider tracks with knobs | 16x16 |
| `tab_watermark.png` | `desktop/view/icons.py` | Watermark tab: a film canister with a strip of film | 16x16 |
| `tab_metadata.png` | `desktop/view/icons.py` | Roll Card tab: a luggage tag | 16x16 |
| `eyedropper.png` | `desktop/view/icons.py` | Tone curve eyedropper button | 16x16 |
| `cursor_eyedropper.png` | `desktop/view/icons.py` | Mouse cursor while an eyedropper is armed | 28x28 |
| `button_min.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Minimise (title bar) | 16x14 |
| `button_max.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Maximise (title bar) | 16x14 |
| `button_close.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Close (title bar) | 16x14 |
| `button_help.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Help (every panel header) | 16x14 |
| `button_collapse_open.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Panel open (arrow down) | 16x14 |
| `button_collapse_closed.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Panel closed (arrow right) | 16x14 |
| `button_add.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Add (library folders) | 16x14 |
| `button_menu.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Presets menu (module headers) | 16x14 |
| `button_refresh.png` | `desktop/view/bevel_widgets.py (CaptionButton)` | Reset / refresh | 16x14 |
| `rating_star.png` | `desktop/view/thumbnail_delegate.py` | Star rating drawn on thumbnails | 48x48 |
| `loading_film.png` | `desktop/view/loading_overlay.py` | Loading screen: film running from one roll to another | 440x200 |

`canisters/` holds the film-canister images used by the Watermark tab (Fomapan 200, Ilford Delta 400, Kodak Gold 200, each in plastic, aluminium and scuffed finishes).

## PNG icons the program loads (not drawn)
Rule (Coding Standard, "EFAS icons"): every icon is a PNG in this folder, loaded with `panel_icons.file_icon`. Each has a dark glyph (`bar-x.png`, light themes) and a light one (`bar-x-light.png`, dark themes), 48x48 on a 24-unit grid. Made by `tools/make_bar_icons.py`; the program only reads the files. The packaged build copies this folder (`datas` in both `.spec` files).

| File | Where | What it is |
|---|---|---|
| `bar-reset.png` | the bar under the picture | Reset zoom: four corners round a square (fit the picture to the window) |
| `bar-peaking.png` | the same | Peaking: a mountain with a marked sharp spot |
| `bar-zones.png` | the same | Zones: a strip of black, middle grey and light |
| `bar-hq.png` | the same | HQ: the letters in a frame |
| `bar-split.png` | the same | Before & After: a framed picture with a divider, the Before half shaded |
| `mask-show.png` | the header of every module that has a Mask box | Show the mask: a framed picture with a round mask and its feathered edge (darktable's mask toggle; shown while the module's mask is on) |

The older icons in `src/photoeditor/assets/icon` (Lucide `.svg` files, recoloured by the theme) and the ones drawn in `icons.py` / `bevel_widgets.py` are not converted yet: the rule applies to every icon, so they are open items.
