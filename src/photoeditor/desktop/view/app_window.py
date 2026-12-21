import atexit
import dataclasses
import os
import threading
import time
import weakref

import numpy as np
from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QCursor, QDesktopServices, QIcon, QKeySequence
from PyQt6.QtWidgets import (
    QWidgetItem,
    QCheckBox, QTabWidget,
    QStackedWidget, QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow,
    QLineEdit, QMenu, QPlainTextEdit, QTextEdit, QMenuBar, QMessageBox, QProgressDialog, QPushButton, QScrollArea, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from ... import __version__
from ...features import session as session_store
from ...features.updates import logic as update_logic
from ...features.updates import processor
from ...features.browse.logic import list_images_in_folder
from ...features.open_image.logic import SUPPORTED_EXTS
from ...features.open_image.logic import file_dialog_filter
from ...features.datadir import app_data_dir
from ...features.persistence import edit_store, health
from ...features.persistence import export as data_export
from ...features.retouch.logic import DEFAULT_MANUAL_SENSITIVITY
from ...features.tonecurve.logic import DEFAULT_POINTS
from ...features.watermark import layout as wm_layout
from ...features.watermark.logic import is_active as watermark_active
from ...features.whitebalance.logic import luminance_of
from ...theme.tokens import THEME
from ..controller import AppController
from ..export_worker import ExportWorker
from ..update_worker import UpdateCheckWorker
from .bevel_widgets import thin_sunken_panel
from .collapsible_panel import CollapsiblePanel
from .contrast_panel import ContrastToolPanel
from .denoise_panel import ChromaDenoiseToolPanel
from .local_contrast_panel import LocalContrastToolPanel
from .color_mixer_panel import ColorMixerToolPanel
from .color_toning_panel import ColorToningToolPanel
from .edge_bleed_panel import EdgeBleedPanel
from .edge_color_panel import EdgeColorPanel
from ...features.grainsharp import logic as gs_logic
from .grain_report_dialog import GrainReportDialog
from .blend_box import BlendBox
from .grainsharp_panel import GrainSharpeningPanel
from .altprocess_panel import AltProcessPanel
from ..mask_blend import BLENDABLE
from .halation_panel import HalationPanel
from .carrier_panel import CarrierPanel
from .color_balance_rgb_panel import ColorBalanceRgbPanel
from .contrast_equalizer_panel import ContrastEqualizerPanel
from .diffuse_panel import DiffuseSharpenPanel
from .tone_equalizer_panel import ToneEqualizerPanel
from .module_search import ModuleSearch
from .quick_tab import QuickTab
from .classroom_view import ClassroomView
from .slideshow_view import SlideshowView
from .map_view import MapHost, MapView
from .conflict_badge import ConflictBadge
from ...features.modconflicts import logic as conflict_logic
from ...features.geometry import aicrop as ai_crop_module
from .lab_look_panel import LabLookToolPanel
from .print_response_panel import PrintResponseToolPanel
from ...features.metadata.source_exif import read_exif_from_file
from .contact_sheet_dialog import ContactSheetDialog
from .credits_dialog import CreditsDialog
from .version_dialog import VersionDialog
from .finishing_panel import FinishingPanel
from ..keybinds import KeyMap
from ...features.persistence.consolidate import ensure_ready as ensure_data_ready
from .settings_dialog import SettingsDialog
from .snapshots_panel import SnapshotsPanel
from .versions_panel import VersionsPanel
from .quick_tag_dialog import QuickTagDialog
from .tagging_panel import TaggingPanel
from .tags_panel import TagsPanel
from .shortcuts_dialog import ShortcutsDialog, build_sections
from ..contactsheet_worker import ContactSheetWorker
from ..peaking_worker import PeakingWorker
from ..library_worker import LibraryIndexWorker
from ..live_folder import LiveFolder
from ...features.library import query as library_query
from ...features.export import logic as export_logic
from ...features.proofs import logic as proof_logic
from ...features.keybinds import logic as key_logic
from ...features.settings import logic as app_settings
from ...features.slideshow import logic as slideshow_logic
from ...theme import runtime as theme_runtime
from ...features.library.index import LibraryIndex, read_record
from ...features import gpu as gpu_config
from ...features.gpu import pipeline as gpu_pipeline
from ...features.gpu import colorbalance as gpu_colorbalance
from ...features.gpu import diffuse as gpu_diffuse
from ...features.gpu import contrasteq as gpu_contrasteq
from ...features.livefolder import filing as live_filing
from ...features.livefolder import logic as live_logic
from ...features.focuspeaking.logic import overlay_from_levels
from ...features.whitebalance.logic import range_overlay, range_share
from ...features.contactsheet.logic import SheetOptions
from ...features.metadata.roll import RollCard
from .roll_card_panel import RollCardTab
from .canister_panel import CanisterWatermarkPanel
from .watermark_panel import WatermarkPanel
from . import wheel_guard
from .color_tool_panel import ColorToolPanel
from .crop_tool_panel import CropToolPanel
from .debug_mode import DebugController
from .exposure_tool_panel import ExposureToolPanel
from .filmstrip import Filmstrip
from .flatfield_panel import FlatFieldPanel
from .histogram_panel import STYLES as HISTOGRAM_STYLES
from .histogram_panel import HistogramPanel
from .mini_histogram import MiniHistogram, PanelMorph
from .history_panel import HistoryPanel
from .app_icon import APP_NAME, app_icon
from . import panel_icons
from .icons import eyedropper_cursor
from .image_view import ImageView
from .import_window import ImportWindow
from .library_folder_actions import LibraryFolderActions
from .library_panel import LibraryPanel
from .lighttable_view import LighttableView
from ..paths import old_thumbnail_dirs, system_thumbnail_dir, thumbnail_cache_dir
from .uninstall_dialog import UninstallDialog
from .advanced_preset_dialog import AdvancedPresetDialog
from .batch_settings_dialog import BatchSettingsDialog
from .ai_dust_panel import AiDustPanel
from ...features.dustmodules import logic as dustmods_logic
from ...features.filmdust.engine_install import home as engine_install_home
from .dust_modules_panel import DustGuardPanel, FilmDustPanel, IrDustPanel
from .look_presets_panel import LookPresetsPanel
from .watermark_variables_dialog import WatermarkVariablesDialog
from .preset_sharing import PresetSharing
from .error_marks_panel import ErrorMarksPanel
from .dividers import insert_before_headings
from ...features.errormarks import logic as error_marks_logic
from ...features.presettree import logic as preset_tree
from .module_menu import ModuleMenus
from .loading_overlay import LoadingOverlay
from ...features.masks import properties as mask_properties
from ...features.retouchdt import dwt as rt_dwt
from ...features.instances import logic as inst_logic
from .instance_panel import InstancePanel
from .mask_editor import MaskEditor
from .mask_manager import MaskManagerPanel
from .retouch_panel import RetouchPanel
from .negative_tool_panel import NegativeToolPanel
from .scientific_panel import AdvancedPanels
from .merge_dialog import MergeDialog
from .stitch_dialog import StitchDialog
from .trichrome_dialog import TrichromeDialog
from .removal_dialogs import RemovedPhotosDialog, confirm_delete_from_disk
from . import module_style
from .bug_report_dialog import BugReportDialog
from .bevel_widgets import CaptionButton
from ...features.scopes import logic as scope_logic
from . import fold
from .scope_view import ScopeView, ZoneStrip
from .tab_header import dress_tab
from ..scan_controller import ScanController
from .scan_panels import PrescanDialog, ScanOutputPanel, ScanSetupPanel, ScannerPanel
from .segmented import SegmentedControl, add_steppers_in
from .theme_layout import ThemeLayout
from .pick_better_dialog import PickBetterDialog
from .slider_row import SliderRow
from .find_dialog import FindDialog
from ...features.find import logic as find_logic
from ..bulk_crop import BulkCropWorker, count_cropped
from .duplicates_dialog import DuplicatesDialog
from ...features.library import duplicates as photo_duplicates
from ...features import platform
from ...features.library import removal as photo_removal
from .roll_check_dialog import RollCheckDialog
from .sharpness_dialog import SharpnessDialog
from .rebate_dialog import RebateDialog
from .characterization_dialog import CharacterizationDialog
from .profile_dialogs import ABCompareDialog, ProfilesDialog, SetupsDialog
from ...features.densitometry import film_profile as fp
from ...features.densitometry import view_model as dens_view_model
from ..settings_store import qsettings
from ...features.densitometry import analysis as dens_analysis
from .dust_panel import DustToolPanel
from .export_panel import ExportPanel
from .shadows_highlights_panel import ShadowsHighlightsToolPanel
from .sharpening_panel import SharpeningToolPanel
from .stats_panel import ChannelStatsPanel
from .title_bar import TitleBar
from .tone_curve_panel import ToneCurveToolPanel
from .film_reference_dialog import FilmReferenceDialog
from .ai_models_dialog import AiModelsDialog
from .light_check_dialog import LightCheckDialog
from .tether_window import TetherWindow
from .tool_rail import SlideOutPanel, ToolRail
from ...features.geometry.stabilize import stabilize as stabilize_rect
from .plugin_host import WindowPluginHost
from .plugin_log_window import PluginLogWindow
from ...plugins.manager import PluginManager
from .window_frame import CursorSyncFilter, WindowFrame

_SIDEBAR_WIDTH = 300
_LEFT_WIDTH = 300
_ZOOM_PRESETS = (25, 50, 85, 100, 150)
_TOOL_LIST_MIN_HEIGHT = 240
_TOOL_LIST_MIN_WIDTH = 260

_live_windows: "weakref.WeakSet[AppWindow]" = weakref.WeakSet()


@atexit.register
def _destroy_live_windows() -> None:
    """Tear down any AppWindow still alive when the interpreter exits."""
    for window in list(_live_windows):
        try:
            controller = getattr(window, "controller", None)
            if controller is not None:
                controller.shutdown()
            sip.delete(window)
        except RuntimeError:
            pass


READINGS_KEY = "histogram/Readings"      # the fold of figures inside the histogram panel (remembered like the module sections)


class _ToolListScroll(QScrollArea):
    """A QScrollArea that sizes itself to its content's natural height, up
    to its own maximumHeight, instead of QAbstractScrollArea's tiny built-in
    default sizeHint (~64px) - without this override the Tone
    dropdown squashed down to a sliver and started scrolling immediately
    even with both tools expanded and plenty of room to just show them.

    The sizeHint() override alone isn't enough: QAbstractScrollArea manages
    its scrolled widget outside the normal QLayout parent-child chain, so a
    tool's own updateGeometry() (fired every frame of its collapse/expand
    animation) bubbles up only as far as that widget and stops there - it
    never reaches this scroll area to make it re-query its own sizeHint.
    Catching the LayoutRequest event the scrolled widget gets in that
    situation, and forwarding our own updateGeometry() from it, closes that
    gap and lets the resize continue bubbling up to the tool rail's row."""

    def setWidget(self, widget: QWidget) -> None:
        super().setWidget(widget)
        if widget is not None:
            widget.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(watched, event)

    def sizeHint(self) -> QSize:
        widget = self.widget()
        if widget is None:
            return super().sizeHint()
        hint = widget.sizeHint()
        # (a tab taller than it may be gets a scroll bar, which takes its share of the width: without it the content was wider than what was left and its right side was clipped)
        bar = self.verticalScrollBar().sizeHint().width() if (hint.height() > self.maximumHeight() or self.verticalScrollBar().isVisible()) else 0
        return QSize(hint.width() + bar, min(hint.height(), self.maximumHeight()))


class _SidebarPane(QWidget):
    """The right-hand pane: the histogram (with its Readings fold) and the search box frozen at the top, the tools scrolling below. The frozen histogram may be as tall as it is, but not so tall
    that the tools are left without room (the Readings fold open in a short window): it is held to what is left after the search box and a strip for the tools, and scrolls inside itself past that."""

    TOOLS_STRIP = 110       # at least this much of the pane stays for the tools

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._frozen: QScrollArea | None = None
        self._search: QWidget | None = None

    def hold(self, frozen: QScrollArea, search: QWidget) -> None:
        self._frozen, self._search = frozen, search
        self._cap()

    def _cap(self) -> None:
        if self._frozen is None or self._search is None:
            return
        room = self.height() - self._search.sizeHint().height() - self.TOOLS_STRIP - 3 * THEME.space_md
        self._frozen.setMaximumHeight(max(180, room))
        self._frozen.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._cap()


class _ClickableLabel(QLabel):
    """A QLabel that also acts as a button - used for the zoom readout, which opens a preset menu on click."""

    clicked = pyqtSignal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


_TEXT_ENTRY = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)


def _typing_in_field() -> bool:
    """True while the keyboard focus is in something you type into - a line, a multi-line note, a number box or an editable dropdown
    (whose editor is a line edit inside it). Single keys like R must be letters there, not commands."""
    if QApplication.activePopupWidget() is not None:
        return True
    widget = QApplication.focusWidget()
    for _ in range(3):
        if widget is None:
            return False
        if isinstance(widget, _TEXT_ENTRY) or (isinstance(widget, QComboBox) and widget.isEditable()):
            return True
        widget = widget.parentWidget()
    return False


def _arrows_belong_to_focus(filmstrip_list) -> bool:
    """True when the arrow keys do something where the keyboard focus is (a list, a slider, a dropdown...) and must be left to it. The
    filmstrip's own list is the exception: arrows there step through the roll."""
    widget = QApplication.focusWidget()
    if widget is None or widget is filmstrip_list:
        return False
    return isinstance(widget, (QAbstractItemView, QAbstractSlider, QComboBox)) or any(isinstance(p, QComboBox) for p in (widget.parentWidget(),))


_ROLL_KEYS = {"prev_photo": Qt.Key.Key_Left, "next_photo": Qt.Key.Key_Right, "first_photo": Qt.Key.Key_Home, "last_photo": Qt.Key.Key_End}
_PHOTO_ACTIONS = ("flag_rejected", "flag_keeper", "flag_clear", "fit_100", "rotate_left", "rotate_right", "flip_h", "flip_v")   # (and the ratings and the roll keys): what a key does to the photo that is open


def _is_photo_action(action: str) -> bool:
    return action in _PHOTO_ACTIONS or action in _ROLL_KEYS or action.startswith("rating_")


class _HotkeyFilter(QObject):
    """Installed on the whole application (see AppWindow.__init__) so these
    keys work no matter which child widget currently has focus - a plain
    keyPressEvent override on AppWindow wouldn't see the key at all once a
    focusable child (a button, the graph) grabs it first, and Qt's own
    focus-traversal machinery swallows Tab before that. Same app-wide-filter
    pattern EthanDailyClocker uses for its resize cursor.

    Which key does what is up to the user (Settings > Keybinds; see desktop/keybinds.py). By default: Tab collapses/expands the sidebar; [ and ]
    rotate the image; hold backslash to see the original scan; R / K / U reject, keep and unflag; 0-5 rate; the arrow keys, Home and End step
    through the roll; Z toggles fit and 100%. None of them fire while you are typing in a field (see _typing_in_field).

    A key for the open photo (rotate, rate, flag, step) pressed while another photo is opening is held and applied once it has opened: it would otherwise be delivered to
    the photo going out - which keeps the turn - and the new one would not get it."""

    def __init__(self, window: "AppWindow"):
        super().__init__(window)
        self._window = window
        self._held: list[str] = []   # keys pressed while a photo was opening, in order
        window.controller.loading_finished.connect(self._replay)

    def eventFilter(self, watched, event) -> bool:
        window = self._window
        if event.type() == QEvent.Type.ShortcutOverride and window.isActiveWindow() and self._settings_key_not_for_the_field(event):
            event.ignore()      # the line or number box would swallow Ctrl+C / Ctrl+V as text; let them reach the menu's Copy / Paste Settings
            return True
        if theme_runtime.BUSY or event.type() == QEvent.Type.KeyRelease:
            return False
        if event.type() != QEvent.Type.KeyPress or not window.isActiveWindow():
            return False
        if _typing_in_field():
            return False
        if event.key() == Qt.Key.Key_Escape and window.view_name() == "editor" and window.loupe_active():
            window.toggle_loupe()
            return True
        if event.key() == Qt.Key.Key_Escape and not window.lighttable_active() and (window.split_active() or window.proof_active()):
            window.set_split(False)
            window.close_proof()
            return True
        if event.key() == Qt.Key.Key_Escape and window.view_name() == "editor" and window.stop_current_tool():
            return True
        action = window.keys().action_for(event)
        if action is None:
            return False
        repeat = event.isAutoRepeat()
        if action == "quick_tag":
            if not repeat:
                window.quick_tag()
            return True
        if action in ("workbench", "editor"):
            if not repeat:
                window.set_view("lighttable" if action == "workbench" else "editor")
            return True
        if window.view_name() not in ("editor", "lighttable"):
            return False   # Slideshow, Maps, Classroom: the editor's keys (arrows step the roll, 0-5 rate) must not act on a photo that is not on screen
        if window.lighttable_active():
            if action == "shortcuts_help":
                window.show_shortcuts()
                return True
            return window.lighttable_action(action)
        if action == "split_view":
            if not repeat:
                window.set_split(not window.split_active())
            return True
        if action == "grain_focuser":
            if not repeat:
                window.toggle_loupe()
            return True
        if action in ("test_strip", "ring_around"):
            if not repeat:
                window.toggle_proof("strip" if action == "test_strip" else "ring")
            return True
        if action == "toggle_panels":
            window.toggle_panels()
            return True
        if action == "shortcuts_help":
            window.show_shortcuts()
            return True
        if not _is_photo_action(action):
            return False
        if action in _ROLL_KEYS and _arrows_belong_to_focus(window.filmstrip_list()):
            return False
        if window.controller.opening:   # a photo is still opening: the key would land on the one going out (and stay there), so it waits and is replayed once the new one is open
            if not repeat:
                self._held.append(action)
            return True
        window.run_photo_action(action)
        return True

    @staticmethod
    def _settings_key_not_for_the_field(event) -> bool:
        """True for Ctrl+C / Ctrl+V (also with Shift) while focus is in a one-line box that has nothing to copy or paste: the keys then copy and paste the
        photo's settings, as in darktable, instead of doing nothing because the box (the zoom box, a slider's number) held them. A box keeps the keys when
        it has selected text to copy, or text on the clipboard it could take (a number box only when that text is a number)."""
        mods = event.modifiers()
        if event.key() not in (Qt.Key.Key_C, Qt.Key.Key_V) or not mods & Qt.KeyboardModifier.ControlModifier or mods & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
            return False
        focus = QApplication.focusWidget()
        spin = focus.parentWidget() if isinstance(focus.parentWidget(), QAbstractSpinBox) else (focus if isinstance(focus, QAbstractSpinBox) else None) if focus is not None else None
        if spin is None and not isinstance(focus, QLineEdit):
            return False        # a multi-line note keeps them; everything else never held them
        edit = spin.lineEdit() if spin is not None else focus
        if edit is None or edit.isReadOnly() and event.key() == Qt.Key.Key_V:
            return edit is not None
        if event.key() == Qt.Key.Key_C:
            return not edit.hasSelectedText()
        text = QApplication.clipboard().text().strip()
        if not text:
            return True
        if spin is None:
            return False
        try:
            float(text.replace(",", ".").rstrip("%"))
        except ValueError:
            return True
        return False

    def _replay(self) -> None:
        if self._held:
            QTimer.singleShot(0, self._drain)   # from the event loop, not from inside the open that has just finished

    def _drain(self) -> None:
        window = self._window
        while self._held and not window.controller.opening:
            action = self._held.pop(0)
            if window.view_name() == "editor":
                window.run_photo_action(action)
        if not window.controller.opening:
            self._held.clear()


# the views the buttons in the menu bar's corner switch between: the page each shows in the window's stack
_VIEW_PAGES = {"editor": 0, "lighttable": 1, "slideshow": 2, "maps": 3, "classroom": 4}


