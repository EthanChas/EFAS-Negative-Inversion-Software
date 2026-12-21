# Stitching: one big negative scanned in sections

**File > Stitch Scans...** joins overlapping scans or photos of one negative that was too big for a single capture (a 120 or 4x5 frame, a panoramic strip) into one 16-bit picture. Open the result like any scan and convert it as usual. It is also a command: `python -m photoeditor stitch TILE1.tif TILE2.tif --out whole.tif`.

## How to shoot the tiles

- Neighbouring tiles should overlap by about **a fifth**, and the overlap needs some detail in it (a flat sky is not enough).
- Move the camera (or the film) **parallel** to the film plane, and keep the exposure, focus and white balance the same for every tile.
- The tiles can be given in **any order and any arrangement**: a row, a column or a grid. EFAS matches every tile to every other one by the picture's own detail.

## What it does

1. Finds points of detail in each tile (SIFT) and matches them between every pair of tiles, keeping only the points that agree on one shift and a small turn.
2. Joins the tiles along their best-matched links, as a tree from the first tile. A tile that cannot be reached is named in the message and nothing is made.
3. Evens the brightness between tiles in the overlaps (a gain per tile and colour, held close to 1) and blends with feathered edges.
4. Writes a 16-bit TIFF and a small record beside it (`.efas-stitch.json`: the tiles, where each went, the gains, every link's strength). A file without that record is never overwritten.

The summary says how many matching points the weakest join rests on, and warns about a weak join, a seam that does not fit exactly, or a tile that had to be changed more than 15% in brightness.

## What was checked, and the limits

- **Checked** on tiles cut from a synthetic texture and from a real 30 megapixel scan with known offsets and brightness changes: tiles landed within 0.1 px, the deliberate brightness differences were undone, and no seam showed. A 1.2 degree turn between tiles was found.
- **Not checked**: tiles shot with a real camera on a real copy stand; RAW tiles (they are read as finished pictures, sRGB-decoded, not as camera data); a lens that bends the picture, which makes a seam show a doubled edge (the summary warns when the fit is off by more than 1.5 px, so correct the lens first); tiles at different zoom (rejected when the scale differs more than 10%).
- Blending is a feathered average, not multi-band, so a seam through a strong brightness change that the gains cannot explain (a light leak, a reflection) can show.
- A tile turned by more than a few degrees leaves dark wedges at the picture's corners.
- At most 40 tiles, and a result over 600 megapixels is refused.
