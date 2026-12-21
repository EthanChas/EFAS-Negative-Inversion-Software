"""The automatic hunt for the sharpest point (TetherSession.hunt_sharpest): from a lens that starts somewhere out of focus it sweeps, goes back to the top of the peak and fine-tunes,
on the newest film scans taken 1:1 (the grain is what it has to focus on) with a counted lens, sensor noise and backlash. Needs the scans (EFAS_FOCUS_SCANS (a folder) or EFAS_FOCUS_SCANS_ROOT (a Hotstack))."""
import os
import sys
import time

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from focus_helpers import Feeder, PhotoLens, film_scans  # noqa: E402
from photoeditor.features.tether import session as sm  # noqa: E402

_SCANS = film_scans(4)
needs_scans = pytest.mark.skipif(len(_SCANS) < 3, reason="needs the newest film scans (EFAS_FOCUS_SCANS, or EFAS_FOCUS_SCANS_ROOT)")


@needs_scans
@pytest.mark.parametrize("name,options,offset", [("starting soft, far side", {}, 60), ("starting soft, near side", {}, -60),
                                                 ("backlash and noise", {"backlash": 5, "noise": 3.0}, 45), ("starting right on it", {}, 0)])
def test_the_hunt_finds_the_sharpest_grain_from_wherever_the_lens_starts(name, options, offset):
    rng = np.random.default_rng(4)
    errors = []
    for _path, rgb in _SCANS[:3]:
        best = int(rng.integers(-30, 30))
        cam = PhotoLens(rgb, best=best, start=best + offset, seed=int(rng.integers(1e6)), **options)
        s = sm.TetherSession(cam, "x")
        s.set_view(positive=False)
        s.open()
        with Feeder(s):
            time.sleep(0.3)
            result = s.hunt_sharpest(settle_s=0.1)
        errors.append(abs(cam.pos - best))
        assert result.ok, (name, result.message)
    assert max(errors) <= 3, (name, errors)       # three positions of a lens that blurs 0.12 pixel for each is a blur of 0.36 pixel
