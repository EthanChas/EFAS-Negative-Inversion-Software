"""The Geotagging module of the map view: put photos on a GPX track by their times (darktable's geotagging module, src/libs/geotagging.c, GPL-3.0).

A camera writes its own clock and no time zone, a GPS writes UTC. Give one photo its true time (a photo of a clock, or the GPS's display) and the difference is the offset; lock the offset to
use it on another set of photos; say what time zone the camera was set to; then apply the track: each picked photo that falls inside a track is given the place the track had at that time."""
import os
from datetime import datetime, timedelta

from PyQt6.QtCore import QEvent, QStringListModel, Qt, pyqtSignal
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QCheckBox, QCompleter, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton, QTreeWidget, QTreeWidgetItem, QWidget

from ...features.maps import gpx as map_gpx
from ...features.maps import timeshift
from ...features.settings import logic as settings
from ...theme.tokens import THEME
from .collapsible_panel import CollapsiblePanel


CELL_STYLE = "padding: 1px 2px;"      # (the theme's own padding would not leave room for the digits)


def _cell(width_chars: int, tip: str, parent: QWidget) -> QLineEdit:
    edit = QLineEdit(parent)
    edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
    edit.setMaxLength(width_chars + 1)
    edit.setStyleSheet(CELL_STYLE)
    edit.setFixedWidth(QFontMetrics(edit.font()).horizontalAdvance("0" * (width_chars + 1)) + 12)
    edit.setToolTip(tip)
    return edit


