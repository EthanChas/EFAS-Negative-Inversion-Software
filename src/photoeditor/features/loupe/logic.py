"""The grain focuser (a port of NegPy's): a round loupe that follows the cursor and shows the picture's own pixels, magnified without smoothing, with an acutance figure so sharpness is a
number you can compare from one part of the frame to another. No Qt in here."""
import cv2
import numpy as np

RADIUS = 200.0                  # the glass, in screen pixels (NegPy 0.71: 200; it was 128 in 0.56)
MAGNIFICATION = 2.0             # screen pixels per picture pixel inside the glass while only the preview picture is there: at the usual fit-to-window zoom the window already shows most of a screen pixel per picture pixel, so a literal 1:1 barely magnifies
BADGE_HEIGHT = 22.0
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def magnification(full_resolution: bool, device_ratio: float = 1.0) -> float:
    """Screen pixels per picture pixel inside the glass. On the photo's full resolution (HQ) it is NegPy's 1:1 on the device's own pixels (so one picture pixel is one dot of the
    monitor); on the ~1600 px preview it is `MAGNIFICATION`, because the preview is already shown at close to one dot per picture pixel."""
    return 1.0 / max(device_ratio, 1.0) if full_resolution else MAGNIFICATION


def window_side(mag: float = MAGNIFICATION) -> float:
    """How many picture pixels the glass shows across."""
    return 2.0 * RADIUS / mag


def source_window(width: int, height: int, cx: float, cy: float, side: float | None = None) -> tuple[int, int, int, int]:
    """(x, y, w, h) of the part of the picture the glass shows: a square `side` wide centred on (cx, cy) and shifted - not cut - to stay inside the picture, so it is always the same size
    (smaller only when the picture is). The numbers are whole pixels."""
    side = window_side() if side is None else side
    side = int(round(max(1.0, min(side, float(width), float(height)))))
    x = int(round(min(max(cx - side / 2.0, 0.0), max(width - side, 0))))
    y = int(round(min(max(cy - side / 2.0, 0.0), max(height - side, 0))))
    return x, y, side, side


def acutance(patch) -> float:
    """The edge energy of an (h, w, 3) display-encoded patch: the RMS of the Laplacian of its luma, times 100. A Laplacian, not a standard deviation: the deviation reads high on a smooth
    gradient, which is the opposite of sharp. It depends on the resolution of the picture it is read on, so compare regions of one picture, not one picture with another."""
    patch = np.asarray(patch)
    if patch.ndim != 3 or patch.shape[-1] < 3 or min(patch.shape[:2]) < 3:
        return 0.0
    scale = 255.0 if patch.dtype == np.uint8 else 65535.0 if patch.dtype == np.uint16 else 1.0
    luma = (np.ascontiguousarray(patch[..., :3], dtype=np.float32) / np.float32(scale)) @ LUMA
    return float(np.sqrt(np.mean(cv2.Laplacian(np.ascontiguousarray(luma), cv2.CV_32F) ** 2)) * 100.0)


def figure_text(value: float, full_resolution: bool, size: tuple[int, int] | None = None, pending: bool = False) -> str:
    """The badge, as NegPy 0.71's: the figure and which picture it was read on. The full-size picture is named by its pixel size ("export W x H px"); until that picture has been
    rendered the glass magnifies the preview and says "rendering export..."; "preview res" is for when no full-size picture is on its way."""
    if full_resolution:
        return f"acutance {value:.1f} · export" + (f" {size[0]} × {size[1]} px" if size else "")
    return f"acutance {value:.1f} · " + ("rendering export…" if pending else "preview res")
