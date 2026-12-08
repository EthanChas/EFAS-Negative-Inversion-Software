"""Finds out why the window sometimes lags or freezes: a watcher thread notices when the window thread has not run its heartbeat for a while, takes a look at where the window thread is (and what the
other threads are doing) every 100 ms while it is stuck, and writes one line to the log when it gets going again.

It records only function names, file names and line numbers of the program's own code, never photo contents, edit values or folders. A stall under THRESHOLD_S is not worth a line.
"""

import os
import sys
import threading
import time
import traceback
from collections import Counter

from . import applog

THRESHOLD_S = 0.35        # shorter than this is just a slow frame
SAMPLE_S = 0.1
BEAT_MS = 100             # how often the window thread has to call beat()
MAX_LINES_PER_RUN = 60    # a runaway stall cannot fill the log


def _frames(frame, depth: int = 6) -> list[str]:
    """The innermost few frames, innermost first, as 'file.py:123 function' (the library frames Python or Qt put underneath are cut at the program's own code)."""
    out: list[str] = []
    while frame is not None and len(out) < depth:
        code = frame.f_code
        out.append(f"{os.path.basename(code.co_filename)}:{frame.f_lineno} {code.co_name}")
        frame = frame.f_back
    return out


def _own_line(frame) -> str:
    """The innermost frame that is in the program's own code (what called into numpy / cv2 / Qt), else the innermost frame."""
    first = ""
    while frame is not None:
        code = frame.f_code
        text = f"{os.path.basename(code.co_filename)}:{frame.f_lineno} {code.co_name}"
        first = first or text
        if "photoeditor" in code.co_filename.replace("\\", "/"):
            return text
        frame = frame.f_back
    return first


_IDLE_FILES = ("threading.py", "queue.py", "thread.py", "selectors.py")       # a thread whose innermost frame is in one of these is waiting for work, not doing any


def _is_idle(frame) -> bool:
    return os.path.basename(frame.f_code.co_filename) in _IDLE_FILES


class StallWatch:
    """beat() is called by a timer on the window thread; run it in a thread of its own with start()."""

    def __init__(self, main_ident: int | None = None, threshold: float = THRESHOLD_S, log=None):
        self.main_ident = main_ident or threading.get_ident()
        self.threshold = threshold
        self._log = log or applog.logger().warning
        self._last = time.monotonic()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.reports: list[str] = []           # (what was written, for tests)

    def beat(self) -> None:
        self._last = time.monotonic()

    def start(self) -> None:
        self._last = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="stallwatch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(1.0)

    def _run(self) -> None:
        lines_left = MAX_LINES_PER_RUN
        while not self._stop.wait(SAMPLE_S / 2):
            if time.monotonic() - self._last < self.threshold:
                continue
            began = self._last
            spots: Counter = Counter()
            deepest: dict[str, list[str]] = {}
            others: Counter = Counter()
            while not self._stop.is_set():
                frames = sys._current_frames()
                main = frames.get(self.main_ident)
                if main is not None:
                    spot = _own_line(main)
                    spots[spot] += 1
                    deepest.setdefault(spot, _frames(main))
                for t in threading.enumerate():
                    f = frames.get(t.ident)
                    if f is not None and t.ident not in (self.main_ident, threading.get_ident()) and not _is_idle(f):
                        others[f"{t.name}: {_own_line(f)}"] += 1
                time.sleep(SAMPLE_S)
                if self._last > began:
                    break
            duration = time.monotonic() - began
            if lines_left <= 0 or not spots:
                continue
            lines_left -= 1
            top = spots.most_common(3)
            where = "; ".join(f"{s} ({n * SAMPLE_S:.1f} s)" for s, n in top)
            stack = " <- ".join(deepest[top[0][0]])
            busy = "; ".join(f"{s}" for s, _n in others.most_common(3)) or "none"
            text = f"UI stalled for {duration:.2f} s. Window thread was in: {where}. Stack: {stack}. Other threads: {busy}"
            self.reports.append(text)
            try:
                self._log(text)
            except Exception:
                traceback.print_exc()
