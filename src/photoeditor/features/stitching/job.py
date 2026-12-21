"""Running a stitch from files: read each tile, join them, save the joined picture as a 16-bit TIFF beside a small record of how it was made, and describe the result in plain words."""
import json
import os

import numpy as np

from . import logic

SIDECAR_SUFFIX = ".efas-stitch.json"
SIDECAR_FORMAT = "efas-stitch"


def sidecar_path(tiff_path: str) -> str:
    return tiff_path + SIDECAR_SUFFIX


def is_stitched_scan(path: str) -> bool:
    return os.path.isfile(sidecar_path(path))


def suggested_output(first_path: str) -> str:
    stem = os.path.splitext(os.path.basename(first_path))[0]
    return os.path.join(os.path.dirname(first_path), f"{stem}_stitched.tif")


def _read(path: str) -> np.ndarray:
    from ..open_image.processor import load_image_rgb

    try:
        return load_image_rgb(path, standard=True)      # (a RAW file is decoded as a finished picture: tiles are joined as pictures, not as camera data)
    except Exception as exc:
        raise logic.StitchError(f"{os.path.basename(path)} could not be read ({type(exc).__name__}: {exc}).") from exc


def save(image: np.ndarray, out_path: str) -> None:
    import cv2

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    tmp = out_path + ".part.tif"
    try:
        if not cv2.imwrite(tmp, np.ascontiguousarray(image[..., ::-1]), [cv2.IMWRITE_TIFF_COMPRESSION, 5]):
            raise OSError("the stitched TIFF could not be written")
        os.replace(tmp, out_path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def run(paths: list[str], out_path: str, even_exposure: bool = True, progress=None) -> dict:
    """Join the tiles in `paths` into `out_path`. Returns {'path', 'sidecar', 'result', 'summary'}; raises logic.StitchError with a plain message when they cannot be joined."""
    if len(paths) < 2:
        raise logic.StitchError("Give at least two tiles to join.")
    if len(paths) > logic.MAX_TILES:
        raise logic.StitchError(f"At most {logic.MAX_TILES} tiles can be joined at once.")
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        raise logic.StitchError(f"{os.path.basename(missing[0])} was not found.")
    if os.path.normcase(os.path.abspath(out_path)) in {os.path.normcase(os.path.abspath(p)) for p in paths}:
        raise logic.StitchError("The stitched picture cannot overwrite one of the tiles.")
    tiles = []
    for i, p in enumerate(paths):
        if progress:
            progress(i, len(paths) + 2, f"Reading {os.path.basename(p)}")
        tiles.append(_read(p))
    result = logic.stitch(tiles, [os.path.basename(p) for p in paths], even_exposure=even_exposure,
                          progress=(lambda i, n, text: progress(len(paths), len(paths) + 2, text)) if progress else None)
    if progress:
        progress(len(paths) + 1, len(paths) + 2, "Saving")
    save(result.image, out_path)
    record = {
        "format": SIDECAR_FORMAT, "version": 1, "shape": [int(result.image.shape[0]), int(result.image.shape[1])], "sources": [os.path.basename(p) for p in paths],
        "matrices": [[[float(v) for v in row] for row in m] for m in result.matrices], "gains": [[float(v) for v in g] for g in result.gains],
        "links": [{"a": l.a, "b": l.b, "inliers": l.inliers, "rms": l.rms, "used": l.used} for l in result.links], "warnings": list(result.warnings),
    }
    side = sidecar_path(out_path)
    with open(side, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return {"path": out_path, "sidecar": side, "result": result, "summary": logic.summarise(result)}
