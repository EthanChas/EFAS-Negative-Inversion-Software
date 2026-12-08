"""Saving a scan as a TIFF EFAS reads: 16-bit RGB, with the infrared channel as a fourth sample when the scanner gave one. numpy + tifffile, no Qt.

The file is an ordinary RGB TIFF with an extra sample, which is what the Infrared Dust module looks for (features/irdust), and it carries the scanner's name in the Make and Model tags, which
is how that module (and the Roll Card) can say which scanner a file came from. It is saved with lossless deflate compression: a 7200 dpi frame is hundreds of megabytes raw."""

import os

import numpy as np

from ..tether import naming
from .result import ScanResult
from ..safefile import replace_file, safe_unlink

SOFTWARE = "EFAS Negative Inversion Software (Scan tab)"


class WriteError(Exception):
    """A scan could not be saved; the sentence says why."""


def _plane(ir: np.ndarray, shape: tuple[int, int], dtype) -> np.ndarray:
    import cv2

    ir = np.asarray(ir)
    if ir.ndim == 3:
        ir = ir[..., 0]
    if ir.shape != shape:
        ir = cv2.resize(ir.astype(np.float32), (shape[1], shape[0]), interpolation=cv2.INTER_AREA)
    if np.issubdtype(ir.dtype, np.floating):
        ir = np.clip(ir, 0.0, 1.0 if ir.max() <= 1.0 else float(np.iinfo(dtype).max))
        ir = ir * float(np.iinfo(dtype).max) if ir.max() <= 1.0 else ir
    if dtype == np.uint8 and ir.dtype == np.uint16:
        ir = ir >> 8
    return np.clip(ir, 0, np.iinfo(dtype).max).astype(dtype)


def make_and_model(device_model: str) -> tuple[str, str]:
    """('Plustek', 'OpticFilm 8200i SE') from 'Plustek OpticFilm 8200i SE': the first word is the maker."""
    text = (device_model or "").strip()
    first, _space, rest = text.partition(" ")
    return (first, rest) if rest else ("", first)


def write_scan(result: ScanResult, folder: str, prefix: str, note: str = "") -> str:
    """Save a scan in `folder` as <prefix><number>.tif (the next number not used) and return the path. `note` goes into the file's description."""
    import tifffile

    rgb = np.asarray(result.rgb)
    if rgb.ndim != 3 or rgb.shape[2] < 3 or rgb.dtype not in (np.uint8, np.uint16):
        raise WriteError("The scanner gave a picture in a form that cannot be saved (it needs red, green and blue, 8 or 16 bits).")
    rgb = np.ascontiguousarray(rgb[..., :3])
    data = rgb
    ir_written = False
    if result.ir is not None:
        data = np.concatenate([rgb, _plane(result.ir, rgb.shape[:2], rgb.dtype)[..., None]], axis=2)
        ir_written = True
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise WriteError(f"The folder {folder} cannot be made ({exc}).") from exc
    prefix = naming.clean_prefix(prefix)
    path = naming.unique_path(folder, f"{prefix}{naming.next_frame(folder, prefix):0{naming.DIGITS}d}.tif")
    make, model = make_and_model(result.device_model)
    description = f"{result.dpi} dpi" + (", with the infrared channel" if ir_written else "") + (f"; {note}" if note else "")
    tags = []      # (the software, the description and the date are tifffile's own arguments below)
    if make:
        tags.append((271, "s", 0, make, True))
    if model:
        tags.append((272, "s", 0, model, True))
    tmp = path + ".part"
    try:
        tifffile.imwrite(tmp, data, photometric="rgb", extrasamples=["unspecified"] if ir_written else None, compression="zlib", software=SOFTWARE, description=description,
                         metadata=None, datetime=True, resolution=(result.dpi, result.dpi), resolutionunit="inch", extratags=tags)
        replace_file(tmp, path)
    except (OSError, ValueError) as exc:
        try:
            safe_unlink(tmp)
        except OSError:
            pass
        raise WriteError(f"The scan could not be saved ({exc}).") from exc
    return path
