from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QComboBox, QLabel, QProgressBar, QPushButton, QWidget

from ...features.dustguard.logic import DEFAULT_SIZE, DEFAULT_THRESHOLD, SIZE_RANGE, THRESHOLD_RANGE
from ...features.filmdust.logic import DEFAULT_SENSITIVITY, POLARITIES, POLARITY_NAMES, SENSITIVITY_RANGE
from ...features.irdust.logic import DEFAULT_GROW as IR_DEFAULT_GROW
from ...features.irdust.logic import DEFAULT_THRESHOLD as IR_DEFAULT_THRESHOLD
from ...features.irdust.logic import GROW_RANGE as IR_GROW_RANGE
from ...features.irdust.logic import THRESHOLD_RANGE as IR_THRESHOLD_RANGE
from ...theme.tokens import THEME
from .collapsible_panel import CollapsiblePanel
from .slider_row import SliderRow

_GUARD_DEBOUNCE_MS = 350
_FILM_DEBOUNCE_MS = 1000      # (a new setting is a new analysis of the whole photo: wait until the hand has stopped)


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


class DustGuardPanel(CollapsiblePanel):
    """Dust Guard: dust and hairs found as Auto Dust Removal finds them, each judged before it is repaired (features/dustguard/logic.py). A long line, or one that goes on past its ends, is
    left alone: it is a wire, a railing or a scratch, not dust. Use it in place of Auto Dust Removal, not with it."""

    changed = pyqtSignal(bool, float, int, bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(
            "Dust Guard",
            help_text=(
                "Finds dust specks and hairs like Auto Dust Removal does, but looks at each mark before repairing it. A speck is repaired. A hair is repaired when it is short and ends. "
                "A mark that is long, or that runs on past its own ends the way a line in the picture does (a power line, a railing, a cable, a spider's web), is left alone and "
                "counted below, so it is not erased from your photo. Marks too big to be dust are left alone too. The repair is the same as the other dust tools' (the nearest clean "
                "grain is borrowed). Threshold: lower marks fainter things; higher is more cautious. Size: how big a speck can be. Turn on Show Detections in Dust & Scratches to see "
                "what is repaired. Use it instead of Auto Dust Removal, not together with it. A scratch along the whole film is still for the Scratch tool."
            ),
            collapsible=True,
            start_expanded=False,
            parent=parent,
        )
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._enable = QPushButton("Dust Guard")
        self._enable.setCheckable(True)
        self._enable.toggled.connect(self._emit_now)
        body.addWidget(self._enable)
        self._threshold = SliderRow("Threshold", min_value=THRESHOLD_RANGE[0], max_value=THRESHOLD_RANGE[1], reset_value=DEFAULT_THRESHOLD)
        self._threshold.set_value(DEFAULT_THRESHOLD)
        self._threshold.setToolTip("How plainly a mark must stand out before it is a candidate. Lower finds fainter marks; higher is more cautious.")
        self._threshold.value_changed.connect(self._on_slider)
        body.addWidget(self._threshold)
        self._size = SliderRow("Size", min_value=SIZE_RANGE[0], max_value=SIZE_RANGE[1], reset_value=DEFAULT_SIZE, decimals=0, step=1.0)
        self._size.set_value(DEFAULT_SIZE)
        self._size.setToolTip("About how big the specks to look for are, in pixels of a 1600 pixel wide picture.")
        self._size.value_changed.connect(self._on_slider)
        body.addWidget(self._size)
        self._lines = QCheckBox("Leave long lines alone")
        self._lines.setChecked(True)
        self._lines.setToolTip("A mark that is long beside the picture, or that goes on past its ends, is a line in the picture (or a scratch) and is not repaired. Turn it off to repair "
                               "those like hairs.")
        self._lines.toggled.connect(self._emit_now)
        body.addWidget(self._lines)
        self._status = QLabel("")
        self._status.setProperty("role", "hint")
        self._status.setWordWrap(True)
        body.addWidget(self._status)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(_GUARD_DEBOUNCE_MS)
        self._settle.timeout.connect(self._emit_now)
        self.set_info({"state": "off"})

    def values(self) -> tuple[bool, float, int, bool]:
        return self._enable.isChecked(), self._threshold.value(), int(round(self._size.value())), self._lines.isChecked()

    def set_values(self, on: bool, threshold: float, size: int, lines: bool) -> None:
        """Show these settings without emitting anything - a new photo, or a history step."""
        self._settle.stop()
        widgets = (self._enable, self._threshold, self._size, self._lines)
        for w in widgets:
            w.blockSignals(True)
        self._enable.setChecked(on)
        self._threshold.set_value(threshold)
        self._size.set_value(float(size))
        self._lines.setChecked(lines)
        for w in widgets:
            w.blockSignals(False)

    def reset(self) -> None:
        self.set_values(False, DEFAULT_THRESHOLD, DEFAULT_SIZE, True)
        self.set_info({"state": "off"})

    def _on_slider(self, _value: float) -> None:
        self._settle.start()

    def _emit_now(self, *_args) -> None:
        self._settle.stop()
        self.changed.emit(*self.values())

    def set_info(self, info: dict) -> None:
        """What the controller reports: state "off", "waiting" or "ready", and for "ready" what was repaired and what was left alone."""
        state = info.get("state", "off")
        if state == "off":
            self._status.setText("Off. Switch it on to repair dust and short hairs and leave lines in the picture alone.")
        elif state == "waiting":
            self._status.setText("Looking at the photo...")
        else:
            repaired, left = info.get("repaired") or {}, info.get("left") or {}
            fixed = ", ".join(_plural(n, kind, kind + "s") for kind, n in sorted(repaired.items())) or "nothing"
            kept = ", ".join(f"{n} left alone: {why}" for why, n in sorted(left.items()))
            self._status.setText(f"Repaired {fixed}." + (f" {kept}." if kept else ""))


class FilmDustPanel(CollapsiblePanel):
    """Film Dust: the dust finder of magholmes/film-dust (MIT), run as it is (features/filmdust/logic.py). It decides mark by mark what is dust, a hair or a fibre and what is the picture,
    with rules and small networks trained on film scans; EFAS repairs what it finds. The photo is looked at once - minutes for a big scan, in the background - and the result is kept."""

    changed = pyqtSignal(bool, str, float)
    cancel_requested = pyqtSignal()
    install_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(
            "Film Dust",
            help_text=(
                "The dust finder of film dust by Magnus Holmes (an open-source Photoshop plugin, MIT licence), run unchanged. It finds white specks on a scanned negative (or black on a "
                "slide), hairs and fibres, and soft out-of-focus dust, and leaves highlights, catchlights and the picture's own detail alone. The photo is looked at once, at full "
                "size, in the background (about 6 seconds a megapixel: a few minutes for a big scan) and the result is remembered; EFAS then repairs what it found with the repair of "
                "the other dust tools. Which dust: let it find out, or say white (a negative) or black (a slide). Sensitivity: higher finds more and leaves less to doubt. A small "
                "scan (under about 40 megapixels) gets the careful pass, which only takes marks that are clearly dust. Turn on Show Detections in Dust & Scratches to see what is repaired."
            ),
            collapsible=True,
            start_expanded=False,
            parent=parent,
        )
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._enable = QPushButton("Film Dust")
        self._enable.setCheckable(True)
        self._enable.toggled.connect(self._emit_now)
        body.addWidget(self._enable)
        self._polarity = QComboBox()
        for key in POLARITIES:
            self._polarity.addItem(POLARITY_NAMES[key], key)
        self._polarity.setToolTip("Which dust to look for: white specks (on a negative) or black (on a slide). Find out lets the engine decide from the photo.")
        self._polarity.currentIndexChanged.connect(self._emit_now)
        body.addWidget(self._polarity)
        self._sensitivity = SliderRow("Sensitivity", min_value=SENSITIVITY_RANGE[0], max_value=SENSITIVITY_RANGE[1], reset_value=DEFAULT_SENSITIVITY)
        self._sensitivity.set_value(DEFAULT_SENSITIVITY)
        self._sensitivity.setToolTip("Higher finds fainter and smaller marks; lower takes only the plain ones. Changing it looks at the photo again.")
        self._sensitivity.value_changed.connect(self._on_slider)
        body.addWidget(self._sensitivity)
        self._status = QLabel("")
        self._status.setProperty("role", "hint")
        self._status.setWordWrap(True)
        body.addWidget(self._status)
        self._progress = QProgressBar()
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(8)
        self._progress.setRange(0, 1000)
        self._progress.hide()
        body.addWidget(self._progress)
        self._cancel = QPushButton("Cancel Analysis")
        self._cancel.clicked.connect(self.cancel_requested)
        self._cancel.hide()
        body.addWidget(self._cancel)
        self._install = QPushButton("Install the Engine...")
        self._install.setToolTip("Downloads the mini-racer package (an embedded JavaScript engine, 15 to 21 MB) from pypi.org into EFAS's own folder. You are told what and from where first.")
        self._install.clicked.connect(self.install_requested)
        self._install.hide()
        body.addWidget(self._install)
        credit = QLabel("Engine: film dust by Magnus Holmes (MIT licence)")
        credit.setProperty("role", "hint")
        credit.setWordWrap(True)
        body.addWidget(credit)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(_FILM_DEBOUNCE_MS)
        self._settle.timeout.connect(self._emit_now)
        self.set_info({"state": "off"})

    def values(self) -> tuple[bool, str, float]:
        return self._enable.isChecked(), self._polarity.currentData() or "auto", float(self._sensitivity.value())

    def set_values(self, on: bool, polarity: str, sensitivity: float) -> None:
        """Show these settings without emitting anything - a new photo, or a history step."""
        self._settle.stop()
        widgets = (self._enable, self._polarity, self._sensitivity)
        for w in widgets:
            w.blockSignals(True)
        self._enable.setChecked(on)
        self._polarity.setCurrentIndex(max(0, self._polarity.findData(polarity)))
        self._sensitivity.set_value(sensitivity)
        for w in widgets:
            w.blockSignals(False)

    def reset(self) -> None:
        self.set_values(False, "auto", DEFAULT_SENSITIVITY)
        self.set_info({"state": "off"})

    def _on_slider(self, _value: float) -> None:
        self._settle.start()

    def _emit_now(self, *_args) -> None:
        self._settle.stop()
        self.changed.emit(*self.values())

    def set_info(self, info: dict) -> None:
        """What the controller reports: state "off", "missing", "error", "waiting", "running" or "ready"."""
        state = info.get("state", "off")
        running = state in ("running", "installing")
        self._progress.setVisible(running)
        self._cancel.setVisible(running)
        self._cancel.setText("Cancel Install" if state == "installing" else "Cancel Analysis")
        self._install.setVisible(state == "missing")
        if running:
            self._progress.setValue(int(max(0.0, min(1.0, float(info.get("fraction", 0.0)))) * 1000))
        usable = state not in ("missing", "installing")
        for w in (self._enable, self._polarity, self._sensitivity):
            w.setEnabled(usable)
        ready = ""
        if state == "ready":
            found = {"bright": "white", "dark": "black"}
            kinds = " and ".join(found.get(p, p) for p in info.get("polarity") or [])
            ready = f"Ready: {_plural(int(info.get('healed', 0)), 'mark', 'marks')} repaired" + (f" ({kinds} dust)" if kinds else "") + f", {int(info.get('left_alone', 0))} looked at and left alone."
            if info.get("small_scan"):
                ready += f" This is a small scan ({float(info['small_scan']):.0f} MP): only the plainest dust is taken."
            if info.get("note"):
                ready += f" Looked at {info['note']}."
        self._status.setText({
            "off": "Off. Switch it on to find dust, hairs and fibres with the film dust engine.",
            "missing": "The engine needs the mini-racer package (an embedded JavaScript engine, 15 to 21 MB), which is not installed on this computer."
                       + (f" The last try failed: {info['install_error']}" if info.get("install_error") else " Install it below: you are told what is downloaded, and from where, first."),
            "installing": f"Installing the engine: {info.get('words') or 'starting'}",
            "error": f"The analysis failed: {info.get('error', '')}",
            "waiting": "Waiting for the analysis...",
            "running": f"Looking at the photo: {info.get('words') or 'starting'}",
            "ready": ready,
        }.get(state, ""))


class IrDustPanel(CollapsiblePanel):
    """Infrared Dust: a film scanner's infrared channel as a dust and scratch mask (features/irdust/logic.py), repaired like the other dust modules. For an RGB + infrared TIFF from a scanner with
    an infrared lamp (the Plustek OpticFilm 8200i among them). Black-and-white silver film shows its picture in infrared, so there the channel is left alone."""

    changed = pyqtSignal(bool, float, int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(
            "Infrared Dust",
            help_text=(
                "Film scanners with an infrared lamp save a fourth channel beside red, green and blue. The dyes of colour film are clear to infrared, so the picture is not in it, but dust, hairs "
                "and scratches block it: they show as dark marks on a plain field. This marks what is dark in that channel and repairs under it with the same repair as the other dust tools, "
                "like Digital ICE or iSRD. It needs an RGB + infrared TIFF (SilverFast and VueScan save one as '64-bit' or 'RGBI'; turn the infrared channel on in the scanner software when "
                "you scan). Threshold: how much darker than its surroundings a mark must be: lower finds fainter marks, higher is more cautious. Grow: how many pixels each mark is widened "
                "by so its edge is repaired too. A black-and-white film made of silver is dark to infrared where its picture is, so the channel is the picture and not the dust: it is then not used. "
                "A film holder's edge and sprocket holes are wide and are left as they are."
            ),
            collapsible=True,
            start_expanded=False,
            parent=parent,
        )
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._enable = QPushButton("Infrared Dust")
        self._enable.setCheckable(True)
        self._enable.toggled.connect(self._emit_now)
        body.addWidget(self._enable)
        self._threshold = SliderRow("Threshold", min_value=IR_THRESHOLD_RANGE[0], max_value=IR_THRESHOLD_RANGE[1], reset_value=IR_DEFAULT_THRESHOLD)
        self._threshold.set_value(IR_DEFAULT_THRESHOLD)
        self._threshold.setToolTip("How much darker than its surroundings (in the infrared) a mark must be. Lower finds fainter marks; higher is more cautious.")
        self._threshold.value_changed.connect(self._on_slider)
        body.addWidget(self._threshold)
        self._grow = SliderRow("Grow", min_value=IR_GROW_RANGE[0], max_value=IR_GROW_RANGE[1], reset_value=IR_DEFAULT_GROW, decimals=0, step=1.0)
        self._grow.set_value(IR_DEFAULT_GROW)
        self._grow.setToolTip("Pixels each marked spot is widened by, so the repair covers its edge.")
        self._grow.value_changed.connect(self._on_slider)
        body.addWidget(self._grow)
        self._status = QLabel("")
        self._status.setProperty("role", "hint")
        self._status.setWordWrap(True)
        body.addWidget(self._status)
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(_GUARD_DEBOUNCE_MS)
        self._settle.timeout.connect(self._emit_now)
        self.set_info({"state": "off"})

    def values(self) -> tuple[bool, float, int]:
        return self._enable.isChecked(), self._threshold.value(), int(round(self._grow.value()))

    def set_values(self, on: bool, threshold: float, grow: int) -> None:
        """Show these settings without emitting anything - a new photo, or a history step."""
        self._settle.stop()
        widgets = (self._enable, self._threshold, self._grow)
        for w in widgets:
            w.blockSignals(True)
        self._enable.setChecked(on)
        self._threshold.set_value(threshold)
        self._grow.set_value(float(grow))
        for w in widgets:
            w.blockSignals(False)

    def reset(self) -> None:
        self.set_values(False, IR_DEFAULT_THRESHOLD, IR_DEFAULT_GROW)
        self.set_info({"state": "off"})

    def _on_slider(self, _value: float) -> None:
        self._settle.start()

    def _emit_now(self, *_args) -> None:
        self._settle.stop()
        self.changed.emit(*self.values())

    def set_info(self, info: dict) -> None:
        """What the controller reports: state "none" (the photo has no infrared channel), "off", "waiting", "picture" or "ready"; and the scanner the file came from when it is known."""
        state = info.get("state", "off")
        has = state != "none"
        for w in (self._enable, self._threshold, self._grow):
            w.setEnabled(has)
        scanner = f"Scanner: {info['scanner']}. " if info.get("scanner") else ""
        self._status.setText(scanner + {
            "none": "This photo has no infrared channel. It needs a TIFF with red, green, blue and infrared (SilverFast and VueScan save one as 64-bit); switch the infrared channel on in the scanner software.",
            "off": "Off. Switch it on to repair what the infrared channel says is dust.",
            "waiting": "Reading the infrared channel...",
            "picture": "This film shows its picture in the infrared channel (black-and-white silver film), so the channel is not used.",
            "ready": f"Ready: {float(info.get('marked', 0.0)) * 100:.2f}% of the frame is marked as dust. Show Detections (Dust & Scratches) shows where.",
        }.get(state, ""))
