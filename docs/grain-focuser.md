# Grain focuser

A loupe that follows the cursor over the editor's picture and shows the picture's own pixels, with a number for how sharp that part is. It is NegPy's *grain focuser* (Shift+L there too), ported: the drawing and the acutance figure are in `features/loupe/logic.py` (no Qt) and `desktop/view/image_view.py` (`_paint_loupe`).

## Using it

* **Shift+L**, or **Edit > Grain Focuser**, turns it on and off; **Esc** puts it away. It is not remembered: it is off when EFAS starts.
* A round glass, 400 pixels across (200 px radius, as in NegPy 0.71; it was 256 in 0.56), sits on the cursor. While only the preview picture is there it shows **2 screen pixels per picture pixel, with no smoothing**, so running out of resolution looks like running out of resolution (a smoothed loupe would invent grain that is not in the scan). At the usual fit-to-window zoom the window shows less than one screen pixel per picture pixel, so the glass always magnifies; zoomed in past 200% it shows less than the window does.
* Under the glass: `acutance 12.3 · preview res`. **Acutance** is the root-mean-square of the Laplacian of the glass's luma, times 100: a smooth gradient reads about 0, a hard edge or fine grain reads high. It is *not* a standard deviation, which reads high on a gradient, the opposite of sharp. It depends on the resolution of the picture it is read on, so compare one part of a frame with another (centre against corner, one side of a negative holder against the other), not one frame with another.
* **The full-size picture is made for you.** As in NegPy, turning the glass on starts a background render of the photo at its full size with your current edit (after 400 ms, with its own renderer, so the picture on screen and the HQ button are not touched). Until it is ready the glass magnifies the preview and the badge says **rendering export…**; then the glass is **1:1 on the monitor's own dots** and the badge says **export 6000 × 4000 px**. Every edit drops that render and a new one is made when you stop. With **HQ on** the picture on screen is already the full one, so no second render is made. **preview res** shows only when no full-size render is on its way (for example if it failed). Code: `AppController.set_loupe_wanted`, `loupe_view`, `_dispatch_loupe_view` (a second `RenderThread` with its own `Renderer`); test `tests/test_loupe_export_render.py`.

The glass is part of what is drawn over the picture: it is not in exports, and it is hidden while the Crop tool is open and in the test strip and ring-around proofs.

Code: `features/loupe/logic.py`, `desktop/view/image_view.py`, `tests/test_grain_focuser.py`.

## What NegPy 0.71 changed (2026-12-04, from its GitHub)
NegPy 0.71.1 (2026-11-26) draws a 200 px radius glass (0.56: 128), samples its separately rendered full-size export picture 1:1 on device pixels while that render is ready (badge "export W × H px"; otherwise the canvas at 2x with "rendering export…" or "preview res"), makes the badge fit its text and moves the densitometer chip clear of the glass. EFAS now does the same with its own full-size render (`loupe_view`); until 2026-12-04 it only went full resolution when HQ was on, which is why NegPy's loupe looked newer. Not ported: the chip offset (it is for NegPy's own cursor reading chip) and the monitor-profile conversion of the patch.
