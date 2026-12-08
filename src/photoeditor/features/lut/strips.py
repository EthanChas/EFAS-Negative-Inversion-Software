"""Splits an image into horizontal strips processed on a shared thread pool -
numpy ufuncs and Pillow filters release the GIL, so strips genuinely run in
parallel on multiple cores. No Qt/UI imports."""

import os
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np

_WORKERS = max(1, min(8, (os.cpu_count() or 2)))
_POOL = ThreadPoolExecutor(max_workers=_WORKERS, thread_name_prefix="strips")
_MIN_ROWS_PER_STRIP = 128

# A render that nobody is waiting for (the HQ pre-warm) works on a pool of its own with two threads. On the shared pool its strips queue up in front of the ones the window is waiting for, and the window
# freezes until they are done (measured: 1.8 s on a 24 MP scan); with every core busy it would also slow the window's own numpy work.
BACKGROUND_WORKERS = 2
_local = threading.local()
_BELOW_NORMAL, _NORMAL = -1, 0          # Windows thread priorities (SetThreadPriority)


def _os_priority(level: int) -> None:
    """Sets the calling thread's priority with Windows (a background pass then gives way to the window thread when every core is busy). Does nothing elsewhere."""
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), level)
        except Exception:
            pass


def lower_priority() -> None:
    """For the `initializer` of a pool made for background work: its threads start below normal priority."""
    _os_priority(_BELOW_NORMAL)


_BG_POOL = ThreadPoolExecutor(max_workers=BACKGROUND_WORKERS, thread_name_prefix="strips-bg", initializer=lower_priority)


def set_background(on: bool) -> None:
    """Marks the calling thread as doing background work: its strip passes (and the bands of the other threaded passes) use BACKGROUND_WORKERS threads of lower priority, and the thread itself
    runs below normal priority until this is switched off again."""
    _local.background = bool(on)
    _os_priority(_BELOW_NORMAL if on else _NORMAL)


def pool_initializer():
    """The `initializer` for a pool a pass makes for one call: lowers its threads' priority when the calling thread is in background mode, else nothing."""
    return lower_priority if is_background() else None


def is_background() -> bool:
    return bool(getattr(_local, "background", False))


def pool() -> ThreadPoolExecutor:
    return _BG_POOL if is_background() else _POOL


def workers() -> int:
    """How many threads a pass may use on the calling thread."""
    return min(_WORKERS, BACKGROUND_WORKERS) if is_background() else _WORKERS


def run_strips(fn, pixels: np.ndarray, overlap: int = 0) -> np.ndarray:
    """fn(strip) -> a same-shaped array of the picture's own depth (uint8 or uint16)."""
    h = pixels.shape[0]
    n = min(workers(), h // _MIN_ROWS_PER_STRIP)
    if n <= 1:
        return fn(pixels)

    bounds = np.linspace(0, h, n + 1).astype(int)
    out = np.empty(pixels.shape, dtype=pixels.dtype)

    def work(i: int) -> None:
        y0, y1 = int(bounds[i]), int(bounds[i + 1])
        r0, r1 = max(0, y0 - overlap), min(h, y1 + overlap)
        res = fn(pixels[r0:r1])
        out[y0:y1] = res[y0 - r0 : (y0 - r0) + (y1 - y0)]

    list(pool().map(work, range(n)))
    return out
