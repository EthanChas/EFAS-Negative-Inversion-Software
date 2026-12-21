from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...features.altprocess import logic as ap
from ...theme.tokens import THEME
from .collapsible_panel import CollapsiblePanel
from .slider_row import SliderRow

_PREVIEW_THROTTLE_MS = 33
_SETTLE_DEBOUNCE_MS = 200
_LABEL_WIDTH = 100

_ROWS = {   # process -> (key, label, tip) of its sliders, in the order they are shown
    "lith": (("ap_lith_exposure", "Exposure (st)", "Extra exposure: more gives warmer, more colourful highlights and softer tones"),
             ("ap_lith_snatch", "Snatch point", "When the print leaves the developer: higher gives deeper, colder blacks, lower stays light and warm"),
             ("ap_lith_abruptness", "Abruptness", "How suddenly the shadows turn black")),
    "cyanotype": (("ap_cyano_exposure", "Exposure (st)", "UV exposure time: more makes the print bluer, less makes it paler"),
                  ("ap_cyano_scale", "Exposure scale", "Contrast: a shorter scale gives more contrast but can lose detail in the shadows and highlights"),
                  ("ap_cyano_bleach", "Bleach", "Washing soda bleach: removes the blue, highlights first"),
                  ("ap_cyano_tannin", "Tannin", "Tea or tannin toner: turns bleached areas brown, so use Bleach first for a full brown")),
    "sabattier": (("ap_sab_strength", "Strength", "Length of the second exposure: above 1 the light tones reverse"),
                  ("ap_sab_reexposure", "Re-exposure", "Where the reversal starts: tones darker than this stay as they are"),
                  ("ap_sab_agitation", "Agitation", "Tray rocking after the flash: less rocking draws wider light lines along the edges")),
}


class AltProcessPanel(CollapsiblePanel):
    """Alternative Processes, under Color: Lith, Cyanotype or Sabattier, one at a time (features/altprocess/logic.py, ported from NegPy). The values travel as one dict, with the same two-tier
    preview / full-recompute split as the other modules. Unlike NegPy, which offers it for black and white film only, it works on any picture: it reads only the brightness."""

    changed = pyqtSignal(object)
    preview_requested = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(
            "Alternative Processes",
            help_text=(
                "Prints the finished black and white picture the way an old process would have. One at a time. "
                "Lith: creamy warm highlights and hard, deep blacks in the paper's own colour (Exposure, Snatch point and Abruptness shape it; the Paper sets the colour and the depth of the black). "
                "Cyanotype: a blue print with green highlights; Classic (Herschel) is lighter, New (Ware) deeper and cleaner; Bleach and Tannin tone it the way a cyanotype printer would. "
                "Sabattier: a flash of light during development reverses the light tones and draws light lines along the edges. "
                "Ported from NegPy. It reads only the picture's brightness, so a colour negative can be printed this way too. The process replaces the print's colour, so Color Toning and the Lab Look's colour are "
                "overridden by it; Color Balance RGB, which works after it, can still tint it. Double-click a slider to reset it."
            ),
            collapsible=True,
            start_expanded=False,
            parent=parent,
        )
        body = self.body()
        body.setSpacing(THEME.space_sm)
        self._rows: dict[str, SliderRow] = {}
        self._blocks: dict[str, QWidget] = {}

        def combo_row(label: str, tip: str, items, current) -> QComboBox:
            row = QHBoxLayout()
            name = QLabel(label)
            name.setFixedWidth(_LABEL_WIDTH)
            row.addWidget(name)
            box = QComboBox()
            for data, text in items:
                box.addItem(text, data)
            box.setToolTip(tip)
            box.currentIndexChanged.connect(self._on_value_changed)
            row.addWidget(box, 1)
            return box, row

        self._process, row = combo_row("Process", "Print normally, or with one of the alternative processes", ((k, ap.PROCESS_LABELS[k]) for k in ap.PROCESSES), "none")
        body.addLayout(row)
        self._paper, self._paper_row = combo_row("Paper", "The paper: its deepest black (Lith and Sabattier) and the colour a Lith print takes", ((k, ap.PAPERS[k]["label"]) for k in ap.PAPERS), "default")
        body.addLayout(self._paper_row)
        for process, rows in _ROWS.items():
            block = QWidget()
            col = QVBoxLayout(block)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(THEME.space_sm)
            if process == "cyanotype":
                self._sensitizer, sens_row = combo_row("Sensitizer", "Classic gives a light blue with green highlights; New gives deeper, cleaner blues and more range",
                                                       ((k, ap.SENSITIZER_LABELS[k]) for k in ap.SENSITIZERS), "classic")
                col.addLayout(sens_row)
            for key, label, tip in rows:
                low, high = ap.RANGES[key]
                row_w = SliderRow(label, min_value=low, max_value=high, reset_value=ap.DEFAULTS[key], decimals=2, step=ap.STEPS.get(key, 0.01), label_width=_LABEL_WIDTH)
                row_w.setToolTip(tip)
                row_w.value_changed.connect(self._on_value_changed)
                self._rows[key] = row_w
                col.addWidget(row_w)
            self._blocks[process] = block
            body.addWidget(block)

        self._pending_preview: dict | None = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(_PREVIEW_THROTTLE_MS)
        self._preview_timer.timeout.connect(self._flush_pending_preview)
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.setInterval(_SETTLE_DEBOUNCE_MS)
        self._settle_timer.timeout.connect(lambda: self.changed.emit(self.values()))
        self._show_parts()

    def values(self) -> dict:
        out = {key: row.value() for key, row in self._rows.items()}
        out["ap_process"] = self._process.currentData() or "none"
        out["ap_paper"] = self._paper.currentData() or "default"
        out["ap_cyano_sensitizer"] = self._sensitizer.currentData() or "classic"
        return out

    def _show_parts(self) -> None:
        process = self._process.currentData() or "none"
        for name, block in self._blocks.items():
            block.setVisible(process == name)
        # (the Paper row is a layout: its widgets are shown for the two processes that read the paper)
        for i in range(self._paper_row.count()):
            item = self._paper_row.itemAt(i).widget()
            if item is not None:
                item.setVisible(process in ("lith", "sabattier"))

    def reset(self) -> None:
        """Back to neutral without emitting anything - used when a new file is opened, since the controller has already reset its own state."""
        self._settle_timer.stop()
        self._pending_preview = None
        self.set_values(ap.DEFAULTS)

    def set_values(self, values) -> None:
        """Sync the controls without emitting anything - used by reset() and after a history revert."""
        for key, row in self._rows.items():
            row.blockSignals(True)
            row.set_value(float(values.get(key, ap.DEFAULTS[key])))
            row.blockSignals(False)
        for box, key in ((self._process, "ap_process"), (self._paper, "ap_paper"), (self._sensitizer, "ap_cyano_sensitizer")):
            box.blockSignals(True)
            box.setCurrentIndex(max(0, box.findData(values.get(key, ap.DEFAULTS[key]))))
            box.blockSignals(False)
        self._show_parts()

    def _on_value_changed(self, _value=None) -> None:
        self._show_parts()
        values = self.values()
        if self._preview_timer.isActive():
            self._pending_preview = values
        else:
            self.preview_requested.emit(values)
            self._preview_timer.start()
        self._settle_timer.start()

    def _flush_pending_preview(self) -> None:
        if self._pending_preview is not None:
            values, self._pending_preview = self._pending_preview, None
            self.preview_requested.emit(values)
            self._preview_timer.start()