class AppWindow(QMainWindow):
    """The app's root window - runs full screen (showMaximized, see __main__.py) with a Win98 menu bar at the top."""

    def __init__(self):
        ensure_data_ready()
        super().__init__()
        module_style.STYLE.apply(app_settings.load())
        wheel_guard.install()   # the wheel changes a slider, number box or drop-down only once it has been clicked
        _live_windows.add(self)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(480, 360)

        self._import_window: ImportWindow | None = None
        self._sidebar_last_width = _SIDEBAR_WIDTH
        self._left_last_width = _LEFT_WIDTH
        self._panels_hidden = False
        self._export_worker = None
        self._sheet_worker = None
        self._quick_export = False
        self._index_worker = None
        self._folder_actions = LibraryFolderActions(self)   # the Library lists' New / Rename / Delete Folder and Remove from Library
        self._live = LiveFolder(self)
        self._live_session: list[str] = list(app_settings.get("live_session"))   # photos that arrived in a hotstack folder and are not filed yet
        self._live_aside: list[str] = list(app_settings.get("live_aside"))       # the photos of it that were retaken, set aside
        self._retake: str | None = None                                          # the photo the next arrival replaces
        self._retake_note = ""                                                   # why a retake could not be done, for the arrival's message
        self._update_worker = None
        self._export_paths_override: list[str] = []
        self._peaking_request = 0
        self._peaking_levels = None
        self._peaking_workers: list = []
        self._peaking_timer = QTimer(self)
        self._peaking_timer.setSingleShot(True)
        self._peaking_timer.setInterval(150)
        self._peaking_timer.timeout.connect(self._run_peaking)
        self._split = False
        self._proof_kind: str | None = None
        self._proof_renders: list = []
        self._proof_rotation = 0
        self._keys = KeyMap()
        self._base_pick_image = None
        self._pick_kind = "base"
        self._viewer_profile = str(qsettings().value("sensitometry/viewer_profile", "") or "")
        self._probe_image = None
        self._region_drawing = False
        self._measure_timer = QTimer(self)
        self._measure_timer.setSingleShot(True)
        self._measure_timer.setInterval(300)
        self._measure_timer.timeout.connect(self._run_measurement)
        self._session = session_store.load()
        self._open_tab = ""
        self._plugin_manager: PluginManager | None = None
        self._plugin_host: WindowPluginHost | None = None
        self._plugin_log: PluginLogWindow | None = None
        self._plugins_panel = None
        self._plugin_edit_quiet_until = 0.0
        self._filmstrip_folder = ""
        self.setAcceptDrops(True)

        self.controller = AppController()
        self.controller.file_changed.connect(self._on_file_changed)
        self.controller.image_adjusted.connect(self._on_image_adjusted)
        self.controller.image_preview_changed.connect(self._on_image_preview_changed)
        self.controller.file_load_failed.connect(self._on_file_load_failed)
        self.controller.history_changed.connect(self._on_history_changed)
        self.controller.image_adjusted.connect(self._queue_peaking)
        self.controller.image_preview_changed.connect(self._queue_peaking)
        self.controller.reverted.connect(self._on_reverted)
        self.controller.hq_busy_changed.connect(self._on_hq_busy)
        for signal in (self.controller.image_adjusted, self.controller.history_changed, self.controller.file_changed, self.controller.reverted):
            signal.connect(self._refresh_conflicts)

        frame = WindowFrame()
        self._window_frame = frame
        frame.layout().addWidget(TitleBar(APP_NAME), 0)

        self._cursor_sync = CursorSyncFilter(frame)
        QApplication.instance().installEventFilter(self._cursor_sync)

        self._menubar = self._build_menu()
        frame.layout().addWidget(self._menubar, 0)
        self._build_ui()
        self._lighttable = LighttableView(thumbnail_cache_dir())
        self._lighttable.set_key_resolver(self._keys.action_for)
        self._view_stack = QStackedWidget()
        self._view_stack.addWidget(self._splitter)
        self._view_stack.addWidget(self._lighttable)
        self._slideshow = SlideshowView(self.controller.db_path)
        self._slideshow.set_sources({"shown": self._slideshow_shown, "selected": self._slideshow_selected, "folder": self._slideshow_folder})
        self._view_stack.addWidget(self._slideshow)
        self._maps = MapView(self._map_host())   # the map of where photos were taken, after darktable's map view
        self._view_stack.addWidget(self._maps)
        self._classroom = ClassroomView()   # the built-in guide: lessons from the basics of photography to every tool
        self._classroom.set_shortcuts_provider(lambda: build_sections(self._keys.all()))
        self._classroom.module_requested.connect(self.show_module)
        self._view_stack.addWidget(self._classroom)
        frame.layout().addWidget(self._view_stack, 1)
        self._lighttable.open_requested.connect(self.open_in_editor)
        self._lighttable.rate_requested.connect(self._on_lighttable_rate)
        self._lighttable.tags_requested.connect(lambda paths, add, remove: self.controller.set_tags_for(paths, add, remove))
        self._wire_tagging(self._lighttable.tagging)
        self._lighttable.selection_changed.connect(self._refresh_tagging)
        self._refresh_known_tags()
        self.controller.tag_dictionary_changed.connect(self._refresh_tagging)
        self.controller.file_changed.connect(self._refresh_tagging)
        self._lighttable.flag_requested.connect(self._on_lighttable_flag)
        self._lighttable.export_requested.connect(self.export_selected)
        self._lighttable.copy_settings_requested.connect(self.controller.copy_settings_from_path)
        self._lighttable_paste = lambda paths: self.controller.paste_settings_to_paths(paths) and self._lighttable_reload_rows()
        self._lighttable.paste_settings_requested.connect(self._lighttable_paste)
        self._lighttable.set_settings_requested.connect(self._on_set_settings)
        self._lighttable.refresh_requested.connect(lambda: self.lighttable_refresh(force=True))
        self._lighttable.reveal_requested.connect(self._reveal_in_folder)
        self._lighttable.remove_requested.connect(self.remove_photos)
        self._lighttable.copy_requested.connect(self.make_virtual_copies)
        self._lighttable.collection_save_requested.connect(self._on_collection_save)
        self._lighttable.collection_delete_requested.connect(self._on_collection_delete)
        self._lighttable.set_collections(edit_store.list_collections(self.controller._db))
        self._lighttable.set_library_visible(app_settings.get("workbench_library"))
        self._lighttable.library_panel.root_removed.connect(self._on_workbench_root_removed)
        self._lighttable.library_panel.root_added.connect(self._on_workbench_root_added)
        self._lighttable.library_panel.sort_changed.connect(lambda mode: self._library_panel.apply_sort(mode))
        self._folder_actions.connect(self._lighttable.library_panel)
        self._lighttable.delete_requested.connect(self.delete_photos)
        self._lighttable.move_requested.connect(self._folder_actions.move_photos)
        self._lighttable.removed_list_requested.connect(self.show_removed_photos)
        self._lighttable.duplicates_requested.connect(self.find_duplicates)
        self._live.arrived.connect(self._on_live_arrived)
        self._lighttable.library_panel.hotstack_requested.connect(self._on_hotstack_requested)
        self._lighttable.selection_changed.connect(self._refresh_hotstack_ui)
        self.controller.file_changed.connect(self._refresh_hotstack_ui)
        self._lighttable.live_editor_toggled.connect(lambda on: app_settings.save({"live_open_editor": on}))
        self._lighttable.set_live_editor(app_settings.get("live_open_editor"))
        self._lighttable.finish_requested.connect(self.finish_live_session)
        self._lighttable.date_folder_requested.connect(self.choose_live_date_folder)
        self._lighttable.date_folder_reset_requested.connect(lambda: self.set_live_date_folder(""))
        self._lighttable.clear_folder_toggled.connect(lambda on: app_settings.save({"live_clear_folder": on}))
        self._lighttable.set_clear_folder(app_settings.get("live_clear_folder"))
        self._lighttable.set_date_folder(app_settings.get("live_date_folder"))
        self._lighttable.retake_requested.connect(self.arm_retake)
        self.controller.rating_changed.connect(lambda path, stars: self._lighttable.update_item(library_query.norm(path), rating=stars))
        self.controller.flag_changed.connect(lambda path, flag: self._lighttable.update_item(library_query.norm(path), flag=flag))
        self.controller.history_changed.connect(self._mark_lighttable_edited)

        self._preset_sharing = PresetSharing(self.controller, self)
        self._module_menus = ModuleMenus(self.controller, self, self._preset_sharing)
        for key, panel in (
            ("exposure", self._exposure_tool), ("contrast", self._contrast_tool), ("printresponse", self._print_response_tool), ("lablook", self._lab_look_tool), ("colormixer", self._color_mixer_tool), ("colortoning", self._color_toning_tool), ("edgebleed", self._edge_tool), ("edgecolor", self._edge_color_tool), ("halation", self._halation_tool), ("carrier", self._carrier_tool), ("tonecurve", self._curve_tool),
            ("shadows_highlights", self._shadows_highlights_tool), ("color", self._color_tool), ("sharpening", self._sharpening_tool), ("grainsharp", self._grainsharp_tool),
            ("altprocess", self._altprocess_tool), ("diffuse", self._diffuse_tool), ("contrasteq", self._contrast_eq_tool), ("toneequalizer", self._tone_eq_tool), ("colorbalancergb", self._color_balance_tool),
            ("localcontrast", self._local_contrast_tool), ("denoise", self._denoise_tool), ("negative", self._negative_tool),
            ("watermark", self._watermark_tool), ("canisterwm", self._canister_tool), ("finishing", self._finishing_tool),
        ):
            self._module_menus.attach(panel, key)
            add_steppers_in(panel)   # ‹ › either side of each of its dropdowns
            if key in BLENDABLE:
                self._add_blend_box(key, panel)
        for panel in (self._crop_tool, self._dust_tool, self._retouch_tool, self._ai_dust_tool, self._dust_guard_tool, self._film_dust_tool, self._ir_dust_tool, self._error_marks_panel, self._flatfield_tool):
            add_steppers_in(panel)
        folded = fold.folded_state()   # the titled groups inside a module fold, as in NegPy's modules
        self._negative_tool.restore_folds(folded, fold.remember)      # (the Negative module's groups are its numbered steps: they fold themselves, the same way)
        for scope, panel, start_closed in (("lablook", self._lab_look_tool, ()), ("crop", self._crop_tool, ()), ("edgebleed", self._edge_tool, ()),
                                           ("canisterwm", self._canister_tool, ()), ("watermark", self._watermark_tool, ())):
            for section in fold.fold_sections(panel.body(), scope, folded, start_closed):
                section.folded.connect(fold.remember)
        for signal in (
            self.controller.module_presets_changed, self.controller.modules_enabled_changed, self.controller.history_changed, self.controller.image_adjusted,
            self.controller.image_preview_changed, self.controller.reverted, self.controller.file_changed,
        ):
            signal.connect(self._module_menus.refresh)
        for signal in (self.controller.masks_changed, self.controller.history_changed, self.controller.reverted, self.controller.file_changed):
            signal.connect(self._refresh_blend_boxes)   # (not on every slider tick: that would put a slider back under the hand that is dragging it)
        self._mask_editor = MaskEditor(self.controller, self._image_view, self._blend_boxes, self._mask_manager, before_start=self._end_picture_tools, parent=self)
        self._mask_editor.ai_models_requested.connect(self.show_ai_models)
        self._wire_mask_manager()
        self._wire_retouch()
        self._wire_extra_power()
        self._wire_instances()
        self._wire_module_marks()

        self._filmstrip = Filmstrip()
        self._filmstrip.image_selected.connect(self.controller.open_file)
        self._filmstrip.remove_requested.connect(self.remove_photos)
        self._filmstrip.retake_requested.connect(self.arm_retake)
        self._filmstrip.set_retake_filter(self._path_in_hotstack)
        self._filmstrip.crop_roll_requested.connect(lambda: self.bulk_crop("auto"))
        self._filmstrip.reset_crops_requested.connect(lambda: self.bulk_crop("reset"))
        self._filmstrip.undo_roll_requested.connect(self.undo_roll_action)
        self.controller.roll_undo_changed.connect(self._refresh_roll_undo)
        self._bulk_worker = None
        self._filmstrip.delete_requested.connect(self.delete_photos)
        self._filmstrip.rate_requested.connect(self._on_lighttable_rate)
        self._filmstrip.flag_requested.connect(self._on_lighttable_flag)
        self._filmstrip.paste_requested.connect(lambda paths: self._lighttable_paste(paths))
        self._filmstrip.set_settings_requested.connect(self._on_set_settings)
        self._filmstrip.combine_requested.connect(self._on_trichrome)
        self._filmstrip.set_paste_filter(lambda: self.controller._copied_look is not None)
        self._filmstrip.move_requested.connect(self._folder_actions.move_photos)
        self.controller.flag_changed.connect(self._filmstrip.set_flag)
        self.controller.rating_changed.connect(self._filmstrip.set_rating)
        self.controller.notice.connect(self._coord_label.setText)
        frame.layout().addWidget(self._filmstrip, 0)

        self.setCentralWidget(frame)

        self._loading_overlay = LoadingOverlay(frame)
        self.controller.loading_started.connect(lambda: self._loading_overlay.show_over(frame))
        self.controller.loading_finished.connect(self._loading_overlay.hide)

        self._hotkey_filter = _HotkeyFilter(self)
        QApplication.instance().installEventFilter(self._hotkey_filter)
        self.apply_keybinds()
        self._apply_tab_settings()

        self._debug_controller = DebugController(self)
        QApplication.instance().installEventFilter(self._debug_controller)
        self._debug_action.toggled.connect(self._debug_controller.set_enabled)
        for panel in self.findChildren(CollapsiblePanel):
            insert_before_headings(panel.body())  # a thin line in front of each section heading inside a module
        self._apply_hotstack()
        self._apply_gpu_settings()
        self._start_plugins()
        self._quick_sync()
        self._theme_layout = ThemeLayout(
            self, panels={"library": self._library_panel, "tagging": self._tagging_panel, "history": self._history_panel, "masks": self._mask_manager, "snapshots": self._snapshots_panel,
                          "versions": self._versions_panel, "presets": self._presets_panel, "export": self._export_panel},
            left_column=self._left_tools_col, splitter=self._splitter, side_panes=(self._left_scroll, self._sidebar_pane), rail=self._tool_rail, rail_row=self._tool_row,
            frame_layout=self._window_frame.layout(), filmstrip=self._filmstrip)
        self._theme_layout.apply(first=True)

    def apply_theme(self) -> None:
        """A theme was put in force: the window is arranged as it says (which panels, in what order, on which side; the tool rail; the filmstrip)."""
        layout = getattr(self, "_theme_layout", None)
        if layout is not None:
            layout.apply()

    # ------------------------------------------------------------ plugins
    def _start_plugins(self) -> None:
        """Create the plugin manager over this window and load the plugins that are switched on (each of them starts switched off)."""
        self._plugin_host = WindowPluginHost(self, self._plugins_menu, self._plugin_menu_anchor, self._tab_columns, self._plugin_tab_changed)
        self._plugin_manager = PluginManager(self._plugin_host, __version__, parent=self)
        self._plugin_manager.record_added.connect(self._on_plugin_record)
        self._plugin_edit_timer = QTimer(self)
        self._plugin_edit_timer.setSingleShot(True)
        self._plugin_edit_timer.setInterval(150)
        self._plugin_edit_timer.timeout.connect(lambda: self._plugin_emit("edit_changed", {"path": self.controller.state.image_path or ""}))
        self.controller.file_changed.connect(self._on_plugin_photo_opened)
        self.controller.image_adjusted.connect(self._on_plugin_edit_changed)
        self._plugin_manager.load_enabled()
        QTimer.singleShot(0, lambda: self._plugin_emit("app_started", {}))

    def _plugin_emit(self, event: str, payload: dict) -> None:
        if self._plugin_manager is not None:
            self._plugin_manager.emit(event, payload)

    def _on_plugin_photo_opened(self) -> None:
        path = self.controller.state.image_path
        if path:
            self._plugin_emit("photo_opened", {"path": path, "name": os.path.basename(path), "folder": os.path.dirname(path)})

    def _on_plugin_edit_changed(self) -> None:
        """The edit moved (sliders, undo, presets): tell the plugins once it has settled. Edits a plugin made itself are not announced, so it cannot trigger itself."""
        if time.monotonic() < self._plugin_edit_quiet_until or self._plugin_manager is None:
            return
        self._plugin_edit_timer.start()

    def plugin_edit_made(self) -> None:
        """Called by the plugin host after a plugin changed the edit: the changes that follow (they arrive a moment later) are not announced."""
        self._plugin_edit_quiet_until = time.monotonic() + 0.8
        self._plugin_edit_timer.stop()

    def _plugin_tab_changed(self, tab: str, count: int) -> None:
        """A tool tab gained or lost a plugin module. The Plugins tab only shows while it has one."""
        self._quick_sync()
        if tab != "plugins":
            return
        self._tool_rail.set_tab_visible("plugins", count > 0)
        if count == 0 and self._plugins_panel is not None and self._plugins_panel._is_open:
            self._tool_rail.set_tab_checked("plugins", False)
            self._on_tool_tab_toggled("plugins", False)

    def _apply_plugin_choices(self, choices: dict) -> None:
        manager = self._plugin_manager
        if manager is None:
            return
        for plugin_id, wanted in choices.items():
            entry = manager.entry(plugin_id)
            if entry is not None and entry.enabled != wanted:
                manager.set_enabled(plugin_id, wanted)

    def set_plugin_output_visible(self, visible: bool) -> None:
        """View > Plugin Output: show or hide the window with the plugins' output."""
        if self._plugin_manager is None:
            return
        if visible:
            if self._plugin_log is None:
                self._plugin_log = PluginLogWindow(self._plugin_manager.logbook, self)
                self._plugin_log.closed.connect(lambda: self._plugin_output_action.setChecked(False))
            self._plugin_log.show()
            self._plugin_log.raise_()
            self._plugin_log.activateWindow()
        elif self._plugin_log is not None:
            self._plugin_log.hide()
        if self._plugin_output_action.isChecked() != visible:
            self._plugin_output_action.setChecked(visible)

    def _on_plugin_record(self, record) -> None:
        if self._plugin_log is not None:
            self._plugin_log.add_record(record)

    def _shutdown_plugins(self) -> None:
        if self._plugin_manager is not None:
            self._plugin_emit("app_closing", {})
            self._plugin_manager.shutdown()
        if self._plugin_log is not None:
            self._plugin_log.close()


    def _build_menu(self) -> QMenuBar:
        menubar = QMenuBar()

        file_menu = menubar.addMenu("File")
        open_action = QAction("Open Image...", self)
        open_action.triggered.connect(self._open_file)
        file_menu.addAction(open_action)

        open_folder_action = self._open_folder_action = QAction("Open Folder...", self)
        open_folder_action.setToolTip("Load a whole roll into the filmstrip")
        open_folder_action.triggered.connect(self._open_folder_dialog)
        file_menu.addAction(open_folder_action)
        self._recent_menu = file_menu.addMenu("Open Recent")
        self._recent_menu.aboutToShow.connect(self._fill_recent_menu)

        quick_export_action = self._quick_export_action = QAction("Quick Export", self)
        quick_export_action.setToolTip("Export the open image with the highlighted export preset")
        quick_export_action.triggered.connect(self.quick_export)
        file_menu.addAction(quick_export_action)

        self._contact_sheet_action = QAction("Contact Sheet (PDF)...", self)
        self._contact_sheet_action.setToolTip("Every frame of this roll on printable pages, with its roll details, frame numbers, stars and flags")
        self._contact_sheet_action.triggered.connect(self._on_contact_sheet)
        file_menu.addAction(self._contact_sheet_action)

        self._remove_open_action = QAction("Remove Open Photo from Workbench", self)
        self._remove_open_action.setToolTip("Take the open photo off the Workbench and the filmstrip. The file stays on disk.")
        self._remove_open_action.triggered.connect(lambda: self._photo_action_for_open(self.remove_photos))
        file_menu.addAction(self._remove_open_action)
        self._delete_open_action = QAction("Delete Open Photo from Disk...", self)
        self._delete_open_action.setToolTip("Delete the open photo from your disk (to the Recycle Bin), after a confirmation")
        self._delete_open_action.triggered.connect(lambda: self._photo_action_for_open(self.delete_photos))
        file_menu.addAction(self._delete_open_action)
        self._duplicates_action = QAction("Find Duplicates...", self)
        self._duplicates_action.setToolTip("Look for identical files and look-alike photos in the library")
        self._duplicates_action.triggered.connect(self.find_duplicates)
        file_menu.addAction(self._duplicates_action)
        self._removed_action = QAction("Removed Photos...", self)
        self._removed_action.setToolTip("Photos taken off the Workbench (still on disk); bring them back")
        self._removed_action.triggered.connect(self.show_removed_photos)
        file_menu.addAction(self._removed_action)
        self._finish_live_action = QAction("Finish Session...", self)
        self._finish_live_action.setEnabled(False)
        self._finish_live_action.setToolTip("Put the photos that arrived in the hotstack folder into a dated folder (DD-MM-YYYY), with their edits, ratings, flags and tags. Available while you are in a hotstack folder.")
        self._finish_live_action.triggered.connect(self.finish_live_session)
        file_menu.addAction(self._finish_live_action)
        self._retake_action = QAction("Retake Open Photo", self)
        self._retake_action.setToolTip("Shoot the open photo again: the next photo that arrives in a hotstack folder takes its place, and this one is set aside in a Retakes folder")
        self._retake_action.triggered.connect(lambda: self._photo_action_for_open(lambda paths: self.arm_retake(paths[0])))
        self._retake_action.setVisible(False)   # shown while the person is in a hotstack folder (_refresh_hotstack_ui)
        file_menu.addAction(self._retake_action)
        self._cancel_retake_action = QAction("Cancel Retake", self)
        self._cancel_retake_action.setEnabled(False)
        self._cancel_retake_action.setVisible(False)
        self._cancel_retake_action.triggered.connect(self.cancel_retake)
        file_menu.addAction(self._cancel_retake_action)
        file_menu.addSeparator()

        self._merge_action = QAction("Merge Scans...", self)
        self._merge_action.setToolTip("Combine an exposure bracket, or red, green and blue lit scans, of one frame into one measured scan")
        self._merge_action.triggered.connect(self._on_merge_scans)
        file_menu.addAction(self._merge_action)

        self._stitch_action = QAction("Stitch Scans...", self)
        self._stitch_action.setToolTip("Join overlapping scans or photos of one big negative (a frame scanned in sections) into one picture")
        self._stitch_action.triggered.connect(self._on_stitch_scans)
        file_menu.addAction(self._stitch_action)

        self._trichrome_action = QAction("Combine Photos into Colour (Trichrome)...", self)
        self._trichrome_action.setToolTip("Combine three black-and-white frames shot through a red, a green and a blue filter into one colour picture")
        self._trichrome_action.triggered.connect(lambda: self._on_trichrome())
        file_menu.addAction(self._trichrome_action)

        self._roll_check_action = QAction("Check Roll Consistency...", self)
        self._roll_check_action.setToolTip("Find frames of this folder that were scanned with a different light level or colour from the rest")
        self._roll_check_action.triggered.connect(self._on_roll_check)
        file_menu.addAction(self._roll_check_action)

        self._grade_sharpness_action = QAction("Grade Sharpness...", self)
        self._grade_sharpness_action.setToolTip("Grade how sharp each frame of this folder is (is what you focused on in focus?), mark the filmstrip with the scores and show where each was measured")
        self._grade_sharpness_action.triggered.connect(self._on_grade_sharpness)
        file_menu.addAction(self._grade_sharpness_action)

        import_action = QAction("Import Images...", self)
        import_action.triggered.connect(self._open_import_window)
        file_menu.addAction(import_action)

        file_menu.addSeparator()
        backup_action = QAction("Back Up Data Now", self)
        backup_action.setToolTip("Copy the database (all saved edits and folder flat-fields) to the backups folder")
        backup_action.triggered.connect(self.controller.backup_now)
        file_menu.addAction(backup_action)
        data_folder_action = QAction("Open Data Folder", self)
        data_folder_action.triggered.connect(self._open_data_folder)
        file_menu.addAction(data_folder_action)
        self._uninstall_action = QAction("Uninstall EFAS...", self)
        self._uninstall_action.setToolTip("Remove EFAS from this computer - the program and, if you choose, all your data. Asks you to confirm.")
        self._uninstall_action.triggered.connect(self._on_uninstall)
        file_menu.addAction(self._uninstall_action)

        file_menu.addSeparator()
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        edit_menu = menubar.addMenu("Edit")
        self._search_modules_action = QAction("Search Modules", self)
        self._search_modules_action.setToolTip("Put the cursor in the module search box above the modules: type to gather the modules that match, from every tab")
        self._search_modules_action.triggered.connect(self.focus_module_search)
        edit_menu.addAction(self._search_modules_action)
        self._find_action = QAction("Find a Control or Action...", self)
        self._find_action.setToolTip("Type a name (or what it does) and jump to the module, slider or menu action")
        self._find_action.triggered.connect(self.show_find)
        edit_menu.addAction(self._find_action)
        edit_menu.addSeparator()
        self._undo_action = QAction("Undo", self)
        self._undo_action.triggered.connect(self._undo_pressed)
        edit_menu.addAction(self._undo_action)
        self._redo_action = QAction("Redo", self)
        self._redo_action.triggered.connect(self._redo_pressed)
        edit_menu.addAction(self._redo_action)
        edit_menu.addSeparator()
        self._auto_crop_action = QAction("Auto Crop && Straighten", self)
        self._auto_crop_action.setToolTip("Find the picture inside the scan, level it and crop to it")
        self._auto_crop_action.triggered.connect(self._on_auto_crop)
        edit_menu.addAction(self._auto_crop_action)
        self._gradient_crop_action = QAction("Gradient Border Crop && Rotate", self)
        self._gradient_crop_action.setToolTip("Find the picture by the gradient where the border turns into it, level it and crop to it")
        self._gradient_crop_action.triggered.connect(self._on_gradient_crop)
        edit_menu.addAction(self._gradient_crop_action)
        self._ai_crop_action = QAction("AI Crop && Rotate", self)
        self._ai_crop_action.setToolTip("Find the negative with the trained AI model (the frame plus a thin edge of the border), level it and crop to it")
        self._ai_crop_action.triggered.connect(self._on_ai_crop)
        self._ai_crop_action.setVisible(ai_crop_module.available())
        edit_menu.addAction(self._ai_crop_action)
        self._test_strip_action = QAction("Test Strip...", self)
        self._test_strip_action.setToolTip("Print this photo at 25 exposure and contrast steps side by side and pick the one that looks right")
        self._test_strip_action.triggered.connect(lambda: self.toggle_proof("strip"))
        edit_menu.addAction(self._test_strip_action)
        self._ring_around_action = QAction("Ring-Around...", self)
        self._ring_around_action.setToolTip("Step the colour balance round this photo in a 5 x 5 mosaic: the tile where a cast disappears shows which way to move")
        self._ring_around_action.triggered.connect(lambda: self.toggle_proof("ring"))
        edit_menu.addAction(self._ring_around_action)
        self._reset_action = QAction("Reset All Edits...", self)
        self._reset_action.setToolTip("Put this photo back to how it was when first opened (one undoable step)")
        self._reset_action.triggered.connect(self._on_reset_edits)
        edit_menu.addAction(self._reset_action)
        self._peaking_action = QAction("Focus Peaking", self)
        self._peaking_action.setCheckable(True)
        self._peaking_action.setToolTip("Mark what is in focus: blue some detail, green sharp, yellow very sharp")
        self._peaking_action.triggered.connect(lambda _c=False: self._peaking_btn.toggle())
        edit_menu.addAction(self._peaking_action)
        self._loupe_action = QAction("Grain Focuser", self)
        self._loupe_action.setCheckable(True)
        self._loupe_action.setToolTip("A loupe at the cursor showing the picture's own pixels (the full-size picture is rendered in the background, then shown 1:1; no smoothing) with an acutance figure, to compare sharpness from one part of the frame to another (Shift+L)")
        self._loupe_action.triggered.connect(lambda _c=False: self.toggle_loupe())
        edit_menu.addAction(self._loupe_action)
        self._hq_action = QAction("High Quality (HQ)", self)
        self._hq_action.setCheckable(True)
        self._hq_action.setToolTip("Work at the photo's full resolution instead of the fast preview; a yellow HQ tag shows once it has loaded")
        self._hq_action.triggered.connect(lambda _c=False: self.toggle_hq())
        edit_menu.addAction(self._hq_action)
        edit_menu.addSeparator()
        self._copy_settings_action = QAction("Copy Settings", self)
        self._copy_settings_action.setToolTip("Copy this photo's look (tone, color, film type, sharpening, watermark)")
        self._copy_settings_action.triggered.connect(self._on_copy_settings)
        edit_menu.addAction(self._copy_settings_action)
        self._paste_settings_action = QAction("Paste Settings", self)
        self._paste_settings_action.triggered.connect(self._on_paste_settings)
        edit_menu.addAction(self._paste_settings_action)
        self._paste_folder_action = QAction("Paste Settings to Whole Folder...", self)
        self._paste_folder_action.setToolTip("Apply the copied look to every photo in this photo's folder (crops and dust repairs are kept)")
        self._paste_folder_action.triggered.connect(self._on_paste_settings_to_folder)
        edit_menu.addAction(self._paste_folder_action)
        edit_menu.aboutToShow.connect(self._refresh_edit_actions)

        settings_menu = menubar.addMenu("Settings")
        preferences_action = QAction("Preferences...", self)
        preferences_action.setToolTip("Auto-advance, RAW decoding, keybinds, backups and export, caches")
        preferences_action.triggered.connect(self.show_settings)
        settings_menu.addAction(preferences_action)

        extra_menu = menubar.addMenu("Extra")
        self._debug_action = QAction("Debug", self)
        self._debug_action.setCheckable(True)
        self._debug_action.setToolTip(
            "Drag a widget to preview a move, drag its edge/corner to preview a "
            "resize, double-click a label to rename it - logged, not applied "
            "live (moves/resizes), so the layout keeps working underneath."
        )
        extra_menu.addAction(self._debug_action)
        self._film_reference_action = QAction("Film Colour Reference...", self)
        self._film_reference_action.setToolTip("Search a film stock and see photos shot on it, from lomography.com, to judge colour against")
        self._film_reference_action.triggered.connect(lambda _c=False: self.show_film_reference())
        extra_menu.addAction(self._film_reference_action)
        self._light_check_action = QAction("Check My Scanning Light...", self)
        self._light_check_action.setToolTip("Measure whether the light you scan film with is steady and even, and whether a roll was scanned consistently under it, from RAW photos taken with your scanning camera")
        self._light_check_action.triggered.connect(lambda _c=False: self.show_light_check())
        extra_menu.addAction(self._light_check_action)
        self._ai_models_action = QAction("AI Models...", self)
        self._ai_models_action.setToolTip("Download or choose the AI model the AI object mask uses (darktable's Segment Anything 2.1 models). Nothing is downloaded unless you ask")
        self._ai_models_action.triggered.connect(lambda _c=False: self.show_ai_models())
        extra_menu.addAction(self._ai_models_action)
        self._grain_report_action = QAction("Grain Report...", self)
        self._grain_report_action.setToolTip("Measure the open photo's grain: how strong it is, whether your capture resolves it, and whether your sharpening and denoise keep it. Changes nothing")
        self._grain_report_action.triggered.connect(lambda _c=False: self.show_grain_report())
        extra_menu.addAction(self._grain_report_action)
        self._tether_action = QAction("Canon Tether and Live View...", self)
        self._tether_action.setToolTip("See a Canon camera's live picture in EFAS (as a positive, with focus peaking and a loupe), focus its lens from the computer with a sharpness meter, and take pictures into a roll folder")
        self._tether_action.triggered.connect(lambda _c=False: self.show_tether())
        extra_menu.addAction(self._tether_action)

        self._plugins_menu = menubar.addMenu("Plugins")
        self._plugin_menu_anchor = self._plugins_menu.addSeparator()
        manage_plugins = QAction("Manage Plugins...", self)
        manage_plugins.setToolTip("Switch plugins on or off, open the plugins folder, install the examples")
        manage_plugins.triggered.connect(lambda _c=False: self.show_settings("Plugins"))
        self._plugins_menu.addAction(manage_plugins)
        reload_plugins = QAction("Reload Plugins", self)
        reload_plugins.setToolTip("Unload and load the switched-on plugins again, after editing one")
        reload_plugins.triggered.connect(lambda _c=False: self._plugin_manager and self._plugin_manager.reload_all())
        self._plugins_menu.addAction(reload_plugins)
        open_plugins = QAction("Open Plugins Folder", self)
        open_plugins.triggered.connect(lambda _c=False: self._plugin_manager and QDesktopServices.openUrl(QUrl.fromLocalFile(self._plugin_manager.folder())))
        self._plugins_menu.addAction(open_plugins)

        info_menu = menubar.addMenu("Info")
        shortcuts_action = self._shortcuts_action = QAction("Keyboard Shortcuts", self)
        shortcuts_action.triggered.connect(self.show_shortcuts)
        info_menu.addAction(shortcuts_action)
        credits_action = QAction("Credits", self)
        credits_action.setToolTip("Who this editor was inspired by")
        credits_action.triggered.connect(self.show_credits)
        info_menu.addAction(credits_action)
        version_action = QAction(f"Version {__version__}", self)
        version_action.setToolTip("The installed version, and a check for a newer one")
        version_action.triggered.connect(self.show_version)
        info_menu.addAction(version_action)
        report_action = QAction("Report a Problem...", self)
        report_action.setToolTip("Prepare a problem report (nothing is sent) and open a GitHub issue to attach it to")
        report_action.triggered.connect(lambda: BugReportDialog(__version__, self).exec())
        info_menu.addAction(report_action)
        update_action = QAction("Check for Updates...", self)
        update_action.triggered.connect(lambda: self.show_version(check=True))
        info_menu.addAction(update_action)

        view_menu_anchor = menubar.addMenu("View")
        self._split_action = QAction("Before && After", self)
        self._split_action.setCheckable(True)
        self._split_action.setToolTip("Show the picture before the edit left of a draggable divider and the edit right of it")
        self._split_action.toggled.connect(self.set_split)
        view_menu_anchor.addAction(self._split_action)
        self._error_marks_action = QAction("Error Marks", self)
        self._error_marks_action.setCheckable(True)
        self._error_marks_action.setChecked(app_settings.get("error_marks_visible"))
        self._error_marks_action.setToolTip("Show the boxes marked round scratches, watermarks, transport lines and other faults (Negative tab > Error marking)")
        self._error_marks_action.toggled.connect(self.set_error_marks_visible)
        view_menu_anchor.addAction(self._error_marks_action)
        self._lighttable_action = QAction("Workbench", self)
        self._lighttable_action.setToolTip("The whole library as a grid: search, filter, sort, rate and flag")
        self._lighttable_action.triggered.connect(lambda: self.set_view("lighttable"))
        view_menu_anchor.addAction(self._lighttable_action)
        self._editor_action = QAction("Editor   (D)", self)
        self._editor_action.triggered.connect(lambda: self.set_view("editor"))
        view_menu_anchor.addAction(self._editor_action)
        view_menu_anchor.addSeparator()
        self._plugin_output_action = QAction("Plugin Output", self)
        self._plugin_output_action.setCheckable(True)
        self._plugin_output_action.setToolTip("A window with everything the plugins print and log, and the errors found in them")
        self._plugin_output_action.toggled.connect(self.set_plugin_output_visible)
        view_menu_anchor.addAction(self._plugin_output_action)

        corner = QWidget()
        corner_row = QHBoxLayout(corner)
        self._view_row = corner_row       # (a theme can rename the buttons and put them in another order)
        corner_row.setContentsMargins(0, 0, THEME.space_sm, 0)
        corner_row.setSpacing(2)
        self._view_buttons: dict[str, QPushButton] = {}
        self._conflict_badge = ConflictBadge()      # a small warning, left of the view buttons, while modules that are not meant to be on together are (it hides itself the rest of the time)
        corner_row.addWidget(self._conflict_badge)
        for key, text in (("slideshow", "Slideshow"), ("maps", "Maps"), ("classroom", "Classroom"), ("lighttable", "Workbench"), ("editor", "Editor")):
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setFixedHeight(22)
            btn.setStyleSheet("padding: 0px 10px;")
            btn.setToolTip({"lighttable": "Workbench: the whole library as a grid (W)", "editor": "Editor (D)", "slideshow": "Slideshow: play the Workbench's photos, with their edits",
                                   "classroom": "Classroom: lessons on photography, film and every tool, with a search box",
                                   "maps": "Maps: a world map of the photos that have a place; drag photos onto it to give them one, or put them on a GPX track"}.get(key, f"{text}: coming soon"))
            btn.clicked.connect(lambda _c=False, k=key: self.set_view(k))
            self._view_buttons[key] = btn
            corner_row.addWidget(btn)
        self._view_buttons["editor"].setChecked(True)
        menubar.setCornerWidget(corner, Qt.Corner.TopRightCorner)

        return menubar

    def _build_ui(self) -> None:
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setHandleWidth(4)
        self._splitter.setChildrenCollapsible(True)
        self._layout_save_timer = QTimer(self)
        self._layout_save_timer.setSingleShot(True)
        self._layout_save_timer.setInterval(400)
        self._layout_save_timer.timeout.connect(self._save_session_layout)
        self._splitter.splitterMoved.connect(lambda _pos, _index: self._layout_save_timer.start())

        left_widget = QWidget()
        left_col = QVBoxLayout(left_widget)
        left_col.setContentsMargins(THEME.space_md, THEME.space_md, THEME.space_md, THEME.space_md)
        left_col.setSpacing(THEME.space_sm)

        main_row = QHBoxLayout()
        main_row.setContentsMargins(0, 0, 0, 0)
        main_row.setSpacing(THEME.space_sm)

        left_tools_col_widget = QWidget()
        left_tools_col = QVBoxLayout(left_tools_col_widget)
        self._left_tools_col = left_tools_col
        left_tools_col.setContentsMargins(0, 0, 0, 0)
        left_tools_col.setSpacing(THEME.space_sm)

        self._library_panel = LibraryPanel()
        self._library_panel.folder_selected.connect(self._on_library_folder_selected)
        self._library_panel.folder_double_clicked.connect(self._on_library_folder_double_clicked)
        self._library_panel.root_removed.connect(self._on_library_root_removed)
        self._library_panel.hotstack_requested.connect(self._on_hotstack_requested)
        self._library_panel.root_added.connect(self._on_editor_root_added)
        self._library_panel.sort_changed.connect(lambda mode: self._lighttable.library_panel.apply_sort(mode))
        self._folder_actions.connect(self._library_panel)
        left_tools_col.addWidget(self._library_panel)
        self._tagging_panel = TaggingPanel()
        left_tools_col.addWidget(self._tagging_panel)
        self._wire_tagging(self._tagging_panel)

        self._history_panel = HistoryPanel()
        self._history_panel.revert_requested.connect(self.controller.revert_to)
        left_tools_col.addWidget(self._history_panel)

        self._mask_manager = MaskManagerPanel()      # under History, on the left
        left_tools_col.addWidget(self._mask_manager)

        self._presets_panel = LookPresetsPanel()
        self._presets_panel.set_sort(app_settings.get("preset_sort"))
        self._presets_panel.set_presets(self.controller.look_presets(), None, self.controller.look_folders())
        self._presets_panel.new_folder_requested.connect(self.controller.create_look_folder)
        self._presets_panel.remove_folder_requested.connect(self.controller.remove_look_folder)
        self._presets_panel.move_requested.connect(self.controller.move_look_preset)
        self._presets_panel.move_folder_requested.connect(self.controller.move_look_folder)
        self._presets_panel.duplicate_requested.connect(self.controller.duplicate_look_preset)
        self._presets_panel.remove_empty_folders_requested.connect(self.controller.remove_empty_look_folders)
        self._presets_panel.copy_builtin_folder_requested.connect(self._on_copy_builtin_folder)
        self._presets_panel.sort_changed.connect(lambda mode: app_settings.save({"preset_sort": mode}))
        self._presets_panel.export_requested.connect(lambda kind, target: self._preset_sharing.export_presets(self._presets_panel, kind, target))
        self._presets_panel.import_requested.connect(lambda: self._preset_sharing.import_presets(self._presets_panel))
        self._presets_panel.save_requested.connect(self.controller.save_look_preset)
        self._presets_panel.apply_requested.connect(self.controller.apply_look_preset)
        self._presets_panel.apply_folder_requested.connect(self._on_apply_preset_to_folder)
        self._presets_panel.clear_requested.connect(self.controller.clear_look)
        self._presets_panel.apply_builtin_requested.connect(self.controller.apply_builtin_preset)
        self._presets_panel.apply_builtin_folder_requested.connect(lambda name: self._on_apply_preset_to_folder(name, True))
        self._presets_panel.copy_builtin_requested.connect(self._on_copy_builtin_preset)
        self._presets_panel.rename_requested.connect(lambda old, new: self.controller.replace_look_preset(old, new, self.controller.look_preset(old)))
        self._presets_panel.rename_folder_requested.connect(self.controller.rename_look_folder)
        self._presets_panel.delete_folder_requested.connect(self.controller.delete_look_folder)
        self._presets_panel.set_builtin_presets(self.controller.builtin_look_presets(), self.controller.builtin_descriptions())
        self._presets_panel.delete_requested.connect(self.controller.delete_look_preset)
        self._presets_panel.advanced_requested.connect(self._on_advanced_preset_edit)
        self._presets_panel.preview_requested.connect(self._on_preset_hover)
        self._presets_panel.preview_ended.connect(self._on_preset_hover_ended)
        self._preset_hover_name: str | None = None
        self._preset_hover_builtin = False
        self._preset_previewing = False
        self._preset_hover_timer = QTimer(self)
        self._preset_hover_timer.setSingleShot(True)
        self._preset_hover_timer.setInterval(140)
        self._preset_hover_timer.timeout.connect(self._show_preset_preview)
        self.controller.look_presets_changed.connect(lambda select: self._presets_panel.set_presets(self.controller.look_presets(), select or None, self.controller.look_folders()))
        for signal in (self.controller.look_preset_changed, self.controller.history_changed, self.controller.image_adjusted, self.controller.reverted, self.controller.file_changed,
                       self.controller.look_presets_changed):
            signal.connect(lambda *_a: self._refresh_look_preset_label())
        self._snapshots_panel = SnapshotsPanel()
        self._snapshots_panel.take_requested.connect(self.controller.take_snapshot)
        self._snapshots_panel.apply_requested.connect(self.controller.apply_snapshot)
        self._snapshots_panel.update_requested.connect(self.controller.update_snapshot)
        self._snapshots_panel.delete_requested.connect(self.controller.delete_snapshot)
        self.controller.snapshots_changed.connect(
            lambda select: self._snapshots_panel.set_snapshots(self.controller.snapshot_list(), select or None)
        )
        left_tools_col.addWidget(self._snapshots_panel)
        self._versions_panel = VersionsPanel()
        self._versions_panel.new_requested.connect(self.controller.new_version)
        self._versions_panel.switch_requested.connect(self.controller.switch_version)
        self._versions_panel.rename_requested.connect(self.controller.rename_version)
        self._versions_panel.delete_requested.connect(self.controller.delete_version)
        self.controller.versions_changed.connect(self._on_versions_changed)
        left_tools_col.addWidget(self._versions_panel)
        left_tools_col.addWidget(self._presets_panel)

        self._export_panel = ExportPanel()
        self._export_panel.export_requested.connect(self._on_export_requested)
        self._export_panel.cancel_requested.connect(self._on_export_cancel)
        left_tools_col.addWidget(self._export_panel)

        left_tools_col.addStretch(1)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_tools_col.setContentsMargins(THEME.space_md, THEME.space_md, 2, THEME.space_md)
        left_scroll.setWidget(left_tools_col_widget)
        self._left_scroll = left_scroll

        self._image_view = ImageView()
        self._image_view.set_loupe_resolution(lambda: self.controller.state.hq_enabled and not self.controller._hq_busy)
        self._image_view.set_loupe_export(self.controller.loupe_view, self.controller.loupe_pending)
        self.controller.loupe_view_ready.connect(self._image_view.loupe_repaint)
        self._image_view.pixel_hovered.connect(self._on_pixel_hovered)
        self._image_view.hover_cleared.connect(self._on_hover_cleared)
        self._image_view.pixel_picked.connect(self._on_pixel_picked)
        self._image_view.zoom_changed.connect(self._on_zoom_changed)
        main_row.addWidget(self._image_view, 1)

        left_col.addLayout(main_row, 1)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(THEME.space_sm)

        size_panel = thin_sunken_panel(h_margin=THEME.space_sm, v_margin=THEME.space_sm // 2)
        self._size_label = QLabel("Size: –")
        size_panel.layout().addWidget(self._size_label)
        size_panel.setFixedHeight(24)
        bottom_row.addWidget(size_panel, 0)

        coord_panel = thin_sunken_panel(h_margin=THEME.space_sm, v_margin=THEME.space_sm // 2)
        self._coord_label = QLabel("No image open.")
        coord_panel.layout().addWidget(self._coord_label)
        coord_panel.setFixedHeight(24)
        bottom_row.addWidget(coord_panel, 1)

        zoom_panel = thin_sunken_panel(h_margin=THEME.space_sm, v_margin=THEME.space_sm // 2)
        self._zoom_label = _ClickableLabel("Zoom: –")
        self._zoom_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_label.clicked.connect(self._show_zoom_presets)
        zoom_panel.layout().addWidget(self._zoom_label)
        zoom_panel.setFixedHeight(24)
        bottom_row.addWidget(zoom_panel, 0)

        reset_zoom_btn = QPushButton()
        reset_zoom_btn.clicked.connect(self._image_view.reset_zoom)
        reset_zoom_btn.setToolTip("Reset zoom: fit the whole picture in the window")
        self._bar_icon(reset_zoom_btn, "bar-reset", "Reset zoom")
        bottom_row.addWidget(reset_zoom_btn, 0)

        self._peaking_btn = QPushButton()
        self._peaking_btn.setCheckable(True)
        self._bar_icon(self._peaking_btn, "bar-peaking", "Peaking")
        self._peaking_btn.setToolTip(
            "Peaking - focus peaking (Ctrl+Shift+F): mark what is in focus, the way darktable does - blue for some detail, green for sharp, "
            "yellow for very sharp. It follows your edits."
        )
        self._peaking_btn.toggled.connect(self._on_peaking_toggled)
        self._image_view.peaking_slider.level_changed.connect(self._on_peaking_level)
        bottom_row.addWidget(self._peaking_btn, 0)

        self._zones_btn = QPushButton()
        self._zones_btn.setCheckable(True)
        self._bar_icon(self._zones_btn, "bar-zones", "Zones")
        self._zones_btn.setToolTip("Zones - zone map: colour the picture by brightness in eleven zones (0 black to X white; V is the middle grey) to see at a glance what is crushed, what is a middle tone and "
                                   "what is blown. It follows your edits; hover for each zone's share of the picture.")
        self._zones_tip = self._zones_btn.toolTip()
        self._zones_btn.toggled.connect(self._on_zones_toggled)
        bottom_row.addWidget(self._zones_btn, 0)

        self._hq_btn = QPushButton()
        self._hq_btn.setCheckable(True)
        self._bar_icon(self._hq_btn, "bar-hq", "HQ")
        self._hq_btn.setToolTip(
            "HQ (Ctrl+H) - work at the image's full original resolution instead of the fast ~1600px preview. "
            "Slider drags still preview at preview resolution; the settled result is full quality."
        )
        self._hq_btn.toggled.connect(self._on_hq_toggled)
        bottom_row.addWidget(self._hq_btn, 0)

        self._split_btn = QPushButton()
        self._split_btn.setCheckable(True)
        self._bar_icon(self._split_btn, "bar-split", "Before & After")
        self._split_btn.setToolTip(
            "Before & After (\\): the picture as it is right after inversion on the left of a draggable divider, your edit on the right, framed the "
            "same so the two line up. It stays up while you work, so you can judge a slider against a fixed reference. Press \\ (backslash) or Esc "
            "to close it."
        )
        self._split_btn.toggled.connect(self.set_split)
        bottom_row.addWidget(self._split_btn, 0)

        self._loupe_btn = QPushButton()
        self._loupe_btn.setCheckable(True)
        self._bar_icon(self._loupe_btn, "bar-loupe", "Grain focuser")
        self._loupe_btn.setToolTip("Grain focuser (Shift+L) - a loupe at the cursor showing the picture's own pixels 1:1 (the full-size picture is rendered in the background), with an acutance figure to compare sharpness across the frame.")
        self._loupe_btn.clicked.connect(lambda _c=False: self.toggle_loupe())
        bottom_row.addWidget(self._loupe_btn, 0)
        self._split_source = None                        # which picture is the "before": None, right after inversion, or the index of a history step
        self._split_forced_hq = False                    # Before & After switched HQ on (so both sides are sharp) and will switch it off again when it closes
        self._split_box = QComboBox()
        self._split_box.setToolTip("What the left side (Before) shows: the picture right after inversion, or the picture as it was after any step of the History. The After side is the edit as it is now.")
        self._split_box.setMinimumWidth(170)
        self._split_box.setMaximumWidth(260)
        self._split_box.activated.connect(self._on_split_source)
        self._split_box.hide()
        bottom_row.addWidget(self._split_box, 0)

        left_col.addLayout(bottom_row, 0)

        left_tools_col_widget.adjustSize()
        left_scroll.setMinimumWidth(left_tools_col_widget.minimumSizeHint().width())
        self._splitter.addWidget(left_scroll)
        self._splitter.addWidget(left_widget)

        sidebar_content = QWidget()
        sidebar = QVBoxLayout(sidebar_content)
        sidebar.setContentsMargins(0, 0, 0, THEME.space_md)
        sidebar.setSpacing(THEME.space_md)

        sidebar_scroll = QScrollArea()
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        sidebar_scroll.setMinimumWidth(0)
        self._sidebar_scroll = sidebar_scroll
        sidebar_scroll.setWidget(sidebar_content)

        self._wb_panel = CollapsiblePanel(
            "White Balance",
            help_text=(
                "Shows the open image's tonal and color distribution.\n\n"
                "Color / Exposure: switch between the R/G/B channel graph "
                "and a single brightness (luminance) graph.\n"
                "Scroll over the graph to zoom, double-click to reset.\n"
                "Hover the image to mark that pixel's brightness on the "
                "graph; hover the graph itself for a value/count reading.\n\n"
                "Click the title bar (or the arrow) to shut the whole panel to just its title; click it again to open it. It stays the way you left it."
            ),
            start_expanded=app_settings.get("histogram_open"),
            collapsible=True,
        )
        self._wb_panel.pin()
        self._wb_panel.toggled.connect(lambda open_: app_settings.save({"histogram_open": bool(open_)}))
        self._hist_mini_btn = self._wb_panel.enable_mini_button(
            "Mini histogram: with this on, shutting this panel shrinks the histogram into a small one that stays here under the title (it follows the Color / Exposure and Log choices), "
            "and opening the panel grows it back. Off: shutting the panel just shuts it.")
        self._hist_mini_btn.setChecked(bool(app_settings.get("histogram_mini")))
        self._hist_mini_btn.toggled.connect(self._on_histogram_mini_toggled)
        self._wb_panel.toggled.connect(self._on_wb_panel_toggled)
        self._morph = None          # (made below, once the big histogram exists)
        body = self._wb_panel.body()
        body.setSpacing(THEME.space_sm)

        button_frame = thin_sunken_panel(h_margin=THEME.space_sm, v_margin=THEME.space_sm)
        button_row = QHBoxLayout()
        button_row.setSpacing(THEME.space_sm)
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)

        self._exposure_btn = QPushButton("Exposure")
        self._exposure_btn.setCheckable(True)
        self._mode_group.addButton(self._exposure_btn)
        button_row.addWidget(self._exposure_btn)

        self._color_btn = QPushButton("Color")
        self._color_btn.setCheckable(True)
        self._color_btn.setChecked(True)
        self._mode_group.addButton(self._color_btn)
        button_row.addWidget(self._color_btn)

        self._mode_group.buttonClicked.connect(self._on_mode_button_clicked)
        self._hist_log_btn = QPushButton("Log")
        self._hist_log_btn.setCheckable(True)
        self._hist_log_btn.setChecked(app_settings.get("histogram_log"))
        self._hist_log_btn.setToolTip("Logarithmic height: the thin tails of the shadows and highlights show up beside the big peaks")
        self._hist_log_btn.toggled.connect(self._on_histogram_log_toggled)
        button_row.addWidget(self._hist_log_btn)
        self._hist_curve_btn = QPushButton("Density")
        self._hist_curve_btn.setCheckable(True)
        self._hist_curve_btn.setChecked(app_settings.get("histogram_curve"))
        self._hist_curve_btn.setToolTip("Draw the paper curve over the histogram: for each print level (along the bottom) the density of negative that prints as it (scale down the right), one line for "
                                        "each colour in the Color graph. Steep means a lot of density squeezed into few levels. The dashed lines bound the density the picture uses. The scale is the density of the light the scan recorded "
                                        "(0 is as much light as the scan can hold, so the film base itself reads above 0), worked out with the scan's encoding (Convert tab, Scan encoding). Needs an inverted negative.")
        self._hist_curve_btn.toggled.connect(self._on_histogram_curve_toggled)
        button_row.addWidget(self._hist_curve_btn)
        second_row = QHBoxLayout()      # (a sixth button in the one row made the whole sidebar about 100 px wider: Split and Style go on a row of their own)
        second_row.setSpacing(THEME.space_sm)
        self._hist_split_btn = QPushButton("Split")
        self._hist_split_btn.setCheckable(True)
        self._hist_split_btn.setChecked(app_settings.get("histogram_split"))
        self._hist_split_btn.setToolTip("Show red, green and blue one above the other, each on its own scale, instead of blended together (Color graph only)")
        self._hist_split_btn.toggled.connect(self._on_histogram_split_toggled)
        second_row.addWidget(self._hist_split_btn)
        self._hist_style_btn = QPushButton("Style")
        self._hist_style_btn.setToolTip("How the graph is drawn: Chunky (every level, as it has always been), Smooth (a smoothed curve with value bars) or Bars (a bar graph in 64 steps)")
        style_menu = QMenu(self._hist_style_btn)
        self._hist_style_actions = {}
        for key, label in HISTOGRAM_STYLES.items():
            action = style_menu.addAction(label)
            action.setCheckable(True)
            action.triggered.connect(lambda _c=False, k=key: self._on_histogram_style(k))
            self._hist_style_actions[key] = action
        self._hist_style_btn.setMenu(style_menu)
        second_row.addWidget(self._hist_style_btn)
        second_row.addStretch(1)
        self._mode_before_bw: str | None = None
        button_frame.layout().addLayout(button_row)
        button_frame.layout().addLayout(second_row)
        body.addWidget(button_frame)

        self._clip_row = QWidget()
        clip_layout = QHBoxLayout(self._clip_row)
        clip_layout.setContentsMargins(0, 0, 0, 0)
        clip_layout.setSpacing(THEME.space_sm)
        self._shadow_clip_btn = QPushButton("Shadow Clipping")
        self._shadow_clip_btn.setCheckable(True)
        self._shadow_clip_btn.setToolTip("Mark crushed shadows on the image in blue (checker pattern).")
        self._highlight_clip_btn = QPushButton("Highlight Clipping")
        self._highlight_clip_btn.setCheckable(True)
        self._highlight_clip_btn.setToolTip("Mark blown highlights on the image in red (checker pattern).")
        for button in (self._shadow_clip_btn, self._highlight_clip_btn):
            button.toggled.connect(self._on_clipping_toggled)
            clip_layout.addWidget(button)
        self._clip_row.setVisible(False)
        body.addWidget(self._clip_row)

        self._histogram_panel = HistogramPanel()
        self._mini_histogram = MiniHistogram(self._wb_panel)          # the small form of the histogram: a child of the panel, drawn over it, shown in a strip under the title while the panel is shut
        self._mini_histogram.hide()
        self._morph = PanelMorph(self._wb_panel, self._histogram_panel, self._mini_histogram)
        if self._hist_mini_btn.isChecked() and not self._wb_panel.is_open():
            self._morph.shut(animate=False)          # (started with the panel shut: the small graph is simply there once the first histogram is made)
        self._histogram_panel.setFixedHeight(150)
        self._histogram_panel.set_log(app_settings.get("histogram_log"))
        self._histogram_panel.set_split(app_settings.get("histogram_split"))
        self._on_histogram_style(app_settings.get("histogram_style"), save=False)
        self._histogram_panel.set_curve_view(app_settings.get("histogram_curve"))
        self._histogram_panel.bin_hovered.connect(self._on_bin_hovered)
        self._histogram_panel.hover_cleared.connect(self._on_graph_hover_cleared)
        self._histogram_panel.range_selected.connect(self._on_range_selected)
        self._histogram_panel.range_cleared.connect(self._on_range_cleared)
        self._histogram_panel.clip_toggled.connect(self._on_histogram_clip_toggled)
        self._graph_choice = SegmentedControl()      # the picture's tones read as a histogram, a waveform, an RGB parade or a vectorscope
        for label, key, tip in (("Histogram", "histogram", "How many pixels have each brightness"), ("Waveform", "waveform", "The picture laid out as it is across: each column of the graph holds the brightnesses of that column of the picture"),
                                ("Parade", "parade", "The red, green and blue waveforms side by side: a colour cast is one channel sitting above or below the others"),
                                ("Vector", "vector", "Every pixel plotted by hue (the angle) and saturation (the distance from the middle); the dashed line is where skin tones fall")):
            self._graph_choice.addItem(label, key, None, tip)
        self._graph_choice.currentIndexChanged.connect(self._on_graph_choice)
        body.addWidget(self._graph_choice)
        body.addWidget(self._histogram_panel)
        self._scope_view = ScopeView()
        self._scope_view.setFixedHeight(190)
        self._scope_view.hide()
        body.addWidget(self._scope_view)
        self._hover_zone = -1
        self._zone_strip = ZoneStrip()      # under a scope: hover a zone to see where it is in the picture, double-click for the zone map
        self._zone_strip.hide()
        self._zone_strip.zone_hovered.connect(self._on_zone_hovered)
        self._zone_strip.zone_map_toggled.connect(self._zones_btn.toggle)
        body.addWidget(self._zone_strip)

        self._graph_reading_label = QLabel("Hover the graph for a reading.")
        self._graph_reading_label.setProperty("role", "hint")
        self._graph_reading_label.setWordWrap(True)
        body.addWidget(self._graph_reading_label)

        self._stats_panel = ChannelStatsPanel()
        readings_title = QLabel("Readings")      # the figures under the graph are part of the histogram now: a section of its panel that folds, and is remembered open or shut
        readings_title.setProperty("role", "subtitle")
        self._readings_fold = fold.FoldSection(READINGS_KEY, readings_title, [], closed=fold.folded_state().get(READINGS_KEY, True))      # shut until opened: the frozen part must leave the tools room
        self._readings_fold.add_item(QWidgetItem(self._stats_panel))
        self._readings_fold.folded.connect(fold.remember)
        body.addWidget(self._readings_fold)

        tool_row_host = QWidget()
        tool_row = QHBoxLayout(tool_row_host)
        self._tool_row = tool_row
        tool_row.setContentsMargins(0, 0, 0, 0)
        tool_row.setSpacing(THEME.space_sm)

        self._tool_rail = ToolRail()
        # in the order a picture is worked on: convert the negative, frame and clean it, tone it, colour it, bring out detail, finish it
        self._tool_rail.add_tab("active", panel_icons.for_tab("active", 18, THEME.text_primary), "Enabled modules")
        self._tool_rail.add_tab("quick", panel_icons.for_tab("quick", 18, THEME.text_primary), "Favorites")
        self._tool_rail.add_tab("scan", panel_icons.for_tab("scan", 18, THEME.text_primary), "Scan")
        self._tool_rail.add_tab("negative", panel_icons.for_tab("negative", 18, THEME.text_primary), "Convert")
        self._tool_rail.add_tab("correction", panel_icons.for_tab("correction", 18, THEME.text_primary), "Frame & Clean")
        self._tool_rail.add_tab("exposure", panel_icons.for_tab("exposure", 18, THEME.text_primary), "Tone")
        self._tool_rail.add_tab("color", panel_icons.for_tab("color", 18, THEME.text_primary), "Color")
        self._tool_rail.add_tab("detail", panel_icons.for_tab("detail", 18, THEME.text_primary), "Detail")
        self._tool_rail.add_tab("watermark", panel_icons.for_tab("watermark", 18, THEME.text_primary), "Finish")
        self._tool_rail.add_tab("metadata", panel_icons.for_tab("metadata", 18, THEME.text_primary), "Roll Card")
        self._tool_rail.add_tab("plugins", panel_icons.for_tab("plugins", 18, THEME.text_primary), "Plugins")
        self._tool_rail.set_tab_visible("plugins", False)
        self._tool_rail.tab_toggled.connect(self._on_tool_tab_toggled)
        tool_row.addWidget(self._tool_rail, 0, Qt.AlignmentFlag.AlignTop)
        self._tab_actions: dict[str, QAction] = {}      # Ctrl+1 ... Ctrl+9: go to a tool tab (the keys are set in apply_keybinds)
        for tab_id in ("active", "quick", "scan", "negative", "correction", "exposure", "color", "detail", "watermark", "metadata", "plugins"):
            tab_action = QAction(self)
            tab_action.triggered.connect(lambda _c=False, t=tab_id: self.go_to_tool_tab(t))
            self.addAction(tab_action)
            self._tab_actions[tab_id] = tab_action

        tools_content = QWidget()
        tools_col = QVBoxLayout(tools_content)
        tools_col.setContentsMargins(0, 0, 0, 0)
        tools_col.setSpacing(THEME.space_sm)

        self._exposure_tool = ExposureToolPanel()
        self._exposure_tool.exposure_changed.connect(self.controller.set_exposure_ev)
        self._exposure_tool.preview_requested.connect(self.controller.preview_exposure_ev)

        self._contrast_tool = ContrastToolPanel()
        self._contrast_tool.changed.connect(self.controller.set_contrast)
        self._contrast_tool.preview_requested.connect(self.controller.preview_contrast)

        self._print_response_tool = PrintResponseToolPanel()
        self._print_response_tool.changed.connect(self.controller.set_print_response)
        self._print_response_tool.preview_requested.connect(self.controller.preview_print_response)

        self._lab_look_tool = LabLookToolPanel()
        self._lab_look_tool.changed.connect(self.controller.set_lab_look)
        self._lab_look_tool.preview_requested.connect(self.controller.preview_lab_look)

        self._color_mixer_tool = ColorMixerToolPanel()
        self._color_mixer_tool.changed.connect(self.controller.set_color_mixer)
        self._color_mixer_tool.preview_requested.connect(self.controller.preview_color_mixer)

        self._color_toning_tool = ColorToningToolPanel()
        self._color_toning_tool.changed.connect(self.controller.set_color_toning)
        self._color_toning_tool.preview_requested.connect(self.controller.preview_color_toning)

        self._edge_color_tool = EdgeColorPanel()
        self._edge_color_tool.changed.connect(self.controller.set_edge_color)
        self._edge_color_tool.preview_requested.connect(self.controller.preview_edge_color)
        self._edge_color_tool.auto_requested.connect(self._on_edge_color_auto)

        self._carrier_tool = CarrierPanel()
        self._carrier_tool.changed.connect(self.controller.set_carrier)
        self._carrier_tool.preview_requested.connect(self.controller.preview_carrier)
        self._halation_tool = HalationPanel()
        self._halation_tool.changed.connect(self.controller.set_halation)
        self._halation_tool.preview_requested.connect(self.controller.preview_halation)

        # the three modules ported from darktable that have many controls: tone equalizer (Tone tab), color balance rgb (Color tab), diffuse or sharpen (Detail tab)
        self._tone_eq_tool = ToneEqualizerPanel()
        self._tone_eq_tool.changed.connect(self.controller.set_tone_equalizer)
        self._tone_eq_tool.preview_requested.connect(self.controller.preview_tone_equalizer)
        self._tone_eq_tool.wand_requested.connect(self._on_tone_eq_wand)
        self._tone_eq_tool.mask_display_toggled.connect(self.controller.set_tone_eq_mask_display)
        self._contrast_eq_tool = ContrastEqualizerPanel()
        self._contrast_eq_tool.changed.connect(self.controller.set_contrast_eq)
        self._contrast_eq_tool.preview_requested.connect(self.controller.preview_contrast_eq)
        self._color_balance_tool = ColorBalanceRgbPanel()
        self._color_balance_tool.changed.connect(self.controller.set_color_balance_rgb)
        self._color_balance_tool.preview_requested.connect(self.controller.preview_color_balance_rgb)
        self._diffuse_tool = DiffuseSharpenPanel()
        self._diffuse_tool.changed.connect(self.controller.set_diffuse)
        self._diffuse_tool.preview_requested.connect(self.controller.preview_diffuse)

        self._curve_tool = ToneCurveToolPanel()
        self._curve_tool.curve_changed.connect(self.controller.set_tone_curve)
        self._curve_tool.preview_requested.connect(self.controller.preview_tone_curve)
        self._curve_tool.eyedropper_toggled.connect(self._on_eyedropper_toggled)
        self._curve_tool.picker_toggled.connect(self._on_curve_picker_toggled)
        self._curve_tool.auto_requested.connect(lambda: self._curve_tool.apply_auto(self.controller.state.image_rgb))

        self._shadows_highlights_tool = ShadowsHighlightsToolPanel()
        self._shadows_highlights_tool.changed.connect(self.controller.set_shadows_highlights)
        self._shadows_highlights_tool.preview_requested.connect(self.controller.preview_shadows_highlights)

        tools_scroll = _ToolListScroll()
        tools_scroll.setWidgetResizable(True)
        tools_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        tools_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tools_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        tools_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        tools_scroll.setWidget(tools_content)

        self._wb_tools_panel = SlideOutPanel(tools_scroll)
        tool_row.addWidget(self._wb_tools_panel, 0)

        negative_tools_content = QWidget()
        negative_tools_col = QVBoxLayout(negative_tools_content)
        negative_tools_col.setContentsMargins(0, 0, 0, 0)
        negative_tools_col.setSpacing(THEME.space_sm)

        self._negative_tool = NegativeToolPanel()
        self._negative_tool.detect_requested.connect(self._on_negative_detect_requested)
        self._negative_tool.inverted_toggled.connect(self.controller.set_negative_inverted)
        self._negative_tool.film_type_changed.connect(self.controller.set_film_type)
        self._negative_tool.base_pick_toggled.connect(self._on_base_pick_toggled)
        self._negative_tool.point_dropper_toggled.connect(self._on_point_dropper_toggled)
        self._negative_tool.auto_base_requested.connect(self._on_auto_base_requested)
        self._negative_tool.roll_base_requested.connect(self._on_roll_base_requested)
        self._negative_tool.roll_range_requested.connect(self._on_roll_range_requested)
        self._negative_tool.base_cleared.connect(lambda: self.controller.set_film_base(None))
        self.controller.film_base_changed.connect(self._sync_film_base)
        self._negative_tool.rgb_changed.connect(self.controller.set_invert_rgb)
        self._negative_tool.light_source_requested.connect(self._on_light_source)
        self._negative_tool.metering_changed.connect(self.controller.set_metering)
        self._negative_tool.pick_better_requested.connect(self._open_pick_better)
        self._negative_tool.metering_preview.connect(self.controller.preview_metering)
        self._negative_tool.region_draw_toggled.connect(self._on_region_draw_toggled)
        self._negative_tool.region_cleared.connect(lambda: self.controller.set_metering_rect(None))
        self._negative_tool.metering_reset_requested.connect(self._on_metering_reset)
        self._negative_tool.noritsu_suggest_requested.connect(lambda look: self._negative_tool.show_noritsu_suggestion(self.controller.noritsu_suggestion(look)))
        self._negative_tool.negadoctor_values_requested.connect(lambda take: self._negative_tool.show_negadoctor_values(self.controller.negadoctor_values(fresh=take), take))
        self._negative_tool.rgb_preview_requested.connect(self.controller.preview_invert_rgb)
        self.controller.negative_state_changed.connect(self._sync_negative_panel)
        negative_tools_col.addWidget(self._negative_tool)

        self._advanced = AdvancedPanels()
        self._advanced.probe_toggled.connect(self._on_probe_toggled)
        self._advanced.clear_pick_toggled.connect(self._on_clear_pick_toggled)
        self._advanced.clear_ref_cleared.connect(lambda: self.controller.set_linear_reference("clear", None))
        self._advanced.transfer_changed.connect(self._on_scan_transfer_changed)
        self._advanced.characterize_requested.connect(self._open_characterization)
        self._advanced.profiles_requested.connect(self._open_profiles)
        self._advanced.setups_requested.connect(self._open_setups)
        self._advanced.profile_chosen.connect(self._on_viewer_profile_chosen)
        self._advanced.profile_imported.connect(self._on_profile_imported)
        self._negative_tool.inversion_requested.connect(self._on_inversion_requested)
        self._negative_tool.compare_requested.connect(self._on_compare_requested)
        self.controller.history_changed.connect(self._refresh_split_sources)
        self._negative_tool.film_reference_requested.connect(self.show_film_reference)
        self.controller.inversion_changed.connect(self._sync_inversion)
        self.controller.negative_state_changed.connect(self._sync_inversion)     # the film type decides which film profiles are offered
        self._advanced.set_transfer(app_settings.get("scan_transfer"))
        self._negative_tool.advanced_toggled.connect(self._on_advanced_toggled)
        self._negative_tool.set_advanced(app_settings.get("advanced_mode"))
        self._advanced.setVisible(app_settings.get("advanced_mode"))
        self.controller.measurement_changed.connect(self._on_measurement_changed)
        self._sync_inversion()

        self._flatfield_tool = FlatFieldPanel()
        self._flatfield_tool.reference_picked.connect(self._on_flatfield_reference_picked)
        self._flatfield_tool.check_requested.connect(self._on_flatfield_check)
        self.controller.flatfield_checked.connect(self._on_flatfield_gain_checked)
        self._flatfield_tool.roll_requested.connect(self.controller.start_roll_flatfield)
        self._flatfield_tool.cancel_requested.connect(self.controller.cancel_roll_flatfield)
        self._flatfield_tool.remove_requested.connect(self.controller.clear_folder_flatfield)
        self._flatfield_tool.enabled_toggled.connect(self.controller.set_flatfield_enabled)
        self._flatfield_tool.method_changed.connect(self.controller.set_flatfield_method)
        self._flatfield_tool.permanent_reference_picked.connect(self._on_permanent_flatfield_picked)
        self._flatfield_tool.permanent_from_folder_requested.connect(self.controller.make_folder_flatfield_permanent)
        self._flatfield_tool.permanent_remove_requested.connect(self.controller.clear_permanent_flatfield)
        self._flatfield_tool.permanent_enabled_toggled.connect(self.controller.set_permanent_flatfield_enabled)
        self.controller.flatfield_changed.connect(self._refresh_flatfield_panel)
        self.controller.flatfield_busy_changed.connect(lambda _busy: self._refresh_flatfield_panel())
        self.controller.flatfield_progress.connect(self._flatfield_tool.set_progress)
        negative_tools_col.addWidget(self._flatfield_tool)
        self._edge_tool = EdgeBleedPanel()
        self._edge_tool.changed.connect(self.controller.set_edge_bleed)
        self._edge_tool.preview_requested.connect(self.controller.preview_edge_bleed)
        self._edge_tool.estimate_requested.connect(self._on_edge_estimate)
        negative_tools_col.addWidget(self._edge_tool)
        negative_tools_col.addWidget(self._advanced)

        self._crop_tool = CropToolPanel()
        self._crop_tool.rotate_left_requested.connect(lambda: self.rotate_proof(1) if self.proof_active() else self.controller.rotate(-1))
        self._crop_tool.rotate_right_requested.connect(lambda: self.rotate_proof(-1) if self.proof_active() else self.controller.rotate(1))
        self._crop_tool.flip_h_toggled.connect(self.controller.set_flip_h)
        self._crop_tool.flip_v_toggled.connect(self.controller.set_flip_v)
        self._crop_tool.crop_mode_toggled.connect(self._on_crop_mode_toggled)
        self._image_view.proof_picked.connect(self._on_proof_picked)
        self._exposure_tool.proof_requested.connect(self.toggle_proof)
        self._crop_tool.straighten_tool_toggled.connect(self._on_straighten_tool_toggled)
        self._crop_tool.corners_tool_toggled.connect(self._on_corners_tool_toggled)
        self._crop_tool.crop_cleared.connect(self._on_crop_cleared)
        self._crop_tool.enable_reset_button("Put Crop & Rotate back to its defaults: no crop, turn, flip, straightening, distortion, keystone or lens correction").clicked.connect(self._on_reset_geometry)
        self._crop_tool.auto_crop_requested.connect(self._on_auto_crop)
        self._crop_tool.gradient_crop_requested.connect(self._on_gradient_crop)
        self._crop_tool.ai_crop_requested.connect(self._on_ai_crop)
        self._crop_tool.auto_adjust_changed.connect(self.controller.adjust_auto_crop)
        self.controller.auto_adjust_available.connect(self._crop_tool.set_auto_adjust_enabled)
        self._crop_tool.guide_changed.connect(self._image_view.set_crop_guide)
        self._crop_tool.ratio_changed.connect(self._image_view.set_crop_ratio)
        self._crop_tool.fine_rotation_changed.connect(self.controller.set_fine_rotation)
        self._crop_tool.fine_rotation_preview.connect(self.controller.preview_fine_rotation)
        self._crop_tool.distortion_changed.connect(self.controller.set_distortion)
        self._crop_tool.distortion_preview.connect(self.controller.preview_distortion)
        self._crop_tool.lens_correction_changed.connect(self.controller.set_lens_correction)
        self._crop_tool.lens_distortion_requested.connect(self._on_lens_distortion)
        self.controller.lens_changed.connect(lambda: self._crop_tool.set_lens_info(self.controller.lens_info()))
        self._crop_tool.keystone_changed.connect(self.controller.set_keystone)
        self._crop_tool.keystone_preview.connect(self.controller.preview_keystone)
        self._crop_tool.auto_keystone_requested.connect(self._on_auto_keystone)
        self._image_view.set_crop_guide(*self._crop_tool.current_guide())
        self._image_view.crop_requested.connect(self._on_crop_requested)
        self._color_tool = ColorToolPanel()
        self._color_tool.color_changed.connect(self.controller.set_color)
        self._color_tool.preview_requested.connect(self.controller.preview_color)
        correction_widgets = [self._crop_tool]

        self._sharpening_tool = SharpeningToolPanel()
        self._sharpening_tool.changed.connect(self.controller.set_sharpen)
        self._sharpening_tool.preview_requested.connect(self.controller.preview_sharpen)

        self._blend_boxes: dict[str, BlendBox] = {}
        self._local_contrast_tool = LocalContrastToolPanel()
        self._local_contrast_tool.changed.connect(self.controller.set_local_contrast)
        self._local_contrast_tool.preview_requested.connect(self.controller.preview_local_contrast)

        self._denoise_tool = ChromaDenoiseToolPanel()
        self._denoise_tool.changed.connect(self.controller.set_chroma_denoise)
        self._denoise_tool.preview_requested.connect(self.controller.preview_chroma_denoise)

        self._altprocess_tool = AltProcessPanel()                  # NegPy's Alternative Processes: Lith, Cyanotype, Sabattier
        self._altprocess_tool.changed.connect(self.controller.set_altprocess)
        self._altprocess_tool.preview_requested.connect(self.controller.preview_altprocess)

        self._grainsharp_tool = GrainSharpeningPanel()
        self._grainsharp_tool.changed.connect(self.controller.set_grain_sharpening)
        self._grainsharp_tool.preview_requested.connect(self.controller.preview_grain_sharpening)
        self._grainsharp_tool.match_requested.connect(self.match_grain_size)

        self._dust_tool = DustToolPanel()
        self._dust_tool.changed.connect(
            lambda auto, threshold, size, sensitivity: self.controller.set_dust(auto, threshold, int(round(size)), sensitivity)
        )
        self._dust_tool.tool_changed.connect(self._on_dust_tool_changed)
        self._dust_tool.toggled.connect(lambda expanded: None if expanded else self._put_down_dust_tools())
        self._dust_tool.overlay_toggled.connect(self.controller.set_show_detections)
        self._dust_tool.undo_requested.connect(self.controller.undo_last_retouch)
        self._dust_tool.clear_requested.connect(self.controller.clear_retouch)
        self._dust_tool.enable_reset_button("Put Dust & Scratches back to its defaults: detection off, the manual repairs cleared").clicked.connect(lambda _c=False: self.controller.reset_dust())
        self.controller.scratches_changed.connect(self._dust_tool.set_manual_count)
        self._dust_tool.restore_deleted_requested.connect(self.controller.reset_deleted_detections)
        self.controller.detections_deleted_changed.connect(self._dust_tool.set_deleted_count)
        self._image_view.stroke_completed.connect(self._on_stroke_completed)
        self._image_view.tool_clicked.connect(self._on_tool_clicked)
        self._image_view.source_picked.connect(self.controller.set_clone_source)
        self.controller.clone_source_changed.connect(self._refresh_clone_marker)
        self.controller.image_adjusted.connect(self._refresh_clone_marker)
        self._dust_tool.clone_tool_shown.connect(lambda _on: self._refresh_clone_marker())
        self.controller.notice.connect(self._coord_label.setText)

        self._retouch_tool = RetouchPanel()
        self._retouch_tool.enable_reset_button("Put Retouch back to its defaults: every shape taken off").clicked.connect(lambda _c=False: self.controller.reset_retouch())
        self._retouch_picked = 0
        self._ai_dust_tool = AiDustPanel()
        self._ai_dust_tool.enable_reset_button("Put AI Dust back to its defaults: off").clicked.connect(lambda _c=False: self.controller.reset_ai_dust())
        self._ai_dust_tool.changed.connect(self.controller.set_ai_dust)
        self._ai_dust_tool.cancel_requested.connect(self.controller.cancel_ai_dust)
        self.controller.ai_dust_status.connect(self._refresh_ai_dust_panel)
        self._dust_guard_tool = DustGuardPanel()
        self._dust_guard_tool.enable_reset_button("Put Dust Guard back to its defaults: off").clicked.connect(lambda _c=False: self.controller.reset_dust_module("dustguard"))
        self._dust_guard_tool.changed.connect(lambda on, threshold, size, lines: self.controller.set_dust_module("dustguard", on, {"threshold": threshold, "size": size, "lines": lines}))
        self._film_dust_tool = FilmDustPanel()
        self._film_dust_tool.enable_reset_button("Put Film Dust back to its defaults: off").clicked.connect(lambda _c=False: self.controller.reset_dust_module("filmdust"))
        self._film_dust_tool.changed.connect(lambda on, polarity, sensitivity: self.controller.set_dust_module("filmdust", on, {"polarity": polarity, "sensitivity": sensitivity}))
        self._film_dust_tool.cancel_requested.connect(self.controller.cancel_film_dust)
        self._film_dust_tool.install_requested.connect(self._on_film_dust_install)
        self._ir_dust_tool = IrDustPanel()
        self._ir_dust_tool.enable_reset_button("Put Infrared Dust back to its defaults: off").clicked.connect(lambda _c=False: self.controller.reset_dust_module("irdust"))
        self._ir_dust_tool.changed.connect(lambda on, threshold, grow: self.controller.set_dust_module("irdust", on, {"threshold": threshold, "grow": grow}))
        self.controller.dust_modules_status.connect(self._refresh_dust_module_panels)
        self.controller.image_adjusted.connect(lambda *_a: self._refresh_dust_module_panels())      # (Dust Guard says what it repaired once the picture is drawn)

        self._error_marks_panel = ErrorMarksPanel()
        self._error_marks_panel.set_marks_visible(app_settings.get("error_marks_visible"))
        self._error_marks_panel.kind_chosen.connect(self._on_error_kind_chosen)
        self._error_marks_panel.toggled.connect(lambda expanded: None if expanded else self._put_down_error_tool())
        self._error_marks_panel.visibility_toggled.connect(self.set_error_marks_visible)
        self._error_marks_panel.clear_requested.connect(self._on_clear_error_marks)
        self._error_marks_panel.enable_reset_button("Remove every error mark from this photo").clicked.connect(lambda _c=False: self._on_clear_error_marks())
        self._image_view.error_mark_drawn.connect(self._on_error_mark_drawn)
        self._image_view.error_mark_context.connect(self._on_error_mark_context)
        self._image_view.set_error_marks_visible(app_settings.get("error_marks_visible"))
        self._error_tool_kind = ""
        self.controller.error_marks_changed.connect(self._refresh_error_marks)
        self.controller.file_changed.connect(self._sync_histogram_for_film)
        self.controller.negative_state_changed.connect(self._sync_histogram_for_film)
        self.controller.reverted.connect(self._sync_histogram_for_film)
        self.controller.image_adjusted.connect(self._refresh_error_marks)
        self.controller.reverted.connect(self._refresh_error_marks)
        self.controller.file_changed.connect(self._refresh_error_marks)

        negative_tools_col.addStretch(1)

        negative_tools_scroll = _ToolListScroll()
        negative_tools_scroll.setWidgetResizable(True)
        negative_tools_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        negative_tools_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        negative_tools_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        negative_tools_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        negative_tools_scroll.setWidget(negative_tools_content)

        self._negative_panel = SlideOutPanel(negative_tools_scroll)
        tool_row.addWidget(self._negative_panel, 0)

        correction_content = QWidget()
        correction_col = QVBoxLayout(correction_content)
        correction_col.setContentsMargins(0, 0, 0, 0)
        correction_col.setSpacing(THEME.space_sm)
        correction_widgets += [self._dust_tool, self._ai_dust_tool, self._dust_guard_tool, self._film_dust_tool, self._ir_dust_tool, self._retouch_tool, self._error_marks_panel]
        for panel in correction_widgets:
            correction_col.addWidget(panel)
        correction_col.addStretch(1)

        correction_scroll = _ToolListScroll()
        correction_scroll.setWidgetResizable(True)
        correction_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        correction_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        correction_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        correction_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        correction_scroll.setWidget(correction_content)

        self._correction_panel = SlideOutPanel(correction_scroll)
        tool_row.addWidget(self._correction_panel, 0)

        # the Tone tab is filled in the order the picture is made: exposure, contrast, shadows and highlights, the curve, the print's response, then the local masks
        for panel in (self._exposure_tool, self._contrast_tool, self._shadows_highlights_tool, self._tone_eq_tool, self._curve_tool, self._print_response_tool):
            tools_col.addWidget(panel)
        tools_col.addStretch(1)

        def new_tab(widgets):
            content = QWidget()
            col = QVBoxLayout(content)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(THEME.space_sm)
            for widget in widgets:
                col.addWidget(widget)
            col.addStretch(1)
            scroll = _ToolListScroll()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
            scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
            scroll.setWidget(content)
            return SlideOutPanel(scroll), col

        # Color: white balance and saturation, the colour mixer, then the lab's look (the last word on colour)
        self._color_panel, color_col = new_tab([self._color_tool, self._color_balance_tool, self._color_mixer_tool, self._color_toning_tool, self._lab_look_tool, self._altprocess_tool, self._edge_color_tool, self._halation_tool])
        tool_row.addWidget(self._color_panel, 0)
        # Detail, in the order the picture is made: chroma noise, local contrast, sharpening last
        self._detail_panel, detail_col = new_tab([self._denoise_tool, self._local_contrast_tool, self._sharpening_tool, self._grainsharp_tool, self._contrast_eq_tool, self._diffuse_tool])
        tool_row.addWidget(self._detail_panel, 0)

        self._finishing_tool = FinishingPanel()
        self._finishing_tool.changed.connect(self.controller.set_finishing)
        self._finishing_tool.preview_requested.connect(self.controller.preview_finishing)
        self._watermark_tool = WatermarkPanel()                    # darktable's Watermark: the marker
        self._watermark_tool.marks_changed.connect(lambda marks: self.controller.set_marks(marks, "watermark"))
        self._canister_tool = CanisterWatermarkPanel()             # EFAS's own: the canister, the camera and lens text, the old text mark
        self._canister_tool.changed.connect(self.controller.set_watermark)
        self._canister_tool.marks_changed.connect(lambda marks: self.controller.set_marks(marks, "canisterwm"))
        self._canister_tool.marks_replaced.connect(self._on_marks_replaced)
        self._canister_tool.edit_on_picture_toggled.connect(self._on_mark_editing_toggled)
        self._mark_editing = False
        self._watermark_tool.edit_on_picture_toggled.connect(self._on_mark_editing_toggled)
        self._watermark_tool.variables_requested.connect(self._show_watermark_variables)
        self._image_view.mark_edited.connect(self._on_mark_edited)
        watermark_content = QWidget()
        watermark_col = QVBoxLayout(watermark_content)
        watermark_col.setContentsMargins(0, 0, 0, 0)
        watermark_col.setSpacing(THEME.space_sm)
        watermark_col.addWidget(self._finishing_tool)
        watermark_col.addWidget(self._carrier_tool)
        watermark_col.addWidget(self._watermark_tool)
        watermark_col.addWidget(self._canister_tool)
        watermark_col.addStretch(1)

        watermark_scroll = _ToolListScroll()
        watermark_scroll.setWidgetResizable(True)
        watermark_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        watermark_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        watermark_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        watermark_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        watermark_scroll.setWidget(watermark_content)

        self._watermark_panel = SlideOutPanel(watermark_scroll)
        tool_row.addWidget(self._watermark_panel, 0)

        self._metadata_tab = RollCardTab(
            effective=self.controller.effective_metadata, source_exif=self._source_exif_for_metadata, other_rolls=self.controller.other_rolls
        )
        self._metadata_tab.roll_edited.connect(self.controller.set_roll)
        self._metadata_tab.frame_edited.connect(self.controller.set_metadata)
        self.controller.roll_changed.connect(self._on_roll_changed)
        metadata_content = QWidget()
        metadata_col = QVBoxLayout(metadata_content)
        metadata_col.setContentsMargins(0, 0, 0, 0)
        metadata_col.setSpacing(THEME.space_sm)
        self._tags_panel = TagsPanel()
        self._tags_panel.editor.add_requested.connect(lambda tags: self.controller.set_tags_for([self.controller.state.image_path], add=tags))
        self._tags_panel.editor.remove_requested.connect(lambda tags: self.controller.set_tags_for([self.controller.state.image_path], remove=tags))
        self.controller.tags_changed.connect(self._on_tags_changed)
        metadata_col.addWidget(self._tags_panel)
        metadata_col.addWidget(self._metadata_tab)
        metadata_col.addStretch(1)

        metadata_scroll = _ToolListScroll()
        metadata_scroll.setWidgetResizable(True)
        metadata_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        metadata_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        metadata_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        metadata_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        metadata_scroll.setWidget(metadata_content)

        self._metadata_panel = SlideOutPanel(metadata_scroll)
        tool_row.addWidget(self._metadata_panel, 0)

        # the Scan tab: the scanner, what it is set to, a prescan to crop on, and where the scan is saved (after NegPy's Scan tab)
        self._scan = ScanController()
        self._scanner_tool = ScannerPanel(self._scan)
        self._scan_setup_tool = ScanSetupPanel(self._scan)
        self._scan_output_tool = ScanOutputPanel(self._scan)
        self._scan_setup_tool.preview_button.clicked.connect(self._open_prescan)
        self._scanner_tool.install_requested.connect(self._scan.find_driver_plan)
        self._scan.driver_plan_ready.connect(self._on_driver_plan)
        self._scan.scan_finished.connect(self._on_scan_finished)
        scan_content = QWidget()
        scan_col = QVBoxLayout(scan_content)
        scan_col.setContentsMargins(0, 0, 0, 0)
        scan_col.setSpacing(THEME.space_sm)
        for panel in (self._scanner_tool, self._scan_setup_tool, self._scan_output_tool):
            scan_col.addWidget(panel)
        scan_col.addStretch(1)
        scan_scroll = _ToolListScroll()
        scan_scroll.setWidgetResizable(True)
        scan_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scan_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scan_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        scan_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        scan_scroll.setWidget(scan_content)
        self._scan_panel = SlideOutPanel(scan_scroll)
        tool_row.addWidget(self._scan_panel, 0)

        plugins_content = QWidget()
        plugins_col = QVBoxLayout(plugins_content)
        plugins_col.setContentsMargins(0, 0, 0, 0)
        plugins_col.setSpacing(THEME.space_sm)
        plugins_col.addStretch(1)
        plugins_scroll = _ToolListScroll()
        plugins_scroll.setWidgetResizable(True)
        plugins_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        plugins_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        plugins_scroll.setMinimumHeight(_TOOL_LIST_MIN_HEIGHT)
        plugins_scroll.setMinimumWidth(_TOOL_LIST_MIN_WIDTH)
        plugins_scroll.setWidget(plugins_content)
        self._plugins_panel = SlideOutPanel(plugins_scroll)
        tool_row.addWidget(self._plugins_panel, 0)
        self._tab_columns = {"scan": scan_col, "plugins": plugins_col, "exposure": tools_col, "correction": correction_col, "negative": negative_tools_col,
                             "watermark": watermark_col, "metadata": metadata_col, "color": color_col, "detail": detail_col}
        # each tab opens with its name and what it is for, and its modules sit under named groups (after NegPy's tabs)
        dress_tab(scan_col, "scan", "Scan", "Scan film with a film scanner: choose the scanner, set it up, preview and crop the frame, and scan it into a folder.")
        dress_tab(negative_tools_col, "negative", "Convert", "Turn the scan into a positive: the film, its base, and how it is metered and printed.")
        dress_tab(correction_col, "correction", "Frame & Clean", "Crop and straighten the picture, then take the dust, scratches and marks off it.",
                  (("Frame", self._crop_tool), ("Clean", self._dust_tool)))
        dress_tab(tools_col, "exposure", "Tone", "How light the picture is, and how its brightness is spread from shadows to highlights.",
                  (("Light", self._exposure_tool), ("Curves and response", self._tone_eq_tool)))
        dress_tab(color_col, "color", "Color", "Balance the colour, mix it, and give the picture the character of a lab or a film.",
                  (("Balance", self._color_tool), ("Mix and tone", self._color_mixer_tool), ("Look", self._lab_look_tool)))
        dress_tab(detail_col, "detail", "Detail", "Take out colour noise and bring out texture and sharpness.",
                  (("Noise", self._denoise_tool), ("Sharpness", self._local_contrast_tool)))
        dress_tab(watermark_col, "watermark", "Finish", "The last touches: a border, a vignette and the marks written on the picture.")
        dress_tab(metadata_col, "metadata", "Roll Card", "What the picture is: the roll, the film, the camera and the lens, and its tags.")
        dress_tab(plugins_col, "plugins", "Plugins", "The tools that plugins add.")

        # A module can be as narrow as the sidebar is made: its card follows the sidebar (what is inside it that cannot be that narrow is cut at the card's edge) instead of keeping its natural
        # width and running behind the frame, as every tab did once its controls grew wider than the sidebar's smallest size.
        for column in (scan_col, negative_tools_col, correction_col, tools_col, color_col, detail_col, watermark_col, metadata_col, plugins_col):
            for i in range(column.count()):
                item = column.itemAt(i).widget() if column.itemAt(i) is not None else None
                if item is not None:
                    item.setSizePolicy(QSizePolicy.Policy.Ignored, item.sizePolicy().verticalPolicy())

        # Search: the box above the modules. Type, and the modules that match - from every tab - are gathered in a list of their own, in place of the tab that was showing; clear
        # it and each goes back to its tab (see module_search.py). The list is a tab panel with no button on the rail.
        self._module_search_edit = QLineEdit()
        self._module_search_edit.setPlaceholderText("Search modules: tint, sharpen, dust, crop...")
        self._module_search_edit.setClearButtonEnabled(True)
        self._module_search_edit.setToolTip("Find modules by name, by what they do, or by a control inside them. Esc clears it and puts every module back")
        self._module_search_edit.addAction(QIcon(panel_icons.pixmap("search", 16, THEME.text_secondary)), QLineEdit.ActionPosition.LeadingPosition)
        self._module_search_status = QLabel("")
        self._module_search_status.setProperty("role", "hint")
        self._module_search_status.setWordWrap(True)
        self._search_panel, search_col = new_tab([])
        tool_row.addWidget(self._search_panel, 0)
        self._tab_before_search = ""
        self._active_tab_open = False
        self._quick_tab_open = False
        self._module_search_edit.textChanged.connect(self._on_search_text_for_tabs)
        self._module_search = ModuleSearch(self._tab_columns, search_col, 0, self._module_search_edit, self._module_search_status, self._show_search_results, self)
        self._quick_key_map: dict[int, str] = {}
        self._quick = QuickTab(self._module_search, lambda: self._search_panel._is_open, self._quick_key_of, self)

        tool_row.addStretch(1)

        sidebar.addWidget(tool_row_host, 1)       # (the search box is frozen above, with the histogram: see frozen_col below)

        sidebar_content.adjustSize()
        sidebar_scroll.setMinimumWidth(0)

        sidebar_pane = _SidebarPane()
        pane_col = QVBoxLayout(sidebar_pane)
        pane_col.setContentsMargins(2, THEME.space_md, THEME.space_md, 0)
        pane_col.setSpacing(THEME.space_md)
        bar_width = self.style().pixelMetric(self.style().PixelMetric.PM_ScrollBarExtent)
        frozen_content = QWidget()  # the histogram with its readings: as wide as the scrolling content below it, which has a scroll bar beside it
        frozen_col = QVBoxLayout(frozen_content)
        frozen_col.setContentsMargins(0, 0, bar_width, 0)
        frozen_col.addWidget(self._wb_panel)
        frozen = _ToolListScroll()  # as tall as the histogram and its readings are, but never so tall that the tools below lose their room: past that it scrolls inside itself
        frozen.setWidgetResizable(True)
        frozen.setFrameShape(QScrollArea.Shape.NoFrame)
        frozen.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        frozen.setWidget(frozen_content)
        frozen_search = QWidget()       # frozen too, like the header row of a spreadsheet: the search is always in reach however far the tools are scrolled
        search_col = QVBoxLayout(frozen_search)
        search_col.setContentsMargins(0, 0, bar_width, 0)
        search_col.setSpacing(THEME.space_md)
        search_col.addWidget(self._module_search_edit)
        search_col.addWidget(self._module_search_status)
        sidebar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        pane_col.addWidget(frozen, 0)  # frozen like the top row of a spreadsheet: it stays in view while the tools below scroll
        pane_col.addWidget(frozen_search, 0)
        pane_col.addWidget(sidebar_scroll, 1)
        sidebar_pane.hold(frozen, frozen_search)
        self._frozen_top = frozen
        self._sidebar_base_min = max(sidebar_content.minimumSizeHint().width(), self._wb_panel.minimumSizeHint().width() + bar_width)      # (the histogram has the scroll bar's width beside it, to line up with the tools below)
        sidebar_pane.setMinimumWidth(self._sidebar_base_min)
        self._sidebar_pane = sidebar_pane
        self._splitter.addWidget(sidebar_pane)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setStretchFactor(2, 0)
        for pane in (left_scroll, left_widget, sidebar_pane):
            pane.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self._left_last_width = max(_LEFT_WIDTH, left_scroll.minimumWidth())
        self._splitter.setSizes([self._left_last_width, 1000, _SIDEBAR_WIDTH])

    def _open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Image", "", file_dialog_filter()
        )
        if path:
            self.controller.open_file(path)

    def _after_film_base_change(self, paths: list[str]) -> None:
        """Photos were given (or lost) their own film base: their thumbnails are stale."""
        from ...features.browse.processor import forget_edited_thumbnail

        for p in paths:
            forget_edited_thumbnail(thumbnail_cache_dir(), p)
            self._lighttable.thumbnail_changed(p)
        self._filmstrip.reload_tiles(paths)
        self._lighttable_reload_rows()

    def _on_roll_check(self) -> None:
        paths, reference = self.controller.roll_check_inputs()
        RollCheckDialog(paths, reference, self, controller=self.controller, on_changed=self._after_film_base_change).exec()

    def _on_lens_distortion(self) -> None:
        """Crop & Rotate > Use the Profile's Distortion: the Distortion slider takes the value that matches the photo's lens profile."""
        k1 = self.controller.lens_profile_distortion()
        if k1 is None:
            self.statusBar().showMessage("The lens profile has no distortion data for this focal length.", 5000)
            return
        self.controller.set_distortion(k1)
        self._crop_tool.set_distortion(self.controller.state.distortion)
        self.statusBar().showMessage(f"Distortion set to {k1:+.3f} from the lens profile.", 5000)

    def _on_grade_sharpness(self) -> None:
        """File > Grade Sharpness: grade the frames of the folder in the filmstrip (or, with none there, the open photo's folder); each grade is kept and shows on its tile."""
        paths = self._filmstrip.paths() or self.controller.roll_check_inputs()[0]
        if not paths:
            self.statusBar().showMessage("Open a folder of photos first.", 4000)
            return
        dialog = SharpnessDialog(paths, self.controller._db, self, current=self.controller.state.image_path or "", on_graded=self._filmstrip.set_grade, open_frame=self.controller.open_file)
        self._sharpness_dialog = dialog
        dialog.exec()

    def _on_merge_scans(self) -> None:
        dlg = MergeDialog(self)
        dlg.open_requested.connect(self.controller.open_file)
        dlg.exec()

    def _on_stitch_scans(self) -> None:
        """File > Stitch Scans: join overlapping tiles of one big negative into one 16-bit picture, which can then be opened and converted like any scan."""
        dlg = StitchDialog(self)
        dlg.open_requested.connect(self.controller.open_file)
        dlg.exec()

    def _on_trichrome(self, paths: list | None = None) -> None:
        """File > Combine Photos into Colour (Trichrome), or the filmstrip's menu over three selected photos: three filtered black-and-white frames become one colour picture."""
        if self.controller.state.image_path:
            self.controller._save_edit_state()                 # the frames are read as edited, so the open photo's latest edits have to be saved first
        dlg = TrichromeDialog(self.controller.db_path, list(paths) if paths else None, self)
        dlg.open_requested.connect(self.controller.open_file)
        dlg.exec()

    def _on_contact_sheet(self) -> None:
        """File > Contact Sheet: ask for the layout and a file name, then build the PDF in the background with a progress box."""
        folder = self._filmstrip_folder
        paths = list_images_in_folder(folder) if folder else []
        if not paths:
            self._coord_label.setText("Contact sheet: open a photo or folder first.")
            return
        if self._sheet_worker is not None:
            self._coord_label.setText("A contact sheet is already being made.")
            return
        self._metadata_tab.flush()
        flags = edit_store.get_flags(self.controller._db, paths)
        rejected = sum(1 for p in paths if flags.get(p) == edit_store.FLAG_REJECTED)
        sess = self._session
        initial = SheetOptions(columns=sess["sheet_columns"], page=sess["sheet_page"], landscape=sess["sheet_landscape"],
                               include_rejected=sess["sheet_rejected"])
        dialog = ContactSheetDialog(len(paths), rejected, initial, self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        options = dialog.options()
        sess.update(sheet_columns=options.columns, sheet_page=options.page, sheet_landscape=options.landscape, sheet_rejected=options.include_rejected)
        session_store.save(sess)
        roll_name = RollCard.from_dict(edit_store.get_folder_roll(self.controller._db, edit_store.folder_key(folder, is_file=False))).name.strip()
        stem = (roll_name or os.path.basename(folder.rstrip("\\/")) or "roll") + " contact sheet.pdf"
        out, _filter = QFileDialog.getSaveFileName(self, "Save Contact Sheet", os.path.join(self._contact_sheet_folder(paths[0], folder), stem), "PDF (*.pdf)")
        if not out:
            return
        if not out.lower().endswith(".pdf"):
            out += ".pdf"
        shown = len(paths) - (0 if options.include_rejected else rejected)
        progress = QProgressDialog("Rendering frames...", "Cancel", 0, max(1, shown), self)
        progress.setWindowTitle("Contact Sheet")
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        worker = ContactSheetWorker(paths, options, out, self.controller.db_path)
        worker.progress.connect(lambda done, total, name: (progress.setMaximum(max(1, total)), progress.setValue(done), progress.setLabelText(f"Rendering {name} ({done} of {total})")))
        progress.canceled.connect(worker.cancel)
        worker.finished_all.connect(lambda summary: self._on_contact_sheet_finished(summary, progress))
        self._sheet_worker = worker
        worker.start()

    def _contact_sheet_folder(self, first_photo: str, fallback: str) -> str:
        """Where the contact sheet is offered to be saved: the Export panel's destination (the custom folder, or beside the originals), not the
        folder the photos were imported from. Falls back to that folder when the Export panel has no destination yet."""
        try:
            opts = dataclasses.replace(self._export_panel.options(), date_folders=False, preset_folders=False)
            where = export_logic.resolve_directory(first_photo, opts)
        except Exception:
            return fallback
        if not where or not os.path.isabs(where):
            return fallback
        try:
            os.makedirs(where, exist_ok=True)
        except OSError:
            return fallback
        return where

    def _on_contact_sheet_finished(self, summary: dict, progress) -> None:
        progress.close()
        self._sheet_worker = None
        if summary["cancelled"]:
            self._coord_label.setText("Contact sheet cancelled.")
            return
        if summary["error"] or not summary["path"]:
            QMessageBox.warning(self, "Contact Sheet", f"The contact sheet could not be made. {summary['error']}")
            return
        failed = summary["failed"]
        note = f" {len(failed)} photo{'s' if len(failed) != 1 else ''} could not be read and {'are' if len(failed) != 1 else 'is'} missing from it." if failed else ""
        self._coord_label.setText(f"Contact sheet saved: {summary['path']}")
        box = QMessageBox(QMessageBox.Icon.Information, "Contact Sheet", f"Saved {summary['frames']} frames to {os.path.basename(summary['path'])}.{note}", parent=self)
        open_btn = box.addButton("Open PDF", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Close", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(summary["path"]))

    def view_name(self) -> str:
        """Which page is up: "editor", "lighttable" (the Workbench), "slideshow", "maps" or "classroom"."""
        index = self._view_stack.currentIndex()
        return next((name for name, page in _VIEW_PAGES.items() if page == index), "editor")

    def slideshow_active(self) -> bool:
        return self.view_name() == "slideshow"

    def _slideshow_shown(self) -> list[tuple[str, str]]:
        return [(r["path"], slideshow_logic.caption(r["name"], r)) for r in self._lighttable.shown_rows()]

    def _slideshow_selected(self) -> list[tuple[str, str]]:
        return [(r["path"], slideshow_logic.caption(r["name"], r)) for r in self._lighttable.selected_rows()]

    def _slideshow_folder(self) -> list[tuple[str, str]]:
        return [(p, slideshow_logic.caption(p)) for p in self._filmstrip.paths()]

    def loupe_active(self) -> bool:
        return self._image_view.loupe_on()

    def toggle_loupe(self) -> None:
        """The grain focuser (Shift+L): a loupe at the cursor in the editor's picture."""
        on = not self._image_view.loupe_on()
        self._image_view.set_loupe(on)
        self.controller.set_loupe_wanted(on)         # (the photo is rendered at full size in the background so the glass can show real pixels, without HQ)
        self._loupe_action.setChecked(on)
        self._loupe_btn.setChecked(on)

    def lighttable_active(self) -> bool:
        return self._view_stack.currentIndex() == 1

    def lighttable_key(self, event) -> bool:
        return self._lighttable.handle_key(event)

    def set_view(self, name: str) -> None:
        """Switch between the editor, the Workbench (the Lighttable) and the pages that are still to come (Slideshow, Maps, Classroom)."""
        page = _VIEW_PAGES.get(name)
        if page is None or page == self._view_stack.currentIndex():
            return
        c = self.controller
        if self._view_stack.currentIndex() == _VIEW_PAGES["slideshow"] and name != "slideshow":
            self._slideshow.leave()
        leaving_maps = self._view_stack.currentIndex() == _VIEW_PAGES["maps"] and name != "maps"
        if leaving_maps:
            self._maps.leave()
        if self._view_stack.currentIndex() == 0:   # leaving the editor
            self._metadata_tab.flush()
            if c.state.image_path is not None:
                c._save_edit_state()
                self._lighttable.thumbnail_changed(c.state.image_path)
            self._peaking_timer.stop()
        self._filmstrip.set_in_editor(name == "editor")
        self._conflict_badge.set_in_editor(name == "editor")
        self._view_stack.setCurrentIndex(page)
        self._refresh_edit_actions()
        if name == "lighttable":
            self._lighttable_reload_rows()
            self.lighttable_refresh()
            self._lighttable.focus_grid()
        elif name == "slideshow":
            if self._lighttable.row_count() == 0:   # the Workbench has not been opened yet this session: read the library for it (and look for new photos)
                self._lighttable_reload_rows()
                self.lighttable_refresh()
            self._slideshow.open_slideshow(self.controller.state.image_path)
        elif name == "maps":
            if self._lighttable.row_count() == 0:   # the Workbench has not been opened yet this session: read the library for the map (and look for new photos)
                self._lighttable_reload_rows()
                self.lighttable_refresh()
            self._maps.enter()
            self._maps.map_widget.setFocus()
            self._undo_action.setEnabled(True)
            self._redo_action.setEnabled(True)
        elif name == "classroom":
            self._classroom.open_classroom()
        elif name == "editor":
            self._image_view.setFocus()
        for key, btn in self._view_buttons.items():
            btn.setChecked(key == name)
        if leaving_maps:
            self._refresh_edit_actions()
        self._plugin_emit("view_changed", {"view": "workbench" if name == "lighttable" else name})
        self._refresh_hotstack_ui()

    def _photo_action_for_open(self, action) -> None:
        path = self.controller.state.image_path
        if path:
            action([path])
        else:
            self._coord_label.setText("Open a photo first.")

    def _leave_photos(self, paths: list[str]) -> None:
        """If the open photo is among `paths`, move the editor to the nearest photo in the filmstrip that is staying."""
        current = self.controller.state.image_path
        gone = {library_query.norm(p) for p in paths}
        if not current or library_query.norm(current) not in gone:
            return
        strip = self._filmstrip.paths()
        keys = [library_query.norm(p) for p in strip]
        here = keys.index(library_query.norm(current)) if library_query.norm(current) in keys else -1
        ordered = strip[here + 1:] + strip[:here][::-1] if here >= 0 else []
        stay = next((p for p in ordered if library_query.norm(p) not in gone), None)
        if stay is not None:
            self.controller.open_file(stay)

    def _after_photos_left(self, paths: list[str], message: str) -> None:
        self._filmstrip.remove_paths(paths)
        self._lighttable_reload_rows()
        self._lighttable.set_index_status(message)
        self._coord_label.setText(message)

    def _on_collection_save(self, name: str, state: dict) -> None:
        edit_store.save_collection(self.controller._db, name, state)
        self._lighttable.set_collections(edit_store.list_collections(self.controller._db), select=name)
        self._lighttable.set_index_status(f"Saved smart collection '{name}'")

    def _on_collection_delete(self, name: str) -> None:
        if QMessageBox.question(self, "Delete smart collection", f"Delete the smart collection '{name}'? Your photos are not touched.") != QMessageBox.StandardButton.Yes:
            return
        edit_store.delete_collection(self.controller._db, name)
        self._lighttable.set_collections(edit_store.list_collections(self.controller._db))

    def _ask_bulk_crop(self, mode: str, n: int, cropped: int) -> tuple[bool, bool]:
        """The small confirmation before a whole-roll crop. Returns (go ahead, also replace crops that already exist)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        replace = None
        if mode == "auto":
            box.setWindowTitle("Crop Roll")
            box.setText(f"Auto-crop {n} photo{'s' if n != 1 else ''} in this roll?")
            box.setInformativeText("Each photo is cropped to the picture inside its scan border, and straightened if slightly tilted. Photos with no clear border are left as they "
                                   "are. This cannot be undone in one step.")
            if cropped:
                replace = QCheckBox(f"Also replace the {cropped} crop{'s' if cropped != 1 else ''} already made")
                box.setCheckBox(replace)
            same = QCheckBox("Make every crop the same size")
            same.setChecked(app_settings.get("crop_roll_same_size"))
            same.setToolTip("Frames of one roll are one size: the crops are made the size most of them share, each centred where its own border was found. "
                            "A frame whose crop is quite different (a half frame, a partly hidden border) is left as found.")
            grid = box.layout()
            grid.addWidget(same, grid.rowCount(), 0, 1, grid.columnCount())
            go = box.addButton(f"Crop {n} Photo{'s' if n != 1 else ''}", QMessageBox.ButtonRole.AcceptRole)
        else:
            same = None
            box.setWindowTitle("Reset Crops")
            box.setText(f"Remove the crop from {cropped} photo{'s' if cropped != 1 else ''}?")
            box.setInformativeText("Only crops are removed. Rotation, straightening, tone, colour and every other edit stay. This cannot be undone in one step.")
            go = box.addButton("Reset Crops", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if same is not None and box.clickedButton() is go:
            app_settings.save({"crop_roll_same_size": same.isChecked()})
        return box.clickedButton() is go, bool(replace is not None and replace.isChecked())

    def bulk_crop(self, mode: str) -> None:
        """Crop Roll / Reset Crops: every photo in the filmstrip. The open photo goes through the editor (so it can be undone); the rest are saved straight to the database."""
        if self._bulk_worker is not None and self._bulk_worker.isRunning():
            self._bulk_worker.cancel()
            return
        paths = self._filmstrip.paths()
        if not paths:
            self._coord_label.setText("Open a roll first (click a folder in the Library).")
            return
        c = self.controller
        open_path = c.state.image_path
        open_key = library_query.norm(open_path) if open_path else None
        others = [p for p in paths if library_query.norm(p) != open_key]
        in_roll = len(others) != len(paths)
        cropped = count_cropped(c._db, others) + (1 if in_roll and c.state.crop_rect else 0)
        if mode == "reset" and not cropped:
            QMessageBox.information(self, "Reset Crops", "None of the photos in this roll have a crop.")
            return
        go, replace = self._ask_bulk_crop(mode, len(paths), cropped)
        if not go:
            return
        c._save_edit_state() if open_path else None
        self._bulk_open = (mode, replace, in_roll)
        self._bulk_worker = worker = BulkCropWorker(mode, others, c.db_path, replace, mode == "auto" and app_settings.get("crop_roll_same_size"))
        worker.progress.connect(lambda i, n, name: (self._filmstrip.set_bulk_progress(i, n + (1 if in_roll else 0), name),
                                                     self._coord_label.setText(f"{'Cropping' if mode == 'auto' else 'Resetting crops'}: {i + 1} of {n}  {name}")))
        worker.photo_done.connect(self._refresh_photo_tiles)
        worker.finished_all.connect(self._on_bulk_crop_finished)
        self._filmstrip.set_bulk_busy(True)
        worker.start()

    def _on_bulk_crop_finished(self, summary: dict) -> None:
        mode, replace, in_roll = self._bulk_open
        self._bulk_worker = None
        self._filmstrip.set_bulk_busy(False)
        c = self.controller
        done = len(summary["done"])
        skipped = summary["skipped"]
        if in_roll and not summary["cancelled"]:
            if mode == "auto":
                if replace or not c.state.crop_rect:
                    if c.auto_crop():
                        done += 1
                        self._match_open_crop(summary.get("shared") or {})
                    else:
                        skipped.append((c.state.image_path, "no clear border found"))
                else:
                    skipped.append((c.state.image_path, "has a crop"))
            elif c.state.crop_rect:
                self._on_crop_cleared()
                done += 1
        if summary.get("ops"):
            self.controller.record_roll_action(self._filmstrip_folder, "Crop Roll" if mode == "auto" else "Reset Crops", summary["ops"])
        for p in summary["done"]:
            self._filmstrip.mark_edited(p)
            self._lighttable.thumbnail_changed(p)
        self._filmstrip.reload_tiles(summary["done"])
        parts = [f"{'Cropped' if mode == 'auto' else 'Reset the crop on'} {done} photo{'s' if done != 1 else ''}"]
        resized = len(summary.get("resized") or [])
        kept = sum(1 for _p, why in skipped if why == "has a crop")
        none = sum(1 for _p, why in skipped if why == "no clear border found")
        if resized:
            parts.append(f"{resized} made the same size as the rest")
        if kept:
            parts.append(f"{kept} already had a crop")
        if none:
            parts.append(f"{none} had no clear border")
        if summary["failed"]:
            parts.append(f"{len(summary['failed'])} failed")
        if summary["cancelled"]:
            parts.append("stopped early")
        self._coord_label.setText("; ".join(parts) + ".")
        self._lighttable_reload_rows()
        self._show_bulk_crop_result(mode, done, kept, none, summary)

    def _match_open_crop(self, shared: dict) -> None:
        """The open photo's crop, just made in the editor, takes the size the rest of the roll's crops were given (Crop Roll > Make every crop the same size)."""
        c = self.controller
        rect = c.state.crop_rect
        if not shared or rect is None:
            return
        frame_h, frame_w = c._current_frame_size()
        new = stabilize_rect(tuple(rect), frame_w, frame_h, shared)
        if new != tuple(rect):
            c.set_crop_rect(new)

    def _refresh_photo_tiles(self, path: str) -> None:
        """One photo's crop (or other saved edit) changed behind the editor's back: its tile in the filmstrip and the Workbench show it straight away."""
        self._filmstrip.reload_tiles([path])
        self._filmstrip.mark_edited(path)
        self._lighttable.thumbnail_changed(path)

    def _refresh_roll_undo(self) -> None:
        entry = self.controller.roll_undo_entry(self._filmstrip_folder)
        if entry is None:
            self._filmstrip.set_roll_undo(None)
        else:
            n = len(entry.ops)
            self._filmstrip.set_roll_undo(entry.label, f"Undo {entry.label} ({n} photo{'s' if n != 1 else ''}, {entry.created}). Photos edited since are left alone. "
                                                      "The photo open in the editor is undone with Ctrl+Z.")

    def _ask_undo_roll(self, label: str, n: int) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(f"Undo {label}")
        box.setText(f"Undo {label} on {n} photo{'s' if n != 1 else ''}?")
        box.setInformativeText("Their edits go back to how they were before. A photo you have edited since is left as it is. The photo open in the editor is not changed here (use Ctrl+Z).")
        go = box.addButton("Undo", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is go

    def undo_roll_action(self) -> None:
        """The filmstrip's Undo button: the last whole-roll action in this folder, undone in one step."""
        entry = self.controller.roll_undo_entry(self._filmstrip_folder)
        if entry is None or not self._ask_undo_roll(entry.label, len(entry.ops)):
            return
        _entry, result = self.controller.undo_roll_action(self._filmstrip_folder)
        from ...features.browse.processor import forget_edited_thumbnail

        for p in result.restored:
            forget_edited_thumbnail(thumbnail_cache_dir(), p)
            self._lighttable.thumbnail_changed(p)
            self._filmstrip.mark_edited(p)
        self._filmstrip.reload_tiles(result.restored)
        self._lighttable_reload_rows()
        lines = [f"Undid {entry.label} on {len(result.restored)} photo{'s' if len(result.restored) != 1 else ''}."]
        if result.skipped:
            lines.append(f"{len(result.skipped)} left as they are, because they were edited since: " + ", ".join(os.path.basename(p) for p, _w in result.skipped[:8])
                         + ("..." if len(result.skipped) > 8 else ""))
        self._coord_label.setText(lines[0])
        QMessageBox.information(self, f"Undo {entry.label}", "\n\n".join(lines))

    def _show_bulk_crop_result(self, mode: str, done: int, kept: int, none: int, summary: dict) -> None:
        """A plain account of what a whole-roll crop did, so it is never a guess whether it worked."""
        lines = [f"{'Cropped' if mode == 'auto' else 'Removed the crop from'} {done} photo{'s' if done != 1 else ''}."]
        if kept:
            lines.append(f"{kept} already had a crop and {'was' if kept == 1 else 'were'} left alone.")
        if none:
            lines.append(f"{none} had no clear border around the picture, so {'it was' if none == 1 else 'they were'} left as {'it is' if none == 1 else 'they are'}. "
                         "Auto crop needs the picture to stand out from the scan's border; use the editor's Gradient Border Crop or draw the crop by hand for those.")
        if summary["cancelled"]:
            lines.append("You stopped it early; the photos not reached were not changed.")
        if summary["failed"]:
            lines.append(f"{len(summary['failed'])} could not be changed (see below).")
        box = QMessageBox.information if not summary["failed"] else QMessageBox.warning
        detail = "\n".join(f"{os.path.basename(p)}: {why}" for p, why in summary["failed"][:10])
        box(self, "Crop Roll" if mode == "auto" else "Reset Crops", "\n\n".join(lines) + (("\n\n" + detail) if detail else ""))

    def _on_versions_changed(self, path: str) -> None:
        """The open photo's versions changed (or a photo opened): the panel and the Workbench's x2 badges follow."""
        if path == self.controller.state.image_path:
            self._versions_panel.set_versions(self.controller.version_list(), next((n for n, a in self.controller.version_list() if a), None))
        if self.lighttable_active():
            self._lighttable_reload_rows()

    def make_virtual_copies(self, paths: list[str]) -> None:
        """The Workbench's Make Virtual Copy: another version of each selected photo, starting from its saved edit."""
        made = [p for p in paths if p and self.controller.new_version_for_path(p)]
        if made:
            self._lighttable.set_index_status(f"Made {len(made)} virtual cop{'ies' if len(made) != 1 else 'y'}")
        self._lighttable_reload_rows()

    def remove_photos(self, paths: list[str]) -> None:
        """Take photos off the Workbench and the filmstrip. Nothing on disk changes."""
        paths = [p for p in dict.fromkeys(paths) if p]
        if not paths:
            return
        self._leave_photos(paths)
        self.controller.hide_photos(paths)
        n = len(paths)
        self._after_photos_left(paths, f"Removed {n} photo{'s' if n != 1 else ''} from the Workbench. {'They are' if n != 1 else 'It is'} still on disk (restore from Removed Photos in the Workbench or the File menu).")

    def delete_photos(self, paths: list[str]) -> None:
        """Delete photos from disk (to the Recycle Bin) after a very explicit confirmation."""
        paths = [p for p in dict.fromkeys(paths) if p]
        if not paths or not confirm_delete_from_disk(paths, self):
            return
        self._leave_photos(paths)
        try:
            result = self.controller.delete_photos_from_disk(paths)
        except photo_removal.TrashUnavailable as exc:
            QMessageBox.warning(self, "Delete from Disk", str(exc))
            return
        gone = result.deleted + [p for p in result.skipped if not os.path.exists(p)]
        if gone:
            self._after_photos_left(gone, f"Deleted {len(result.deleted)} photo{'s' if len(result.deleted) != 1 else ''} from disk (in the Recycle Bin).")
        if result.failed:
            lines = "\n".join(f"{os.path.basename(p)}: {why}" for p, why in result.failed[:10])
            QMessageBox.warning(self, "Delete from Disk", f"{len(result.failed)} photo(s) could not be deleted and were left where they are:\n\n{lines}")

    def find_duplicates(self) -> None:
        """Open the duplicate finder on every photo in the Workbench."""
        rows = self._lighttable.all_rows()
        if len(rows) < 2:
            self._coord_label.setText("Find Duplicates: the Workbench needs at least two photos (press Refresh in the Workbench first).")
            return
        infos = [photo_duplicates.Info(r["path"], int(r["size"]), int(r["width"]), int(r["height"]), int(r["rating"]), bool(r["edited"]), int(r.get("versions", 1)), len(r.get("tags", ())))
                 for r in rows]
        dlg = DuplicatesDialog(infos, thumbnail_cache_dir(), self)
        dlg.remove_requested.connect(self.remove_photos)

        def delete(paths: list[str]) -> None:
            self.delete_photos(paths)
            dlg.drop([p for p in paths if not os.path.exists(p)])

        dlg.delete_requested.connect(delete)
        dlg.exec()

    def show_removed_photos(self) -> None:
        dlg = RemovedPhotosDialog(self.controller.hidden_photos(), self)

        def restore(paths: list[str]) -> None:
            self.controller.restore_photos(paths)
            dlg.set_paths(self.controller.hidden_photos())
            folder = self._filmstrip_folder
            if folder:
                self._on_library_folder_selected(folder)
            self._lighttable_reload_rows()
            self._lighttable.set_index_status(f"Restored {len(paths)} photo{'s' if len(paths) != 1 else ''} to the Workbench.")

        dlg.restore_requested.connect(restore)
        dlg.exec()

    def open_in_editor(self, path: str) -> None:
        self.set_view("editor")
        self.controller.open_file(path)

    def _map_host(self) -> MapHost:
        """What the Maps view uses of the rest of the program: the library's photos, the database, tags, opening a photo."""
        c = self.controller
        return MapHost(
            conn=lambda: c._db,
            all_rows=self._lighttable.all_rows,
            shown_rows=self._lighttable.shown_rows,
            selected_paths=self._lighttable.selected_paths,
            open_photo=self.open_in_editor,
            show_workbench=self._show_workbench_search,
            set_tags=lambda paths, add, remove: c.set_tags_for(paths, add, remove),
            delete_tag=lambda tag: c.delete_tag(tag, True),
            rename_tag=lambda old, new: c.rename_tag(old, new, True),
            reload_rows=self._lighttable_reload_rows,
            places_changed=self._after_places_changed,
            thumb_cache_dir=thumbnail_cache_dir(),
        )

    def _show_workbench_search(self, query: str) -> None:
        """Go to the Workbench, with a search typed in (the Maps view's "go to collection")."""
        self.set_view("lighttable")
        if query:
            self._lighttable.set_search(query)

    def _after_places_changed(self, paths: list[str]) -> None:
        """Photos were given other places on the map: the open photo's export details and watermark variables may use its place."""
        current = self.controller.state.image_path
        if current and library_query.norm(current) in {library_query.norm(p) for p in paths}:
            self.controller._refresh_watermark_variables()

    def lighttable_roots(self) -> list[str]:
        """The folders the Lighttable covers: the Library panel's roots, and the folders opened recently or now (outside them)."""
        roots = [r for r in self._library_panel._tree.roots() if r]
        extra = [f for f in (*self._session.get("recent_folders", []), self._filmstrip_folder, *self._live.folders()) if f and os.path.isdir(f)]
        chosen: list[str] = []
        for r in sorted(roots + extra, key=lambda p: len(library_query.norm(p))):
            n = library_query.norm(r).rstrip("\\/") + os.sep
            if not any(n.startswith(library_query.norm(c).rstrip("\\/") + os.sep) or n == library_query.norm(c) + os.sep for c in chosen):
                chosen.append(r)
        return chosen

    def _lighttable_reload_rows(self) -> None:
        """Show what the index already holds, with the editor's ratings, flags and edits joined in."""
        roots = self.lighttable_roots()
        index = LibraryIndex()
        try:
            records = index.under(roots)
        finally:
            index.close()
        hidden = self.controller.hidden_keys()
        if hidden:
            records = [r for r in records if library_query.norm(r["path"]) not in hidden]
        self._lighttable.set_removed_count(len(hidden))
        meta = library_query.load_meta(self.controller._db, records)
        self._lighttable.set_rows(library_query.build_rows(records, meta))

    def lighttable_refresh(self, force: bool = False) -> None:
        """Bring the index up to date in the background (new, changed and removed photos); the grid reloads when it has news."""
        if self._index_worker is not None and self._index_worker.isRunning():
            return
        roots = self.lighttable_roots()
        if not roots:
            self._lighttable.set_index_status("No folders yet: add one in the Library panel")
            return
        worker = LibraryIndexWorker(roots, excluded=self._library_panel.hidden_folders())
        worker.progress.connect(lambda done, total: self._lighttable.set_index_status(f"Reading photos {done:,} of {total:,}", done, total))
        worker.finished_ok.connect(self._on_index_finished)
        self._index_worker = worker
        self._lighttable.set_index_status("Looking for photos...")
        worker.start()

    # ------------------------------------------------------------ hotstack folders
    def hotstack_folders(self) -> list[str]:
        """The folders marked as hotstack (all of them, whether or not they can be reached just now)."""
        return list(app_settings.get("hotstack_folders"))

    def _on_hotstack_requested(self, folder: str, on: bool) -> None:
        """A folder was marked (or unmarked) as a hotstack in a Library list: it is saved, drawn red in both lists, and watched - each photo that lands in it is shown as it arrives."""
        norm = library_query.norm
        folders = [f for f in self.hotstack_folders() if norm(f) != norm(folder)]
        if on:
            folders.append(folder)
        app_settings.save({"hotstack_folders": folders})
        self._apply_hotstack()
        name = os.path.basename(folder.rstrip("\\/")) or folder
        if on:
            self._coord_label.setText(f"{name} is a hotstack now: photos that land in it are shown as they arrive.")
            self.lighttable_refresh()   # what is in the folder already is read into the Workbench
        else:
            self._coord_label.setText(f"{name} is not a hotstack any more.")

    def _apply_hotstack(self) -> None:
        """Draw the marked folders red, watch them, and update what depends on them."""
        folders = self.hotstack_folders()
        self._library_panel.set_hotstack(folders)
        self._lighttable.library_panel.set_hotstack(folders)
        self._live.set_folders(folders)
        self._sync_live_ui()

    def _sync_live_ui(self) -> None:
        self._lighttable.set_hotstack_info(self._live.folders())
        self._lighttable.set_retake(self._retake)
        self._cancel_retake_action.setEnabled(self._retake is not None)
        self._refresh_hotstack_ui()

    def _path_in_hotstack(self, path: str) -> bool:
        """Whether a photo or folder is a hotstack folder or inside one."""
        norm = library_query.norm
        return any(live_filing.is_under(path, f) or norm(path) == norm(f) for f in self._live.folders())

    def _in_hotstack(self) -> bool:
        """Whether the person is in a hotstack folder: browsing it in the Workbench's Library list, or with a photo of it selected there, or - in the editor - with one of its photos open."""
        if not self._live.folders():
            return False
        if self.lighttable_active():
            chosen = self._lighttable.library_panel.selected_folder()
            return bool(chosen and self._path_in_hotstack(chosen)) or any(self._path_in_hotstack(p) for p in self._lighttable.selected_paths())
        path = self.controller.state.image_path
        return bool(path) and self._path_in_hotstack(path)

    def _refresh_hotstack_ui(self, *_args) -> None:
        """What belongs to a hotstack shows only while the person is in a hotstack folder: the flame button (with Retake in its menu), Retake in the File menu, and - when there are photos to
        file - Finish Session. Cancel Retake stays available for as long as a retake is waiting."""
        inside = self._in_hotstack()
        show = bool(self._live_session) and inside
        self._lighttable.set_in_hotstack(inside)
        self._lighttable.set_session(len(self._live_session), show)
        finish, retake, cancel = (getattr(self, name, None) for name in ("_finish_live_action", "_retake_action", "_cancel_retake_action"))   # (this can run while the window is still being built)
        if finish is not None:
            finish.setEnabled(show)
        if retake is not None:
            retake.setVisible(inside)
        if cancel is not None:
            cancel.setVisible(self._retake is not None)

    def _on_live_arrived(self, paths: list[str]) -> None:
        """Photos landed in a hotstack folder: they are read into the library, shown in the Workbench (the newest one selected) and, if asked, opened in the editor. When a retake is
        waiting, the first of them takes the place of the photo being retaken."""
        added = list(paths)
        swapped = self._take_retake(paths[0]) if self._retake else None
        if swapped is not None:
            target, in_session = swapped
            paths = [target, *paths[1:]]
            added = paths[1:] + ([target] if in_session else [])
        last = paths[-1]
        records = []
        for path in paths:
            try:
                records.append(read_record(path))
            except OSError:
                continue
        if records:
            index = LibraryIndex()
            try:
                index.upsert(records)
            finally:
                index.close()
        self._remember_session(added)
        name = os.path.basename(paths[0])
        message = (f"Retake: the new photo is {name}. The old one is set aside in its Retakes folder, and the new one starts with the old one's edits."
                   if swapped is not None else live_logic.describe(paths))
        if swapped is None and self._retake_note:
            message += " " + self._retake_note
        self._retake_note = ""
        if self.lighttable_active():
            self._lighttable_reload_rows()
            if not self._lighttable.select_path(last):
                message += " (the Workbench's search or filters are hiding it)"
            self._lighttable.set_index_status(message)
        self._coord_label.setText(message)
        if self._lighttable.live_editor():
            if library_query.norm(last) not in {library_query.norm(p) for p in self._filmstrip.paths()}:
                self._on_library_folder_selected(os.path.dirname(last))   # the filmstrip lists the folder again, with the new frame in it
            self.open_in_editor(last)

    def _remember_session(self, added: list[str]) -> None:
        """The photos that arrived are part of the session until it is finished (kept across restarts)."""
        norm = library_query.norm
        have = {norm(p) for p in self._live_session}
        for path in added:
            if norm(path) not in have:
                self._live_session.append(path)
                have.add(norm(path))
        app_settings.save({"live_session": self._live_session, "live_aside": self._live_aside})
        self._refresh_hotstack_ui()

    # ------------------------------------------------------------ retakes
    def arm_retake(self, path: str) -> None:
        """Retake a photo: shoot it again, and the next photo that arrives replaces it - it takes the name and place of this one, which is set aside in a Retakes folder beside it (never
        deleted). Choosing the same photo again cancels."""
        norm = library_query.norm
        if self._retake and norm(self._retake) == norm(path):
            self.cancel_retake()
            return
        if not os.path.isfile(path):
            self._coord_label.setText("That photo is not on disk any more, so it cannot be retaken.")
            return
        if not self._live.running():
            self._coord_label.setText("A retake needs a hotstack folder to catch the new photo: right-click a folder in the Library list, choose Mark as Hotstack, then ask again.")
            return
        self._retake = path
        self._sync_live_ui()
        name = os.path.basename(path)
        self._coord_label.setText(f"Retake armed for {name}: take the photo again. The next photo to arrive replaces it (this one is set aside in a Retakes folder). Choose Retake again to cancel.")
        self._lighttable.set_index_status(f"Retake: waiting for the new {name}")

    def cancel_retake(self) -> None:
        if self._retake is None:
            return
        self._retake = None
        self._sync_live_ui()
        self._coord_label.setText("Retake cancelled.")
        self._lighttable.set_index_status("Retake cancelled")

    def _take_retake(self, new: str) -> tuple[str, bool] | None:
        """The photo waiting to be retaken is set aside and `new` takes its name and place. Returns (where the new photo is, whether the old one belonged to this session), or None when it
        could not be done - the new photo is then an ordinary arrival."""
        old, self._retake = self._retake, None
        self._sync_live_ui()
        name = os.path.basename(old)
        if not os.path.isfile(old):
            self._retake_note = f"The photo to retake ({name}) is not there any more, so the new photo is kept as it is."
            return None
        c = self.controller
        norm = library_query.norm
        open_here = bool(c.state.image_path) and norm(c.state.image_path) == norm(old)
        if open_here:
            c._save_edit_state()   # what was done to the old photo moves on to the retake
        try:
            aside, target = live_filing.swap_in_retake(old, new)
        except OSError as exc:
            self._retake_note = f"The retake could not replace {name} ({exc}), so the new photo is kept as it is."
            return None
        self._live.ignore([aside, target])
        c.swap_in_retake(old, aside, target)
        in_session = norm(old) in {norm(p) for p in self._live_session}
        if in_session:
            self._live_aside.append(aside)
            self._live_session = [target if norm(p) == norm(old) else p for p in self._live_session]
        if open_here and not self._lighttable.live_editor():
            c.open_file(target)   # the editor shows the new file, not the one that was set aside
        return target, in_session

    # ------------------------------------------------------------ finishing a session
    def choose_live_date_folder(self) -> None:
        """Pick the folder Finish Session puts its dated folders (DD-MM-YYYY) into; it is kept until it is changed."""
        start = app_settings.get("live_date_folder") or next(iter(self._live.folders()), "")
        folder = QFileDialog.getExistingDirectory(self, "Where should the dated folders go?", start if os.path.isdir(start) else "")
        if folder:
            self.set_live_date_folder(os.path.normpath(folder))

    def set_live_date_folder(self, folder: str) -> None:
        """Remember where Finish Session puts its dated folders ("" = inside the hotstack folder, as before)."""
        app_settings.save({"live_date_folder": folder})
        folder = app_settings.get("live_date_folder")
        self._lighttable.set_date_folder(folder)
        if not folder:
            self._coord_label.setText("Dated folders go inside the hotstack folder.")
            return
        roots = self._lighttable.library_panel.roots()
        shown = any(live_filing.is_under(folder, r) or library_query.norm(folder) == library_query.norm(r) for r in roots)
        self._coord_label.setText(f"Finish Session now puts its dated folders into {folder}." + ("" if shown else " That folder is not in your Library, so the filed photos will not show in the Workbench until you add it."))

    def finish_live_session(self) -> None:
        """Done with the photos that arrived in a hotstack folder: put them into a dated folder (DD-MM-YYYY, by the day of each file) inside it - or inside the folder chosen for them - and the
        retaken ones that were set aside into a Retakes folder in that. With "Clear the Hotstack Folder When Finished" on, the older photos lying loose in the hotstack folder go the same way.
        Everything saved for a photo - edits, rating, flag, tags, versions - and its folder's flat field and Roll Card go with it. Nothing is deleted."""
        norm = library_query.norm
        date_root = app_settings.get("live_date_folder")
        if date_root and not os.path.isdir(date_root) and not os.path.isdir(os.path.dirname(date_root.rstrip("/\\"))):
            QMessageBox.warning(self, "Finish Session", f"The folder chosen for the dated folders is not there:\n{date_root}\n\nChoose it again from the flame menu (Date Folder Location), or use the hotstack folder.")
            return
        session = [p for p in self._live_session if os.path.isfile(p)]
        asides = [p for p in self._live_aside if os.path.isfile(p)]
        folders = self._live.folders()
        leftovers, arriving = live_filing.leftover_photos(folders, session + asides) if self._lighttable.clear_folder() else ([], 0)
        old = {norm(p) for p in leftovers}
        plan = live_filing.finish_plan(session, asides, folders, date_root, leftovers)
        if not plan:
            self._live_session, self._live_aside = [], []
            app_settings.save({"live_session": [], "live_aside": []})
            self._refresh_hotstack_ui()
            self._coord_label.setText("Nothing to file: the photos of this session are already in their dated folders, or are gone.")
            return
        kept = [(src, dst) for src, dst in plan if os.path.basename(os.path.dirname(dst)) != live_filing.RETAKES]
        days = sorted({os.path.basename(os.path.dirname(dst)) for _src, dst in kept}) or sorted({os.path.basename(os.path.dirname(os.path.dirname(dst))) for _s, dst in plan})
        n_old = sum(1 for src, _dst in plan if norm(src) in old)
        n_new = len(kept) - n_old
        where = f"{'a dated folder' if len(days) == 1 else 'dated folders'} ({', '.join(days)})" + (f" inside {date_root}" if date_root else "")
        if n_new:
            text = f"Move {n_new} photo{'s' if n_new != 1 else ''} from this live session into {where}?"
        else:
            text = f"Move {n_old} older photo{'s' if n_old != 1 else ''} lying loose in the hotstack folder into {where}?"
        text += "\n\nEach photo goes with its edits, ratings, flags and tags."
        if n_new and n_old:
            text += f"\n\nThe hotstack folder is cleared too: {n_old} older photo{'s' if n_old != 1 else ''} lying loose in it go into dated folders, by their file date."
        if len(plan) > len(kept):
            n = len(plan) - len(kept)
            text += f"\n{n} retaken photo{'s' if n != 1 else ''} that were set aside go into a Retakes folder beside them."
        if arriving:
            text += f"\n{arriving} photo{'s' if arriving != 1 else ''} still arriving {'are' if arriving != 1 else 'is'} left alone."
        text += "\n\nNothing is deleted."
        if QMessageBox.question(self, "Finish Session", text) != QMessageBox.StandardButton.Yes:
            return
        c = self.controller
        self._live.set_folders([])   # the filed photos would look new in their new folders
        open_path = c.state.image_path
        if open_path and norm(open_path) in {norm(src) for src, _dst in plan}:
            c._save_edit_state()
        moved: dict[str, str] = {}
        failed: list[str] = []
        roots = self._lighttable.library_panel.roots()
        for src, dst in plan:
            alt = live_filing.spelled_like_library(src, roots)            # the photo's records may be saved under the spelling the hotstack folder has, or the one the Library has
            thumbnail, plain = c.photo_thumbnails(src)
            if not (thumbnail or plain) and alt != src:
                thumbnail, plain = c.photo_thumbnails(alt)
            try:
                final = live_filing.move_photo(src, dst)
            except OSError:
                failed.append(src)
                continue
            final = live_filing.spelled_like_library(final, roots)       # and they are saved again under the Library's spelling, which is what the Workbench and the folder views look them up by
            c.relocate_photo(src, final, thumbnail, plain, also_from=(alt,))
            moved[norm(src)] = final
        self._live_session = [p for p in self._live_session if os.path.isfile(p) and norm(p) not in moved]
        self._live_aside = [p for p in self._live_aside if os.path.isfile(p) and norm(p) not in moved]
        app_settings.save({"live_session": self._live_session, "live_aside": self._live_aside})
        self._live.set_folders(self.hotstack_folders())   # watched again from what is there now
        self._sync_live_ui()
        self._lighttable_reload_rows()
        self.refresh_thumbnails(list(moved.values()))
        self.lighttable_refresh()
        if open_path and norm(open_path) in moved:
            c.open_file(moved[norm(open_path)])   # the editor's open photo is at its new path now
        elif self._filmstrip_folder and os.path.isdir(self._filmstrip_folder):
            self._on_library_folder_selected(self._filmstrip_folder)
        message = f"Filed {len(moved)} photo{'s' if len(moved) != 1 else ''} into {', '.join(days)}."
        cleared = sum(1 for key in moved if key in old)
        if cleared:
            message += f" {cleared} of them were older photos cleared from the hotstack folder."
        if failed:
            message += f" {len(failed)} could not be moved and stay in the session."
        self._coord_label.setText(message)
        self._lighttable.set_index_status(message)

    def refresh_thumbnails(self, paths: list[str]) -> None:
        """Photos have just been moved or replaced: their tiles in the Workbench are asked for now (not when they first scroll into view, which may be a repaint away), and the editor's strip
        reads them from the cache again, so a tile shows its photo without the photo having to be opened first."""
        for path in paths:
            self._lighttable.thumbnail_changed(path)
        self._filmstrip.reload_tiles(paths)

    def _on_index_finished(self, added: int, changed: int, removed: int) -> None:
        self._index_worker = None
        self._lighttable.set_index_status(
            f"{added:,} new, {changed:,} changed, {removed:,} removed" if (added or changed or removed) else "Up to date"
        )
        if added or changed or removed:
            self._lighttable_reload_rows()
            if self.view_name() == "maps":   # the map was opened before the library was read
                self._maps.reload(recenter=True)
            if self.slideshow_active() and not self._slideshow.is_playing():   # the slideshow was opened before the library was read
                self._slideshow.reload_items(self._slideshow.current_path())

    def _tagging_targets(self) -> list[str]:
        """The photos the Tagging panel works on: the Workbench's selection there, the open photo in the editor."""
        if self.lighttable_active():
            return [p for p in self._lighttable.selected_paths() if p]
        path = self.controller.state.image_path
        return [path] if path else []

    def _wire_tagging(self, panel) -> None:
        c = self.controller
        panel.set_tag_lists_provider(c.tag_lists)
        panel.attach_requested.connect(lambda tags: c.set_tags_for(self._tagging_targets(), add=tags))
        panel.detach_requested.connect(lambda tags: c.set_tags_for(self._tagging_targets(), remove=tags))
        panel.create_requested.connect(lambda tag, attach: c.create_tag(tag, self._tagging_targets() if attach else None))
        panel.rename_requested.connect(lambda old, new: c.rename_tag(old, new, True))
        panel.delete_requested.connect(lambda tag, children: c.delete_tag(tag, children))
        panel.collection_requested.connect(self.show_tag_collection)

        panel.import_requested.connect(lambda text: self._coord_label.setText(f"Imported {c.import_tags(text)} tags into the dictionary."))
        panel.export_requested.connect(self._export_tags)

    def _refresh_tagging(self, *_args) -> None:
        """The Tagging panels (editor and Workbench) show the tags of the photos in front of you against the whole dictionary."""
        paths = self._tagging_targets()
        per_path, dictionary = self.controller.tagging_data(paths)
        for panel in (self._tagging_panel, self._lighttable.tagging):
            panel.set_data(paths, per_path, dictionary)
        self._refresh_known_tags()

    def _refresh_known_tags(self) -> None:
        """The tag boxes (the Metadata tab's and the Workbench Selection's) complete from, and list in their drop-down, every tag that has been made."""
        tags = self.controller.all_tags()
        self._tags_panel.editor.set_suggestions(tags)
        self._lighttable.set_known_tags(tags)

    def _export_tags(self, path: str) -> None:
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(self.controller.export_tags_text())
            self._coord_label.setText(f"Saved the tags to {os.path.basename(path)}.")
        except OSError as e:
            QMessageBox.warning(self, "Export tags", f"The file could not be written.\n\n{e}")

    def show_tag_collection(self, tag: str) -> None:
        """The Workbench, showing only the photos with this tag (and anything inside it)."""
        self.set_view("lighttable")
        state = library_query.default_state()
        state["tag"] = tag
        self._lighttable.set_filter_state(state)

    def _on_tags_changed(self, paths: list) -> None:
        """Tags changed (here, or on opening a photo): the open photo's panel and the Workbench's rows follow."""
        self._refresh_tagging()
        current = self.controller.state.image_path
        if current is not None and current in paths:
            self._tags_panel.editor.set_active(True)
            self._tags_panel.editor.set_tags(self.controller.photo_tags(current))
        elif current is None:
            self._tags_panel.editor.set_active(False)
            self._tags_panel.editor.set_tags([])
        self._tags_panel.editor.set_suggestions(self.controller.all_tags())
        if self.lighttable_active():
            self._lighttable_reload_rows()

    def _on_lighttable_rate(self, paths: list, stars: int) -> None:
        for path in paths:
            self.controller.set_rating_for(path, stars)
        self._coord_label.setText(f"Rated {len(paths)} photo{'s' if len(paths) != 1 else ''}: " + (("\u2605" * stars) if stars else "no rating"))

    def _on_lighttable_flag(self, paths: list, flag) -> None:
        for path in paths:
            self.controller.set_flag_for(path, flag)
        self._coord_label.setText(f"{ {'keeper': 'Kept', 'rejected': 'Rejected', None: 'Cleared the flag on'}[flag] } {len(paths)} photo{'s' if len(paths) != 1 else ''}")

    def _mark_lighttable_edited(self) -> None:
        state = self.controller.state
        if state.image_path is not None and len(state.history) > 1:
            self._lighttable.update_item(library_query.norm(state.image_path), edited=True)

    def _reveal_in_folder(self, path: str) -> None:
        import subprocess

        command = platform.reveal_command(path)
        try:
            if command is None:
                raise OSError("no file-manager command on this system")
            subprocess.Popen(command)
        except OSError:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def export_selected(self, paths: list) -> None:
        """Lighttable > Export Selected: the photos picked there, with the presets ticked in the Export panel."""
        if not paths:
            return
        if self._export_worker is not None:
            self._lighttable.set_index_status("An export is already running")
            return
        self._export_paths_override = list(paths)
        self._on_export_requested("paths", self._export_panel.preset_jobs() or self._export_panel.current_job())

    def keys(self) -> KeyMap:
        return self._keys

    def lighttable_action(self, action_id: str) -> bool:
        return self._lighttable.handle_action(action_id)

    def quick_tag(self) -> None:
        """The quick tag bar: type a few letters of a tag and Enter adds the closest one - to the open photo, or to the Workbench's selection."""
        c = self.controller
        paths = self._lighttable.selected_paths() if self.lighttable_active() else [c.state.image_path]
        paths = [p for p in paths if p]
        if not paths:
            self._coord_label.setText("Open a photo (or select some in the Workbench) to tag it.")
            return
        dialog = QuickTagDialog(c.tag_usage(), len(paths), self)
        dialog.chosen.connect(lambda tag: c.set_tags_for(paths, add=[tag]))
        self._quick_tag_dialog = dialog
        dialog.exec()

    def apply_keybinds(self) -> None:
        """Put the keys as they are bound now onto the menu items, the Workbench's tooltips and the cheat sheet."""
        self._keys.reload()
        current = self._keys.all()

        def seq(action_id: str) -> list[QKeySequence]:
            return [QKeySequence(current[action_id])] if current.get(action_id) else []

        for action, ids in (
            (self._open_folder_action, ("open_folder",)), (self._quick_export_action, ("quick_export",)), (self._undo_action, ("undo",)),
            (self._redo_action, ("redo", "redo_alt")), (self._auto_crop_action, ("auto_crop",)), (self._gradient_crop_action, ("gradient_crop",)), (self._reset_action, ("reset_edits",)),
            (self._peaking_action, ("peaking",)), (self._error_marks_action, ("error_marks",)), (self._hq_action, ("hq",)), (self._copy_settings_action, ("copy_settings", "copy_settings_alt")),
            (self._paste_settings_action, ("paste_settings", "paste_settings_alt")), (self._shortcuts_action, ("shortcuts_menu",)), (self._find_action, ("find",)),
            *((tab_action, (f"tab_{tab_id}",)) for tab_id, tab_action in self._tab_actions.items()),
        ):
            action.setShortcuts([k for i in ids for k in seq(i)])
        w = current.get("workbench", "")
        self._lighttable_action.setText(f"Workbench   ({w})" if w else "Workbench")
        e = current.get("editor", "")
        self._editor_action.setText(f"Editor   ({e})" if e else "Editor")
        self._lighttable.set_key_labels(current)
        self._shortcuts_dialog = None

    # --- Find (Ctrl+K) ----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _panel_of(widget) -> "CollapsiblePanel | None":
        w = widget.parentWidget()
        while w is not None and not isinstance(w, CollapsiblePanel):
            w = w.parentWidget()
        return w

    def _would_show(self, widget) -> bool:
        """True unless the widget or something above it is hidden on purpose (a page of a tab or stack that is not the current one does not count: it is one click away)."""
        w = widget
        while w is not None and w is not self:
            parent = w.parentWidget()
            if w.isHidden() and not isinstance(parent, QStackedWidget) and not isinstance(w, SlideOutPanel):      # (a closed tab is hidden too: it is one click away)
                return False
            w = parent
        return True

    def _menu_entries(self, menu, trail: str) -> list:
        out = []
        for action in menu.actions():
            text = action.text().replace("&", "").split("\t")[0].strip()
            sub = action.menu()
            if action.isSeparator() or not text:
                continue
            if sub is not None:
                out += self._menu_entries(sub, f"{trail} > {text}" if trail else text)
            else:
                out.append(find_logic.Entry("action", text, f"{trail} menu" if trail else "menu", action.toolTip() or "", action))
        return out

    def find_entries(self) -> list:
        """Everything Find can take you to: modules, sliders, checkboxes and buttons inside modules, and every menu action."""
        entries: list = []
        for panel in self.findChildren(CollapsiblePanel):
            if self._would_show(panel):
                entries.append(find_logic.Entry("module", panel._title, "Workbench" if self._lighttable.isAncestorOf(panel) else "Editor", "", panel))
        for slider in self.findChildren(SliderRow):
            if self._would_show(slider):
                panel = self._panel_of(slider)
                entries.append(find_logic.Entry("control", slider.label_text, f"in {panel._title}" if panel else "", "", slider))
        for cls in (QCheckBox, QPushButton):
            for w in self.findChildren(cls):
                text = w.text().replace("&", "").strip()
                panel = self._panel_of(w)
                if panel is not None and 3 <= len(text) <= 48 and self._would_show(w) and not isinstance(w, CaptionButton):
                    entries.append(find_logic.Entry("control", text, f"in {panel._title}", "", w))
        for top in self._menubar.actions():
            if top.menu() is not None:
                entries += self._menu_entries(top.menu(), top.text().replace("&", ""))
        entries += self._preset_entries()
        return entries

    def _preset_entries(self) -> list:
        """The presets Find can take you to: your own and the built-in ones in the Presets list, the presets of each module, and the Workbench's smart collections."""
        c = self.controller
        out = []
        for builtin, names in ((False, c.look_presets()), (True, c.builtin_look_presets())):
            for name in names:
                out.append(find_logic.Entry("preset", preset_tree.display(name), "Built-in Presets" if builtin else "My Presets", "preset look style saved " + name,
                                            self._presets_panel, {"name": name, "builtin": builtin}))
        for key, panel in self._module_menus._panels.items():
            for name in c.module_preset_names(key):
                out.append(find_logic.Entry("preset", name, f"{c.module_title(key)} presets", "preset module saved", panel, {"module": key}))
        for name, _state in self._lighttable._collections:
            out.append(find_logic.Entry("collection", name, "Workbench smart collection", "saved search filter", self._lighttable._collection_box, {"name": name}))
        return out

    def _arrive_at_preset(self, entry) -> None:
        """After Find has shown the panel a preset is in: pick the preset in its list (nothing is applied)."""
        extra = entry.extra or {}
        if entry.kind == "collection":
            box = self._lighttable._collection_box
            index = box.findData(extra.get("name"))
            if index >= 0:
                box.setCurrentIndex(index)
        elif "name" in extra:
            self._presets_panel.show_builtin(bool(extra.get("builtin")))
            self._presets_panel._tree.select_name(extra["name"])
        elif "module" in extra:
            self._coord_label.setText(f"'{entry.title}' is in the Presets menu in the module's header (the menu button): choose it there to apply it.")

    def show_find(self) -> None:
        dialog = FindDialog(self.find_entries(), self)
        dialog.chosen.connect(self.go_to_entry)
        geometry = self.geometry()
        dialog.move(geometry.center().x() - 230, geometry.top() + 90)
        dialog.exec()

    def show_module(self, title: str) -> None:
        """The Classroom's Show me: take the person to the module called `title` - the editor (or the Workbench, for the modules that live there), its tab, the module open and in view, flashed."""
        panels = [p for p in self.findChildren(CollapsiblePanel) if p._title == title]
        if not panels:
            self._coord_label.setText(f"Could not find the {title} module.")
            return
        panel = sorted(panels, key=lambda p: self._lighttable.isAncestorOf(p))[0]   # the editor's, when there is one in both
        in_workbench = self._lighttable.isAncestorOf(panel)
        self.set_view("lighttable" if in_workbench else "editor")
        self.go_to_entry(find_logic.Entry("module", title, "Workbench" if in_workbench else "Editor", "", panel))

    def go_to_entry(self, entry) -> None:
        """Take the person to what Find chose: switch to the Workbench or the editor, show the panels and tabs it is in, scroll to it and flash it."""
        if entry.kind == "action":
            if entry.target.isEnabled():
                entry.target.trigger()
            else:
                self._coord_label.setText(f"'{entry.title}' is not available right now.")
            return
        widget = entry.target
        in_workbench = self._lighttable.isAncestorOf(widget)
        if in_workbench != self.lighttable_active():
            self.set_view("lighttable" if in_workbench else "editor")
        if self._panels_hidden and not in_workbench:
            self.toggle_panels()
        if not in_workbench:
            self._open_tab_holding(widget)
        chain = []
        w = widget
        while w is not None:
            chain.append(w)
            parent = w.parentWidget()
            if isinstance(parent, QTabWidget) or isinstance(parent, QStackedWidget):
                pass
            w = parent
        for ancestor in chain:
            if isinstance(ancestor, QTabWidget):
                for cand in chain:
                    if ancestor.indexOf(cand) >= 0:
                        ancestor.setCurrentIndex(ancestor.indexOf(cand))
                        break
            elif isinstance(ancestor, QStackedWidget):
                for cand in chain:
                    if ancestor.indexOf(cand) >= 0:
                        ancestor.setCurrentIndex(ancestor.indexOf(cand))
                        break
            if isinstance(ancestor, CollapsiblePanel):
                ancestor._pinned = True
                ancestor.set_expanded(True)
        target = getattr(widget, "_slider", None) or widget
        if entry.kind in ("preset", "collection"):
            self._arrive_at_preset(entry)

        def arrive() -> None:
            for ancestor in chain:
                if isinstance(ancestor, QScrollArea):
                    self._scroll_into_view(ancestor, widget, entry.kind == "module")
            target.setFocus()
            self._flash(widget)

        QTimer.singleShot(260, arrive)

    @staticmethod
    def _scroll_into_view(area: QScrollArea, widget, whole_module: bool) -> None:
        """Bring `widget` into view in a scroll area. A module that is open is taller than the view, so what is wanted is its top, and only when that is not showing already (scrolling to its
        bottom, as ensureWidgetVisible does, takes the tabs and the rest of the list out of view). The lists have no sideways scroll bar, so nothing moves sideways."""
        sideways = area.horizontalScrollBar().value()
        if whole_module and area.widget() is not None:
            bar = area.verticalScrollBar()
            top = widget.mapTo(area.widget(), QPoint(0, 0)).y()
            if top < bar.value() or top > bar.value() + area.viewport().height() - 60:
                bar.setValue(max(0, top - 12))
        else:
            area.ensureWidgetVisible(widget, 20, 60)
        if area.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff:
            area.horizontalScrollBar().setValue(sideways)

    def _flash(self, widget) -> None:
        old = widget.styleSheet()
        widget.setStyleSheet(old + f"QWidget#findflash, SliderRow {{ background: {THEME.accent_primary}55; }}" if isinstance(widget, SliderRow)
                             else old + f"{widget.metaObject().className()} {{ border: 2px solid {THEME.accent_primary}; }}")
        QTimer.singleShot(1300, lambda: widget.setStyleSheet(old))

    def _apply_gpu_settings(self) -> None:
        """Hand the graphics card settings to the render code, and open the card in the background (it takes about a second) so the first big picture does not wait for it."""
        gpu_config.configure(enabled=app_settings.get("gpu_enabled"), limit=app_settings.get("gpu_limit"))
        if gpu_config.enabled():
            threading.Thread(target=gpu_pipeline.warm_up, name="gpu-warm-up", daemon=True).start()
            threading.Thread(target=gpu_diffuse.warm_up, name="gpu-warm-up-diffuse", daemon=True).start()
            threading.Thread(target=gpu_colorbalance.warm_up, name="gpu-warm-up-colorbalance", daemon=True).start()
            threading.Thread(target=gpu_contrasteq.warm_up, name="gpu-warm-up-contrasteq", daemon=True).start()

    def show_settings(self, page: str = "") -> None:
        dialog = SettingsDialog(self, self.controller, plugins=self._plugin_manager, start_page=page if isinstance(page, str) else "")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        old_theme = app_settings.get("theme")
        changed = dialog.decoding_changed()
        app_settings.save(dialog.values())
        module_style.STYLE.apply(app_settings.load())
        self._apply_plugin_choices(dialog.plugin_choices())
        if app_settings.get("theme") != old_theme:
            self._plugin_emit("theme_changed", {"theme": app_settings.get("theme")})
        self._lighttable.set_library_visible(app_settings.get("workbench_library"))
        self._apply_gpu_settings()
        self.apply_keybinds()
        self._apply_tab_settings()
        path = self.controller.state.image_path
        if changed and path:
            self.controller.open_file(path)

    def _roll_film(self) -> str:
        """The film named on the open photo's Roll Card, to start the Film Colour Reference's search with."""
        path = self.controller.state.image_path
        if not path:
            return ""
        try:
            from ..export_worker import load_roll

            return load_roll(path, self.controller._db).film.strip()
        except Exception:
            return ""

    def show_tether(self) -> None:
        """Extra > Canon Tether and Live View (features/tether): the camera's live picture, the lens drive and the shutter. Each picture can open in the editor as it is taken."""
        existing = getattr(self, "_tether", None)
        try:
            still_open = existing is not None and existing.isVisible()
        except RuntimeError:  # closed with the window's X: Qt has already deleted it
            still_open = False
        if still_open:
            existing.raise_()
            existing.activateWindow()
            return
        folder = self._filmstrip_folder if self._filmstrip_folder and os.path.isdir(self._filmstrip_folder) and not app_settings.get("tether_folder") else ""
        dialog = TetherWindow(self, start_folder=folder, saved_flatfield=self.controller.permanent_flatfield_gain)
        dialog.open_requested.connect(self._on_tether_open)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.destroyed.connect(lambda *_: setattr(self, "_tether", None) if getattr(self, "_tether", None) is dialog else None)
        self._tether = dialog
        dialog.show()

    def _on_tether_open(self, path: str) -> None:
        """A picture was taken from the tether window: its roll loads in the filmstrip and it opens in the editor (the Workbench picks the folder up as a recent one)."""
        if os.path.isfile(path):
            self.open_folder(os.path.dirname(path), prefer=path)

    # ------------------------------------------------------------ each module's Mask box
    def _add_blend_box(self, key: str, panel) -> None:
        box = BlendBox(key)
        panel.body().addWidget(box)
        self._blend_boxes[key] = box
        box.changed.connect(lambda blend, k=key: self.controller.set_blend(k, blend))
        box.preview_requested.connect(lambda blend, k=key: self.controller.preview_blend(k, blend))
        box.draw_requested.connect(lambda kind, k=key: self.begin_mask_drawing(k, kind))
        box.edit_toggled.connect(lambda on, k=key: self.set_mask_editing(k, on))
        box.show_toggled.connect(lambda on, k=key: self.set_mask_display(k, on))
        header_toggle = panel.enable_mask_button()           # darktable's mask toggle in the module header: the same view as the eye in this box
        header_toggle.toggled.connect(lambda on, k=key: self.set_mask_display(k, on))
        box.shown_changed.connect(panel.set_mask_shown)
        box.availability.connect(lambda available, tip, k=key, p=panel: self._mask_availability(k, p, available, tip))
        panel.toggled.connect(lambda expanded, k=key: None if expanded else self._mask_editor.module_closed(k))     # a folded module lets go of its mask, as darktable's does

    def _mask_availability(self, key: str, panel, available: bool, tip: str) -> None:
        """The module's mask went on or off: its header toggle appears or goes, and a mask that was being shown while it went off is taken off the picture."""
        panel.set_mask_available(available, tip)
        editor = getattr(self, "_mask_editor", None)
        if editor is not None and not available and editor._show_key == key:
            editor.show_module(key, False)

    def _refresh_blend_boxes(self, *_args) -> None:
        """Every module's Mask box shows what the open photo has: its blend, and the shapes and groups there are to choose from."""
        ms = self.controller.mask_set()
        forms = [(f.id, f.name, f.type) for f in ms.forms.values()]
        for key, box in self._blend_boxes.items():
            box.set_forms(forms)
            box.set_blend(self.controller.blend_of(key))

    def begin_mask_drawing(self, key: str, kind: str) -> None:
        """A shape button in a module's Mask box: draw a new shape for that module (see MaskEditor)."""
        self._mask_editor.draw_for_module(key, kind)

    def set_mask_editing(self, key: str, on: bool) -> None:
        """The pencil in a module's Mask box: edit that module's mask on the picture."""
        self._mask_editor.edit_module(key, on)

    def set_mask_display(self, key: str, on: bool) -> None:
        """The eye in a module's Mask box: show that module's mask on the picture."""
        self._mask_editor.show_module(key, on)

    def stop_current_tool(self) -> bool:
        """Esc: what is half drawn is thrown away first (a brush stroke or a mask shape being made; the tool stays), and on the next Esc the tool is put down: a Retouch brush, the mask tool,
        the crop, straighten or four-corner tool, a dropper, the film-base picker, the metering region, an eyedropper or the error-marking tool. True when Esc did something; with
        no tool in hand it does nothing (and the key goes on to whatever else uses it)."""
        iv = self._image_view
        if iv.cancel_pending():
            return True
        stopped = False
        if iv.mask_active():
            self._mask_editor.stop()
            stopped = True
        if self._dust_tool.active_tool() is not None:
            self._dust_tool.deactivate_tools()
            self._on_dust_tool_changed(None)
            stopped = True
        if self._crop_tool.straighten_active():
            self._crop_tool.set_straighten_active(False)
            iv.set_tool(None)
            stopped = True
        if self._crop_tool.corners_active():
            self._leave_corners()
            iv.set_tool(None)
            stopped = True
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            stopped = True
        if getattr(self, "_point_dropper", None) is not None:
            self._end_point_dropper()
            stopped = True
        if self._base_pick_image is not None:
            self._end_base_pick()
            stopped = True
        if self._region_drawing:
            self._end_region_draw()
            stopped = True
        if self._curve_tool.eyedropper_active():
            self._curve_tool.deactivate_eyedropper()
            iv.set_pick_mode(False)
            stopped = True
        if self._error_tool_kind:
            self._put_down_error_tool()
            stopped = True
        if self._probe_image is not None:
            self._end_probe()
            stopped = True
        if iv.tool_mode() is not None or iv.pick_active():
            iv.set_tool(None)
            iv.set_pick_mode(False)
            stopped = True
        return stopped

    def _end_picture_tools(self) -> None:
        """The mask tool is taking the picture: put the other tools that click on it down."""
        self._end_point_dropper()
        self._end_base_pick()
        self._dust_tool.deactivate_tools()
        self._curve_tool.deactivate_eyedropper()
        self._image_view.set_tool(None)
        self._image_view.set_pick_mode(False)
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)

    # ------------------------------------------------------------ the Retouch panel
    def _wire_retouch(self) -> None:
        c, ed = self.controller, self._mask_editor
        self._retouch_panels = {0: self._retouch_tool}          # the module's panel and one for each copy of it, by instance
        ed.retouch_panels = self._retouch_panels
        self._wire_retouch_panel(self._retouch_tool, 0)
        ed.shape_picked.connect(self._on_retouch_picked)
        for signal in (c.retouch_changed, c.masks_changed, c.history_changed, c.reverted, c.file_changed):
            signal.connect(self._refresh_retouch)
        c.file_changed.connect(lambda *_: setattr(self, "_retouch_picked", 0))
        self._refresh_retouch()

    def _wire_retouch_panel(self, r, instance: int) -> None:
        """One Retouch panel (the module's, or a copy's) to the controller: everything it asks for is about its own instance."""
        c, ed = self.controller, self._mask_editor
        r.draw_requested.connect(lambda kind, keep, i=instance: ed.draw_for_retouch(kind, keep, i))
        r.edit_toggled.connect(lambda on, i=instance: ed.retouch_edit(on, i))
        r.algorithm_chosen.connect(lambda algo, ctrl, i=instance: self._on_retouch_algorithm(algo, ctrl, i))
        r.changed.connect(lambda changes, description, preview, picked, i=instance: c.set_retouch(changes, description, preview, picked, i))
        r.view_changed.connect(lambda view, i=instance: c.set_retouch_view(view, i))
        r.paste_requested.connect(lambda a, b, i=instance: c.paste_retouch_scale(a, b, i))
        r.opacity_changed.connect(lambda form, value, preview, i=instance: self._on_retouch_opacity(form, value, preview, i))
        r.toggled.connect(lambda expanded, i=instance: self._on_retouch_toggled(expanded, i))

    def _refresh_retouch(self, *_args) -> None:
        c = self.controller
        state = c.state
        ps = state.preview_rgb.shape[1] / state.original_rgb.shape[1] if state.preview_rgb is not None and state.original_rgb is not None else 1.0
        if self._retouch_picked and c.retouch_instance_of(self._retouch_picked) is None:
            self._retouch_picked = 0
        for number, panel in self._retouch_panels.items():
            s = c.retouch_settings(number)
            form = s.form(self._retouch_picked) if self._retouch_picked else None
            opacity = None
            if form is not None and s.group:
                opacity = next((p["opacity"] for p in c.mask_set().members(s.group) if p["formid"] == form.formid), None)
            panel.set_settings(s, form, opacity, rt_dwt.first_scale_visible(s.num_scales, ps))
            panel.set_view(state.retouch_view if state.retouch_view_of == number else "")

    def _on_retouch_picked(self, form_id: int) -> None:
        if form_id and self.controller.retouch_instance_of(form_id) is None:
            return          # a shape of a module's mask or the Masks panel, not Retouch's
        self._retouch_picked = form_id
        self._refresh_retouch()

    def _on_retouch_algorithm(self, algo: str, ctrl: bool, instance: int = 0) -> None:
        c = self.controller
        form = c.retouch_settings(instance).form(self._retouch_picked) if self._retouch_picked else None
        if form is not None and ctrl:
            if algo != form.algorithm and {form.algorithm, algo} not in ({"clone", "heal"}, {"blur", "fill"}):
                self._refresh_retouch()
                return          # darktable lets a shape change between clone and heal, or between blur and fill, only
            c.set_retouch_form(form.formid, {"algorithm": algo}, f"Retouch: changed a shape to {algo}", instance)
        c.set_retouch({"algorithm": algo}, instance=instance)
        self._mask_editor.rearm_retouch()
        self._refresh_retouch()

    def _on_retouch_opacity(self, form_id: int, value: float, preview: bool, instance: int = 0) -> None:
        group = self.controller.retouch_settings(instance).group
        if group and form_id:
            self.controller.set_mask_element(group, form_id, None if preview else "Changed a Retouch shape's opacity", opacity=value)

    def _on_retouch_toggled(self, expanded: bool, instance: int | None = None) -> None:
        """Retouch's views of the picture, and its shapes on the picture, only while its panel is open (as darktable's only while the module has focus). `instance` None: every Retouch."""
        if expanded:
            return
        c = self.controller
        if instance is None or c.state.retouch_view_of == instance:
            c.set_retouch_view("")
            for panel in self._retouch_panels.values():
                panel.set_view("")
        ed = self._mask_editor
        if ed._retouch and (instance is None or ed.retouch_instance == instance):
            ed.stop()

    # ------------------------------------------------------------ the Masks panel
    def _wire_mask_manager(self) -> None:
        m, c = self._mask_manager, self.controller
        m.rename_requested.connect(c.rename_mask)
        m.duplicate_requested.connect(c.duplicate_mask)
        m.delete_requested.connect(c.delete_masks)
        m.group_requested.connect(lambda ids: c.group_masks(ids) if ids else None)
        m.add_to_group_requested.connect(c.add_to_mask_group)
        m.remove_from_group_requested.connect(c.remove_from_mask_group)
        m.element_changed.connect(lambda group, form, changes: c.set_mask_element(group, form, "Changed a mask in a group", **changes))
        m.opacity_preview.connect(lambda group, form, value: c.set_mask_element(group, form, None, opacity=value))
        m.opacity_committed.connect(lambda group, form, value: c.set_mask_element(group, form, "Changed a mask's opacity", opacity=value))
        m.toggled.connect(lambda expanded: m.show_all() if expanded else self._put_down_masks())     # opening the Masks panel shows all the masks on the picture
        m.property_changed.connect(self._on_mask_property)
        m.smoothing_changed.connect(lambda level: setattr(self._mask_editor.tool, "smoothing", {"low": 0.002, "medium": 0.004, "high": 0.008}.get(level, 0.004)))
        m.detection_picked.connect(self._on_detection_picked)
        m.detection_group_picked.connect(self._on_detection_group_picked)
        self._detection_group = ""
        m.detection_delete_requested.connect(self._on_detection_delete)
        for signal in (c.masks_changed, c.history_changed, c.reverted, c.file_changed):
            signal.connect(self._refresh_mask_manager)
        c.file_changed.connect(self._forget_detections)
        self._detections_timer = QTimer(self)
        self._detections_timer.setSingleShot(True)
        self._detections_timer.setInterval(350)
        self._detections_timer.timeout.connect(self._fill_detections)
        for signal in (c.image_adjusted, c.image_preview_changed, c.reverted):      # the list follows the picture: what dust detection finds changes with its settings (and a photo just opened has its first picture drawn without either of the first two)
            signal.connect(lambda *_: self._detections_timer.start())
        self._detections_key = None
        self._refresh_mask_manager()

    def _on_mask_property(self, form_id: int, name: str, value: float, final: bool) -> None:
        """A slider of the Masks panel's properties: the picked shape changes as the wheel over it would change it."""
        c = self.controller
        form = c.mask_set().get(form_id)
        points = mask_properties.apply(form, name, value) if form is not None else None
        if points is not None:
            c.set_mask_points(form_id, points, f"Changed the {name} of {form.name}" if final else None)

    def _put_down_masks(self) -> None:
        """The Masks panel was closed: nothing picked in it stays on the picture - the shapes being drawn or edited, a mask shown, the dust folder shown, the ring on a detection."""
        self._mask_manager.set_all_shown(False)
        self._mask_manager._tree.clearSelection()     # (this lets go of the mask view, the folder view and the ring)
        self._mask_editor.stop()
        self._on_detection_group_picked("")

    def _refresh_mask_manager(self, *_args) -> None:
        self._mask_manager.set_masks(self.controller.mask_set(), self.controller.mask_owners())

    def _forget_detections(self, *_args) -> None:
        self._detections_key = None
        self._image_view.set_focus_marks([])
        self._mask_manager.clear_detections()
        self._detections_timer.start()      # and listed again once the new photo has been drawn

    def _fill_detections(self) -> None:
        """Dust, Hairs and Scratches in the Masks panel's Dust Detection folder, read from what dust detection found in the picture just drawn (made again only when it differs)."""
        c = self.controller
        if c.state.image_rgb is None:
            return
        items = c.detection_items()
        key = tuple((k, tuple((round(i.get("x", i.get("index", 0))), round(i.get("y", 0))) for i in items[k])) for k in ("dust", "hairs", "scratches"))
        if key == self._detections_key:
            return
        self._detections_key = key
        self._mask_manager.set_detections(items)
        if self._detection_group:
            self._show_detection_group()
        counts = ", ".join(f"{len(items[k])} {k}" for k in ("dust", "hairs", "scratches"))
        self._mask_manager.set_note(f"Found {counts}. Pick one to ring it on the picture; Delete leaves it unrepaired.")
        self._image_view.set_focus_marks([])

    def _group_kinds(self) -> tuple:
        return {"all": ("dust", "hairs", "scratches"), "dust": ("dust",), "hairs": ("hairs",), "scratches": ("scratches",)}.get(self._detection_group, ())

    def _detection_view(self):
        """What the picture shows while a folder of the Dust Detection list is picked: every speck and hair of it in its own colour (the scratches are underlined, see _show_detection_group)."""
        return self.controller.detection_wash(self._group_kinds())

    def _on_detection_group_picked(self, group: str) -> None:
        """A whole folder of the Dust Detection list was clicked: everything in it is shown on the picture, ringed and washed; clicking away puts the picture back."""
        self._detection_group = group
        if group:
            self._fill_detections()         # (the list is as fresh as what is about to be shown)
        self._show_detection_group()

    def _show_detection_group(self) -> None:
        c = self.controller
        if not self._detection_group:
            self._image_view.set_focus_marks([])
            self._image_view.set_overlay(c.state.overlay_rgba if c.state.show_detections else None)
            return
        items = c.detection_items()
        marks = []
        for kind in self._group_kinds():
            for item in items[kind]:
                if kind == "scratches":
                    marks.append(("line", [tuple(p) for p in item["pts"]]))
                else:
                    marks.append(("ring", item["x"], item["y"], max(item["w"], item["h"]) / 2 + 4))
        self._image_view.set_focus_marks(marks)
        self._image_view.set_overlay(self._detection_view())

    def _on_detection_picked(self, kind: str, item) -> None:
        if item is None:
            self._show_detection_group()      # (nothing single picked: whatever whole folder is picked, or the plain picture)
            return
        if kind == "scratches":
            self._image_view.set_focus_marks([("line", [tuple(p) for p in item["pts"]])])
        else:
            self._image_view.set_focus_marks([("ring", item["x"], item["y"], max(item["w"], item["h"]) / 2 + 4)])

    def _on_detection_delete(self, kind: str, item) -> None:
        c = self.controller
        self._image_view.set_focus_marks([])
        if kind == "scratches":
            done = c.delete_scratch_line(item["index"])
        else:
            done = c.delete_detection_at(item["x"], item["y"])

    def match_grain_size(self) -> None:
        """Grain Sharpening > Match My Grain: set Size to the width the Grain Report measures in the open photo."""
        if self.controller.state.original_rgb is None:
            self._grainsharp_tool.set_note("Open a photo first.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            width = self.controller.measured_grain_width()
        finally:
            QApplication.restoreOverrideCursor()
        if width is None:
            self._grainsharp_tool.set_note("No flat, mid-tone area to measure in this photo: set Size by eye.")
            return
        size = min(max(width, gs_logic.SIZE_RANGE[0]), gs_logic.SIZE_RANGE[1])
        self._grainsharp_tool.apply_size(size)
        self._grainsharp_tool.set_note(f"This photo's grain is about {width:.1f} px wide in the scan: Size set to {size:.1f}.")

    def show_grain_report(self) -> None:
        """Extra > Grain Report: measure the open photo's grain at the scan's own resolution (features/grain). It changes nothing."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            report = self.controller.grain_report()
        finally:
            QApplication.restoreOverrideCursor()
        dialog = GrainReportDialog(report, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._grain_report = dialog
        dialog.show()

    def show_ai_models(self, reason: str = "") -> None:
        """Extra > AI Models, or what the AI object tool opens when no model is installed yet."""
        dialog = AiModelsDialog(self, reason)
        self._ai_models_dialog = dialog
        dialog.exec()

    def show_light_check(self) -> None:
        """Extra > Check My Scanning Light: the bare-light check and the film-scan check (features/lightcheck). It reads RAW photos and changes nothing."""
        existing = getattr(self, "_light_check", None)
        try:
            still_open = existing is not None and existing.isVisible()
        except RuntimeError:  # closed with the window's X: Qt has already deleted it
            still_open = False
        if still_open:
            existing.raise_()
            existing.activateWindow()
            return
        folder = self._filmstrip_folder if self._filmstrip_folder and os.path.isdir(self._filmstrip_folder) else ""
        dialog = LightCheckDialog(folder, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.destroyed.connect(lambda *_: setattr(self, "_light_check", None) if getattr(self, "_light_check", None) is dialog else None)
        self._light_check = dialog
        dialog.show()

    def show_film_reference(self, ask: bool = True) -> None:
        """Extra > Film Colour Reference / the Negative tab's button: photos of a film stock from lomography.com. It is the one feature besides the update check
        that goes online, so the first time it asks (and Settings > General can switch it off again)."""
        if not app_settings.get("film_reference_online"):
            if not ask:
                return
            answer = QMessageBox.question(
                self, "Film Colour Reference",
                "The Film Colour Reference gets the list of film stocks and sample photos from lomography.com, only while its window is open. "
                "Nothing about you or your photos is sent (lomography.com sees your internet address, as any website does), and what you type in the search box "
                "stays on this computer. The photos are shown, not saved.\n\nAllow this?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            app_settings.save({"film_reference_online": True})
        existing = getattr(self, "_film_reference", None)
        try:
            still_open = existing is not None and existing.isVisible()
        except RuntimeError:  # closed with the window's X: Qt has already deleted it
            still_open = False
        if still_open:
            existing.raise_()
            existing.activateWindow()
            return
        dialog = FilmReferenceDialog(self, self._roll_film())
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.destroyed.connect(lambda *_: setattr(self, "_film_reference", None) if getattr(self, "_film_reference", None) is dialog else None)
        self._film_reference = dialog
        dialog.show()

    def show_credits(self) -> None:
        CreditsDialog(self).exec()

    def show_version(self, check: bool = False, release=None, auto_start: bool = False) -> None:
        dialog = VersionDialog(self, release=release, auto_start=auto_start)
        if check and release is None:
            dialog._start_check()
        dialog.exec()
        if dialog.restart_requested:
            self.close()
            QApplication.quit()

    def _check_for_update(self) -> None:
        """At start, quietly ask GitHub whether a newer version exists; say so only when it does."""
        if os.environ.get("PHOTOEDITOR_DATA_DIR") or not app_settings.get("check_updates"):
            return
        self._update_worker = UpdateCheckWorker()
        self._update_worker.found.connect(self._on_update_found)
        self._update_worker.start()

    def _on_update_found(self, release) -> None:
        if release is None or not update_logic.is_newer(release.version, update_logic.parse_version(__version__)):
            return
        box = QMessageBox(self)
        box.setWindowTitle("New version available")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"Version {update_logic.version_text(release.version)} is available (you have {__version__}).\n\nWould you like to update?")
        yes = box.addButton("Update" if processor.can_self_update() else "See What's New", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Not Now", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.show_version(release=release, auto_start=True)

    def show_shortcuts(self) -> None:
        if getattr(self, "_shortcuts_dialog", None) is None:
            self._shortcuts_dialog = ShortcutsDialog(self, self._keys.all())
        self._shortcuts_dialog.show()
        self._shortcuts_dialog.raise_()
        self._shortcuts_dialog.activateWindow()

    def _remember_photo(self, path: str) -> None:
        """Called whenever a photo opens: it becomes the one to come back to, and its folder is shown in the filmstrip (so the arrow keys
        walk its roll) when something other than the Library panel opened it."""
        session_store.remember_photo(self._session, path)
        session_store.save(self._session)
        folder = os.path.dirname(path)
        if os.path.normcase(os.path.abspath(folder)) != os.path.normcase(os.path.abspath(self._filmstrip_folder or "?")):
            self._on_library_folder_selected(folder)

    def _fill_recent_menu(self) -> None:
        self._recent_menu.clear()
        folders = [f for f in self._session["recent_folders"] if os.path.isdir(f)]
        if not folders:
            self._recent_menu.addAction("No recent folders").setEnabled(False)
            return
        for folder in folders:
            label = os.path.basename(folder.rstrip("\\/")) or folder
            action = self._recent_menu.addAction(label)
            action.setToolTip(folder)
            action.setStatusTip(folder)
            action.triggered.connect(lambda _c=False, f=folder: self.open_folder(f))

    def open_folder(self, folder: str, prefer: str | None = None) -> bool:
        """Load a roll into the filmstrip and open a photo in it: prefer, else the one that was open last time, else the first."""
        paths = list_images_in_folder(folder)
        if not paths:
            self._coord_label.setText(f"No photos found in {folder}")
            return False
        self._on_library_folder_selected(folder)
        remembered = self._session["last_by_folder"].get(folder, "")
        norm = lambda x: os.path.normcase(os.path.abspath(x))
        by_norm = {norm(p): p for p in paths}
        target = next((by_norm[norm(p)] for p in (prefer, remembered) if p and norm(p) in by_norm), paths[0])
        self.controller.open_file(target)
        return True

    def _open_folder_dialog(self) -> None:
        start = self._filmstrip_folder or ""
        folder = QFileDialog.getExistingDirectory(self, "Open Folder", start)
        if folder:
            self.open_folder(folder)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        local = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if self._open_dropped(local):
            event.acceptProposedAction()

    def _open_dropped(self, local: list[str]) -> bool:
        """A dropped folder opens as a roll; dropped photos open the first one (its folder is then shown in the filmstrip)."""
        for item in local:
            if os.path.isdir(item):
                return self.open_folder(item)
        for item in local:
            if os.path.isfile(item) and os.path.splitext(item)[1].lower() in SUPPORTED_EXTS:
                self.controller.open_file(item)
                return True
        return False

    def restore_session(self) -> None:
        """At startup: bring back the sidebar widths, the open tab, the filmstrip filter and the photo that was open - in its folder."""
        QApplication.processEvents()
        sess = self._session
        if "auto_advance" in sess and not sess["auto_advance"] and not app_settings.has("auto_advance"):
            app_settings.save({"auto_advance": False})
        self._image_view.peaking_slider.set_level(sess["peaking_level"])
        left, center, right = self._splitter.sizes()
        want_left, want_right = sess["left_width"] or left, sess["right_width"] or right
        total = left + center + right
        if total > 0 and want_left + want_right < total - 300:
            sizes = [want_left, total - want_left - want_right, want_right]
            self._splitter.setSizes([sizes[2], sizes[1], sizes[0]] if self._theme_layout.swapped else sizes)
        last = sess["last_image"]
        if last and os.path.isfile(last):
            self.open_folder(os.path.dirname(last), prefer=last)
        self._filmstrip.set_filter(sess["filter"])
        tab = sess["tab"]
        if tab in self._tool_rail._buttons:
            self._tool_rail._buttons[tab].click()
        QTimer.singleShot(1500, self._check_data_health)
        QTimer.singleShot(4000, self._check_for_update)

    def _check_data_health(self) -> None:
        """If the database holds far less than a backup does, say so and offer the backup (it is put in place the next time the app starts)."""
        c = self.controller
        problem = health.startup_check(c.db_path, c.backup_dir())
        if problem is None:
            return
        box = QMessageBox(self)
        box.setWindowTitle("Your saved edits look incomplete")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(
            f"The editor's database holds {problem['live_rows']:,} saved items, but a backup ({os.path.basename(problem['backup'])}) holds "
            f"{problem['backup_rows']:,}.\n\nRestore that backup? What is there now is kept in the backups folder. It takes effect the next "
            "time the editor starts."
        )
        restore = box.addButton("Restore the Backup", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Keep What I Have", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is restore:
            try:
                data_export.stage_import(problem["backup"], app_data_dir())
            except Exception as exc:
                QMessageBox.warning(self, "Restore", f"The backup could not be prepared:\n{exc}")
                return
            QMessageBox.information(self, "Restore", "Close the editor and open it again to finish the restore.")

    def _save_session_layout(self) -> None:
        left, _center, right = self._splitter.sizes()
        if self._theme_layout.swapped:
            left, right = right, left
        if left > 0:
            self._session["left_width"] = left
        if right > 0:
            self._session["right_width"] = right
        self._session["tab"] = self._open_tab
        self._session["filter"] = self._filmstrip.filter_mode()
        session_store.save(self._session)

    def _open_import_window(self) -> None:
        self._ensure_import_window()
        self._import_window.show()
        self._import_window.raise_()
        self._import_window.activateWindow()

    def _ensure_import_window(self) -> ImportWindow:
        if self._import_window is None:
            self._import_window = ImportWindow(self)
        return self._import_window

    def _on_library_folder_selected(self, folder: str) -> None:
        paths = list_images_in_folder(folder)
        hidden = self.controller.hidden_keys()
        if hidden:
            paths = [p for p in paths if library_query.norm(p) not in hidden]
        db = self.controller._db
        self._filmstrip_folder = folder
        self._filmstrip.load_folder(
            paths, edit_store.get_flags(db, paths), edit_store.get_ratings(db, paths), edit_store.touched_paths(db, paths, DEFAULT_POINTS), edit_store.get_sharpness_grades(db, paths)
        )
        self._library_panel.reveal(folder)
        self._refresh_roll_undo()

    def _on_workbench_root_added(self, folder: str) -> None:
        """A root was added in the Workbench's Library: the editor's Library follows, and the new folder is read into the index."""
        self._library_panel.reload_roots()
        self.lighttable_refresh(force=True)

    def _on_editor_root_added(self, folder: str) -> None:
        self._lighttable.library_panel.reload_roots()
        if self.lighttable_active():
            self.lighttable_refresh(force=True)

    def _on_workbench_root_removed(self, folder: str) -> None:
        """A root was taken off in the Workbench's Library: same as in the editor's (index, recent folders), and the editor's list follows."""
        self._library_panel.reload_roots()
        self._on_library_root_removed(folder)

    def _on_library_root_removed(self, folder: str) -> None:
        """A folder was taken off the Library: forget it in the recents and the Workbench's index (photos and edits stay on disk and in the database)."""
        prefix = library_query.norm(folder).rstrip("\\/") + os.sep
        gone = [f for f in self.hotstack_folders() if (library_query.norm(f) + os.sep).startswith(prefix)]
        if gone:   # a hotstack that is no longer in the list could not be seen to be watched
            app_settings.save({"hotstack_folders": [f for f in self.hotstack_folders() if f not in gone]})
            self._apply_hotstack()
        self._lighttable.library_panel.reload_roots()
        self._lighttable.forget_folder_filter(folder)
        recents = self._session.get("recent_folders", [])
        self._session["recent_folders"] = [f for f in recents if not (library_query.norm(f) + os.sep).startswith(prefix)]
        session_store.save(self._session)
        if self._index_worker is not None and self._index_worker.isRunning():
            self._index_worker.cancel()
            self._index_worker.wait(5000)
        index = LibraryIndex()
        try:
            index.remove_under(folder)
        finally:
            index.close()
        self._lighttable_reload_rows()

    def _on_library_folder_double_clicked(self, folder: str) -> None:
        self._on_library_folder_selected(folder)

    def _sync_roll_card(self) -> None:
        c = self.controller
        path = c.state.image_path
        self._metadata_tab.refresh_suggestions()
        self._canister_tool.refresh_suggestions()
        self._metadata_tab.set_state(c.state.roll, c.state.metadata, c.frame_position(), os.path.dirname(path) if path else "")

    def _on_roll_changed(self) -> None:
        """The folder's card was loaded or changed: a photo opening re-syncs the whole tab, a card edited or copied elsewhere only its fields."""
        c = self.controller
        if c.state.image_path is not None:
            self._metadata_tab.refresh_roll(c.state.roll)

    def _source_exif_for_metadata(self) -> dict | None:
        """The open photo's own EXIF (a scan's, usually) - the Metadata preview and the map's starting view read it."""
        path = self.controller.state.image_path
        return read_exif_from_file(path) if path else None

    def _on_file_changed(self) -> None:
        state = self.controller.state
        self._presets_panel.set_has_photo(state.image_path is not None)
        self._snapshots_panel.set_has_photo(state.image_path is not None)
        self._versions_panel.set_has_photo(state.image_path is not None)
        self._peaking_levels = None
        self._image_view.set_peaking_overlay(None)
        self._queue_peaking()
        self.close_proof()
        if self._split:
            self._split = False
            self._split_source = None
            self._split_forced_hq = False
            self._sync_split_widgets(False)
            self._image_view.set_split(None)
        self._region_drawing = False
        if self._base_pick_image is not None:
            self._base_pick_image = None
            self._negative_tool.set_pick_active(False)
            self._image_view.set_pick_mode(False)
        self._sync_film_base()
        self._sync_inversion()
        self._negative_tool.set_quality(self.controller.scan_quality())
        self._refresh_scan_grading()
        self._probe_image = None
        self._advanced.set_probe_active(False)
        self._advanced.set_probe(None)
        self._schedule_measurement(now=True)
        self._refresh_edit_actions()
        self._exposure_tool.reset()
        self._exposure_tool.set_value(state.exposure_ev)
        self._contrast_tool.reset()
        self._contrast_tool.set_value(state.contrast)
        self._curve_tool.reset()
        self._curve_tool.set_curve(self.controller._curve_values())
        self._color_tool.reset()
        self._color_tool.set_values(state.saturation, state.temperature, state.tint)
        self._shadows_highlights_tool.reset()
        self._shadows_highlights_tool.set_values(state.shadows, state.highlights)
        self._denoise_tool.reset()
        self._denoise_tool.set_value(state.chroma_denoise)
        self._local_contrast_tool.reset()
        self._local_contrast_tool.set_value(state.local_contrast)
        self._print_response_tool.reset()
        self._print_response_tool.set_values(*self.controller._print_values())
        self._lab_look_tool.reset()
        self._lab_look_tool.set_values(self.controller._lab_values())
        self._color_mixer_tool.reset()
        self._color_mixer_tool.set_values(self.controller._color_values())
        self._color_toning_tool.reset()
        self._color_toning_tool.set_values(self.controller._toning_values())
        self._edge_tool.reset()
        self._edge_tool.set_values(self.controller._edge_values())
        self._edge_tool.show_status(self.controller.edge_bleed_info()["text"])
        self._edge_color_tool.reset()
        self._edge_color_tool.set_values(self.controller._ec_values())
        self._halation_tool.reset()
        self._halation_tool.set_values(self.controller._hal_values())
        self._carrier_tool.reset()
        self._carrier_tool.set_values(self.controller._carrier_values())
        self._grainsharp_tool.reset()
        self._grainsharp_tool.set_values(self.controller._gs_values())
        self._grainsharp_tool.set_note("Judge it at 100% zoom: on the small preview the grain is under a pixel.")
        for tool, values in ((self._diffuse_tool, self.controller._dif_values()), (self._tone_eq_tool, self.controller._teq_values()), (self._color_balance_tool, self.controller._cbr_values()), (self._contrast_eq_tool, self.controller._ce_values()), (self._altprocess_tool, self.controller._ap_values())):
            tool.reset()
            tool.set_values(values)
        self._tone_eq_tool.put_mask_display(False)
        self._canister_tool.set_values(
            state.wm_film, state.wm_texture, state.wm_size, state.wm_position, state.wm_info, state.wm_camera, state.wm_lens
        )
        self._show_watermark_marks(state.marks)
        self._finishing_tool.set_values(state.vignette, state.vignette_size, state.border, state.border_color)
        self._sync_roll_card()
        self._sharpening_tool.reset()
        self._sharpening_tool.set_values(
            state.sharpen_amount, state.sharpen_radius, state.sharpen_masking, state.sharpen_method
        )
        self._dust_tool.reset()
        self._dust_tool.set_values(state.dust_auto, state.dust_threshold, state.dust_size, state.scratch_sensitivity)
        self._ai_dust_tool.set_values(state.ai_dust, state.ai_threshold, state.ai_grow)
        self._refresh_ai_dust_panel()
        self._show_dust_module_values(state)
        self._image_view.set_pick_mode(False)
        self._image_view.set_tool(None)
        self._end_point_dropper()  # a new photo: no dropper left armed
        self._hq_btn.blockSignals(True)
        self._hq_btn.setChecked(False)
        self._hq_btn.blockSignals(False)
        self._hq_action.setChecked(False)
        self._image_view.set_hq_state("off")
        if app_settings.get("hq_always") and state.preview_rgb is not None:
            self._hq_btn.setChecked(True)  # Settings > Always work in HQ: the same as pressing the HQ button on every photo
        self._crop_tool.reset()
        self._crop_tool.set_flips(state.flip_h, state.flip_v)
        self._crop_tool.set_fine_rotation(state.fine_rotation)
        self._crop_tool.set_distortion(state.distortion)
        self._crop_tool.set_lens_info(self.controller.lens_info())
        self._negative_tool.set_roll_range_info(self.controller.roll_range_info())
        self._crop_tool.set_keystone(state.keystone_v, state.keystone_h)
        self._image_view.reset_crop_mode()
        self._negative_tool.reset()
        if state.detected_mode is not None:
            self._negative_tool.show_detection(state.detected_mode)
        self._sync_negative_panel()
        if state.image_path is not None:
            self._remember_photo(state.image_path)
        self._filmstrip.set_active_path(state.image_path)
        self._filmstrip.update_active_thumbnail(state.image_rgb)
        self._image_view.set_image(state.image_rgb)
        self._refresh_overlay()
        self._refresh_export_hints()
        self._refresh_size_label()
        self._histogram_panel.clear_selection()
        self._image_view.set_range_overlay(None)
        self._histogram_panel.set_data(state.histogram, state.luminance_histogram)
        self._histogram_panel.set_curve_data(state.curve_view)
        self._refresh_mini_histogram()
        self._update_scope()
        self._update_zones()
        self._stats_panel.set_stats(state.channel_stats, state.exposure_label, state.luminance["avg"], state.readout)
        self._refresh_scan_grading()
        self._coord_label.setText("Move the mouse over the image to inspect a pixel.")

        self._refresh_size_label()

    # ------------------------------------------------------------ error marking
    def set_error_marks_visible(self, visible: bool) -> None:
        """View > Error Marks, or the box in the Negative tab's Error marking module: show or hide the marks. Stopping them showing also stops marking."""
        visible = bool(visible)
        app_settings.save({"error_marks_visible": visible})
        self._image_view.set_error_marks_visible(visible)
        self._error_marks_panel.set_marks_visible(visible)
        if self._error_marks_action.isChecked() != visible:
            self._error_marks_action.blockSignals(True)
            self._error_marks_action.setChecked(visible)
            self._error_marks_action.blockSignals(False)
        if not visible and self._error_tool_kind:
            self._on_error_kind_chosen("")
            self._error_marks_panel.set_active_kind("")

    def _on_error_kind_chosen(self, kind: str) -> None:
        self._error_tool_kind = kind
        if kind and not app_settings.get("error_marks_visible"):
            self.set_error_marks_visible(True)
        self._image_view.set_error_tool(kind or None)
        if kind:
            self._coord_label.setText(f"Marking {error_marks_logic.kind(kind).label.lower()}: drag a box round each one on the picture.")

    def _on_error_mark_drawn(self, x1: float, y1: float, x2: float, y2: float) -> None:
        if self._error_tool_kind:
            self.controller.add_error_mark(self._error_tool_kind, x1, y1, x2, y2)

    def _on_error_mark_context(self, index: int, where) -> None:
        marks = self.controller.error_marks()
        if not 0 <= index < len(marks):
            return
        current = marks[index]["kind"]
        menu = QMenu(self)
        change = menu.addMenu("Change to")
        for kind in error_marks_logic.KINDS:
            action = change.addAction(kind.label)
            action.setCheckable(True)
            action.setChecked(kind.id == current)
            action.triggered.connect(lambda _c=False, k=kind.id: self.controller.set_error_mark_kind(index, k))
        menu.addAction("Remove this mark", lambda: self.controller.delete_error_mark(index))
        menu.addAction(f"Remove all {error_marks_logic.kind(current).label.lower()}", lambda: self.controller.clear_error_marks(current))
        menu.exec(where)

    def _on_clear_error_marks(self) -> None:
        n = len(self.controller.error_marks())
        if n and QMessageBox.question(self, "Clear error marks", f"Remove all {n} mark{'s' if n != 1 else ''} from this photo?") == QMessageBox.StandardButton.Yes:
            self.controller.clear_error_marks()

    def _refresh_error_marks(self) -> None:
        """Put the marks on the picture where the current crop, rotation and straightening put them, and update the module's count."""
        c = self.controller
        self._image_view.set_error_marks(c.error_mark_shapes())
        self._error_marks_panel.set_summary(c.state.error_marks)

    def _on_light_source(self, r: float, g: float, b: float, name: str) -> None:
        """Negative > Color trim > Scanning light: the trim for that light goes on the open photo as an ordinary edit (so it can be undone and adjusted)."""
        if self.controller.state.image_path is None:
            self._coord_label.setText("Open a photo first.")
            return
        self._negative_tool.set_rgb(r, g, b)
        self.controller.set_invert_rgb(r, g, b)
        self._coord_label.setText(f"Color trim set for {name} (R {r:+.2f}, G {g:+.2f}, B {b:+.2f}); adjust it by eye.")

    def _sync_negative_panel(self) -> None:
        state = self.controller.state
        self._negative_tool.set_film_type(state.film_type)
        self._negative_tool.set_inverted(state.negative_inverted)
        self._negative_tool.set_rgb(state.invert_r, state.invert_g, state.invert_b)
        self._negative_tool.set_metering(state.metering)

    def _show_flat_check(self, result, what: str, ask: bool = False) -> bool:
        """Show a flat-field check. With ask=True it is a question (use it anyway?) and returns the answer; otherwise it just informs."""
        icon = {"good": QMessageBox.Icon.Information, "fair": QMessageBox.Icon.Warning, "poor": QMessageBox.Icon.Warning}[result.level]
        box = QMessageBox(icon, "Check Flat Field", f"{what}\n\n{result.headline}", parent=self)
        if result.findings:
            box.setInformativeText("\n\n".join(result.findings))
        if not ask:
            box.exec()
            return True
        use = box.addButton("Use It Anyway", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is use

    def _on_flatfield_check(self, path: str) -> None:
        found = self.controller.check_flatfield(path or None)
        if found is None:
            self._coord_label.setText("Open a photo first.")
            return
        result, what = found
        self._flatfield_tool.show_message(result.headline)
        self._show_flat_check(result, what)

    def _on_flatfield_reference_picked(self, path: str) -> None:
        """Check a reference before it is saved: a reference that is clipped or dusty would be copied into every frame, so the problems are shown first."""
        try:
            result, what = self.controller.check_flatfield(path)
        except Exception:
            result = None
        if result is not None and not result.ok and not self._show_flat_check(result, os.path.basename(path), ask=True):
            self._flatfield_tool.show_message("Not used.")
            return
        self.controller.set_folder_flatfield_from_reference(path)
        if result is not None and result.ok:
            self._flatfield_tool.show_message(result.headline)

    def _on_permanent_flatfield_picked(self, path: str) -> None:
        """Same check as a folder reference - but it would be copied into every photo you ever open."""
        try:
            result, _what = self.controller.check_flatfield(path)
        except Exception:
            result = None
        if result is not None and not result.ok and not self._show_flat_check(result, os.path.basename(path), ask=True):
            self._flatfield_tool.show_message("Not used.")
            return
        self.controller.set_permanent_flatfield_from_reference(path)
        if result is not None and result.ok:
            self._flatfield_tool.show_message(result.headline)

    def _on_flatfield_gain_checked(self, result) -> None:
        self._flatfield_tool.show_message(result.headline)
        if not result.ok:
            self._show_flat_check(result, "The flat field built from this roll")

    def _on_edge_color_auto(self) -> None:
        """Edge Color's Auto: set Tint, Warmth and Light so the picture's outer band matches its middle."""
        values = self.controller.suggest_edge_color()
        if values is not None:
            self._edge_color_tool.apply_suggestion(values)

    def _on_edge_estimate(self) -> None:
        """Edge Bleed's Auto strength: fit the repair to how the picture's own edge brightens toward the clear border."""
        strength = self.controller.estimate_edge_bleed()
        self._edge_tool.show_status(self.controller.edge_bleed_info()["text"] + (f" Estimated strength {strength:.2f}." if strength > 0 else " No bleed found to fit."))
        if strength > 0:
            self._edge_tool.set_strength(strength)

    def _refresh_flatfield_panel(self) -> None:
        self._flatfield_tool.refresh(self.controller.flatfield_info())

    def _refresh_size_label(self) -> None:
        """Bottom-left size readout: the true file dimensions (not image_rgb's,
        which may be downsampled for interactive editing), following the crop
        and rotation - what an export of this image would be."""
        state = self.controller.state
        size = self.controller.export_size()
        if size is None:
            self._size_label.setText("Size: \u2013")
            return
        w, h = size
        full_h, full_w = state.original_rgb.shape[:2]
        rotated = state.rotation_quarter_turns % 2
        uncropped = (full_h, full_w) if rotated else (full_w, full_h)
        text = f"Size: {w} \u00d7 {h}  (~{(w * h) / 1_000_000:.1f} MP)"
        if state.crop_rect is not None:
            text += f"  cropped from {uncropped[0]} \u00d7 {uncropped[1]}"
        self._size_label.setText(text)

    def _refresh_export_hints(self) -> None:
        state = self.controller.state
        name = os.path.splitext(os.path.basename(state.image_path))[0] if state.image_path else None
        self._export_panel.set_source_info(name, self.controller.export_size())

    def _refresh_overlay(self) -> None:
        state = self.controller.state
        self._image_view.set_overlay(self._detection_view() if self._detection_group else (state.overlay_rgba if state.show_detections else None))
        marking = state.show_shadow_clip or state.show_highlight_clip
        self._image_view.set_clip_overlay(state.clip_rgba if marking else None)
        if marking and state.clip_fractions is not None:
            self._shadow_clip_btn.setToolTip(f"Mark crushed shadows in blue ({state.clip_fractions[0] * 100:.1f}% of the image).")
            self._highlight_clip_btn.setToolTip(f"Mark blown highlights in red ({state.clip_fractions[1] * 100:.1f}% of the image).")

    def _preview_allowed(self) -> bool:
        """A look may be shown on the picture only while the picture is the plain edited one (not while cropping or picking a point on it)."""
        return (app_settings.get("hover_preview") and self.controller.state.image_rgb is not None and not self._showing_pre_crop()
                and self._base_pick_image is None and self._probe_image is None and not self.lighttable_active())

    def _on_preset_hover(self, name: str, builtin: bool = False) -> None:
        self._preset_hover_name = name
        self._preset_hover_builtin = builtin
        if self._preview_allowed():
            self._preset_hover_timer.start()

    def _show_preset_preview(self) -> None:
        name = self._preset_hover_name
        if name is None or not self._preview_allowed():
            return
        image = self.controller.preview_look_preset(name, self._preset_hover_builtin)
        if image is not None:
            self._image_view.update_pixels(image)
            self._preset_previewing = True
            self._coord_label.setText(f"Previewing the preset '{preset_tree.display(name)}': nothing is applied until you press Apply")

    def _on_preset_hover_ended(self) -> None:
        self._preset_hover_name = None
        self._preset_hover_timer.stop()
        if self._preset_previewing:
            self._preset_previewing = False
            if self._preview_allowed() or self.controller.state.image_rgb is not None:
                self._image_view.update_pixels(self.controller.state.image_rgb)

    def _on_zones_toggled(self, on: bool) -> None:
        if not on:
            self._image_view.set_zone_overlay(None)
            self._zones_btn.setToolTip(self._zones_tip)
        self._update_zones()

    def _on_zone_hovered(self, zone: int) -> None:
        """The pointer is over a zone of the strip (-1: it left): show where that zone is in the picture, or go back to the zone map (or nothing)."""
        self._hover_zone = zone
        self._update_zones()

    def _update_zones(self) -> None:
        """What the zone overlay shows now: the zone being hovered on the strip alone, else the zone map when it is on, else nothing; and each zone's share in the tips."""
        pixels = self.controller.state.image_rgb
        if pixels is None:
            return
        if self._zone_strip.isVisible():
            self._zone_strip.set_shares(scope_logic.zone_shares(pixels))
        if self._hover_zone >= 0:
            self._image_view.set_zone_overlay(scope_logic.zone_highlight(pixels, self._hover_zone))
            return
        if not self._zones_btn.isChecked():
            self._image_view.set_zone_overlay(None)
            return
        self._image_view.set_zone_overlay(scope_logic.zone_overlay(pixels))
        shares = scope_logic.zone_shares(pixels)
        self._zones_btn.setToolTip(self._zones_tip + "\n\n" + "   ".join(f"{name}: {100 * share:.0f}%" for name, share in zip(scope_logic.ZONE_NAMES, shares)))

    def _on_graph_choice(self, _index: int) -> None:
        """Histogram, Waveform, Parade or Vector: the graph above the readings."""
        key = self._graph_choice.currentData()
        self._histogram_panel.setVisible(key == "histogram")
        self._scope_view.setVisible(key != "histogram")
        self._zone_strip.setVisible(key != "histogram")
        if key == "histogram":
            self._on_zone_hovered(-1)
        if key != "histogram":
            self._scope_view.set_mode(key)
        self._update_scope()

    def _update_scope(self) -> None:
        """Redraw the scope (when one is showing) from the picture on the screen."""
        if self._scope_view.isHidden():
            return
        self._scope_view.set_picture(self.controller.state.image_rgb)

    def _on_image_adjusted(self) -> None:
        self._preset_previewing = False
        state = self.controller.state
        if self._showing_pre_crop():
            self._image_view.update_pixels(state.pre_crop_rgb)
            if self._crop_tool.is_crop_active() and not self._region_drawing:
                self._image_view.follow_crop(state.crop_rect)      # a turn or flip moved the crop with the picture: the box follows
        elif self._base_pick_image is None and self._probe_image is None:
            self._image_view.update_pixels(state.image_rgb)
        self._schedule_measurement()
        self._refresh_split()
        self._refresh_overlay()
        self._refresh_export_hints()
        self._refresh_size_label()
        self._histogram_panel.set_data(state.histogram, state.luminance_histogram)
        self._histogram_panel.set_curve_data(state.curve_view)
        self._refresh_mini_histogram()          # (the small histogram follows every edit, not only a new photo)
        self._update_scope()
        self._update_zones()
        self._stats_panel.set_stats(state.channel_stats, state.exposure_label, state.luminance["avg"], state.readout)
        self._refresh_scan_grading()
        self._filmstrip.update_active_thumbnail(state.image_rgb)
        self._refresh_range()
        self._refresh_mark_boxes()

    def _on_mark_editing_toggled(self, on: bool) -> None:
        self._mark_editing = on
        for panel in (self._watermark_tool, self._canister_tool):     # both modules have the box: it is one setting
            panel.set_edit_on_picture(on)
        self._refresh_mark_boxes()

    def _show_watermark_marks(self, marks) -> None:
        """Show the marks in both watermark modules (the Watermark module takes the marker's part, Canister Watermark the rest)."""
        self._watermark_tool.set_marks(marks)
        self._canister_tool.set_marks(marks)

    def _on_marks_replaced(self, marks) -> None:
        """The old text watermark was made into a marker: whole marks, taking in both modules."""
        self.controller.set_marks(marks)
        self._show_watermark_marks(self.controller.state.marks)
        self._refresh_mark_boxes()

    def _show_watermark_variables(self) -> None:
        """The list of $(NAME) variables for the open photo (the Variables... button of the Watermark tab)."""
        values = self.controller.watermark_variables()
        dialog = WatermarkVariablesDialog(values, self)
        dialog.exec()

    def _refresh_mark_boxes(self) -> None:
        """Frame the watermarks that can be dragged (when Move and resize on the picture is on), in the displayed picture's pixels."""
        s = self.controller.state
        if not self._mark_editing or s.image_rgb is None or self._showing_pre_crop():
            self._image_view.set_mark_boxes(None)
            return
        h, w, b = wm_layout.unframe_shape(s.image_rgb.shape, s.border)
        canister = {"film": s.wm_film, "texture": s.wm_texture, "size": s.wm_size, "position": s.wm_position} if watermark_active(s.wm_film) else None
        found = wm_layout.boxes((h, w), canister, s.marks, s.wm_info, s.wm_camera or s.roll_camera, s.wm_lens or s.roll_lens, dict(s.wm_vars))
        self._image_view.set_mark_boxes({name: (x + b, y + b, bw, bh) for name, (x, y, bw, bh) in found.items()}, wm_layout.LABELS)

    def _on_mark_edited(self, name: str, cx: float, cy: float, ratio: float) -> None:
        """A watermark was dragged or resized on the picture (centre in displayed-picture pixels): store it as fractions of the picture inside any border."""
        s = self.controller.state
        if s.image_rgb is None:
            return
        h, w, b = wm_layout.unframe_shape(s.image_rgb.shape, s.border)
        self.controller.edit_mark(name, (cx - b) / w, (cy - b) / h, ratio, (h, w))
        self._show_watermark_marks(self.controller.state.marks)
        self._refresh_mark_boxes()

    def _on_image_preview_changed(self) -> None:
        state = self.controller.state
        if self._showing_pre_crop():
            self._image_view.update_pixels(state.pre_crop_rgb)
        elif self._base_pick_image is None:
            self._image_view.update_pixels(state.image_rgb)
        if self._histogram_panel.selection() is not None:
            self._refresh_range()

    def _refresh_conflicts(self) -> None:
        """Warn (the icon at the top right) when modules that are not meant to be on together are on for the open photo."""
        if self.controller.state.image_path is None:
            self._conflict_badge.set_conflicts([])
        else:
            self._conflict_badge.set_conflicts(conflict_logic.find(conflict_logic.snapshot_of(self.controller.state)))

    def _on_history_changed(self) -> None:
        descriptions = [entry.description for entry in self.controller.state.history]
        self._history_panel.set_entries(descriptions)
        state = self.controller.state
        if state.image_path is not None and len(state.history) > 1:
            self._filmstrip.mark_edited(state.image_path)
        self._refresh_edit_actions()

    def _undo_pressed(self) -> None:
        """Undo: the map's own (every photo moved on it) while the Maps view is up, else the editor's."""
        if self.view_name() == "maps":
            self._maps.undo()
        else:
            self.controller.undo()

    def _redo_pressed(self) -> None:
        if self.view_name() == "maps":
            self._maps.redo()
        else:
            self.controller.redo()

    def _refresh_edit_actions(self) -> None:
        c = self.controller
        opened = c.state.image_path is not None
        if self.view_name() == "maps":      # Undo and Redo are the map's: always there (they say "nothing to undo" when there is nothing)
            self._undo_action.setEnabled(True)
            self._redo_action.setEnabled(True)
            return
        self._undo_action.setEnabled(c.can_undo())
        self._reset_action.setEnabled(opened)
        self._auto_crop_action.setEnabled(opened)
        self._ai_crop_action.setEnabled(opened)
        self._redo_action.setEnabled(c.can_redo())
        bench = self.lighttable_active()      # (in the Workbench the keys copy from, and paste onto, the selected photos)
        self._copy_settings_action.setEnabled(opened or bench)
        self._paste_settings_action.setEnabled((opened or bench) and c.has_copied_settings())
        self._paste_folder_action.setEnabled(opened and c.has_copied_settings())

    def _on_auto_crop(self, method: str = "color") -> None:
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            self._on_crop_mode_toggled(False)
        if self.controller.auto_crop(method=method if isinstance(method, str) else "color"):
            self._update_open_thumbnail()

    def _update_open_thumbnail(self) -> None:
        """Show the open photo's new look in its filmstrip tile and its Workbench tile at once, without waiting for the edit to settle."""
        state = self.controller.state
        if state.image_rgb is None or state.image_path is None:
            return
        self._filmstrip.update_active_thumbnail(state.image_rgb)
        self.controller._save_edit_state()
        self._lighttable.thumbnail_changed(state.image_path)

    def _on_gradient_crop(self) -> None:
        self._on_auto_crop("gradient")

    def _on_ai_crop(self) -> None:
        self._on_auto_crop("ai")

    def _on_reset_edits(self) -> None:
        if self.controller.state.image_path is None:
            return
        answer = QMessageBox.question(
            self, "Reset All Edits",
            "Put this photo back to how it was when first opened?\n\nEvery tone, color, crop, rotation, repair and watermark setting is "
            "cleared. Its Roll Card and frame details stay. You can undo this with Ctrl+Z.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.reset_edits()

    def filmstrip_list(self):
        return self._filmstrip.list_widget()

    def run_photo_action(self, action: str) -> None:
        """What a key (by its action name, see desktop/keybinds.py) does to the open photo: flag, rate, fit, rotate, or step through the roll."""
        c = self.controller
        chosen = self.strip_selection()
        if chosen and (action.startswith("flag_") or action.startswith("rating_")):
            self.mark_selection(action, chosen)   # several photos are selected in the strip: the key is for all of them
            return
        if action == "flag_rejected":
            self.flag_and_advance("rejected")
        elif action == "flag_keeper":
            self.flag_and_advance("keeper")
        elif action == "flag_clear":
            c.set_flag(None)
        elif action == "fit_100":
            self.toggle_fit_100()
        elif action.startswith("rating_"):
            c.toggle_rating(int(action[-1]))
        elif action in _ROLL_KEYS:
            self.step_roll(_ROLL_KEYS[action])
        elif action == "flip_h":
            c.set_flip_h(not c.state.flip_h)
        elif action == "flip_v":
            c.set_flip_v(not c.state.flip_v)
        elif action in ("rotate_left", "rotate_right"):
            turn = -1 if action == "rotate_left" else 1
            if self.proof_active():
                self.rotate_proof(-turn)
            else:
                c.rotate(turn)

    def strip_selection(self) -> list[str]:
        """The photos selected in the editor's filmstrip, when there are several (the rating and flag keys then act on all of them); an empty list for none or one."""
        if not self._filmstrip.isVisible():
            return []
        chosen = self._filmstrip.selected_paths()
        return chosen if len(chosen) > 1 else []

    def mark_selection(self, action: str, paths: list[str]) -> None:
        """A flag or rating key with several photos selected in the strip: it sets the mark on all of them, or takes it off all of them when they already have it (as the key does for one photo)."""
        if action.startswith("rating_"):
            stars = int(action[-1])
            have = self._filmstrip.ratings()
            self._on_lighttable_rate(paths, 0 if stars and all(have.get(p, 0) == stars for p in paths) else stars)
            return
        flag = {"flag_rejected": "rejected", "flag_keeper": "keeper", "flag_clear": None}[action]
        have = self._filmstrip.flags()
        self._on_lighttable_flag(paths, None if flag is not None and all(have.get(p) == flag for p in paths) else flag)

    def step_roll(self, key) -> None:
        """Arrow keys: previous/next photo of the filmstrip as filtered; Home/End: its first/last."""
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self._filmstrip.step(-1 if key == Qt.Key.Key_Left else 1)
        else:
            path = self._filmstrip.edge(key == Qt.Key.Key_End)
            if path is not None and path != self.controller.state.image_path:
                self.controller.open_file(path)

    def flag_and_advance(self, flag: str) -> None:
        """K / R: mark the photo, and (with Auto-advance on in Settings) move to the next one - which is looked up first, because the new mark may hide
        this photo from a filtered strip."""
        advance = app_settings.get("auto_advance")
        nxt = self._filmstrip.neighbor(1) if advance else None
        self.controller.toggle_flag(flag)
        if advance and self.controller.state.flag == flag and nxt is not None:
            self.controller.open_file(nxt)

    def toggle_fit_100(self) -> None:
        self._image_view.toggle_fit_100()

    def _on_copy_settings(self) -> None:
        """Ctrl+C: the open photo's settings in the editor; in the Workbench, those of the one photo that is selected (as darktable's lighttable does)."""
        if self.lighttable_active():
            paths = self._lighttable.selected_paths()
            if len(paths) != 1:
                self.controller.notice.emit("Select one photo to copy its settings from")
                return
            if self.controller.copy_settings_from_path(paths[0]):
                self._refresh_edit_actions()
            return
        if self.controller.copy_settings():
            self._refresh_edit_actions()

    def _on_paste_settings(self) -> None:
        """Ctrl+V: the copied settings onto the open photo in the editor; in the Workbench, onto every selected photo."""
        if self.lighttable_active():
            paths = self._lighttable.selected_paths()
            if not paths:
                self.controller.notice.emit("Select the photos to paste the settings onto")
                return
            self._lighttable_paste(paths)
            return
        self.controller.paste_settings()

    def _on_advanced_preset_edit(self, name: str) -> None:
        look = self.controller.look_preset(name)
        if look is None:
            return
        others = [n for n in self.controller.look_presets() if n.casefold() != name.casefold()]
        dialog = AdvancedPresetDialog(name, look, others, self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            new_look = dialog.look()
            if "marks" in look and any(k.startswith("wm_") for k in new_look):
                new_look["marks"] = look["marks"]
            self.controller.replace_look_preset(name, dialog.name(), new_look)

    def _on_copy_builtin_preset(self, name: str) -> None:
        stored = self.controller.copy_builtin_preset(name)
        if stored:
            self._presets_panel.show_builtin(False)
            self._presets_panel.set_presets(self.controller.look_presets(), stored, self.controller.look_folders())

    def _on_copy_builtin_folder(self, folder: str) -> None:
        if self.controller.copy_builtin_folder(folder):
            self._presets_panel.show_builtin(False)
            self._presets_panel.set_presets(self.controller.look_presets(), None, self.controller.look_folders())

    def _on_apply_preset_to_folder(self, name: str, builtin: bool = False) -> None:
        path = self.controller.state.image_path
        if path is None:
            return
        folder = os.path.dirname(path)
        count = len(list_images_in_folder(folder))
        answer = QMessageBox.question(
            self, "Apply Preset to Whole Folder",
            f"Apply '{name}' to all {count} photos in '{os.path.basename(folder)}'?\n\n"
            "Each photo keeps its own crop, rotation and dust repairs. This replaces their current tone and color settings.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            (self.controller.apply_builtin_preset_to_folder if builtin else self.controller.apply_look_preset_to_folder)(name)

    def _on_set_settings(self, paths: list) -> None:
        """Set Settings for the selected photos: choose settings (the film type first), then put them on every selected photo."""
        if not paths:
            return
        dialog = BatchSettingsDialog(len(paths), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        if values and self.controller.set_settings_on_paths(list(paths), values):
            self._lighttable_reload_rows()

    def _on_paste_settings_to_folder(self) -> None:
        path = self.controller.state.image_path
        if path is None or not self.controller.has_copied_settings():
            return
        folder = os.path.dirname(path)
        count = len(list_images_in_folder(folder))
        answer = QMessageBox.question(
            self, "Paste Settings to Whole Folder",
            f"Apply the copied look (tone, color, film type, sharpening, watermark) to all {count} photos in "
            f"'{os.path.basename(folder)}'?\n\nEach photo keeps its own crop, rotation and dust repairs. "
            "This replaces their current tone and color settings.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.paste_settings_to_folder()

    def _open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.controller.db_path)))

    def _on_uninstall(self) -> None:
        """File > Uninstall EFAS: ask what to remove (with a warning that deleting data cannot be undone), start the helper that removes it once
        this program has closed, then close."""
        from ...features.uninstall import logic as uninstall

        cache = list(dict.fromkeys([system_thumbnail_dir(), *old_thumbnail_dirs()]))
        dialog = UninstallDialog(uninstall.data_folders(cache), uninstall.program_path(), uninstall.shared_folder_files(), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        delete_data, delete_program = dialog.choices()
        plan = uninstall.make_plan(delete_data, delete_program, cache)
        if plan.is_empty():
            QMessageBox.information(self, "Uninstall EFAS", "There was nothing to remove.")
            return
        try:
            uninstall.launch(plan)
        except Exception as e:
            QMessageBox.critical(self, "Uninstall EFAS", f"EFAS could not start the removal, so nothing was removed.\n\n{e}")
            return
        self.close()


    def split_active(self) -> bool:
        return self._split

    def proof_active(self) -> bool:
        return self._proof_kind is not None

    def toggle_proof(self, kind: str) -> None:
        """Test Strip / Ring-Around (the buttons under Tone > Exposure, the Edit menu, Shift+T / Shift+F): the same kind again closes it."""
        if self._proof_kind == kind:
            self.close_proof()
        else:
            self.show_proof(kind)

    def show_proof(self, kind: str) -> None:
        """Print a test strip or ring-around on the picture: the photo is rendered 25 ways and each way contributes only its own patch of a 5 x 5 grid,
        so the patches read as one picture (like a darkroom test strip). Click a patch to take its settings (one undoable step); [ and ] turn the
        ladder; Esc, or the same button, closes it."""
        c = self.controller
        if c.state.preview_rgb is None or self.lighttable_active():
            self._coord_label.setText("Test strip / ring-around: open a photo in the editor first.")
            return
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            self._on_crop_mode_toggled(False)
        self.set_split(False)
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            renders = c.render_proof(kind)
        finally:
            QApplication.restoreOverrideCursor()
        if not renders:
            return
        self._proof_kind, self._proof_renders, self._proof_rotation = kind, renders, 0
        self._show_proof_mosaic()
        title = proof_logic.KINDS[kind].title
        self._coord_label.setText(f"{title}: click a patch to keep it  -  [ ] turn the ladder  -  Esc closes")

    def _show_proof_mosaic(self) -> None:
        top, left = proof_logic.labels(self._proof_kind, self._proof_rotation)
        self._image_view.set_proof(proof_logic.mosaic(self._proof_renders, self._proof_rotation), top, left)

    def rotate_proof(self, direction: int) -> None:
        """[ and ] while a proof is up turn the ladder (the far ends move onto other edges of the picture), not the image."""
        if self._proof_kind is not None:
            self._proof_rotation = (self._proof_rotation + direction) % 4
            self._show_proof_mosaic()

    def close_proof(self) -> None:
        if self._proof_kind is None:
            return
        self._proof_kind, self._proof_renders = None, []
        self._image_view.set_proof(None)

    def _on_proof_picked(self, row: int, col: int) -> None:
        kind, rotation = self._proof_kind, self._proof_rotation
        self.close_proof()
        if kind is None:
            return
        base = proof_logic.base_cell(rotation, row, col)
        if base != (proof_logic.GRID // 2, proof_logic.GRID // 2):
            self.controller.apply_proof_cell(kind, *base)

    def set_split(self, on: bool) -> None:
        """The Before / After split view: the picture before the edit left of a draggable divider, the edit right of it."""
        state = self.controller.state
        on = bool(on)
        if on == self._split:
            return
        if on and (state.preview_rgb is None or self._crop_tool.is_crop_active() or self.lighttable_active()):
            self._sync_split_widgets(False)
            return
        if on:
            self.close_proof()
            if not state.hq_enabled and self._hq_btn.isEnabled():     # both sides are made from the full-resolution picture: switch HQ on for as long as the split is up
                self._split_forced_hq = True
                self._hq_btn.setChecked(True)
        elif self._split_forced_hq:
            self._split_forced_hq = False
            if state.hq_enabled:
                self._hq_btn.setChecked(False)
        self._split = on
        self._split_source = None
        self._sync_split_widgets(on)
        self._refresh_split_sources()
        self._refresh_split()

    def _sync_split_widgets(self, on: bool) -> None:
        for widget in (self._split_btn, self._split_action):
            widget.blockSignals(True)
            widget.setChecked(on)
            widget.blockSignals(False)
        self._split_box.setVisible(on)

    def _refresh_split_sources(self, *_args) -> None:
        """The choices for the Before side: right after inversion, then each history step. The choice stays while its step is still there."""
        self._split_box.blockSignals(True)
        self._split_box.clear()
        self._split_box.addItem("Right after inversion", None)
        for i, text in enumerate(self.controller.split_sources()):
            self._split_box.addItem(text if len(text) <= 44 else text[:43] + "...", i)
        if self._split_source is not None and self._split_source >= len(self.controller.state.history):
            self._split_source = None
        self._split_box.setCurrentIndex(0 if self._split_source is None else self._split_box.findData(self._split_source))
        self._split_box.blockSignals(False)

    def _on_split_source(self, _index: int) -> None:
        self._split_source = self._split_box.currentData()
        self._refresh_split()

    def _refresh_split(self) -> None:
        """Draw the split's before side again (the edit changed, or the framing did)."""
        if not self._split:
            self._image_view.set_split(None)
            return
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            before = self.controller.render_split_before(self._split_source, hq=self.controller.state.hq_enabled)
        finally:
            QApplication.restoreOverrideCursor()
        self._image_view.set_split(before)

    def _on_reverted(self) -> None:
        state = self.controller.state
        self._exposure_tool.set_value(state.exposure_ev)
        self._contrast_tool.set_value(state.contrast)
        self._curve_tool.set_curve(self.controller._curve_values())
        self._sync_negative_panel()
        self._crop_tool.set_flips(state.flip_h, state.flip_v)
        self._crop_tool.set_fine_rotation(state.fine_rotation)
        self._crop_tool.set_distortion(state.distortion)
        self._crop_tool.set_lens_info(self.controller.lens_info())
        self._negative_tool.set_roll_range_info(self.controller.roll_range_info())
        self._crop_tool.set_keystone(state.keystone_v, state.keystone_h)
        self._color_tool.set_values(state.saturation, state.temperature, state.tint)
        self._shadows_highlights_tool.set_values(state.shadows, state.highlights)
        self._denoise_tool.set_value(state.chroma_denoise)
        self._local_contrast_tool.set_value(state.local_contrast)
        self._print_response_tool.set_values(*self.controller._print_values())
        self._lab_look_tool.set_values(self.controller._lab_values())
        self._color_mixer_tool.set_values(self.controller._color_values())
        self._color_toning_tool.set_values(self.controller._toning_values())
        self._edge_tool.set_values(self.controller._edge_values())
        self._edge_color_tool.set_values(self.controller._ec_values())
        self._halation_tool.set_values(self.controller._hal_values())
        self._carrier_tool.set_values(self.controller._carrier_values())
        self._grainsharp_tool.set_values(self.controller._gs_values())
        self._diffuse_tool.set_values(self.controller._dif_values())
        self._altprocess_tool.set_values(self.controller._ap_values())
        self._tone_eq_tool.set_values(self.controller._teq_values())
        self._color_balance_tool.set_values(self.controller._cbr_values())
        self._contrast_eq_tool.set_values(self.controller._ce_values())
        self._canister_tool.set_values(
            state.wm_film, state.wm_texture, state.wm_size, state.wm_position, state.wm_info, state.wm_camera, state.wm_lens
        )
        self._show_watermark_marks(state.marks)
        self._finishing_tool.set_values(state.vignette, state.vignette_size, state.border, state.border_color)
        self._sharpening_tool.set_values(
            state.sharpen_amount, state.sharpen_radius, state.sharpen_masking, state.sharpen_method
        )
        self._dust_tool.set_values(state.dust_auto, state.dust_threshold, state.dust_size, state.scratch_sensitivity)
        self._ai_dust_tool.set_values(state.ai_dust, state.ai_threshold, state.ai_grow)
        self._refresh_ai_dust_panel()
        self._show_dust_module_values(state)
        if self._crop_tool.is_crop_active():
            self._image_view.enter_crop_mode(state.pre_crop_rgb, state.crop_rect, QCursor(Qt.CursorShape.CrossCursor))

    def _on_file_load_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Couldn't open image", message)

    def _on_pixel_hovered(self, x: int, y: int, rgb: tuple[int, int, int]) -> None:
        if self._probe_image is not None:
            values = self.controller.linear_values_at(x, y)
            m = self.controller.current_measurement()
            if values is not None and m is not None:
                self._advanced.set_probe(dens_analysis.density_at(m, values))
        r, g, b = rgb
        self._coord_label.setText(f"X: {x}   Y: {y}       RGB: ({r}, {g}, {b})")
        self._histogram_panel.set_marker(luminance_of(rgb))

    def _on_hover_cleared(self) -> None:
        if self.controller.state.image_rgb is not None:
            self._coord_label.setText("Move the mouse over the image to inspect a pixel.")
        self._histogram_panel.set_marker(None)

    def _sync_inversion(self) -> None:
        """Bring the Negative tab's inversion-method controls and the Sensitometry viewer in line with the open photo and the stored profiles."""
        c = self.controller
        try:
            profiles = c.profile_store().list()
            setups = c.setup_store().list()
        except OSError:
            profiles, setups = [], []
        status = c.inversion_status()
        self._negative_tool.set_inversion(status, profiles, setups)
        self._advanced.set_profiles(profiles, self._viewer_profile)
        self._show_viewer_profile()
        text = ""
        if status["engine"] == "curve" and status["profile_id"]:
            try:
                g = dens_view_model.guidance_for(c.profile_store().load(status["profile_id"]))
            except fp.ProfileError:
                g = None
            if g is not None:
                text = f"{g.shadow} {g.highlight} {g.note}"
        self._negative_tool.set_guidance(text)

    def _show_viewer_profile(self) -> None:
        profile = None
        if self._viewer_profile:
            try:
                profile = self.controller.profile_store().load(self._viewer_profile)
            except fp.ProfileError:
                profile = None
        self._advanced.set_profile(profile)

    def _on_viewer_profile_chosen(self, ident: str) -> None:
        self._viewer_profile = ident
        qsettings().setValue("sensitometry/viewer_profile", ident)
        self._show_viewer_profile()

    def _on_profile_imported(self, profile) -> None:
        try:
            self.controller.profile_store().save(profile)
        except (OSError, fp.ProfileError) as exc:
            QMessageBox.warning(self, "Film profile", f"The profile could not be saved: {exc}")
            return
        self._on_viewer_profile_chosen(profile.id)
        self._sync_inversion()
        self.controller.notice.emit(f"Imported '{profile.name}' as a supplied film profile")

    def _on_inversion_requested(self, engine: str, profile_id: str, setup_id: str) -> None:
        message = self.controller.set_inversion_engine(engine, profile_id, setup_id)
        if message:
            QMessageBox.information(self, "Inversion method", message)
        self._sync_inversion()

    def _on_compare_requested(self, profile_id: str, setup_id: str) -> None:
        if not profile_id:
            QMessageBox.information(self, "Compare methods", "Choose a film profile first.")
            return
        dlg = ABCompareDialog(self.controller, profile_id, setup_id, self)
        dlg.adopt.connect(lambda ident: self._on_inversion_requested("curve", ident, setup_id))
        dlg.exec()

    def _open_characterization(self) -> None:
        if self.controller.state.image_path is None:
            QMessageBox.information(self, "Film Characterization", "Open the photo of a step tablet, or of a developed exposure strip, first.")
            return
        dlg = CharacterizationDialog(self.controller, self)
        dlg.profile_saved.connect(lambda ident: (self._on_viewer_profile_chosen(ident), self._sync_inversion()))
        dlg.setup_saved.connect(lambda _ident: self._sync_inversion())
        dlg.exec()

    def _open_profiles(self) -> None:
        dlg = ProfilesDialog(self.controller, self)
        dlg.use_for_photo.connect(lambda ident: (self._on_inversion_requested("curve", ident, ""), dlg.refresh()))
        dlg.use_in_viewer.connect(lambda ident: (self._on_viewer_profile_chosen(ident), self._sync_inversion()))
        dlg.changed.connect(self._sync_inversion)
        dlg.exec()
        self._sync_inversion()

    def _open_setups(self) -> None:
        dlg = SetupsDialog(self.controller, self)
        dlg.changed.connect(self._sync_inversion)
        dlg.exec()

    def _on_auto_keystone(self) -> None:
        """Suggest a keystone correction from the straight lines in the open scan and apply it as one undoable step; the sliders can be adjusted after."""
        found = self.controller.suggest_keystone()
        if found is None:
            self._coord_label.setText("Open a photo first.")
            return
        if not found.found():
            QMessageBox.information(self, "Auto Keystone", " ".join(found.notes) or "No converging lines were found.")
            return
        self._crop_tool.apply_keystone(found.v, found.h)
        self._coord_label.setText(f"Auto Keystone: vertical {found.v:+.2f}, horizontal {found.h:+.2f}. Adjust the sliders if it is not quite right.")

    def _on_auto_base_requested(self) -> None:
        """Offer the film border EFAS found, with a preview, and use it only if the user confirms."""
        self._end_probe()
        self._end_base_pick()
        found = self.controller.suggest_film_base()
        if not found["found"]:
            QMessageBox.information(self, "Film base", found["message"])
            return
        dlg = RebateDialog(found["raw"], found["rebate"], self)
        if dlg.exec():
            self.controller.apply_suggested_film_base(found["rebate"])

    def _on_driver_plan(self, plan) -> None:
        """The Plustek driver's files were found on pypi.org: say what is downloaded and from where, and only on a Yes download them."""
        from ...features.scanning import driver_install

        licences = {name: licence for name, _folder, licence in driver_install.wanted()}
        lines = "\n".join(f"  {w.name} ({w.size_mb} MB, version {w.version}, {licences.get(w.name.split('-')[0].replace('_', '-').lower(), '')})" for w in plan)
        ask = QMessageBox.question(
            self, "Install the Plustek driver",
            f"The Scan tab reaches Plustek OpticFilm scanners through pyopticfilm, a separate open-source driver.\n\nEFAS will download these files from pypi.org and check each against the checksum pypi.org lists:\n\n{lines}\n\n"
            f"They are unpacked into EFAS's own folder ({driver_install.home()}); nothing is installed into Python or anywhere else, and nothing else is sent or downloaded. "
            "This does not change the scanner's USB driver: on Windows that is still done with Zadig (see docs/scanning.md).\n\nContinue?")
        if ask == QMessageBox.StandardButton.Yes:
            self._scan.start_driver_install(plan)

    def _open_prescan(self) -> None:
        """Preview and Crop: the whole frame scanned quickly and the part to scan drawn on it. Apply keeps the crop; Scan keeps it and scans."""
        dialog = PrescanDialog(self._scan, self)
        if dialog.exec():
            self._scan.window_from_crop(dialog.crop())
            if dialog.scan_now:
                self._scan.start_scan()

    def _on_scan_finished(self, path: str) -> None:
        """A scan was saved: open it in the editor when the person asked for that."""
        if self._scan.open_when_done and os.path.isfile(path):
            self.open_folder(os.path.dirname(path), prefer=path)

    def _on_roll_range_requested(self, action: str) -> None:
        """Measure the density range of the roll's frames for the Noritsu look (Measure the Roll), or forget the folder's (Clear)."""
        if action == "clear":
            self.controller.clear_roll_range()
        else:
            found = self.controller.measure_roll_range()
            if not found["found"]:
                QMessageBox.information(self, "Roll density range", found["message"])
                return
            if found["spread"] > 0.6:
                QMessageBox.information(
                    self, "Roll density range",
                    f"The range was read from {found['frames']} of the {found['checked']} frames. Their white points differ by as much as {found['spread']:.2f} in density, which is a roll of very "
                    "different exposures: stretching them all alike will leave the thin and the dense ones noticeably apart.")
        self._negative_tool.set_roll_range_info(self.controller.roll_range_info())

    def _on_roll_base_requested(self) -> None:
        """Offer one film base read from the clear border of several frames of the roll, and use it only if the user confirms."""
        self._end_probe()
        self._end_base_pick()
        found = self.controller.suggest_roll_base()
        if not found["found"]:
            QMessageBox.information(self, "Film base", found["message"])
            return
        r, g, b = found["rgb"]
        ask = QMessageBox.question(
            self, "Film base for the roll",
            f"The clear film border of {found['frames']} of the {found['checked']} frames looked at agree on one film base: RGB {r}, {g}, {b}.\n\n"
            "Use it for every photo in this folder? Clear in the Film Base section goes back to estimating each photo on its own.")
        if ask == QMessageBox.StandardButton.Yes:
            self.controller.set_film_base(found["rgb"])

    def _refresh_look_preset_label(self) -> None:
        """The small grey "PRESET: name" beside the Presets panel's title: the look preset applied to the open photo, and "(edited)" once its settings have been changed."""
        status = self.controller.look_preset_status()
        if status is None:
            self._presets_panel.set_preset_status(None, False)
        else:
            leaf, full, modified = status
            self._presets_panel.set_preset_status(leaf, modified, full_name=full, scope="photo", show_edited=True)

    def _on_advanced_toggled(self, on: bool) -> None:
        app_settings.save({"advanced_mode": bool(on)})
        self._advanced.setVisible(on)
        if on:
            self._schedule_measurement(now=True)
        else:
            self._end_probe()

    def _schedule_measurement(self, now: bool = False) -> None:
        advanced = getattr(self, "_advanced", None)
        if advanced is None or not advanced.isVisibleTo(self):
            return
        if now:
            self._measure_timer.stop()
            self._run_measurement()
        else:
            self._measure_timer.start()

    def _run_measurement(self) -> None:
        if self._advanced.isVisibleTo(self):
            self.controller.request_linear()

    def _refresh_scan_grading(self) -> None:
        """The SCAN section under the histogram follows the photo, its scan check and the Negative tab's settings."""
        quality, summary = self.controller.scan_grading()
        self._stats_panel.set_scan(quality, summary)

    def _on_measurement_changed(self) -> None:
        c = self.controller
        self._negative_tool.set_quality(c.scan_quality())
        self._refresh_scan_grading()
        self._advanced.set_measurement(c.current_measurement(), c.linear_error(), c.linear_busy(), c.state.image_path is not None)

    def _on_scan_transfer_changed(self, key: str) -> None:
        app_settings.save({"scan_transfer": key})
        self.controller.scan_transfer_changed()

    def _on_probe_toggled(self, on: bool) -> None:
        """On: the raw scan replaces the view and the cursor reads the density under it (the same scan the film base is sampled on)."""
        if not on:
            self._end_probe()
            return
        self._end_base_pick()
        self._end_point_dropper()
        raw = self.controller.render_raw_scan()
        if raw is None:
            self._advanced.set_probe_active(False)
            return
        self.controller.request_linear()
        if self._split:
            self.set_split(False)
        self._probe_image = raw
        self._image_view.update_pixels(raw)
        self._coord_label.setText("Probe: move the cursor over the raw scan to read its density.")

    def _end_probe(self) -> None:
        if self._probe_image is None:
            return
        self._probe_image = None
        self._advanced.set_probe_active(False)
        self._advanced.set_probe(None)
        state = self.controller.state
        if state.image_rgb is not None:
            self._image_view.update_pixels(state.pre_crop_rgb if self._showing_pre_crop() else state.image_rgb)

    def _on_clear_pick_toggled(self, on: bool) -> None:
        """Arms the same raw-scan pick as the film base, but the click samples the bare backlight."""
        if not on:
            self._end_base_pick()
            return
        self._end_probe()
        self._end_point_dropper()
        self._arm_raw_pick("clear", "Clear light: click a spot with no film in it (the bare backlight) on the raw scan.")

    def _on_base_pick_toggled(self, on: bool) -> None:
        """Armed: the raw scan - uncropped and uninverted, so the clear film border is on screen - replaces the view, and the next click on
        it measures the film base for the whole roll. Disarmed: the edit comes back."""
        if not on:
            self._end_base_pick()
            return
        self._end_probe()
        self._end_point_dropper()
        self._arm_raw_pick("base", "Film base: click the clear, unexposed film border on the raw scan.")

    def _arm_raw_pick(self, kind: str, message: str) -> None:
        c = self.controller
        self._end_region_draw()
        raw = c.render_raw_scan()
        if raw is None:
            self._negative_tool.set_pick_active(False)
            self._advanced.set_clear_pick_active(False)
            return
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            self._on_crop_mode_toggled(False)
        self._dust_tool.deactivate_tools()
        self._curve_tool.deactivate_eyedropper()
        self._image_view.set_tool(None)
        self.set_split(False)
        self._base_pick_image = raw
        self._pick_kind = kind
        self._image_view.update_pixels(raw)
        self._image_view.set_pick_mode(True, eyedropper_cursor())
        self._coord_label.setText(message)

    def _end_base_pick(self) -> None:
        if self._base_pick_image is None:
            return
        self._base_pick_image = None
        self._image_view.set_pick_mode(False)
        self._negative_tool.set_pick_active(False)
        self._advanced.set_clear_pick_active(False)
        state = self.controller.state
        if state.image_rgb is not None:
            self._image_view.update_pixels(state.pre_crop_rgb if self._showing_pre_crop() else state.image_rgb)

    def _sample_base(self, x: int, y: int) -> tuple[int, int, int]:
        """The median color of a small patch around the click on the raw scan - steadier than one pixel, which is grain and dust."""
        img = self._base_pick_image
        h, w = img.shape[:2]
        r = 6
        patch = img[max(0, y - r):min(h, y + r + 1), max(0, x - r):min(w, x + r + 1)].reshape(-1, 3)
        med = np.median(patch, axis=0)
        return int(round(med[0])), int(round(med[1])), int(round(med[2]))

    def _sync_film_base(self) -> None:
        self._negative_tool.set_film_base(self.controller.state.film_base)

    def _on_point_dropper_toggled(self, kind: str, on: bool) -> None:
        """The Negative tab's white / black point dropper: armed, the next click on the picture sets that point from the spot clicked."""
        if not on:
            self._end_point_dropper()
            return
        self._end_probe()
        self._end_base_pick()
        self._curve_tool.deactivate_eyedropper()
        self._dust_tool.deactivate_tools()
        self._image_view.set_tool(None)
        self._point_dropper = kind
        self._image_view.set_pick_mode(True, eyedropper_cursor())
        self._coord_label.setText(f"{kind.capitalize()} point dropper: click the spot that should be pure {kind}.")

    def _end_point_dropper(self) -> None:
        """Put the dropper away: the click is taken, the button pops up and the cursor is the ordinary one again."""
        if getattr(self, "_point_dropper", None) is None:
            return
        self._point_dropper = None
        self._image_view.set_pick_mode(False)
        self._negative_tool.set_dropper_active(None)

    def _on_pixel_picked(self, x: int, y: int, rgb: tuple[int, int, int]) -> None:
        kind = getattr(self, "_point_dropper", None)
        if kind is not None:
            self._end_point_dropper()  # one click, then the tool deselects itself
            state = self.controller.state
            uncropped = self._showing_pre_crop()
            shown = state.pre_crop_rgb if uncropped else state.image_rgb
            if shown is not None:
                message = self.controller.set_point_from_pixel(kind, x, y, shown.shape[:2], uncropped=uncropped)
                self._negative_tool.set_metering(state.metering)
                self._coord_label.setText(message)
            return
        if self._base_pick_image is not None:
            kind = self._pick_kind
            if kind == "clear":
                self._end_base_pick()
                problems = self.controller.set_linear_reference("clear", (x, y))
                self.controller.notice.emit(problems[0] if problems else "Clear light sampled for this roll")
                return
            base = self._sample_base(x, y)
            self._end_base_pick()
            self.controller.set_film_base(base, pick=(x, y))
            return
        tool = self._dust_tool.active_tool()
        if tool == "line":
            self.controller.trace_scratch_at(x, y)
            return
        if tool == "delete":
            self.controller.delete_manual_repair_at(x, y)
            return
        picker = self._curve_tool.armed_picker()
        if picker is not None:
            self._image_view.set_pick_mode(False)
            self._curve_tool.apply_pick(picker, rgb)   # one click, then the picker puts itself away
            return
        self._curve_tool.set_marker(luminance_of(rgb))

    def _on_curve_picker_toggled(self, kind: str, active: bool) -> None:
        """The tone curve's Black / Grey / White picker: armed, the next click on the picture sets the colour channels' curves from that spot."""
        if active:
            self._mask_editor.stop()
            self._end_point_dropper()
            self._end_base_pick()
            self._dust_tool.deactivate_tools()
            self._image_view.set_tool(None)
        self._image_view.set_pick_mode(active, eyedropper_cursor() if active else None)

    def _on_eyedropper_toggled(self, active: bool) -> None:
        if active:
            self._mask_editor.stop()
            self._end_point_dropper()
            self._end_base_pick()
            self._dust_tool.deactivate_tools()
            self._image_view.set_tool(None)
        self._image_view.set_pick_mode(active, eyedropper_cursor() if active else None)

    def _on_dust_tool_changed(self, tool) -> None:
        iv = self._image_view
        if tool is not None:
            self._mask_editor.stop()
            self._crop_tool.set_straighten_active(False)
            self._leave_corners()
        iv.set_tool(None)
        iv.set_pick_mode(False)
        if tool is None:
            return
        self._curve_tool.deactivate_eyedropper()
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
        if tool == "delete":
            self._dust_tool.show_detections()
        if tool in ("line", "delete"):
            iv.set_pick_mode(True, QCursor(Qt.CursorShape.CrossCursor))
        else:
            mode = {"heal": "heal", "smart": "smart", "scratch": "polyline", "curve": "curve", "manualline": "line2", "clone": "clone"}[tool]
            iv.set_tool(mode, lambda: self._brush_radius(tool))

    def _brush_radius(self, tool: str) -> float:
        """Cursor radius in displayed-image pixels for the active brush tool."""
        from ...features.retouch.logic import SMART_HEAL_SEARCH_SIZE

        size = SMART_HEAL_SEARCH_SIZE if tool == "smart" else self._dust_tool.brush_size()
        return size / 2 * self.controller.brush_scale()

    def _on_stroke_completed(self, points: list) -> None:
        if self._crop_tool.corners_active():
            self._on_corners_finished(points)
            return
        if self._crop_tool.straighten_active():
            if len(points) >= 2:
                self.controller.straighten_by_line(points[0], points[1])
            self._crop_tool.set_straighten_active(False)
            self._image_view.set_tool(None)
            return
        tool = self._dust_tool.active_tool()
        if tool == "manualline" and len(points) >= 2:
            self.controller.add_manual_line(points[0], points[1], self._dust_tool.brush_size(), self._dust_tool.repair_method())
            return
        if tool == "clone":
            if self._dust_tool.clone_source_armed():
                self._dust_tool.set_clone_source_armed(False)
                self.controller.set_clone_source(*points[0])
                return
            strength, feather, match_tone = self._dust_tool.clone_settings()
            self.controller.add_clone_stroke(points, self._dust_tool.brush_size(), strength, feather, match_tone)
            return
        if tool not in ("heal", "scratch", "curve"):
            return
        self.controller.add_heal_stroke(
            points,
            self._dust_tool.brush_size(),
            DEFAULT_MANUAL_SENSITIVITY,
            True,
            self._dust_tool.repair_method(),
            {"heal": "Healed", "scratch": "Healed scratch", "curve": "Healed curved scratch"}[tool],
        )

    def _refresh_ai_dust_panel(self) -> None:
        self._ai_dust_tool.set_info(self.controller.ai_dust_info())

    def _on_film_dust_install(self) -> None:
        """Film Dust's Install button: find the file for this computer, say what is downloaded and from where, and only on a Yes download it."""
        found = self.controller.film_dust_install_lookup()
        if isinstance(found, str):
            QMessageBox.information(self, "Film Dust engine", found)
            return
        ask = QMessageBox.question(
            self, "Install the Film Dust engine",
            f"Film Dust runs on the mini-racer package, an embedded JavaScript engine (ISC licence).\n\nEFAS will download {found.name} ({found.size_mb} MB), version {found.version}, from pypi.org and check it "
            "against the checksum pypi.org lists. It is unpacked into EFAS's own folder (" + engine_install_home() + "); nothing is installed into Python or anywhere else, and nothing else is sent or "
            "downloaded.\n\nContinue?")
        if ask == QMessageBox.StandardButton.Yes:
            self.controller.start_film_dust_install(found)

    def _show_dust_module_values(self, state) -> None:
        """Dust Guard and Film Dust show what the open photo has them set to (off, at their defaults, when it has them off)."""
        guard = dustmods_logic.clean({"dustguard": state.dust_extra.get("dustguard") or {}})["dustguard"]
        self._dust_guard_tool.set_values("dustguard" in state.dust_extra, guard["threshold"], guard["size"], guard["lines"])
        film = dustmods_logic.clean({"filmdust": state.dust_extra.get("filmdust") or {}})["filmdust"]
        self._film_dust_tool.set_values("filmdust" in state.dust_extra, film["polarity"], film["sensitivity"])
        infrared = dustmods_logic.clean({"irdust": state.dust_extra.get("irdust") or {}})["irdust"]
        self._ir_dust_tool.set_values("irdust" in state.dust_extra, infrared["threshold"], infrared["grow"])
        self._refresh_dust_module_panels()

    def _refresh_dust_module_panels(self) -> None:
        self._dust_guard_tool.set_info(self.controller.dust_module_info("dustguard"))
        self._film_dust_tool.set_info(self.controller.dust_module_info("filmdust"))
        self._ir_dust_tool.set_info(self.controller.dust_module_info("irdust"))

    def _refresh_clone_marker(self) -> None:
        """The dashed circle of the clone tool: where it copies from."""
        c = self.controller
        active = self._dust_tool.active_tool() == "clone"
        self._image_view.set_clone_marker(c.clone_source_display() if active else None, c.clone_offset_display() if active else None)
        self._dust_tool.set_clone_hint(c.clone_source_display() is not None)

    def _on_tool_clicked(self, x: float, y: float) -> None:
        if self._dust_tool.active_tool() == "smart":
            self.controller.smart_heal_at(x, y, self._dust_tool.smart_sensitivity())

    def _on_histogram_clip_toggled(self, kind: str) -> None:
        """An arrow beside a clipped share on the histogram: mark (or stop marking) that kind of clipping on the picture."""
        button = self._shadow_clip_btn if kind == "shadows" else self._highlight_clip_btn
        button.setChecked(not button.isChecked())

    def _on_clipping_toggled(self, _checked: bool = False) -> None:
        self._histogram_panel.set_clip_marking(self._shadow_clip_btn.isChecked(), self._highlight_clip_btn.isChecked())
        self.controller.set_clipping(self._shadow_clip_btn.isChecked(), self._highlight_clip_btn.isChecked())

    def _on_peaking_toggled(self, on: bool) -> None:
        self._peaking_action.setChecked(on)
        self._peaking_request += 1
        self._image_view.set_peaking_slider_visible(on, self._peaking_anchor_x)
        if on:
            self._peaking_timer.start(0)
        else:
            self._peaking_timer.stop()
            self._image_view.set_peaking_overlay(None)

    def _bar_icon(self, button: QPushButton, name: str, label: str) -> None:
        """A button under the picture shows a PNG icon (assets/icon, loaded from the file, not drawn) instead of words; the words are its tooltip and its accessible name. It is
        made again when a theme is put in force, since a dark theme wants the light glyph."""
        button.setAccessibleName(label)
        button.setFixedSize(34, 26)
        button.setIconSize(QSize(22, 22))
        button.setIcon(panel_icons.file_icon(name))
        self._bar_buttons = getattr(self, "_bar_buttons", [])
        self._bar_buttons.append((button, name))
        if len(self._bar_buttons) == 1:
            theme_runtime.HOOKS.append(self._refresh_bar_icons)

    def _refresh_bar_icons(self) -> None:
        try:
            for button, name in self._bar_buttons:
                button.setIcon(panel_icons.file_icon(name))
        except RuntimeError:        # the window is gone (a test closed it)
            pass

    def _peaking_anchor_x(self) -> int:
        """Where the slider sits: centred over the Peaking button, in the image view's coordinates."""
        btn = self._peaking_btn
        return self._image_view.mapFromGlobal(btn.mapToGlobal(btn.rect().center())).x()

    def _on_peaking_level(self, level: int) -> None:
        self._session["peaking_level"] = level
        self._apply_peaking()

    def _apply_peaking(self) -> None:
        """Colour the latest level map for the slider's level and put it on the picture."""
        if not self._peaking_btn.isChecked():
            return
        self._image_view.set_peaking_overlay(overlay_from_levels(self._peaking_levels, self._image_view.peaking_slider.level()))

    def _queue_peaking(self, *_args) -> None:
        """The picture on screen changed: analyse it again once the changes stop."""
        if self._peaking_btn.isChecked():
            self._peaking_timer.start()

    def _run_peaking(self) -> None:
        pixels = self.controller.state.image_rgb
        if not self._peaking_btn.isChecked() or pixels is None:
            return
        self._peaking_workers = [w for w in self._peaking_workers if w.isRunning()]
        if self._peaking_workers:
            self._peaking_timer.start()
            return
        self._peaking_request += 1
        worker = PeakingWorker(self._peaking_request, pixels)
        worker.done.connect(self._on_peaking_done)
        self._peaking_workers.append(worker)
        worker.start()

    def _on_peaking_done(self, request: int, levels) -> None:
        if request != self._peaking_request or not self._peaking_btn.isChecked():
            return
        self._peaking_levels = levels
        self._apply_peaking()

    def _on_hq_toggled(self, enabled: bool) -> None:
        self._hq_action.setChecked(enabled)
        if not enabled:
            self._image_view.set_hq_state("off")
        self.controller.set_hq(enabled)

    def toggle_hq(self) -> None:
        if self.controller.state.preview_rgb is not None:
            self._hq_btn.toggle()

    def _on_hq_busy(self, busy: bool) -> None:
        """The full-resolution render started (a loading bar in the corner) or finished (a yellow HQ tag with the resolution on screen)."""
        state = self.controller.state
        if busy and state.hq_enabled:
            self._image_view.set_hq_state("loading")
        elif state.hq_enabled and state.image_rgb is not None:
            h, w = state.image_rgb.shape[:2]
            self._image_view.set_hq_state("ready", f"{w}\u00d7{h}")
        else:
            self._image_view.set_hq_state("off")

    def _on_zoom_changed(self, percent: float) -> None:
        self._zoom_label.setText(f"Zoom: {percent:.0f}%")

    def _show_zoom_presets(self) -> None:
        if self.controller.state.image_rgb is None:
            return
        menu = QMenu(self)
        for pct in _ZOOM_PRESETS:
            action = menu.addAction(f"{pct}%")
            action.triggered.connect(lambda checked=False, p=pct: self._image_view.set_zoom_percent(p))
        menu.exec(self._zoom_label.mapToGlobal(self._zoom_label.rect().bottomLeft()))

    def _on_bin_hovered(self, value: int, reading: dict[str, int]) -> None:
        if "luminance" in reading:
            self._graph_reading_label.setText(f"{self._histogram_panel.value_label(value)}   Luminance: {reading['luminance']} pixels")
        else:
            self._graph_reading_label.setText(
                f"{self._histogram_panel.value_label(value)}   R: {reading['r']}   G: {reading['g']}   B: {reading['b']} pixels"
            )

    def _on_graph_hover_cleared(self) -> None:
        self._graph_reading_label.setText(self._range_summary() or "Hover the graph for a reading.")

    def _range_summary(self) -> str:
        """"Selected 96-160: 23.4% of the picture (123,456 pixels)" - or "" with no selection."""
        sel = self._histogram_panel.selection()
        hist = self.controller.state.luminance_histogram
        if sel is None or not hist:
            return ""
        pixels, share = range_share(hist, *sel)
        return f"Selected {sel[0]}-{sel[1]}: {share * 100:.1f}% of the picture ({pixels:,} pixels)"

    def _on_range_selected(self, low: int, high: int) -> None:
        self._refresh_range(shown_share=True)

    def _on_range_cleared(self) -> None:
        self._image_view.set_range_overlay(None)
        self._on_graph_hover_cleared()

    def _refresh_range(self, shown_share: bool = False) -> None:
        """Put the selected span of the graph on the picture as a green grid, and say how much of the picture it is."""
        sel = self._histogram_panel.selection()
        state = self.controller.state
        if sel is None or state.image_rgb is None:
            self._image_view.set_range_overlay(None)
            return
        self._image_view.set_range_overlay(range_overlay(state.image_rgb, *sel))
        hist = state.luminance_histogram
        if hist:
            pixels, share = range_share(hist, *sel)
            self._histogram_panel.set_share_text(f"{share * 100:.1f}%")
        self._graph_reading_label.setText(self._range_summary() or "Hover the graph for a reading.")

    def _on_histogram_log_toggled(self, on: bool) -> None:
        app_settings.save({"histogram_log": bool(on)})
        self._histogram_panel.set_log(on)
        self._refresh_mini_histogram()

    def _on_wb_panel_toggled(self, open_: bool) -> None:
        """The White Balance panel was shut or opened: with the mini histogram on, the histogram shrinks into its small form under the title, or grows back."""
        if self._morph is None or not self._hist_mini_btn.isChecked():
            return
        self._refresh_mini_histogram()
        if open_:
            self._morph.open(animate=True)
        else:
            self._morph.shut(animate=True)

    def _on_histogram_mini_toggled(self, on: bool) -> None:
        app_settings.save({"histogram_mini": bool(on)})
        if self._morph is None:
            return
        self._refresh_mini_histogram()
        if on and not self._wb_panel.is_open():
            self._morph.shut(animate=True)
        elif not on:
            self._morph.open(animate=True)

    def _refresh_mini_histogram(self) -> None:
        """Give the small histogram the picture's histogram, in the big one's mode (Color / Exposure) and Log setting."""
        state = self.controller.state
        mini = self._mini_histogram
        if state.histogram:
            mini.set_mode("exposure" if self._exposure_btn.isChecked() else "color")
            mini.set_log(self._hist_log_btn.isChecked())
            mini.set_data(state.histogram, state.luminance_histogram)
            self._morph.data_arrived()

    def _on_histogram_style(self, style: str, save: bool = True) -> None:
        if style not in HISTOGRAM_STYLES:
            style = "chunky"
        if save:
            app_settings.save({"histogram_style": style})
        self._histogram_panel.set_style(style)
        self._hist_style_btn.setText(HISTOGRAM_STYLES[style])
        for key, action in self._hist_style_actions.items():
            action.setChecked(key == style)

    def _open_pick_better(self) -> None:
        """Negative > Conversion > Pick Better...: the window that tunes the open photo's print by choosing the better of two."""
        if getattr(self, "_pick_better", None) is None:
            self._pick_better = PickBetterDialog(self.controller, self)
        self._pick_better.show()
        self._pick_better.raise_()
        self._pick_better.begin()

    def _on_histogram_curve_toggled(self, on: bool) -> None:
        app_settings.save({"histogram_curve": bool(on)})
        self._histogram_panel.set_curve_view(on)
        self._image_view.set_range_overlay(None)
        self._graph_reading_label.setText("Hover the graph for a reading.")

    def _on_histogram_split_toggled(self, on: bool) -> None:
        app_settings.save({"histogram_split": bool(on)})
        self._histogram_panel.set_split(on)

    def _sync_histogram_for_film(self, *_args) -> None:
        """A black-and-white negative has no colour channels: the Color graph (and Split) are greyed out and the graph shows brightness; it goes back to Color when a colour film is opened."""
        bw = self.controller.is_black_and_white()
        self._color_btn.setEnabled(not bw)
        self._color_btn.setToolTip("A black-and-white negative has no colour channels to show" if bw else "")
        if bw and self._color_btn.isChecked():
            self._mode_before_bw = "color"
            self._exposure_btn.setChecked(True)
            self._on_mode_button_clicked(self._exposure_btn)
        elif not bw and self._mode_before_bw == "color" and not self._color_btn.isChecked():
            self._color_btn.setChecked(True)
            self._on_mode_button_clicked(self._color_btn)
        if not bw:
            self._mode_before_bw = None
        self._hist_split_btn.setEnabled(self._color_btn.isChecked() and not bw)

    def _on_mode_button_clicked(self, button: QPushButton) -> None:
        mode = "exposure" if button is self._exposure_btn else "color"
        self._histogram_panel.set_mode(mode)
        self._refresh_mini_histogram()
        self._hist_split_btn.setEnabled(mode == "color" and not self.controller.is_black_and_white())
        if mode != "exposure":
            self._image_view.set_range_overlay(None)
        self._clip_row.setVisible(mode == "exposure")
        if mode != "exposure":
            self._shadow_clip_btn.setChecked(False)
            self._highlight_clip_btn.setChecked(False)
        self._on_graph_hover_cleared()

    def _tool_tab_panels(self) -> dict:
        """The tool tabs' slide-out panels by the id the rail knows them by."""
        return {
            "scan": self._scan_panel,
            "exposure": self._wb_tools_panel,
            "negative": self._negative_panel,
            "correction": self._correction_panel,
            "color": self._color_panel,
            "detail": self._detail_panel,
            "watermark": self._watermark_panel,
            "metadata": self._metadata_panel,
            "plugins": self._plugins_panel,
        }

    def _open_tab_holding(self, widget) -> None:
        """Open the tool tab that has `widget` in it, if it is closed, so the person can see it. (Find and the Classroom's Show me go to modules in tabs that are not open; without this they
        would scroll the sidebar to a panel with no width, and the rail and modules would be out of view.)"""
        self._sidebar_scroll.verticalScrollBar().setValue(0)
        for tab_id, panel in self._tool_tab_panels().items():
            if panel.isAncestorOf(widget):
                if tab_id == "scan" and not self.scan_tab_enabled():
                    return
                if not panel._is_open:
                    self._tool_rail.set_tab_checked(tab_id, True)
                    self._on_tool_tab_toggled(tab_id, True)
                return

    def scan_tab_enabled(self) -> bool:
        return bool(app_settings.get("scan_tab"))

    def _apply_tab_settings(self) -> None:
        """Settings > General: the Scan tab shown or put away, and whether the rail widens on hover to show the tabs' names or stays icons only."""
        self._tool_rail.set_expand_on_hover(bool(app_settings.get("tabs_expand_on_hover")))
        show = self.scan_tab_enabled()
        if not show and self._scan_panel._is_open:
            self._tool_rail.set_tab_checked("scan", False)
            self._on_tool_tab_toggled("scan", False)
        self._tool_rail.set_tab_visible("scan", show)
        self._scan_panel.setVisible(show)         # (with the modules stacked in one column there is no rail: the whole tab goes)

    def go_to_tool_tab(self, tab_id: str) -> None:
        """Ctrl+1 ... Ctrl+9: open that tool tab (Enabled modules, Convert, Frame & Clean, Tone, Color, Detail, Finish, Roll Card, Plugins), closing the one that was open. Nothing in the
        Workbench, which has no tool tabs, and nothing for the Plugins tab while it is hidden."""
        if self.lighttable_active() or tab_id not in self._tab_actions:
            return
        if tab_id not in ("active", "quick") and tab_id not in self._tool_tab_panels():
            return
        if tab_id == "scan" and not self.scan_tab_enabled():
            return
        layout = getattr(self, "_theme_layout", None)
        if layout is not None and layout.stacked:       # (every tab is open, in one column, with no rail: the key takes the column to that tab)
            panel = self._tool_tab_panels().get(tab_id)
            if panel is not None and not panel.isHidden():
                self._sidebar_scroll.ensureWidgetVisible(panel, 0, 0)
            return
        if tab_id == "plugins" and not self._tool_rail.tab_visible("plugins"):
            return
        self._tool_rail.set_tab_checked(tab_id, True)
        self._on_tool_tab_toggled(tab_id, True)

    def _toggle_active_tab(self, checked: bool) -> None:
        """The Enabled modules tab (the power button): every module that is on and doing something to this photo, gathered into one list - as darktable's active modules - whichever tab it lives in."""
        panels = self._tool_tab_panels()
        self._module_search.dismiss()
        self._close_quick_tab()
        if not checked:
            self._active_tab_open = False
            self._tool_rail.set_tab_checked("active", False)
            return
        self._active_tab_open = True
        for other_id, other_panel in panels.items():
            other_panel.set_open(False)
            self._tool_rail.set_tab_checked(other_id, False)
        self._open_tab = ""
        self._module_search.show_modules(self._module_is_listed)
        self._tool_rail.set_tab_checked("active", True)

    # ------------------------------------------------------------ the Favorites tab (quick_tab.py)
    def _quick_key_of(self, panel):
        """A module's key for the Favorites list: the controller's own for EFAS's modules, the one the plugin host gave a plugin's (copies of a module are made per photo and are not kept)."""
        return self._quick_key_map.get(id(panel)) or getattr(panel, "quick_key", None)

    def _quick_sync(self) -> None:
        copies = getattr(self, "_instance_panels", {})
        self._quick_key_map = {id(p): k for k, p in self._all_module_panels().items() if k not in copies}
        self._quick.sync()

    def _close_quick_tab(self) -> None:
        """The Favorites list is not what is shown any more: its star arrows go, and its rail button pops up."""
        if self._quick_tab_open:
            self._quick_tab_open = False
            self._tool_rail.set_tab_checked("quick", False)
        self._quick.close_tab()

    def _toggle_quick_tab(self, checked: bool) -> None:
        """The Favorites tab (the star): the modules the person has starred, gathered into one list in their own order, whichever tab each lives in."""
        panels = self._tool_tab_panels()
        self._module_search.dismiss()
        if not checked:
            self._close_quick_tab()
            return
        self._active_tab_open = False
        self._tool_rail.set_tab_checked("active", False)
        self._quick_tab_open = True
        for other_id, other_panel in panels.items():
            other_panel.set_open(False)
            self._tool_rail.set_tab_checked(other_id, False)
        self._open_tab = ""
        self._quick.open_tab()
        self._tool_rail.set_tab_checked("quick", True)

    def _plugin_module_leaving(self, panel) -> None:
        """A plugin's module is about to be taken away (the plugin was switched off): if modules are gathered in a list (Favorites, Enabled, a search), they go home first."""
        if self._module_search.active():
            self._module_search.dismiss()
            self._active_tab_open = False
            self._close_quick_tab()

    def _on_search_text_for_tabs(self, _text: str) -> None:
        """Typing in the search box: the Enabled and Favorites lists are not what is shown."""
        self._active_tab_open = False
        self._close_quick_tab()

    def _wire_module_marks(self) -> None:
        """The red star beside a module whose settings are not its defaults, and the Enabled list kept the same as the stars: a module put back to its defaults leaves it at once."""
        c = self.controller
        self._marks_timer = QTimer(self)
        self._marks_timer.setSingleShot(True)
        self._marks_timer.setInterval(60)      # (a slider sends a change at every tick: look once it has paused)
        self._marks_timer.timeout.connect(self._refresh_module_marks)
        for signal in (c.module_presets_changed, c.modules_enabled_changed, c.history_changed, c.image_adjusted, c.image_preview_changed, c.reverted, c.file_changed, c.instances_changed,
                       c.flatfield_changed, c.ai_dust_status, c.dust_modules_status, c.lens_changed):
            signal.connect(lambda *_a: self._marks_timer.start())

    def _all_module_panels(self) -> dict:
        """Every module panel by its key: those with Reset and Presets, the ones with a power light, the copies, and the three (Crop & Rotate, AI Dust Detection, Flat Field) that have neither."""
        plain = {"crop": self._crop_tool, "aidust": self._ai_dust_tool, "dustguard": self._dust_guard_tool, "filmdust": self._film_dust_tool, "irdust": self._ir_dust_tool, "flatfield": self._flatfield_tool}
        return {**self._module_menus._panels, **getattr(self, "_extra_panels", {}), **plain, **getattr(self, "_instance_panels", {})}

    def _refresh_module_marks(self) -> None:
        c = self.controller
        panels = self._all_module_panels()
        active = {}
        for key, panel in panels.items():
            active[id(panel)] = on = c.module_is_active(key)
            panel.set_changed(on)
        if not self._active_tab_open or self._module_search_edit.text():
            return
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:      # a slider is under the hand: the list changes once it lets go
            self._marks_timer.start()
            return
        if {id(m[0]) for m in self._module_search._moved} != {i for i, on in active.items() if on}:
            self._module_search.show_modules(lambda panel: active.get(id(panel), False))

    def _module_is_listed(self, panel) -> bool:
        keys = getattr(self, "_panel_keys", None)
        if keys is None:
            keys = self._panel_keys = {id(p): k for k, p in self._all_module_panels().items()}
        key = keys.get(id(panel))
        return key is not None and self.controller.module_is_active(key)

    def _on_tool_tab_toggled(self, tab_id: str, checked: bool) -> None:
        if tab_id == "active":
            self._toggle_active_tab(checked)
            return
        if tab_id == "quick":
            self._toggle_quick_tab(checked)
            return
        if self._active_tab_open:
            self._active_tab_open = False
            self._tool_rail.set_tab_checked("active", False)
        self._close_quick_tab()
        panels = self._tool_tab_panels()
        if tab_id not in panels:
            return
        if self._module_search.active() or self._search_panel._is_open or self._module_search_edit.text():
            self._module_search.dismiss()   # a tab was chosen: the modules the search gathered go back to their own tabs before anything else moves
        was_open = [other for other, p in panels.items() if p._is_open and (other != tab_id or not checked)]
        panels[tab_id].set_open(checked)
        self._open_tab = tab_id if checked else (self._open_tab if self._open_tab != tab_id else "")
        if app_settings.get("collapse_on_tab_change"):
            for left in was_open:
                self._close_modules_when_hidden(panels[left])
        self._end_masking_in([panels[o] for o in was_open] + ([] if checked else [panels[tab_id]]))
        if checked:
            for other_id, other_panel in panels.items():
                if other_id != tab_id:
                    other_panel.set_open(False)
                    self._tool_rail.set_tab_checked(other_id, False)

    # ------------------------------------------------------------ copies of a module (darktable's multiple instances)
    def _wire_instances(self) -> None:
        c = self.controller
        self._instance_panels: dict[str, InstancePanel] = {}
        for key in inst_logic.COPYABLE:
            panel = self._retouch_tool if key == "retouch" else self._module_menus._panels.get(key)
            if panel is None:
                continue
            button = panel.enable_instance_button("Multiple instances: make another copy of this module (new, with its defaults, or a duplicate of what it is set to now)")
            button.clicked.connect(lambda _c=False, k=key, b=button: self._instance_menu(k, 0, b))
        for signal in (c.instances_changed, c.file_changed, c.reverted, c.history_changed):
            signal.connect(self._rebuild_instances)

    def _instance_menu(self, key: str, instance_id: int, button) -> None:
        from PyQt6.QtWidgets import QMenu
        c = self.controller
        menu = QMenu(button)
        if not instance_id:
            menu.addAction("New instance", lambda: self._new_instance(key, None))
            menu.addAction("Duplicate instance", lambda: self._new_instance(key, 0))
        else:
            menu.addAction("Rename...", lambda: self._rename_instance(key, instance_id))
            menu.addAction("Duplicate instance", lambda: self._new_instance(key, instance_id))
            menu.addSeparator()
            menu.addAction("Delete", lambda: c.remove_instance(key, instance_id))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def _new_instance(self, key: str, copy_of) -> None:
        self._module_search.dismiss()     # (the modules go home first: the new panel is put next to its module)
        self._new_instance_open = True
        new_id = self.controller.add_instance(key, copy_of)
        self._new_instance_open = False
        panel = self._instance_panels.get(inst_logic.instance_key(key, new_id)) if new_id else None
        if panel is not None and not panel._expanded:
            panel.set_expanded(True)

    def _rename_instance(self, key: str, instance_id: int) -> None:
        from PyQt6.QtWidgets import QInputDialog
        item = inst_logic.get(self.controller.state.instances, key, instance_id)
        if item is None:
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name for this copy:", text=item["name"])
        if ok:
            self.controller.rename_instance(key, instance_id, name)

    def _rebuild_instances(self, *_args) -> None:
        """Make the copies' panels match the photo's: new ones are put right after their module (in whichever tab it is), gone ones are taken away, the rest show their settings and name."""
        c = self.controller
        wanted = {inst_logic.instance_key(key, item["id"]): (key, item) for key, items in c.state.instances.items() for item in items}
        for ikey in [k for k in self._instance_panels if k not in wanted]:
            panel = self._instance_panels.pop(ikey)
            self._blend_boxes.pop(ikey, None)
            if self._mask_editor._module == ikey:
                self._mask_editor.stop()
            base_key, number = inst_logic.split_key(ikey)
            if base_key == "retouch":
                self._retouch_panels.pop(number, None)
                if self._mask_editor._retouch and self._mask_editor.retouch_instance == number:
                    self._mask_editor.stop()
            panel.setParent(None)
            panel.deleteLater()
        for key in inst_logic.COPYABLE:
            base = self._retouch_tool if key == "retouch" else self._module_menus._panels.get(key)
            if base is None or base.parentWidget() is None or base.parentWidget().layout() is None:
                continue
            layout = base.parentWidget().layout()
            for item in c.state.instances.get(key, ()):
                ikey = inst_logic.instance_key(key, item["id"])
                title = inst_logic.title(c.state.instances, key, item["id"])
                panel = self._instance_panels.get(ikey)
                if panel is None:
                    if key == "retouch":
                        panel = RetouchPanel()
                        panel.set_display_title(title)
                        if getattr(self, "_new_instance_open", False):
                            panel.set_expanded(True)
                        self._retouch_panels[item["id"]] = panel
                        self._wire_retouch_panel(panel, item["id"])
                        panel.set_settings(c.retouch_settings(item["id"]))
                    else:
                        panel = InstancePanel(key, item["id"], title, item["values"], expanded=getattr(self, "_new_instance_open", False))
                        self._add_blend_box(ikey, panel)
                        panel.enable_reset_button("Put this copy's settings back to their defaults").clicked.connect(lambda _c=False, k=key, i=item["id"]: c.reset_instance(k, i))
                        panel.values_changed.connect(lambda changes, preview, k=key, i=item["id"]: c.set_instance_values(k, i, changes, preview))
                    self._instance_panels[ikey] = panel
                    panel.enable_power_switch()
                    panel.power_toggled.connect(lambda on, k=key, i=item["id"]: c.set_instance_enabled(k, i, on))
                    button = panel.enable_instance_button("This copy: rename, duplicate, delete")
                    button.clicked.connect(lambda _c=False, k=key, i=item["id"], b=button: self._instance_menu(k, i, b))
                    layout.insertWidget(layout.indexOf(base) + 1 + [x["id"] for x in c.state.instances[key]].index(item["id"]), panel)
                else:
                    panel.set_display_title(title)
                    if key != "retouch":
                        panel.set_values(item["values"])
                panel.set_power(item["on"])
        self._panel_keys = None
        self._refresh_blend_boxes()

    def _on_tone_eq_wand(self, key: str) -> None:
        """The wand beside the Tone Equalizer's mask exposure or contrast compensation: read it from the histogram of the open photo's mask (darktable's auto-adjust)."""
        c = self.controller
        if c.state.preview_rgb is None:
            self._tone_eq_tool.set_note("Open a photo first.")
            return
        value = c.auto_tone_eq(key)
        if value is None:
            return
        self._tone_eq_tool.set_row(key, max(-16.0, min(16.0, value)))
        self._tone_eq_tool.set_note("Set from the histogram of the mask: " + ("the average exposure is centred on -4 EV." if key == "teq_exposure_boost" else "90% of the mask is spread over -7 to -1 EV."))

    def _wire_extra_power(self) -> None:
        """The on/off light in the header of Dust & Scratches, Retouch and Error marking (the modules that are not in the presets): off, the picture is made without them and what they have in hand is put away."""
        c = self.controller
        self._extra_panels = {"dust": self._dust_tool, "retouch": self._retouch_tool, "errormarks": self._error_marks_panel}
        for key, panel in self._extra_panels.items():
            panel.enable_power_switch()
            panel.power_toggled.connect(lambda on, k=key: c.set_module_enabled(k, on))
        for signal in (c.modules_enabled_changed, c.file_changed, c.reverted, c.history_changed):
            signal.connect(self._refresh_extra_power)
        self._refresh_extra_power()

    def _refresh_extra_power(self, *_args) -> None:
        c = self.controller
        for key, panel in self._extra_panels.items():
            panel.set_power(c.module_enabled(key))
        if not c.module_enabled("dust"):
            self._put_down_dust_tools()
        if not c.module_enabled("retouch"):
            self._on_retouch_toggled(False)
        if not c.module_enabled("errormarks"):
            self._put_down_error_tool()
        self._image_view.set_error_marks(c.error_mark_shapes())

    def _put_down_dust_tools(self) -> None:
        """Dust & Scratches was closed (or its tab was): the repair tool in hand and Show Detections are put away, as a darktable module's are when it loses focus."""
        d = self._dust_tool
        if d.active_tool() is not None:
            d.deactivate_tools()
            self._image_view.set_tool(None)
            self._image_view.set_pick_mode(False)
        if d.detections_shown():
            d.hide_detections()

    def _put_down_error_tool(self) -> None:
        """Error marking was closed (or its tab was): the kind being marked is put away."""
        if self._error_tool_kind:
            self._on_error_kind_chosen("")
            self._error_marks_panel.set_active_kind("")

    def _end_masking_in(self, closing: list) -> None:
        """Tabs are closing: whatever is being drawn, edited or shown on the picture for a module in them stops (darktable does the same when a module loses focus): a shape being placed is let
        go, shapes are no longer shown for editing, a mask shown for a module goes away, and Retouch's views of the picture (a wavelet scale, its masks, "without Retouch") are put back."""
        if not closing:
            return
        held = lambda widget: any(p.isAncestorOf(widget) for p in closing)
        ed = self._mask_editor
        if (ed._module and held(self._blend_boxes[ed._module])) or (ed._retouch and held(self._retouch_panels.get(ed.retouch_instance, self._retouch_tool))):
            ed.stop()
        if ed._show_key and held(self._blend_boxes[ed._show_key]):
            ed.show_module(ed._show_key, False)
        for number, panel in self._retouch_panels.items():
            if held(panel):
                self._on_retouch_toggled(False, number)
        if held(self._dust_tool):
            self._put_down_dust_tools()
        if held(self._error_marks_panel):
            self._put_down_error_tool()

    def _show_search_results(self, on: bool, reopen: bool = True) -> None:
        """Open (or close) the list of modules the search box found. Opening it closes the tab that was showing (remembered); closing it brings that tab back when `reopen`."""
        panels = self._tool_tab_panels()
        if on:
            if not self._search_panel._is_open:
                self._tab_before_search = self._open_tab
                for tab_id, panel in panels.items():
                    panel.set_open(False)
                    self._tool_rail.set_tab_checked(tab_id, False)
                self._open_tab = ""
                self._tool_rail.set_tab_checked("active", self._active_tab_open)
                self._tool_rail.set_tab_checked("quick", self._quick_tab_open)
                self._search_panel.set_open(True)
            return
        if self._search_panel._is_open:
            self._search_panel.set_open(False)
            back, self._tab_before_search = self._tab_before_search, ""
            layout = getattr(self, "_theme_layout", None)
            if layout is not None and layout.stacked:       # (no rail: every tab opens again)
                for panel in panels.values():
                    panel.set_open(True)
                return
            if reopen and back in self._tool_rail._buttons:
                self._tool_rail._buttons[back].click()

    def focus_module_search(self) -> None:
        """Edit > Search Modules: the cursor goes to the search box above the modules."""
        self._module_search_edit.setFocus()
        self._module_search_edit.selectAll()

    def _close_modules_when_hidden(self, tab_panel) -> None:
        """Settings > General "Close a tab's modules when I switch tabs": once the tab has slid shut, every module in it is folded up, so it is closed
        when you come back (unless you came back at once)."""
        def fold() -> None:
            if not tab_panel._is_open:
                for module in tab_panel.findChildren(CollapsiblePanel):
                    module.collapse_now()

        QTimer.singleShot(240, fold)

    def _on_negative_detect_requested(self) -> None:
        mode = self.controller.detect_negative_mode()
        if mode is not None:
            self._negative_tool.show_detection(mode)

    def _on_metering_reset(self) -> None:
        self.controller.reset_metering()
        self._negative_tool.set_metering(self.controller.state.metering)

    def _on_region_draw_toggled(self, on: bool) -> None:
        """Armed: the whole uncropped frame is shown with a rectangle to drag out, and what is drawn becomes the area the negative is
        metered on (it borrows the crop overlay, but the crop itself is left alone). Disarmed: the edit comes back."""
        state = self.controller.state
        if not on:
            self._end_region_draw()
            return
        if state.preview_rgb is None:
            self._negative_tool.set_region_draw_active(False)
            return
        self._end_base_pick()
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            self._image_view.exit_crop_mode(state.image_rgb)
        self._dust_tool.deactivate_tools()
        self._image_view.set_tool(None)
        self.set_split(False)
        self._region_drawing = True
        pre_crop = state.pre_crop_rgb if state.pre_crop_rgb is not None else state.image_rgb
        self._image_view.enter_crop_mode(pre_crop, state.metering.rect, QCursor(Qt.CursorShape.CrossCursor))
        self._coord_label.setText("Metering: drag a rectangle over a clean, typical part of the film, then switch Draw Region off.")

    def _showing_pre_crop(self) -> bool:
        """The view is deliberately showing the whole uncropped frame: crop mode, or the metering region being drawn."""
        return self._crop_tool.is_crop_active() or self._region_drawing

    def _end_region_draw(self) -> None:
        if not self._region_drawing:
            return
        self._region_drawing = False
        self._negative_tool.set_region_draw_active(False)
        self._image_view.exit_crop_mode(self.controller.state.image_rgb)

    def _on_corners_tool_toggled(self, enabled: bool) -> None:
        """Crop & Rotate > Four-Corner Straighten: show the picture before the crop and take four clicks on it."""
        iv = self._image_view
        state = self.controller.state
        if not enabled:
            iv.set_tool(None)
            if state.image_rgb is not None:
                iv.update_pixels(state.image_rgb)
            return
        if state.image_rgb is None:
            self._crop_tool.set_corners_active(False)
            self._coord_label.setText("Open a photo first.")
            return
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            self._on_crop_mode_toggled(False)
        self.set_split(False)
        self.close_proof()
        self._crop_tool.set_straighten_active(False)
        self._end_region_draw()
        self._dust_tool.deactivate_tools()
        self._curve_tool.deactivate_eyedropper()
        iv.set_pick_mode(False)
        iv.set_tool(None)
        iv.update_pixels(state.pre_crop_rgb if state.pre_crop_rgb is not None else state.image_rgb)
        iv.set_tool("corners", None)
        self._coord_label.setText("Click the four corners of the photo, in any order (Esc starts again).")

    def _leave_corners(self) -> None:
        """Another tool took over from Four-Corner Straighten: put the edited picture back on screen."""
        if self._crop_tool.corners_active():
            self._crop_tool.set_corners_active(False)
            if self.controller.state.image_rgb is not None:
                self._image_view.update_pixels(self.controller.state.image_rgb)

    def _on_corners_finished(self, points: list) -> None:
        self._crop_tool.set_corners_active(False)
        self._image_view.set_tool(None)
        state = self.controller.state
        shown = state.pre_crop_rgb if state.pre_crop_rgb is not None else state.image_rgb
        if len(points) == 4 and shown is not None:
            height, width = shown.shape[:2]
            self.controller.straighten_from_corners([(x / width, y / height) for x, y in points])
        if state.image_rgb is not None:
            self._image_view.update_pixels(state.image_rgb)

    def _on_straighten_tool_toggled(self, enabled: bool) -> None:
        iv = self._image_view
        if not enabled:
            iv.set_tool(None)
            return
        self._leave_corners()
        if self._crop_tool.is_crop_active():
            self._crop_tool.set_crop_mode(False)
            self._on_crop_mode_toggled(False)
        self._end_region_draw()
        self._dust_tool.deactivate_tools()
        self._curve_tool.deactivate_eyedropper()
        iv.set_pick_mode(False)
        iv.set_tool("straighten", None)

    def _on_crop_mode_toggled(self, enabled: bool) -> None:
        state = self.controller.state
        if enabled:
            self.set_split(False)
            self.close_proof()
            self._crop_tool.set_straighten_active(False)
            self._crop_tool.set_corners_active(False)
            self._end_region_draw()
            self._dust_tool.deactivate_tools()
            self._image_view.set_tool(None)
            pre_crop = state.pre_crop_rgb if state.pre_crop_rgb is not None else state.image_rgb
            self._image_view.enter_crop_mode(pre_crop, state.crop_rect, QCursor(Qt.CursorShape.CrossCursor))
        else:
            self._image_view.exit_crop_mode(state.image_rgb)

    def _on_crop_requested(self, x1: int, y1: int, x2: int, y2: int) -> None:
        if self._region_drawing:
            self.controller.set_metering_rect((x1, y1, x2, y2))
            return
        self.controller.set_crop_rect((x1, y1, x2, y2))

    def _on_crop_cleared(self) -> None:
        self.controller.set_crop_rect(None)
        self._image_view.clear_crop_selection()

    def _on_reset_geometry(self) -> None:
        if self.controller.reset_geometry():
            self._image_view.clear_crop_selection()

    def toggle_panels(self) -> None:
        """Tab key - hide the left panels, the right sidebar and the filmstrip
        for a clean view of the image, or bring them all back at the widths
        they had (Photoshop/Lightroom convention for hiding panels)."""
        left, center, right = self._splitter.sizes()
        if left > 0 or right > 0:
            if left > 0:
                self._left_last_width = left
            if right > 0:
                self._sidebar_last_width = right
            self._splitter.setSizes([0, center + left + right, 0])
            self._panels_hidden = True
        else:
            want_left = self._left_last_width or _LEFT_WIDTH
            want_right = self._sidebar_last_width or _SIDEBAR_WIDTH
            self._splitter.setSizes([want_left, max(center - want_left - want_right, 0), want_right])
            self._panels_hidden = False
        self._filmstrip.set_panels_hidden(self._panels_hidden)

    def _ask_export_unedited(self, unedited: int, total: int) -> str:
        """Before exporting photos that were never edited: 'all', 'edited' (only the ones with saved edits) or 'cancel'."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Export")
        box.setText(f"{unedited} of the {total} photos have no saved edits.")
        box.setInformativeText("They would be exported as EFAS first shows them (inverted automatically, no crop or other edits). If that is not what you want, export only the "
                               "photos you have edited, or cancel and edit them first.")
        everything = box.addButton(f"Export All {total}", QMessageBox.ButtonRole.AcceptRole)
        only = box.addButton("Only Edited Photos", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        return "all" if clicked is everything else "edited" if clicked is only else "cancel"

    def _confirm_unedited_export(self, paths: list[str]) -> list[str]:
        """Warn when some of the photos about to be exported were never edited; returns the photos to export (empty = cancelled)."""
        touched = edit_store.touched_paths(self.controller._db, paths, DEFAULT_POINTS)
        unedited = [p for p in paths if p not in touched]
        if not unedited:
            return paths
        choice = self._ask_export_unedited(len(unedited), len(paths))
        if choice == "all":
            return paths
        if choice == "edited":
            return [p for p in paths if p in touched]
        return []

    def _on_export_requested(self, scope: str, jobs: list) -> None:
        self._metadata_tab.flush()
        panel = self._export_panel
        shared = jobs[0][1]
        if shared.dest_mode == "folder" and not shared.folder:
            panel.show_message("Choose an export folder first.")
            return
        state = self.controller.state
        if scope == "current":
            if state.image_path is None:
                panel.show_message("Open an image first.")
                return
            self.controller._save_edit_state()
            paths = [state.image_path]
        elif scope == "paths":
            paths = list(self._export_paths_override)
            if state.image_path in paths:
                self.controller._save_edit_state()
        else:
            paths = self._filmstrip.paths()
            if not paths and state.image_path is not None:
                paths = list_images_in_folder(os.path.dirname(state.image_path))
            if not paths:
                panel.show_message("Load a folder into the filmstrip first (click a folder in the Library).")
                return
            if state.image_path is not None:
                self.controller._save_edit_state()
            flags = edit_store.get_flags(self.controller._db, paths)
            if scope == "keepers":
                paths = [p for p in paths if flags.get(p) == edit_store.FLAG_KEEPER]
                if not paths:
                    panel.show_message("No keepers in this folder yet - press K on an open photo to mark one.")
                    return
            elif scope == "not_rejected":
                paths = [p for p in paths if flags.get(p) != edit_store.FLAG_REJECTED]
                if not paths:
                    panel.show_message("Every photo in this folder is marked rejected.")
                    return
            elif scope == "edited":
                edited = edit_store.edited_paths(self.controller._db, paths)
                paths = [p for p in paths if p in edited]
                if not paths:
                    panel.show_message("None of the photos in this folder have saved edits yet.")
                    return
        if scope != "current" and scope != "edited":
            paths = self._confirm_unedited_export(paths)
            if not paths:
                panel.show_message("Export cancelled.")
                return
        worker = ExportWorker(paths, jobs, self.controller.db_path)
        worker.progress.connect(panel.set_progress)
        steps_per_photo = 1 + len(jobs)
        worker.progress.connect(
            lambda done, total, _name, n=len(paths), k=steps_per_photo: self._image_view.set_export_progress(min(n, done // k), n, done / max(1, total))
        )
        self._image_view.set_export_progress(0, len(paths), 0.0)
        worker.progress.connect(
            lambda done, total, _name, n=len(paths), k=steps_per_photo: self._lighttable.set_index_status(f"Exporting {min(n, done // k)} of {n}", done, total)
        )
        worker.finished_all.connect(self._on_export_finished)
        self._export_worker = worker
        panel.set_busy(True)
        worker.start()

    def quick_export(self) -> None:
        """Ctrl+E: export the open image right now with the settings in the
        Export panel (its highlighted preset) - no scope menu, no batch."""
        if self._export_worker is not None:
            self._coord_label.setText("An export is already running.")
            return
        if self.controller.state.image_path is None:
            self._coord_label.setText("Quick export: open an image first.")
            return
        self._quick_export = True
        self._on_export_requested("current", self._export_panel.current_job())
        if self._export_worker is None:
            self._quick_export = False
            self._coord_label.setText("Quick export: " + self._export_panel._status.text())
        else:
            self._coord_label.setText("Quick export started...")

    def _on_export_cancel(self) -> None:
        if self._export_worker is not None:
            self._export_worker.cancel()
            self._export_panel.show_message("Cancelling after the current photo...")

    def _on_export_finished(self, summary: dict) -> None:
        panel = self._export_panel
        panel.set_busy(False)
        self._image_view.end_export_progress()
        self._lighttable.set_index_status("Export finished")
        done, skipped, failed = summary["done"], summary["skipped"], summary["failed"]
        parts = [f"Wrote {len(done)} file{'s' if len(done) != 1 else ''}"]
        if skipped:
            parts.append(f"{len(skipped)} skipped (file exists)")
        if failed:
            first_path, message = failed[0]
            parts.append(f"{len(failed)} failed - {os.path.basename(first_path)}: {message}")
        notes = summary.get("notes", [])
        if notes:
            parts.append(f"{len(notes)} photo{'s' if len(notes) != 1 else ''} saved as 8-bit although 16-bit was asked for (8-bit-only edits such as sharpening, saturation or a border are on)")
        if summary["cancelled"]:
            parts.append("cancelled")
        folder = os.path.dirname(done[0]) if done else None
        panel.show_message(". ".join(parts) + ".", folder)
        self._export_worker = None
        if self._quick_export:
            self._quick_export = False
            self._coord_label.setText("Quick export: " + (f"saved {os.path.basename(done[0])}" if done else ". ".join(parts)))

    def closeEvent(self, event) -> None:
        tether = getattr(self, "_tether", None)
        if tether is not None:
            try:
                tether.close()   # gives the camera back (its own screen, its session) before the program ends
            except RuntimeError:  # already closed with its own X: Qt has deleted it
                pass
        self._live.set_folders([])
        self._scan.shutdown()
        self._shutdown_plugins()
        self._measure_timer.stop()
        self.controller.wait_linear_workers()
        if self._update_worker is not None:
            self._update_worker.wait(8000)
        if self._index_worker is not None:
            self._index_worker.cancel()
            self._index_worker.wait(5000)
        self._lighttable.shutdown()
        self._slideshow.shutdown()
        self._maps.shutdown()
        self._peaking_timer.stop()
        for worker in self._peaking_workers:
            worker.wait(5000)
        self._metadata_tab.flush()
        self._save_session_layout()
        if self._sheet_worker is not None:
            self._sheet_worker.cancel()
            self._sheet_worker.wait(10000)
        if self._export_worker is not None:
            self._export_worker.cancel()
            self._export_worker.wait(10000)
        super().closeEvent(event)
