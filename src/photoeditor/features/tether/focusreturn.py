"""Going back to the sharpest point the lens passed. No Qt, no camera.

A lens driven over EDSDK has no position to read: it only takes "a step nearer / farther" in three sizes. So the position is counted, as the net number of steps of each size sent since the
session began (`LensTrack`), and every sharpness reading is filed under the count it was taken at. The sharpest point recorded is the count with the best average reading; going back is the
steps of each size that undo the difference. Counting is not exact (a lens has backlash, may stop at its end, may be turned by hand), so after the replay a short search in fine steps
finishes the job: five readings either side of where the lens is, a parabola through them, and a move to its top (`parabola_top`). The search is what makes the answer exact; the count only
puts the lens close enough for it to work.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SIZES = (1, 2, 3)            # the lens drive's step sizes, finest first
LAG_S = 0.15                 # a live picture shows the lens as it was this long ago: a reading is filed under the count from then
MIN_SAMPLES = 2              # a count seen once may only be a noise spike, so counts with at least this many readings are preferred
FLAT = 0.04                  # readings that differ by less than this share of the best across a search window say nothing: the window is widened


@dataclass
class FocusReturn:
    ok: bool
    message: str
    share: float = 0.0       # the reading now, as a share of the best recorded one


class LensTrack:
    """The net number of steps of each size sent to the lens (far is positive), and the readings taken at each count since the records were last cleared."""

    def __init__(self):
        self.position = {s: 0 for s in SIZES}
        self._trail: list[tuple[float, tuple]] = [(float("-inf"), (0, 0, 0))]      # (time, count) after each move, to look a reading's count up by time
        self._records: dict[tuple, list] = {}            # count -> [sum of readings, number of readings]

    def _key(self, position=None) -> tuple:
        position = self.position if position is None else position
        return tuple(position[s] for s in SIZES)

    def moved(self, direction: str, size: int, steps: int, now: float) -> None:
        self.position[size] += (steps if direction == "far" else -steps)
        self._trail.append((now, self._key()))
        del self._trail[:-64]      # (the oldest one kept is then the count from before the oldest move kept: close enough for a reading that is a fraction of a second old)

    def count_at(self, when: float) -> tuple:
        """The count the lens had at time `when`: the one after the last move made at or before it."""
        found = self._trail[0][1]
        for t, key in self._trail:
            if t > when:
                break
            found = key
        return found

    def note(self, value: float, now: float) -> None:
        entry = self._records.setdefault(self.count_at(now - LAG_S), [0.0, 0])
        entry[0] += float(value)
        entry[1] += 1

    def clear_records(self) -> None:
        self._records.clear()

    def sharpest(self):
        """(the count with the best average reading, that average, how many readings it has) - or None when nothing has been read."""
        if not self._records:
            return None
        trusted = {k: v for k, v in self._records.items() if v[1] >= MIN_SAMPLES} or self._records
        key = max(trusted, key=lambda k: trusted[k][0] / trusted[k][1])
        total, n = trusted[key]
        return key, total / n, n

    def difference_to(self, key: tuple) -> dict:
        """The steps of each size (far positive) that take the lens from where it is to the count `key`."""
        return {s: key[i] - self.position[s] for i, s in enumerate(SIZES)}


def parabola_top(offsets, values):
    """Where a parabola through (offset, reading) points has its top, or None when the points do not curve downward (no peak among them)."""
    c = np.polyfit(np.asarray(offsets, float), np.asarray(values, float), 2)
    if c[0] >= 0:
        return None
    return float(-c[1] / (2 * c[0]))
