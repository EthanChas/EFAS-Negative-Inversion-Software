"""One tethering session: a camera, what to see of it, where its pictures go and how they are named. No Qt.

The window asks this for the next live picture (made from the camera's newest frame, once per frame) and tells it what to do: drive the lens, take a picture, change the view.
It also keeps the sharpness readings: the latest, the best seen so far (to find the sharpest spot by going past it and coming back) and a short history."""

import threading
import time
from collections import deque
from dataclasses import replace

import numpy as np

from . import exposure as ex
from . import focusreturn, liveview, naming
from .backend import CameraBackend, TetherError

# how a press of each coarseness drives the lens: (the size of one step, 1 finest to 3 coarsest, and how many steps are sent). One step can be smaller than the picture's own
# noise, so a move you can see takes several; the counts suit a macro lens on a copy stand and are a starting point for others.
FOCUS_MOVES = {"fine": (1, 1), "medium": (2, 5), "coarse": (3, 15)}
HUNT_LADDER = ((2, 2), (2, 5))   # the steps the automatic hunt sweeps with (size, count): small first, because the grain meter has a narrow peak that a big step jumps over; the larger only on a flat stretch (the biggest size is not used: it can run the lens into its end stop, which spoils the count)
HISTORY = 240
CAMERAS = (("practice", "Practice camera (no camera needed)"), ("canon", "Canon camera (Canon's EDSDK, over USB)"))


def make_backend(kind: str, sdk_folder: str = "") -> CameraBackend:
    """The backend for a kind in CAMERAS. The Canon one needs the folder of Canon's own EDSDK, which EFAS does not include."""
    if kind == "canon":
        from .edsdk_camera import EdsdkCamera

        return EdsdkCamera(sdk_folder)
    from .practice_camera import PracticeCamera

    return PracticeCamera()


