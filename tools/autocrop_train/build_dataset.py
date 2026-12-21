"""Build the autocrop training set from the crops Ethan already made in EFAS.

For every photo in the edit database with a saved crop: decode it (half size, camera white balance, as the app's preview is made), shrink it to LONG px on the long side, and map the four corners
of his crop back to the untouched scan with EFAS's own `map_display_to_raw` (it undoes the crop, flips, quarter turns, keystone, distortion and fine rotation). The label is that quadrilateral as
fractions of the scan's width and height. Nothing is written back to the app or the database (read-only).

Output (OUT): images/<n>.png (8-bit RGB), labels.json [{n, path, folder, quad: [[x,y]*4], frame_hw}], and overlays.jpg for a look.
"""
import json
import os
import sqlite3
import sys

import cv2
import numpy as np
import rawpy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from photoeditor.features.geometry.logic import map_display_to_raw  # noqa: E402

DB = os.path.expanduser("~/.EFAS/photo-edits.db")
OUT = os.environ.get("EFAS_AUTOCROP_DATA") or os.path.expanduser("~/autocrop-training-data")      # (private photos: keep this folder out of the repository)
LONG = 768
PREVIEW_LONG = 1600


def decode(path):
    """(rgb uint8 half size, (full_h, full_w) as the app would decode it)."""
    if path.lower().endswith((".cr2", ".cr3", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2")):
        with rawpy.imread(path) as raw:
            s = raw.sizes
            fh, fw = s.iheight, s.iwidth
            if s.flip in (5, 6):
                fh, fw = fw, fh
            rgb = raw.postprocess(use_camera_wb=True, no_auto_bright=True, half_size=True, output_bps=16)
        return (rgb / 257.0).astype(np.uint8), (fh, fw)
    data = cv2.imread(path, cv2.IMREAD_COLOR)
    if data is None:
        return None, None
    return data[:, :, ::-1].copy(), data.shape[:2]


def preview_hw(full_hw):
    h, w = full_hw
    if max(h, w) <= PREVIEW_LONG:
        return h, w
    k = PREVIEW_LONG / max(h, w)
    return max(1, round(h * k)), max(1, round(w * k))


def main():
    os.makedirs(os.path.join(OUT, "images"), exist_ok=True)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        "select path, crop_rect, rotation_quarter_turns, flip_h, flip_v, fine_rotation, distortion, keystone_v, keystone_h from edits "
        "where crop_rect is not null and crop_rect != 'null'").fetchall()
    labels, skipped = [], []
    for path, crop, quarter, fh_, fv_, fine, dist, kv, kh in rows:
        if not os.path.exists(path):
            skipped.append((path, "missing"))
            continue
        try:
            rect = tuple(int(v) for v in json.loads(crop))
            rgb, full_hw = decode(path)
            if rgb is None:
                skipped.append((path, "unreadable"))
                continue
            ph, pw = preview_hw(full_hw)
            frame = (pw, ph) if quarter % 2 else (ph, pw)        # (height, width) of the frame crop_rect is in
            quad = [map_display_to_raw(u, v, rect, frame, quarter, bool(fh_), bool(fv_), fine or 0.0, dist or 0.0, kv or 0.0, kh or 0.0) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
            h, w = rgb.shape[:2]
            k = LONG / max(h, w)
            small = cv2.resize(rgb, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA) if k < 1 else rgb
            n = len(labels)
            cv2.imwrite(os.path.join(OUT, "images", f"{n}.png"), small[:, :, ::-1])
            labels.append({"n": n, "path": path, "folder": os.path.dirname(path), "quad": [[float(x), float(y)] for x, y in quad], "hw": list(small.shape[:2]),
                           "fine": fine, "quarter": quarter, "flip": [bool(fh_), bool(fv_)]})
        except Exception as exc:                      # a photo that cannot be read is left out, and said so
            skipped.append((path, repr(exc)[:80]))
    json.dump(labels, open(os.path.join(OUT, "labels.json"), "w"), indent=1)
    print(f"{len(labels)} photos in the set, {len(skipped)} skipped")
    for item in skipped[:12]:
        print("  skipped", item)
    # a contact sheet of overlays to look at
    tiles = []
    for lab in labels[:: max(1, len(labels) // 24)][:24]:
        img = cv2.imread(os.path.join(OUT, "images", f"{lab['n']}.png"))
        h, w = img.shape[:2]
        q = np.array([[x * w, y * h] for x, y in lab["quad"]], np.int32)
        cv2.polylines(img, [q], True, (0, 255, 255), 3)
        tiles.append(cv2.resize(img, (256, 192)))
    while len(tiles) % 6:
        tiles.append(np.zeros((192, 256, 3), np.uint8))
    sheet = np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)])
    cv2.imwrite(os.path.join(OUT, "overlays.jpg"), sheet)


if __name__ == "__main__":
    main()