class DateTimeEdit(QWidget):
    """YYYY:MM:DD hh:mm:ss in six cells: type new numbers or scroll over a cell (an overflow carries into the next one)."""

    changed = pyqtSignal()
    PARTS = ("year", "month", "day", "hour", "minute", "second")

    def __init__(self, readonly: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._value: datetime | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self._cells: list[QLineEdit] = []
        for i, (name, width, sep) in enumerate((("year", 4, ":"), ("month", 2, ":"), ("day", 2, " "), ("hour", 2, ":"), ("minute", 2, ":"), ("second", 2, ""))):
            cell = _cell(width, f"{name} (type a number or scroll over it)" if not readonly else name, self)
            cell.setReadOnly(readonly)
            if not readonly:
                cell.editingFinished.connect(self._typed)
                cell.installEventFilter(self)
            row.addWidget(cell)
            self._cells.append(cell)
            if sep.strip():
                row.addWidget(QLabel(sep))
        row.addStretch(1)

    def value(self) -> datetime | None:
        return self._value

    def set_value(self, value: datetime | None) -> None:
        self._value = value
        parts = ("", "", "", "", "", "") if value is None else (f"{value.year:04d}", f"{value.month:02d}", f"{value.day:02d}", f"{value.hour:02d}", f"{value.minute:02d}", f"{value.second:02d}")
        for cell, text in zip(self._cells, parts):
            cell.setText(text)
            cell.setEnabled(value is not None)

    def _typed(self) -> None:
        try:
            value = datetime(*(int(c.text()) for c in self._cells))
        except ValueError:
            self.set_value(self._value)           # not a time: the cells go back to what it was
            return
        if value != self._value:
            self.set_value(value)
            self.changed.emit()

    def eventFilter(self, source, event) -> bool:
        if event.type() == QEvent.Type.Wheel and source in self._cells and self._value is not None:
            step = 1 if event.angleDelta().y() > 0 else -1
            self.set_value(self._stepped(self._cells.index(source), step))
            self.changed.emit()
            return True
        return super().eventFilter(source, event)

    def _stepped(self, part: int, step: int) -> datetime:
        v = self._value
        assert v is not None
        if part == 0:
            year, day = min(max(v.year + step, 1), 9999), v.day
            while True:
                try:
                    return v.replace(year=year, day=day)
                except ValueError:       # 29 February in a year that has none
                    day -= 1
        if part == 1:
            month0 = v.year * 12 + v.month - 1 + step
            year, month = divmod(month0, 12)
            year = min(max(year, 1), 9999)
            day = v.day
            while True:
                try:
                    return v.replace(year=year, month=month + 1, day=day)
                except ValueError:
                    day -= 1
        unit = (None, None, timedelta(days=1), timedelta(hours=1), timedelta(minutes=1), timedelta(seconds=1))[part]
        try:
            return v + unit * step
        except OverflowError:
            return v


class OffsetEdit(QWidget):
    """[-]dd hh:mm:ss: the difference between a photo's time and the time it is given."""

    changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._value = timedelta(0)
        self._valid = True
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self._cells = []
        for name, width, sep in (("days (a minus sign makes the offset negative)", 4, " "), ("hours", 2, ":"), ("minutes", 2, ":"), ("seconds", 2, "")):
            cell = _cell(width, f"{name}: type a number or scroll over it", self)
            cell.editingFinished.connect(self._typed)
            cell.installEventFilter(self)
            row.addWidget(cell)
            self._cells.append(cell)
            if sep.strip():
                row.addWidget(QLabel(sep))
        row.addStretch(1)
        self.set_value(timedelta(0))

    def value(self) -> timedelta:
        return self._value

    def valid(self) -> bool:
        return self._valid

    def set_value(self, value: timedelta) -> None:
        self._value = value
        self._valid = timeshift.offset_valid(value)
        text = timeshift.show_offset(value) if self._valid else "-- --:--:--"
        day, rest = text.split(" ", 1) if " " in text else (text, "")
        hms = rest.split(":") if rest else ["--", "--", "--"]
        for cell, part in zip(self._cells, [day] + hms):
            cell.setText(part)
        for cell in self._cells:
            cell.setStyleSheet(CELL_STYLE if self._valid else f"{CELL_STYLE} color: {THEME.status_critical};")

    def _typed(self) -> None:
        text = f"{self._cells[0].text()} {self._cells[1].text()}:{self._cells[2].text()}:{self._cells[3].text()}"
        value = timeshift.parse_offset(text)
        if value is None:
            self.set_value(self._value)
            return
        if value != self._value:
            self.set_value(value)
            self.changed.emit()

    def eventFilter(self, source, event) -> bool:
        if event.type() == QEvent.Type.Wheel and source in self._cells:
            step = 1 if event.angleDelta().y() > 0 else -1
            unit = (timedelta(days=1), timedelta(hours=1), timedelta(minutes=1), timedelta(seconds=1))[self._cells.index(source)]
            self.set_value(self._value + unit * step)
            self.changed.emit()
            return True
        return super().eventFilter(source, event)


class GeotagPanel(CollapsiblePanel):
    changed = pyqtSignal()                    # the date/time, offset, time zone or the picked photos changed: counts need working out again
    apply_offset = pyqtSignal()
    apply_datetime = pyqtSignal()
    apply_gpx = pyqtSignal()
    gpx_chosen = pyqtSignal(str)
    tracks_toggled = pyqtSignal()             # a track was shown or hidden
    preview_toggled = pyqtSignal(bool)
    select_matching = pyqtSignal()
    view_tracks = pyqtSignal()                # fit the map to the shown tracks

    def __init__(self):
        super().__init__("Geotagging", help_text="Put photos on a GPX track by their times. A camera writes its own clock; a GPS writes UTC. Give one photo its true time (a photo of a clock, "
                                                  "or your GPS's display) and the difference is the offset. Lock the offset to use it on other photos, set the camera's time zone, "
                                                  "choose a GPX file, tick the tracks to show and apply: each picked photo inside a track gets the place the track had at its time.",
                         start_expanded=False)
        self._tracks: list[map_gpx.Segment] = []
        self._tz_saved = settings.get("map_timezone")
        self._new = DateTimeEdit()
        self._new.setToolTip("Enter the new date/time (YYYY:MM:DD hh:mm:ss). Key in the new numbers or scroll over a cell.")
        self._new.changed.connect(self._time_typed)
        self._old = DateTimeEdit(readonly=True)
        self._offset = OffsetEdit()
        self._offset.setToolTip("Offset or difference ([-]dd hh:mm:ss)")
        self._offset.changed.connect(self._offset_typed)
        self._lock = QToolButton()
        self._lock.setText("Lock")
        self._lock.setCheckable(True)
        self._lock.setToolTip("Lock the date/time offset to apply it to another selection of photos.")
        rows = [("Date/time", self._new, None), ("Original date/time", self._old, None), ("Date/time offset", self._offset, self._lock)]
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        for i, (title, widget, extra) in enumerate(rows):
            grid.addWidget(QLabel(title), i * 2, 0, 1, 2)
            grid.addWidget(widget, i * 2 + 1, 0)
            if extra is not None:
                grid.addWidget(extra, i * 2 + 1, 1)
        self.body().addLayout(grid)
        buttons = QHBoxLayout()
        self._apply_offset = QPushButton("Apply Offset")
        self._apply_offset.setToolTip("Apply the offset to the picked photos.")
        self._apply_offset.clicked.connect(self.apply_offset.emit)
        self._apply_datetime = QPushButton("Apply Date/Time")
        self._apply_datetime.setToolTip("Apply the same date/time to the picked photos.")
        self._apply_datetime.clicked.connect(self.apply_datetime.emit)
        buttons.addWidget(self._apply_offset)
        buttons.addWidget(self._apply_datetime)
        self.body().addLayout(buttons)
        zone = QHBoxLayout()
        zone.addWidget(QLabel("Camera time zone"))
        self._zone = QLineEdit(self._tz_saved)
        self._zone.setToolTip("Start typing to show a list of permitted values and select your time zone.\nPress Enter to confirm, so that the asterisk * goes away.")
        completer = QCompleter(QStringListModel(timeshift.zones()), self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setMaxVisibleItems(12)
        self._zone.setCompleter(completer)
        self._zone.textEdited.connect(lambda _t: self._zone_mark.setText("*"))
        self._zone.returnPressed.connect(self._zone_confirm)
        self._zone_mark = QLabel("")
        zone.addWidget(self._zone, 1)
        zone.addWidget(self._zone_mark)
        self.body().addLayout(zone)
        # the GPX file and its tracks
        self.body().addWidget(self._section_label("GPX file"))
        file_row = QHBoxLayout()
        self._choose = QPushButton("Choose...")
        self._choose.setToolTip("Select a GPX track file.")
        self._choose.clicked.connect(self._choose_file)
        self._file = QLabel("")
        self._file.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        file_row.addWidget(self._choose)
        file_row.addWidget(self._file, 1)
        self.body().addLayout(file_row)
        self._all_tracks = QCheckBox("All tracks")
        self._all_tracks.setToolTip("Show or hide every track on the map. (Click 'View all tracks' to fit the map to them.)")
        self._all_tracks.clicked.connect(self._all_toggled)
        view = QPushButton("View all tracks")
        view.setToolTip("Zoom the map to show the shown track segments entire.")
        view.clicked.connect(self.view_tracks.emit)
        head = QHBoxLayout()
        head.addWidget(self._all_tracks)
        head.addStretch(1)
        head.addWidget(view)
        self.body().addLayout(head)
        self._tree = QTreeWidget()
        self._tree.setColumnCount(3)
        self._tree.setHeaderLabels(["Start time", "Points", "Images"])
        self._tree.setRootIsDecorated(False)
        self._tree.setMinimumHeight(100)
        self._tree.setMaximumHeight(150)
        self._tree.setToolTip("The track segments in the GPX file, for each: the start date/time in local time (LT), the number of track points, the number of matching photos (from the photos' "
                              "times, the offset and the time zone). Hover a row for more.")
        self._tree.itemChanged.connect(self._track_toggled)
        self._tree.itemDoubleClicked.connect(lambda _i, _c: self.view_tracks.emit())
        self.body().addWidget(self._tree)
        row = QHBoxLayout()
        self._preview = QCheckBox("Preview images")
        self._preview.setChecked(True)
        self._preview.setEnabled(False)
        self._preview.setToolTip("Show on the map the photos that match the shown tracks.")
        self._preview.toggled.connect(self.preview_toggled.emit)
        self._select = QPushButton("Select images")
        self._select.setToolTip("Select the matching photos.")
        self._select.setEnabled(False)
        self._select.clicked.connect(self.select_matching.emit)
        self._count = QLabel("0/0")
        self._count.setToolTip("Number of matching photos versus picked photos.")
        row.addWidget(self._preview)
        row.addWidget(self._select, 1)
        row.addWidget(self._count)
        self.body().addLayout(row)
        self._apply = QPushButton("Apply Geo-location")
        self._apply.setToolTip("Apply geo-location to matching photos.")
        self._apply.setEnabled(False)
        self._apply.clicked.connect(self.apply_gpx.emit)
        self.body().addWidget(self._apply)
        self._set_buttons(0, 0)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("font-weight: bold;")
        return label

    # ---------------------------------------------------------------- the times
    def show_times(self, original: datetime | None, picked: int) -> None:
        """The first picked photo's time: shown as the original and (with the offset, when it is locked) as the date/time."""
        self._old.set_value(original)
        if original is None:
            self._new.set_value(None)
            if not self.locked():
                self._offset.set_value(timedelta(0))
        elif self.locked():
            self._new.set_value(original + self._offset.value())
        else:
            self._new.set_value(original)
            self._offset.set_value(timedelta(0))
        self._apply_offset.setEnabled(picked > 0)
        self._apply_datetime.setEnabled(picked > 0 and original is not None)

    def _time_typed(self) -> None:
        old, new = self._old.value(), self._new.value()
        if old is not None and new is not None:
            self._offset.set_value(new - old)
        self.changed.emit()

    def _offset_typed(self) -> None:
        old = self._old.value()
        if old is not None and self._offset.valid():
            self._new.set_value(old + self._offset.value())
        self.changed.emit()

    def new_time(self) -> datetime | None:
        return self._new.value()

    def offset(self) -> timedelta:
        return self._offset.value() if self._offset.valid() else timedelta(0)

    def locked(self) -> bool:
        return self._lock.isChecked()

    def set_offset(self, value: timedelta) -> None:
        self._offset.set_value(value)

    def clear_offset(self) -> None:
        """After an offset was applied the photos' own times moved: there is nothing left to apply (unless the offset is locked for the next set)."""
        if not self.locked():
            self._offset.set_value(timedelta(0))

    # ---------------------------------------------------------------- the time zone
    def timezone(self) -> str:
        return self._tz_saved

    def _zone_confirm(self) -> None:
        text = self._zone.text().strip()
        if timeshift.zone_ok(text):
            self._tz_saved = "UTC" if text.upper() == "UTC" else text
            settings.save({"map_timezone": self._tz_saved})
            self._zone_mark.setText("")
            self.changed.emit()
        else:
            self._zone.setText(self._tz_saved)
            self._zone_mark.setText("")

    def set_timezone(self, name: str) -> None:
        self._zone.setText(name)
        self._zone_confirm()

    # ---------------------------------------------------------------- the GPX file and its tracks
    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select a GPX track file", self._file.toolTip() or "", "GPX files (*.gpx);;All files (*)")
        if path:
            self.gpx_chosen.emit(path)

    def show_file(self, path: str) -> None:
        self._file.setText(os.path.basename(path))
        self._file.setToolTip(path)

    def set_tracks(self, segments: list[map_gpx.Segment], counts: list[int], zone: str) -> None:
        """Fill the track list (an earlier choice of shown tracks is kept by position when the list has the same length)."""
        keep = self.shown_tracks() if len(segments) == len(self._tracks) else []
        self._tracks = segments
        self._tree.blockSignals(True)
        self._tree.clear()
        for i, seg in enumerate(segments):
            item = QTreeWidgetItem([timeshift.local_text(seg.start, zone), str(seg.count), str(counts[i] if i < len(counts) else 0)])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Checked if i in keep else Qt.CheckState.Unchecked)
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight)
            item.setTextAlignment(2, Qt.AlignmentFlag.AlignRight)
            item.setToolTip(0, f"{timeshift.local_text(seg.start, zone, False)} -> {timeshift.local_text(seg.end, zone, False)} LT\n"
                               f"{timeshift.utc_text(seg.start, False)} -> {timeshift.utc_text(seg.end, False)} UTC" + (f"\n{seg.name}" if seg.name else ""))
            self._tree.addTopLevelItem(item)
        for c in range(3):
            self._tree.resizeColumnToContents(c)
        self._tree.blockSignals(False)
        self._preview.setEnabled(bool(segments))
        self._sync_all_box()

    def set_counts(self, counts: list[int]) -> None:
        self._tree.blockSignals(True)
        for i in range(self._tree.topLevelItemCount()):
            self._tree.topLevelItem(i).setText(2, str(counts[i] if i < len(counts) else 0))
        self._tree.blockSignals(False)

    def shown_tracks(self) -> list[int]:
        return [i for i in range(self._tree.topLevelItemCount()) if self._tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked]

    def set_shown_tracks(self, shown: list[int]) -> None:
        self._tree.blockSignals(True)
        for i in range(self._tree.topLevelItemCount()):
            self._tree.topLevelItem(i).setCheckState(0, Qt.CheckState.Checked if i in shown else Qt.CheckState.Unchecked)
        self._tree.blockSignals(False)
        self._sync_all_box()
        self.tracks_toggled.emit()

    def _track_toggled(self, _item, _column) -> None:
        self._sync_all_box()
        self.tracks_toggled.emit()

    def _all_toggled(self, on: bool) -> None:
        self.set_shown_tracks(list(range(self._tree.topLevelItemCount())) if on else [])

    def _sync_all_box(self) -> None:
        total = self._tree.topLevelItemCount()
        self._all_tracks.blockSignals(True)
        self._all_tracks.setChecked(total > 0 and len(self.shown_tracks()) == total)
        self._all_tracks.blockSignals(False)

    def preview(self) -> bool:
        return self._preview.isChecked()

    def set_matching(self, matching: int, picked: int) -> None:
        """The 'matching/picked' count, and which buttons can be used."""
        self._count.setText(f"{matching}/{picked}")
        self._set_buttons(matching, picked)

    def _set_buttons(self, matching: int, picked: int) -> None:
        offset = self.offset() != timedelta(0)
        self._apply.setText("Apply Offset and Geo-location" if offset else "Apply Geo-location")
        self._apply.setToolTip("Apply the offset and the geo-location to matching photos.\nTwo operations: press Ctrl+Z twice to undo." if offset else "Apply geo-location to matching photos.")
        self._apply.setEnabled(matching > 0)
        self._select.setEnabled(matching > 0 and matching != picked)