class TetherSession:
    def __init__(self, backend: CameraBackend, folder: str, prefix: str = naming.DEFAULT_PREFIX, settle_s: float = 1.5):
        self.backend = backend
        self.folder = folder
        self.prefix = naming.clean_prefix(prefix)
        self.settle_s = max(0.0, float(settle_s))
        self.pipeline = liveview.Pipeline()
        self._view = liveview.View()
        self._lock = threading.Lock()
        self.history: deque = deque(maxlen=HISTORY)
        self.best = 0.0
        self.latest = 0.0
        self.readings = 0                     # how many sharpness readings there have been: a job waiting for fresh ones counts them
        self.lens = focusreturn.LensTrack()   # where the lens is, as steps counted, and the readings taken at each place
        self.opened = False

    # ------------------------------------------------------------ the camera
    def open(self) -> None:
        self.backend.open()
        self.opened = True

    def close(self) -> None:
        self.opened = False
        self.backend.close()

    # ------------------------------------------------------------ what to see
    @property
    def view(self) -> liveview.View:
        with self._lock:
            return self._view

    def set_view(self, **changes) -> liveview.View:
        """Change what is shown (positive, peaking, peaking_sensitivity, base_rgb, region). A new region starts the best-sharpness reading over."""
        with self._lock:
            old = self._view
            self._view = replace(old, **changes)
            if self._view.region != old.region:
                self.best, self.latest = 0.0, 0.0
                self.history.clear()
                self.lens.clear_records()
            return self._view

    def step(self, last_seq: int):
        """(the number of the newest frame, its picture) - or (last_seq, None) when there is nothing new since `last_seq`."""
        seq, jpeg = self.backend.live_frame()
        if jpeg is None or seq == last_seq:
            return last_seq, None
        frame = self.pipeline.process(jpeg, self.view)
        if frame is None:
            return seq, None
        self.note_sharpness(frame.sharpness)
        return seq, frame

    def note_sharpness(self, value: float) -> None:
        self.latest = value
        self.best = max(self.best, value)
        self.history.append(value)
        self.lens.note(value, time.monotonic())
        self.readings += 1

    def reset_best(self) -> None:
        self.best = self.latest
        self.history.clear()
        self.lens.clear_records()

    # ------------------------------------------------------------ doing things
    def focus(self, direction: str, coarseness: str = "medium") -> None:
        if coarseness not in FOCUS_MOVES:
            raise ValueError(f"coarseness is one of {', '.join(FOCUS_MOVES)}, not {coarseness!r}")
        size, steps = FOCUS_MOVES[coarseness]
        self._drive(direction, size, steps)

    def _drive(self, direction: str, size: int, steps: int) -> None:
        """Drive the lens and count the steps that were taken (a step that failed is not counted: the backend raises before it returns)."""
        self.backend.focus(direction, size, steps)
        self.lens.moved(direction, size, steps, time.monotonic())

    def set_zoom(self, level: int, center: tuple[float, float] | None = None) -> str:
        """Zoom the camera's own live picture (1, 5 or 10 times) on `center` (fractions of the picture); what was the best sharpness so far is of a different picture now, so it starts over.
        Returns a sentence about how the camera did it when there is one worth showing (a body that cannot do 10x itself), else ''."""
        if center is None:
            note = self.backend.set_zoom(int(level))
        else:
            note = self.backend.set_zoom(int(level), center)
        self.reset_best()
        return note or ""

    # ------------------------------------------------------------ exposure
    def exposure(self) -> ex.ExposureState | None:
        return self.backend.exposure()

    def set_exposure(self, key: str, code: int) -> None:
        self.backend.set_exposure(key, int(code))
        self.reset_best()       # the readings scale with the light (a stop less is about half the reading), so the best of before no longer means anything

    def _level_after(self, after_seq: int, settle_s: float, timeout_s: float = 4.0) -> tuple[int, float | None]:
        """(the number of the newest frame, its metered level) once the camera has shown a few new pictures after a change (a live picture lags the setting by a few frames)."""
        start = time.monotonic()
        seq = after_seq
        while time.monotonic() - start < timeout_s:
            seq, jpeg = self.backend.live_frame()
            if jpeg is not None and seq >= after_seq + 3 and time.monotonic() - start >= settle_s:
                rgb = liveview.decode(jpeg)
                if rgb is not None:
                    return seq, ex.metered_level(rgb)
            time.sleep(0.01)
        return seq, None

    def auto_exposure(self, settle_s: float = 0.3, say=None) -> ex.AutoResult:
        """Set the shutter speed so the film's brightest colour sits just short of clipping (see features/tether/exposure.py). It reads the live picture, moves the shutter by the number of
        stops that picture is off by, and reads again, up to six times. `say(text)` is told how it is going. Never raises for a picture that cannot be improved: it says why in the result."""
        state = self.backend.exposure()
        if state is None or "tv" not in state.values:
            return ex.AutoResult(False, "This camera does not report its exposure to the computer.")
        if not state.can_set("tv"):
            return ex.AutoResult(False, f"The camera is in {state.mode} mode, which sets the shutter speed itself. Turn its mode dial to M (manual), or to Tv, and try again.")
        seq, level = self._level_after(-3, 0.0)
        for round_no in range(1, ex.MAX_ROUNDS + 1):
            if level is None:
                return ex.AutoResult(False, "No live picture to measure: check the camera is showing one.", round_no - 1)
            stops = ex.stops_to_target(level)
            code = state.values["tv"]
            if abs(stops) < ex.TOLERANCE_STOPS and level < ex.CLIP_VALUE:
                return ex.AutoResult(True, f"Exposure is right: {ex.label('tv', code)} at ISO {ex.label('iso', state.values.get('iso', 0))}, {ex.label('av', state.values.get('av', 0))}.", round_no - 1)
            new = ex.next_shutter(code, stops, state.choices["tv"])
            if new is None and not ex.at_limit(code, stops, state.choices["tv"]) and level < ex.CLIP_VALUE:
                return ex.AutoResult(True, f"As close as the shutter's steps allow: {ex.label('tv', code)} at ISO {ex.label('iso', state.values.get('iso', 0))}, {ex.label('av', state.values.get('av', 0))}.", round_no - 1)
            if new is None:
                where = "slowest" if stops > 0 else "fastest"
                other = "a higher ISO or a wider aperture" if stops > 0 else "a lower ISO or a smaller aperture"
                return ex.AutoResult(False, f"The shutter is at its {where} ({ex.label('tv', code)}) and the picture is still {'dark' if stops > 0 else 'too bright'}: try {other}.", round_no - 1)
            if say is not None:
                say(f"Round {round_no}: {ex.label('tv', code)} to {ex.label('tv', new)} ({stops:+.1f} stops wanted)")
            self.backend.set_exposure("tv", new)
            self.reset_best()
            state = self.backend.exposure() or state
            seq, level = self._level_after(seq, settle_s)
        return ex.AutoResult(False, "It got close but did not settle: the picture may be changing (the light, or the film moving). Try again.", ex.MAX_ROUNDS)

    # ------------------------------------------------------------ back to the sharpest point
    def _fresh(self, count: int = 4, settle_s: float = 0.35, timeout_s: float = 4.0) -> float | None:
        """The average of `count` new sharpness readings, taken once the picture has had `settle_s` to catch up with the lens (a live picture lags the lens); None when none come."""
        time.sleep(settle_s)
        end = time.monotonic() + timeout_s
        seen, got = self.readings, []
        while time.monotonic() < end and len(got) < count:
            if self.readings > seen + len(got):
                got.append(self.latest)
            time.sleep(0.004)
        return float(np.mean(got)) if got else None

    def _drive_by(self, steps: dict) -> None:
        """Drive the lens by `steps` of each size (far positive), the biggest size first, in short runs (one request to the camera can only be so long)."""
        for size in sorted(steps, reverse=True):
            n = int(steps[size])
            while n:
                run = min(abs(n), 20)
                self._drive("far" if n > 0 else "near", size, run)
                n -= run if n > 0 else -run

    def go_to_sharpest(self, say=None, settle_s: float = 0.35) -> focusreturn.FocusReturn:
        """Drive the lens back to the sharpest point the readings have found since they were last cleared (Reset Best, a new region, a new zoom or exposure clear them): the steps that undo the
        difference in the count, then a search in fine steps round that place (see features/tether/focusreturn.py) that finds the top of the peak whatever the count missed by.
        `say(text)` is told how it is going. Never raises for a lens that cannot get there: the result says what happened."""
        say = say or (lambda _t: None)
        found = self.lens.sharpest()
        if found is None:
            return focusreturn.FocusReturn(False, "Nothing has been recorded yet. Drive the lens through the sharp spot first (go past it and back), then press this.")
        target, best, _n = found
        if best <= 1e-9:
            return focusreturn.FocusReturn(False, "The readings so far were all zero (nothing in the measured square to focus on), so there is no sharp point to go back to. Click the picture on a detailed spot and sweep again.")
        difference = self.lens.difference_to(target)
        if any(difference.values()):
            say("Going back to the sharpest point...")
            self._drive_by(difference)
        say("Fine-tuning...")
        at = 0                      # the fine-step offset from where the replay left the lens
        centre, stride = 0, 2
        top = None

        def goto(offset: int) -> None:
            nonlocal at
            offset = int(round(offset))
            if offset != at:
                self._drive_by({1: offset - at})
                at = offset

        def approach(offset: int) -> None:
            """Arrive at `offset` going the same way every time (farther): a lens has slack when it reverses, and a spot reached from the other side is a few steps off from the same spot reached from
            this one. The readings are all taken going farther, so the lens is put where they say it should be by the same route."""
            margin = max(2 * stride, 8)
            goto(offset - margin)
            goto(offset)

        converged = False
        narrowing = False           # a peak has been found at a wide stride and the window is being closed in on it
        for _round in range(20):
            offsets = [centre + k * stride for k in (-2, -1, 0, 1, 2)]
            values = []
            for number, o in enumerate(offsets):
                approach(o) if number == 0 else goto(o)
                reading = self._fresh(3, settle_s)
                if reading is None:
                    return focusreturn.FocusReturn(False, "No live picture came while fine-tuning: check the camera is still showing one.")
                values.append(reading)
            peak = max(values)
            if peak <= 1e-9 or (peak - min(values)) / peak < focusreturn.FLAT:
                if narrowing:
                    top, converged = centre, True   # flat at the fine stride, with the peak found just before: this is the top
                    break
                if stride >= 64:
                    break           # flat even at a wide stride: this part of the range has nothing to tell
                stride *= 2         # the window is inside the noise: a wider one
                continue
            i = int(np.argmax(values))
            if i in (0, len(values) - 1):
                centre = offsets[i]  # the top is outside the window: move the window there and look again, with bigger strides while it keeps climbing
                stride = min(stride * 2, 32)
                narrowing = False
                continue
            vertex = focusreturn.parabola_top(offsets, values)
            top = offsets[i] if vertex is None else min(max(vertex, offsets[1]), offsets[-2])
            if stride > 2:
                centre, stride, narrowing = int(round(top)), max(2, stride // 2), True   # a peak seen at a wide stride is only roughly placed: close in on it before saying it is found
                continue
            converged = True
            break
        if top is None:
            top = centre
        approach(top)
        final = self._fresh(6, settle_s)
        if final is None:
            return focusreturn.FocusReturn(False, "No live picture came to check the result.")
        share = final / best
        if not converged and not (peak <= 1e-9 or (peak - min(values)) / max(peak, 1e-9) < focusreturn.FLAT):
            return focusreturn.FocusReturn(False, f"Stopped before it found the top of the peak (the reading was still rising, now {share * 100:.0f}% of the best recorded): press this again to carry on. "
                                                  "The lens may have been turned by hand.", share)
        if share >= 0.9:
            return focusreturn.FocusReturn(True, f"At the sharpest point: {min(share, 1.0) * 100:.0f}% of the best reading recorded.", share)
        return focusreturn.FocusReturn(False, f"Only {share * 100:.0f}% of the best reading recorded. The lens may have been turned by hand, or the film, light or exposure changed since: "
                                              "drive through the sharp spot again and press this once more.", share)

    def hunt_sharpest(self, say=None, settle_s: float = 0.35, max_moves: int = 24) -> focusreturn.FocusReturn:
        """Find the sharpest point on its own, from wherever the lens is: drive the lens one way in small steps while the reading climbs, stop once it has fallen well past the best (to
        under 60% of it), and if the first way never beat where it began, do the same the other way. Every reading is filed under the lens count as it goes, so the sweep has a peak in it,
        and then `go_to_sharpest` drives back to the top and fine-tunes to it. A flat reading (nothing to focus on, or a long way out) is met with bigger steps. `say(text)` is told how it is
        going. Never raises for a lens that cannot get there: the result says what happened."""
        say = say or (lambda _t: None)
        self.reset_best()
        start = self._fresh(3, settle_s)
        if start is None:
            return focusreturn.FocusReturn(False, "No live picture came: check the camera is showing one.")
        level = 0
        passed = False
        best = start
        everything = [start]
        home = self.lens._key()                 # the lens count where the hunt began: the way back is the exact steps that undo the difference, whatever step sizes were used
        for phase, direction in enumerate(("far", "near")):
            say("Hunting for the sharpest point..." if phase == 0 else "Trying the other way...")
            moved = 0
            readings = [start]
            for _ in range(max_moves):
                self._drive(direction, *HUNT_LADDER[level])
                moved += 1
                reading = self._fresh(2, settle_s)
                if reading is None:
                    return focusreturn.FocusReturn(False, "No live picture came while hunting: check the camera is still showing one.")
                readings.append(reading)
                everything.append(reading)
                best = max(best, reading)
                if best > 1e-9 and reading < 0.6 * best and (best > 1.05 * start or phase == 1 or moved >= 2):
                    passed = True
                    break
                top = max(readings)
                flat = len(readings) >= 4 and top > 1e-9 and (top - min(readings)) / top < focusreturn.FLAT
                plateau = float(np.median(readings[:4]))
                if flat and level < len(HUNT_LADDER) - 1:
                    level += 1                  # nothing to tell at this step size: bigger steps
                    readings = readings[-1:]
                elif flat and len(readings) >= 6:
                    break                       # still nothing at the biggest steps: this way has no picture to focus on
                elif level and reading > 1.15 * plateau:
                    level = 0                   # the reading is climbing: small steps again, so the narrow peak is not jumped over
                if moved >= 3 and best <= 1.05 * start and phase == 0 and reading < 0.85 * start:
                    break                       # this way only gets worse: the top is the other way (or here)
            if passed and best > 1.05 * start:
                break                           # the first way had a peak in it: that is enough
            if phase == 0:
                self._drive_by(self.lens.difference_to(home))     # back to where it began before the other way
                level = 0
                passed = False
        if best <= 1e-9:
            return focusreturn.FocusReturn(False, "The readings were all zero (nothing in the measured square to focus on). Click the picture on a detailed spot and try again.")
        if best < 1.25 * float(np.median(everything)):
            return focusreturn.FocusReturn(False, "It did not find a clear sharp point: no reading stood out from the rest. Click the picture on a detailed spot (grain at 10x zoom), check the film is lit and in view, focus roughly by hand so the lens starts nearer, and try again.")
        say("Going to the sharpest point...")
        return self.go_to_sharpest(say=say, settle_s=settle_s)

    def next_frame_number(self) -> int:
        return naming.next_frame(self.folder, self.prefix)

    def capture(self) -> list[str]:
        """Take a picture and save what the camera makes into the folder as prefix + frame number; a RAW and its JPEG share the number."""
        if not self.folder:
            raise TetherError("Choose a folder to save the pictures in.")
        frame = self.next_frame_number()
        prefix = self.prefix
        return self.backend.shoot(self.folder, lambda camera_name: naming.file_name(prefix, frame, camera_name), self.settle_s)
