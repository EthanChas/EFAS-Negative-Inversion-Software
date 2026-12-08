"""The stall recorder notices a window thread that stops beating, and names where it was stuck."""

import threading
import time

from photoeditor.features.support import stallwatch


def _busy_in_the_window_thread(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        sum(range(1000))


def test_a_stall_is_reported_with_where_the_window_thread_was():
    seen: list[str] = []
    watch = stallwatch.StallWatch(threshold=0.2, log=seen.append)
    watch.start()
    other = threading.Thread(target=lambda: time.sleep(1.6), name="render-worker", daemon=True)
    other.start()
    try:
        for _ in range(5):                         # beating normally: nothing is reported
            watch.beat()
            time.sleep(0.05)
        assert not seen
        _busy_in_the_window_thread(0.7)            # stuck for 0.7 s with no beat
        for _ in range(8):
            watch.beat()
            time.sleep(0.05)
    finally:
        watch.stop()
    assert len(seen) == 1, seen
    text = seen[0]
    assert "UI stalled for" in text and "_busy_in_the_window_thread" in text and "test_stallwatch.py" in text, text
    assert "render-worker" in text, text


def test_a_short_pause_is_not_reported():
    seen: list[str] = []
    watch = stallwatch.StallWatch(threshold=0.3, log=seen.append)
    watch.start()
    try:
        for _ in range(6):
            watch.beat()
            _busy_in_the_window_thread(0.1)
    finally:
        watch.stop()
    assert not seen, seen
