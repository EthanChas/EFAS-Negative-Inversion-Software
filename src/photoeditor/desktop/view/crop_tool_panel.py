from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QWidget

from ...features.geometry import aicrop as ai_crop
from ...features.geometry.guides import GUIDE_LABELS, ORIENTATION_COUNT, CropGuide
from ...features.geometry.logic import DISTORTION_LIMIT, FINE_ROTATION_LIMIT
from ...theme.tokens import THEME
from ..settings_store import qsettings
from .collapsible_panel import CollapsiblePanel
from .dividers import add_divider
from .slider_row import SliderRow

_PREVIEW_THROTTLE_MS = 33
_SETTLE_DEBOUNCE_MS = 200
AUTO_MARGIN_LIMIT = 10.0
AUTO_ROTATE_LIMIT = 3.0
_GUIDE_KEY = "crop/guide"

_RATIOS = (
    ("Free", None),
    ("Original", "original"),
    ("1:1", 1.0),
    ("3:2", 3 / 2),
    ("4:3", 4 / 3),
    ("5:4", 5 / 4),
    ("6:7", 7 / 6),
    ("7:5", 7 / 5),
    ("65:24", 65 / 24),
    ("16:9", 16 / 9),
    ("16:10", 16 / 10),
    ("8.5:11", 11 / 8.5),
)


class CropToolPanel(CollapsiblePanel):
    """A sibling of NegativeToolPanel, stacked below it in the same
    Negative tab dropdown - rotate/flip/crop (features/geometry/logic.py),
    grouped separately from detection/inversion since they're an
    independent concern (straightening and framing a scan vs. correcting
    its color), the same way Exposure and Tone Curve are two separate
    panels under Frame & Clean rather than one."""

    rotate_left_requested = pyqtSignal()
    rotate_right_requested = pyqtSignal()
    flip_h_toggled = pyqtSignal(bool)
    flip_v_toggled = pyqtSignal(bool)
    crop_mode_toggled = pyqtSignal(bool)
    crop_cleared = pyqtSignal()
    auto_crop_requested = pyqtSignal()
    gradient_crop_requested = pyqtSignal()
    ai_crop_requested = pyqtSignal()
    straighten_tool_toggled = pyqtSignal(bool)
    corners_tool_toggled = pyqtSignal(bool)
    auto_adjust_changed = pyqtSignal(float, float)
    guide_changed = pyqtSignal(str, int)
    ratio_changed = pyqtSignal(object)
    fine_rotation_changed = pyqtSignal(float)
    fine_rotation_preview = pyqtSignal(float)
    distortion_changed = pyqtSignal(float)
    distortion_preview = pyqtSignal(float)
    keystone_changed = pyqtSignal(float, float)
    keystone_preview = pyqtSignal(float, float)
    auto_keystone_requested = pyqtSignal()
    lens_correction_changed = pyqtSignal(bool, bool, float)   # colour fringes, vignetting, focus distance in metres
    lens_distortion_requested = pyqtSignal()

    _lens_syncing = False

    def __init__(self, parent: QWidget | None = None):
        super().__init__(
            "Crop & Rotate",
            help_text=(
                "Rotate with the buttons or the [ and ] keys. Flip "
                "horizontally or vertically. Crop: click Crop, drag a "
                "rectangle on the image (drag its handles to adjust), "
                "toggle Crop off when done - Clear Crop removes it. "
                "Rotating/flipping carries an existing crop along with it, "
                "rather than clearing it. Auto Crop & Straighten finds the picture "
                "inside the scan for you.\n\n"
                "Straighten: tilt the picture by up to 45 degrees either way "
                "(positive turns it clockwise) - it's enlarged just enough to "
                "avoid blank corners. Double-click the slider to reset it.\n\n"
                "Distortion Correction: radial lens distortion - positive corrects barrel, "
                "negative corrects pincushion; use the film rebate as a straight reference. "
                "Double-click the slider to reset it.\n\n"
                "Lens Correction: when the photo's EXIF names its camera and lens and the lens is in the Lensfun database, it can correct the lens's colour fringes (lateral chromatic "
                "aberration) and dark corners (vignetting) and start the Distortion slider from the profile's own value. Off by default: a profile is made for ordinary shooting "
                "distances, so close up (as on a copy stand) it is an approximation - set the focus distance. A flat field made through the same lens already has the vignetting in it, so "
                "with one on only the colour fringes are corrected.\n\n"
                "Keystone: corrects lines that lean towards each other because the camera was tilted. Vertical widens the top of the picture (positive) "
                "or the bottom (negative); Horizontal does the same for the left and right. Auto Keystone suggests values from the straight lines it finds.\n\n"
                "Ratio holds the crop to a shape (it turns to landscape or "
                "portrait with your drag); Original keeps the frame's own shape. "
                "Guide picks the composition overlay drawn inside the crop."
            ),
            collapsible=True,
            start_expanded=False,
            parent=parent,
        )
        body = self.body()
        body.setSpacing(THEME.space_sm)

        rotate_row = QHBoxLayout()
        rotate_row.setSpacing(THEME.space_sm)
        rotate_left_btn = QPushButton("Rotate Left [")
        rotate_left_btn.clicked.connect(self.rotate_left_requested)
        rotate_row.addWidget(rotate_left_btn)
        rotate_right_btn = QPushButton("Rotate Right ]")
        rotate_right_btn.clicked.connect(self.rotate_right_requested)
        rotate_row.addWidget(rotate_right_btn)
        body.addLayout(rotate_row)

        flip_row = QHBoxLayout()
        flip_row.setSpacing(THEME.space_sm)
        self._flip_h_btn = QPushButton("Flip Horizontal")
        self._flip_h_btn.setCheckable(True)
        self._flip_h_btn.toggled.connect(self.flip_h_toggled)
        flip_row.addWidget(self._flip_h_btn)
        self._flip_v_btn = QPushButton("Flip Vertical")
        self._flip_v_btn.setCheckable(True)
        self._flip_v_btn.toggled.connect(self.flip_v_toggled)
        flip_row.addWidget(self._flip_v_btn)
        body.addLayout(flip_row)
        add_divider(body)

        auto_btn = QPushButton("Auto Crop && Straighten")
        auto_btn.setToolTip(
            "Find the picture inside the scan (the film border, sprocket holes and holder around it), level it if it sits crooked, and crop to it. "
            "Works best after the negative is inverted."
        )
        auto_btn.clicked.connect(self.auto_crop_requested)
        body.addWidget(auto_btn)
        gradient_btn = QPushButton("Gradient Border Crop && Rotate")
        gradient_btn.setToolTip(
            "Finds the picture by its edge instead of by its colour: the border is a solid colour with a margin, and where the picture starts there "
            "is a gradient - a line of gradual change along the whole side. It follows that line on each side (and its tilt) and crops just inside "
            "it. Better than Auto Crop where the picture fades into the border, such as a dark sky against a dark rebate."
        )
        gradient_btn.clicked.connect(self.gradient_crop_requested)
        body.addWidget(gradient_btn)
        if ai_crop.available():
            ai_btn = QPushButton("AI Crop && Rotate")
            ai_btn.setToolTip(
                "A small neural network, trained on crops made by hand in EFAS, finds the negative (the frame plus a thin edge of the border for sampling), levels it and crops to it. "
                "It sees the whole picture at once, so it copes where the colour or the edge methods lose the frame: a dark sky against a dark rebate, a tilted holder, "
                "a neighbouring frame in view."
            )
            ai_btn.clicked.connect(self.ai_crop_requested)
            body.addWidget(ai_btn)
            from ...features.settings import logic as _app_settings

            keep = QCheckBox("Keep sprockets")
            keep.setToolTip("Off (default): the AI crop goes to the frame only, pulled in past any row of sprocket holes or holder notches it would take in. "
                            "On: it keeps what the network drew, the frame plus a thin edge of the border.")
            keep.setChecked(bool(_app_settings.get("ai_crop_keep_sprockets")))
            keep.toggled.connect(lambda on: _app_settings.save({"ai_crop_keep_sprockets": bool(on)}))
            body.addWidget(keep)
        adjust_tip = "Nudge the result of the Auto Crop, Gradient Border Crop or AI Crop you just ran. Double-click a slider to put it back to 0."
        self._auto_margin = SliderRow("Crop", min_value=-AUTO_MARGIN_LIMIT, max_value=AUTO_MARGIN_LIMIT, reset_value=0.0, decimals=1, step=0.1)
        self._auto_margin.setToolTip(adjust_tip + "\nPositive crops in more from every side, negative lets more of the picture in (percent of the crop).")
        self._auto_rotate = SliderRow("Rotate", min_value=-AUTO_ROTATE_LIMIT, max_value=AUTO_ROTATE_LIMIT, reset_value=0.0, decimals=1, step=0.1)
        self._auto_rotate.setToolTip(adjust_tip + "\nTurns the picture a little more or less than the auto crop straightened it (degrees, clockwise positive).")
        self._auto_tips = (self._auto_margin.toolTip(), self._auto_rotate.toolTip())
        for row in (self._auto_margin, self._auto_rotate):
            row.value_changed.connect(lambda _v: self._auto_adjust_timer.start())
            body.addWidget(row)
        self._auto_adjust_timer = QTimer(self)
        self._auto_adjust_timer.setSingleShot(True)
        self._auto_adjust_timer.setInterval(_SETTLE_DEBOUNCE_MS)
        self._auto_adjust_timer.timeout.connect(lambda: self.auto_adjust_changed.emit(self._auto_margin.value(), self._auto_rotate.value()))
        self.set_auto_adjust_enabled(False)

        add_divider(body)
        crop_row = QHBoxLayout()
        crop_row.setSpacing(THEME.space_sm)
        self._crop_btn = QPushButton("Crop")
        self._crop_btn.setCheckable(True)
        self._crop_btn.toggled.connect(self.crop_mode_toggled)
        crop_row.addWidget(self._crop_btn)
        clear_crop_btn = QPushButton("Clear Crop")
        clear_crop_btn.clicked.connect(self.crop_cleared)
        crop_row.addWidget(clear_crop_btn)
        body.addLayout(crop_row)

        ratio_row = QHBoxLayout()
        ratio_row.setSpacing(THEME.space_sm)
        ratio_label = QLabel("Ratio")
        ratio_label.setFixedWidth(80)
        ratio_row.addWidget(ratio_label)
        self._ratio_combo = QComboBox()
        for label, value in _RATIOS:
            self._ratio_combo.addItem(label, value)
        self._ratio_combo.setToolTip("Hold the crop rectangle to an aspect ratio.")
        self._ratio_combo.currentIndexChanged.connect(lambda _i: self.ratio_changed.emit(self._ratio_combo.currentData()))
        ratio_row.addWidget(self._ratio_combo, 1)
        body.addLayout(ratio_row)

        guide_row = QHBoxLayout()
        guide_row.setSpacing(THEME.space_sm)
        guide_label = QLabel("Guide")
        guide_label.setFixedWidth(80)
        guide_row.addWidget(guide_label)
        self._guide_combo = QComboBox()
        for guide, label in GUIDE_LABELS.items():
            self._guide_combo.addItem(label, guide.value)
        self._guide_combo.setToolTip("Composition guide shown inside the crop rectangle.")
        self._guide_combo.currentIndexChanged.connect(self._on_guide_changed)
        guide_row.addWidget(self._guide_combo, 1)
        self._guide_orient_btn = QPushButton("\u21bb")
        self._guide_orient_btn.setFixedWidth(28)
        self._guide_orient_btn.setProperty("compact", True)   # the theme's padding would leave no room for the arrow
        self._guide_orient_btn.setToolTip("Turn the guide (spiral and triangles have several orientations).")
        self._guide_orient_btn.clicked.connect(self._on_guide_orient)
        guide_row.addWidget(self._guide_orient_btn)
        body.addLayout(guide_row)
        self._guide_orientation = 0
        saved = str(qsettings().value(_GUIDE_KEY, CropGuide.THIRDS.value) or CropGuide.THIRDS.value)
        self._guide_combo.blockSignals(True)
        self._guide_combo.setCurrentIndex(max(0, self._guide_combo.findData(saved)))
        self._guide_combo.blockSignals(False)
        self._refresh_guide_button()

        straighten = QLabel("STRAIGHTEN")
        straighten.setProperty("role", "subtitle")
        body.addWidget(straighten)
        self._straighten_btn = QPushButton("Straighten Tool")
        self._straighten_btn.setCheckable(True)
        self._straighten_btn.setToolTip(
            "Click two points along something that should be level (a horizon, the film's edge) or upright (a wall, a door frame): the "
            "picture is turned to make that line level or plumb. Esc cancels the first point."
        )
        self._straighten_btn.toggled.connect(self.straighten_tool_toggled)
        body.addWidget(self._straighten_btn)
        self._corners_btn = QPushButton("Four-Corner Straighten")
        self._corners_btn.setCheckable(True)
        self._corners_btn.setToolTip(
            "Click the four corners of the photo (the frame itself, not the scan around it), in any order. The picture is turned and keystoned so the four "
            "points become a true rectangle, and cropped to it. The Angle and Keystone sliders below show what it set, so you can adjust it. Esc starts the points again."
        )
        self._corners_btn.toggled.connect(self.corners_tool_toggled)
        body.addWidget(self._corners_btn)
        self._fine = SliderRow(
            "Angle", min_value=-FINE_ROTATION_LIMIT, max_value=FINE_ROTATION_LIMIT, reset_value=0.0, decimals=1, step=0.1
        )
        self._fine.value_changed.connect(self._on_fine_changed)
        body.addWidget(self._fine)
        self._pending_fine: float | None = None
        self._fine_preview_timer = QTimer(self)
        self._fine_preview_timer.setSingleShot(True)
        self._fine_preview_timer.setInterval(_PREVIEW_THROTTLE_MS)
        self._fine_preview_timer.timeout.connect(self._flush_fine_preview)
        self._fine_settle_timer = QTimer(self)
        self._fine_settle_timer.setSingleShot(True)
        self._fine_settle_timer.setInterval(_SETTLE_DEBOUNCE_MS)
        self._fine_settle_timer.timeout.connect(lambda: self.fine_rotation_changed.emit(self._fine.value()))

        distortion = QLabel("DISTORTION CORRECTION")
        distortion.setProperty("role", "subtitle")
        body.addWidget(distortion)
        self._distortion = SliderRow(
            "Distortion", min_value=-DISTORTION_LIMIT, max_value=DISTORTION_LIMIT, reset_value=0.0, decimals=3, step=0.001
        )
        self._distortion.setToolTip(
            "Radial lens distortion. Positive corrects barrel, negative pincushion. "
            "Use the film rebate as a straight reference.\nDouble-click to reset"
        )
        self._distortion.value_changed.connect(self._on_distortion_changed)
        body.addWidget(self._distortion)
        self._pending_distortion: float | None = None
        self._distortion_preview_timer = QTimer(self)
        self._distortion_preview_timer.setSingleShot(True)
        self._distortion_preview_timer.setInterval(_PREVIEW_THROTTLE_MS)
        self._distortion_preview_timer.timeout.connect(self._flush_distortion_preview)
        self._distortion_settle_timer = QTimer(self)
        self._distortion_settle_timer.setSingleShot(True)
        self._distortion_settle_timer.setInterval(_SETTLE_DEBOUNCE_MS)
        self._distortion_settle_timer.timeout.connect(lambda: self.distortion_changed.emit(self._distortion.value()))

        lens = QLabel("LENS CORRECTION")
        lens.setProperty("role", "subtitle")
        body.addWidget(lens)
        self._lens_label = QLabel("")
        self._lens_label.setProperty("role", "hint")
        self._lens_label.setWordWrap(True)
        body.addWidget(self._lens_label)
        self._lens_tca = QCheckBox("Correct colour fringes")
        self._lens_tca.setToolTip("Lateral chromatic aberration: red and blue are imaged a little larger or smaller than green, which shows as coloured edges towards the corners. Moves each colour back by what the lens profile says")
        self._lens_vignetting = QCheckBox("Correct vignetting")
        self._lens_vignetting.setToolTip("Brightens the dark corners by what the lens profile says. Left out while a flat field is on: a flat field made through the same lens has the vignetting in it already")
        for box in (self._lens_tca, self._lens_vignetting):
            box.toggled.connect(self._on_lens_changed)
            body.addWidget(box)
        distance_row = QHBoxLayout()
        distance_row.addWidget(QLabel("Focus distance (m)"))
        self._lens_distance = QDoubleSpinBox()
        self._lens_distance.setRange(0.05, 1000.0)
        self._lens_distance.setDecimals(2)
        self._lens_distance.setSingleStep(0.05)
        self._lens_distance.setValue(0.4)
        self._lens_distance.setToolTip("How far the lens is from the film. A profile is worked out for a distance: 0.4 m suits a 100 mm macro lens at 1:1 on a full frame camera. Far away (1000) is how most photographs are taken")
        self._lens_distance.valueChanged.connect(self._on_lens_changed)
        distance_row.addWidget(self._lens_distance)
        distance_row.addStretch(1)
        body.addLayout(distance_row)
        self._lens_distortion_btn = QPushButton("Use the Profile's Distortion")
        self._lens_distortion_btn.setToolTip("Set the Distortion slider to the value that best matches the lens profile (the slider has one radial term, so it is an approximation of the profile's own model)")
        self._lens_distortion_btn.clicked.connect(self.lens_distortion_requested)
        body.addWidget(self._lens_distortion_btn)
        self.set_lens_info({"available": False, "found": False, "text": "Open a photo.", "tca": False, "vignetting": False, "distance": 0.4, "flat_field": False})

        keystone = QLabel("KEYSTONE")
        keystone.setProperty("role", "subtitle")
        body.addWidget(keystone)
        self._keystone_v = SliderRow("Vertical", min_value=-1.0, max_value=1.0, reset_value=0.0, decimals=2, step=0.01)
        self._keystone_v.setToolTip("Corrects vertical lines that lean in. Positive widens the top of the picture, negative the bottom.\nDouble-click to reset")
        self._keystone_h = SliderRow("Horizontal", min_value=-1.0, max_value=1.0, reset_value=0.0, decimals=2, step=0.01)
        self._keystone_h.setToolTip("Corrects horizontal lines that converge. Positive makes the left side taller, negative the right.\nDouble-click to reset")
        for row in (self._keystone_v, self._keystone_h):
            row.value_changed.connect(self._on_keystone_changed)
            body.addWidget(row)
        self._auto_keystone_btn = QPushButton("Auto Keystone")
        self._auto_keystone_btn.setToolTip("Look for converging straight lines (film borders, frame edges, walls) and set the sliders to straighten them. Check the result.")
        self._auto_keystone_btn.clicked.connect(self.auto_keystone_requested)
        body.addWidget(self._auto_keystone_btn)
        self._pending_keystone: tuple[float, float] | None = None
        self._keystone_preview_timer = QTimer(self)
        self._keystone_preview_timer.setSingleShot(True)
        self._keystone_preview_timer.setInterval(_PREVIEW_THROTTLE_MS)
        self._keystone_preview_timer.timeout.connect(self._flush_keystone_preview)
        self._keystone_settle_timer = QTimer(self)
        self._keystone_settle_timer.setSingleShot(True)
        self._keystone_settle_timer.setInterval(_SETTLE_DEBOUNCE_MS)
        self._keystone_settle_timer.timeout.connect(lambda: self.keystone_changed.emit(self._keystone_v.value(), self._keystone_h.value()))

    def set_auto_adjust_enabled(self, enabled: bool) -> None:
        """The two adjusters work on the last auto crop: off (and back at 0) until one has been run, and again once the crop or rotation is changed
        some other way. Never emits."""
        self._auto_adjust_timer.stop()
        for row in (self._auto_margin, self._auto_rotate):
            row.set_value(0.0)
            row.setEnabled(enabled)
        for row, tip in zip((self._auto_margin, self._auto_rotate), self._auto_tips):
            row.setToolTip(tip if enabled else "Run Auto Crop or Gradient Border Crop first, then nudge its result here.")

    def _on_distortion_changed(self, value: float) -> None:
        if self._distortion_preview_timer.isActive():
            self._pending_distortion = value
        else:
            self.distortion_preview.emit(value)
            self._distortion_preview_timer.start()
        self._distortion_settle_timer.start()

    def _flush_distortion_preview(self) -> None:
        if self._pending_distortion is not None:
            value, self._pending_distortion = self._pending_distortion, None
            self.distortion_preview.emit(value)
            self._distortion_preview_timer.start()

    def _on_keystone_changed(self, _value: float) -> None:
        pair = (self._keystone_v.value(), self._keystone_h.value())
        if self._keystone_preview_timer.isActive():
            self._pending_keystone = pair
        else:
            self.keystone_preview.emit(*pair)
            self._keystone_preview_timer.start()
        self._keystone_settle_timer.start()

    def _flush_keystone_preview(self) -> None:
        if self._pending_keystone is not None:
            pair, self._pending_keystone = self._pending_keystone, None
            self.keystone_preview.emit(*pair)
            self._keystone_preview_timer.start()

    def set_keystone(self, v: float, h: float) -> None:
        """Sync the sliders without emitting anything."""
        for row, value in ((self._keystone_v, v), (self._keystone_h, h)):
            row.blockSignals(True)
            row.set_value(value)
            row.blockSignals(False)

    def apply_keystone(self, v: float, h: float) -> None:
        """Set the sliders and tell the editor (used by Auto Keystone)."""
        self.set_keystone(v, h)
        self.keystone_changed.emit(v, h)

    def set_distortion(self, k1: float) -> None:
        """Sync the slider without emitting anything."""
        self._distortion.set_value(k1)

    def _on_lens_changed(self, *_args) -> None:
        if not self._lens_syncing:
            self.lens_correction_changed.emit(self._lens_tca.isChecked(), self._lens_vignetting.isChecked(), self._lens_distance.value())

    def set_lens_info(self, info: dict) -> None:
        """Show the lens profile found for the open photo and the corrections switched on, without emitting anything."""
        self._lens_syncing = True
        try:
            found = bool(info.get("found"))
            self._lens_label.setText(("Lens profile found: " if found else "No lens profile. ") + str(info.get("text", "")) + ("  A flat field is on, so only the colour fringes are corrected." if found and info.get("flat_field") else ""))
            self._lens_tca.setChecked(bool(info.get("tca")))
            self._lens_vignetting.setChecked(bool(info.get("vignetting")))
            self._lens_distance.setValue(float(info.get("distance") or 0.4))
            for widget in (self._lens_tca, self._lens_vignetting, self._lens_distortion_btn):
                widget.setEnabled(found)
            self._lens_distance.setEnabled(found)
        finally:
            self._lens_syncing = False

    def current_guide(self) -> tuple[str, int]:
        return self._guide_combo.currentData(), self._guide_orientation

    def _refresh_guide_button(self) -> None:
        guide = CropGuide(self._guide_combo.currentData())
        self._guide_orient_btn.setEnabled(guide in ORIENTATION_COUNT)

    def _on_guide_changed(self, _index: int) -> None:
        self._guide_orientation = 0
        self._refresh_guide_button()
        qsettings().setValue(_GUIDE_KEY, self._guide_combo.currentData())
        self.guide_changed.emit(*self.current_guide())

    def _on_guide_orient(self) -> None:
        guide = CropGuide(self._guide_combo.currentData())
        count = ORIENTATION_COUNT.get(guide, 1)
        self._guide_orientation = (self._guide_orientation + 1) % count
        self.guide_changed.emit(*self.current_guide())

    def _on_fine_changed(self, value: float) -> None:
        if self._fine_preview_timer.isActive():
            self._pending_fine = value
        else:
            self.fine_rotation_preview.emit(value)
            self._fine_preview_timer.start()
        self._fine_settle_timer.start()

    def _flush_fine_preview(self) -> None:
        if self._pending_fine is not None:
            value, self._pending_fine = self._pending_fine, None
            self.fine_rotation_preview.emit(value)
            self._fine_preview_timer.start()

    def set_fine_rotation(self, degrees: float) -> None:
        """Sync the slider without emitting anything."""
        self._fine.set_value(degrees)

    def straighten_active(self) -> bool:
        return self._straighten_btn.isChecked()

    def set_straighten_active(self, active: bool) -> None:
        """Sync the Straighten Tool button without emitting anything (the tool finished, or another tool took over)."""
        self._straighten_btn.blockSignals(True)
        self._straighten_btn.setChecked(active)
        self._straighten_btn.blockSignals(False)

    def corners_active(self) -> bool:
        return self._corners_btn.isChecked()

    def set_corners_active(self, active: bool) -> None:
        """Sync the Four-Corner Straighten button without emitting anything (the tool finished, or another tool took over)."""
        self._corners_btn.blockSignals(True)
        self._corners_btn.setChecked(active)
        self._corners_btn.blockSignals(False)

    def is_crop_active(self) -> bool:
        return self._crop_btn.isChecked()

    def set_crop_mode(self, enabled: bool) -> None:
        """Sync the Crop button without emitting anything - a crop just
        got applied/cleared and exited crop mode on its own."""
        self._crop_btn.blockSignals(True)
        self._crop_btn.setChecked(enabled)
        self._crop_btn.blockSignals(False)

    def reset(self) -> None:
        """Back to no flips, crop mode off, without emitting anything -
        used when a new file is opened, since the controller has already
        reset its own state as part of that load."""
        self._flip_h_btn.blockSignals(True)
        self._flip_h_btn.setChecked(False)
        self._flip_h_btn.blockSignals(False)
        self._flip_v_btn.blockSignals(True)
        self._flip_v_btn.setChecked(False)
        self._flip_v_btn.blockSignals(False)
        self.set_crop_mode(False)
        self.set_straighten_active(False)
        self._fine_settle_timer.stop()
        self._pending_fine = None
        self.set_fine_rotation(0.0)
        self._distortion_settle_timer.stop()
        self._pending_distortion = None
        self.set_distortion(0.0)
        self._keystone_settle_timer.stop()
        self._pending_keystone = None
        self.set_keystone(0.0, 0.0)
        self.set_auto_adjust_enabled(False)

    def set_flips(self, flip_h: bool, flip_v: bool) -> None:
        """Sync the flip buttons without emitting anything - used after a history revert."""
        self._flip_h_btn.blockSignals(True)
        self._flip_h_btn.setChecked(flip_h)
        self._flip_h_btn.blockSignals(False)
        self._flip_v_btn.blockSignals(True)
        self._flip_v_btn.setChecked(flip_v)
        self._flip_v_btn.blockSignals(False)
