import math

import numpy as np
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush, QColor, QCursor, QImage, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QWheelEvent,
)
from PyQt6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from ...theme.tokens import THEME
from ...features.errormarks import logic as error_marks
from ...features.geometry.guides import CropGuide, guide_shapes
from ...features.loupe import logic as loupe
from ...features.retouch.curve import smooth_path
from .bevel_widgets import BevelPanel
from .loading_overlay import ExportIndicator, HqIndicator
from .navigator import ImageNavigator, partly_hidden, visible_part
from .peaking_slider import PeakingSlider

_PLACEHOLDER_TEXT = "No image open.\nUse File → Open Image... to get started."
_NO_MAX = 16777215
_MIN_ZOOM = 0.05
_MIDDLE_CLICK_SLOP = 4      # pixels a middle-button press may move and still be a click
_MAX_ZOOM = 8.0
_ZOOM_STEP = 0.9
_CROP_HANDLE_RADIUS = 8


def _checker_pixmap(cell: int = 4) -> QPixmap:
    """An 8x8 two-tone checker: opaque squares on one diagonal, clear on the other."""
    pix = QPixmap(cell * 2, cell * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.fillRect(0, 0, cell, cell, QColor(0, 0, 0, 255))
    p.fillRect(cell, cell, cell, cell, QColor(0, 0, 0, 255))
    p.end()
    return pix


def _grid_pixmap(cell: int = 7) -> QPixmap:
    """A square tile with a one-pixel line along its top and left edge - tiled, a grid of lines every `cell` pixels."""
    pix = QPixmap(cell, cell)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.fillRect(0, 0, cell, 1, QColor(0, 0, 0, 255))
    p.fillRect(0, 0, 1, cell, QColor(0, 0, 0, 255))
    p.end()
    return pix


def _rgb_to_pixmap(pixels: np.ndarray) -> QPixmap:
    pixels = np.ascontiguousarray(pixels)
    h, w, _ = pixels.shape
    image = QImage(pixels.data, w, h, w * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(image.copy())


class _ImageLabel(QLabel):
    """The label that actually shows the scaled pixmap - once an image is
    loaded its size always exactly matches the displayed (zoomed) pixmap, so
    mapping a mouse position to a source-image pixel is a plain division by
    the current scale, no centering-offset math needed."""

    pixel_hovered = pyqtSignal(int, int, object)
    hover_cleared = pyqtSignal()
    pixel_picked = pyqtSignal(int, int, object)
    crop_requested = pyqtSignal(int, int, int, int)
    drag_moved = pyqtSignal(int, int)
    middle_clicked = pyqtSignal(object)      # a middle-button click that did not drag: the point of the picture it was on (QPointF, in the label)
    proof_picked = pyqtSignal(int, int)
    stroke_completed = pyqtSignal(object)
    tool_clicked = pyqtSignal(float, float)
    source_picked = pyqtSignal(float, float)
    mark_edited = pyqtSignal(str, float, float, float)
    error_mark_drawn = pyqtSignal(float, float, float, float)  # a box dragged with the error-marking tool, in image pixels
    error_mark_context = pyqtSignal(int, object)  # right-click on a mark: its index and where on screen

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self._err_shapes: list[dict] = []
        self._err_visible = True
        self._err_tool: str | None = None
        self._err_drag: list | None = None
        self._mark_boxes: dict[str, tuple[float, float, float, float]] = {}
        self._mark_labels: dict[str, str] = {}
        self._mark_sel: str | None = None
        self._mark_drag: dict | None = None
        self._mark_live: tuple[str, tuple[float, float, float, float]] | None = None
        self._pixels: np.ndarray | None = None
        self._scale = 1.0
        self._dragging = False
        self._drag_last_pos = None
        self._mid_origin = None
        self._mid_moved = False
        self._pick_mode = False
        self._pick_cursor: QCursor | None = None
        self._crop_mode = False
        self._cropping = False
        self._crop_rect_image: tuple[int, int, int, int] | None = None
        self._crop_handle: str | None = None
        self._crop_drag_anchor: tuple[float, float] | None = None
        self._crop_drag_start_rect: tuple[int, int, int, int] | None = None
        self._overlay: QImage | None = None
        self._overlay_buf: np.ndarray | None = None
        self._clip: QImage | None = None
        self._clip_buf: np.ndarray | None = None
        self._range: QImage | None = None
        self._range_buf: np.ndarray | None = None
        self._range_grid = QBrush(_grid_pixmap())
        self._peak: QImage | None = None
        self._zone: QImage | None = None      # the zone map: an opaque false-colour picture drawn over the image
        self._zone_buf: np.ndarray | None = None
        self._clone_source: tuple[float, float] | None = None
        self._clone_offset: tuple[float, float] | None = None
        self._peak_buf: np.ndarray | None = None
        self._checker = QBrush(_checker_pixmap())
        self._crop_ratio = None
        self._guide = CropGuide.THIRDS
        self._guide_orientation = 0
        self._tool: str | None = None
        self._tool_radius = None
        self._stroke: list[tuple[float, float]] = []
        self._painting = False
        self._hover: QPointF | None = None
        self._loupe_on = False                       # the grain focuser: a round loupe at the cursor (Shift+L)
        self._loupe_pos: QPointF | None = None
        self._loupe_full: callable = lambda: False   # whether the picture shown is the photo's full resolution (the badge says)
        self._loupe_export: callable = lambda: None  # the photo rendered at its full size with the current edit, when the grain focuser has had one made (else None)
        self._loupe_pending: callable = lambda: False   # whether such a render is on its way
        self._loupe_value: float | None = None
        self._drag_button = Qt.MouseButton.LeftButton
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._proof: QImage | None = None
        self._proof_buf = None
        self._proof_top: list[str] = []
        self._proof_left: list[str] = []
        self._proof_hover: tuple[int, int] | None = None
        self._split: QImage | None = None
        self._split_buf = None
        self._split_pos = 0.5
        self._split_drag = False
        self._mask_tool = None            # desktop/mask_tool.MaskTool, when masks are being drawn or edited on the picture
        self._mask_taken = False          # the tool took the press that is going on: it gets the release too
        self._mask_show: QImage | None = None
        self._focus_marks: list = []      # what the Masks panel has picked in the Dust Detection folder: ("ring", x, y, r) or ("line", [(x, y), ...]) in pixels of the picture
        self._mask_show_buf: np.ndarray | None = None
        self.setMouseTracking(True)

    # ------------------------------------------------------------ masks drawn on the picture (see MaskTool)
    def set_mask_tool(self, tool) -> None:
        self._mask_tool = tool
        self._mask_taken = False
        self.update()

    def _mask_active(self) -> bool:
        return self._mask_tool is not None and self._mask_tool.active and not self._crop_mode and self._pixels is not None and self._proof is None

    def _mask_pt(self, pos) -> tuple[float, float]:
        """A point of the picture under the mouse in the numbering shapes and the picture's pixels use: pixel 0's centre is 0, so a point on the picture's edge pixel is 0.5 less than the continuous
        position the screen gives (and what is painted for a shape is moved 0.5 the other way): a shape then lies exactly where the effect it makes does."""
        x, y = self._img_pt(pos)
        return x - 0.5, y - 0.5

    def _mask_mods(self, event) -> set:
        m = event.modifiers()
        return {name for name, flag in (("ctrl", Qt.KeyboardModifier.ControlModifier), ("shift", Qt.KeyboardModifier.ShiftModifier), ("alt", Qt.KeyboardModifier.AltModifier)) if m & flag}

    def _mask_tol(self) -> float:
        return 8.0 / (self._scale if self._scale > 0 else 1.0)

    def _mask_button(self, event) -> str | None:
        return {Qt.MouseButton.LeftButton: "left", Qt.MouseButton.RightButton: "right"}.get(event.button())

    def set_focus_marks(self, marks: list) -> None:
        """Ring or underline the things the Masks panel has picked (a detected speck, a hair, a traced scratch)."""
        self._focus_marks = list(marks)
        self.update()

    def _paint_focus(self, painter: QPainter) -> None:
        k = self._scale
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for mark in self._focus_marks:
            if mark[0] == "ring":
                path = QPainterPath()
                path.addEllipse(QPointF((mark[1] + 0.5) * k, (mark[2] + 0.5) * k), max(10.0, mark[3] * k), max(10.0, mark[3] * k))
            else:
                pts = mark[1]
                path = QPainterPath(QPointF((pts[0][0] + 0.5) * k, (pts[0][1] + 0.5) * k))
                for x, y in pts[1:]:
                    path.lineTo((x + 0.5) * k, (y + 0.5) * k)
            painter.setPen(QPen(QColor(0, 0, 0, 200), 4.0))
            painter.drawPath(path)
            painter.setPen(QPen(QColor(255, 204, 0), 2.0))
            painter.drawPath(path)

    def set_mask_display(self, rgba: np.ndarray | None) -> None:
        """The mask of a module shown on the picture (yellow where it acts); None takes it away."""
        if rgba is None:
            self._mask_show = self._mask_show_buf = None
        else:
            self._mask_show_buf = np.ascontiguousarray(rgba)
            h, w = self._mask_show_buf.shape[:2]
            self._mask_show = QImage(self._mask_show_buf.data, w, h, 4 * w, QImage.Format.Format_RGBA8888)
        self.update()

    def _paint_masks(self, painter: QPainter) -> None:
        tool = self._mask_tool
        k = self._scale
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        dark, light = QColor(0, 0, 0, 200), QColor(255, 255, 255, 235)
        accent = QColor(255, 204, 0)
        cyan = QColor(90, 200, 255)
        for prim in tool.primitives():
            pts = (prim.pts + 0.5) * k
            role = prim.role
            if prim.kind == "dot" and role in ("ai_fg", "ai_bg"):
                painter.setPen(QPen(QColor(255, 255, 255), 2.0))
                painter.setBrush(QColor(60, 210, 110) if role == "ai_fg" else QColor(240, 80, 80))
                for x, y in pts:
                    painter.drawEllipse(QPointF(x, y), 6.0, 6.0)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                continue
            if prim.kind == "dot":
                big = role in ("handle",)
                for x, y in pts:
                    r = 4.5 if role == "node" else 3.5
                    painter.setPen(QPen(dark, 1.5))
                    painter.setBrush(light if role == "node" else QColor(0, 0, 0, 0))
                    if role == "node":
                        painter.drawRect(QRectF(x - r, y - r, 2 * r, 2 * r))
                    else:
                        painter.drawEllipse(QPointF(x, y), r + 1, r + 1)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                continue
            if len(pts) < 2:
                continue
            path = QPainterPath(QPointF(*pts[0]))
            for x, y in pts[1:]:
                path.lineTo(x, y)
            if prim.kind == "poly":
                path.closeSubpath()
            painter.setBrush(QColor(90, 200, 255, 70) if role == "ai" else Qt.BrushStyle.NoBrush)      # the AI cut so far: the object tinted
            dashed = role in ("feather", "hot_feather", "preview", "source")
            width = 2.4 if role in ("hot",) else 1.4
            painter.setPen(QPen(dark, width + 2.0, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine))
            painter.drawPath(path)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            colour = cyan if role in ("preview", "ai") else (accent if role == "hot" else light)
            painter.setPen(QPen(colour, width, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine))
            painter.drawPath(path)
            if prim.kind == "arrow":
                (x0, y0), (x1, y1) = pts[0], pts[-1]
                angle = math.atan2(y1 - y0, x1 - x0)
                head = QPolygonF([QPointF(x1, y1), QPointF(x1 - 10 * math.cos(angle - 0.45), y1 - 10 * math.sin(angle - 0.45)), QPointF(x1 - 10 * math.cos(angle + 0.45), y1 - 10 * math.sin(angle + 0.45))])
                painter.setBrush(colour)
                painter.drawPolygon(head)
                painter.setBrush(Qt.BrushStyle.NoBrush)

    def set_mark_boxes(self, boxes: dict | None, labels: dict | None = None) -> None:
        """The watermarks that can be dragged: name -> (x, y, width, height) in image pixels. None or empty turns the editing off."""
        self._mark_boxes = dict(boxes or {})
        self._mark_labels = dict(labels or {})
        self._mark_live = None
        if self._mark_sel not in self._mark_boxes:
            self._mark_sel = None
        if not self._mark_boxes:
            self._mark_drag = None
        self.update()

    def _mark_can_edit(self) -> bool:
        return bool(self._mark_boxes) and not self._crop_mode and self._tool is None and not self._pick_mode and self._pixels is not None and self._scale > 0

    def _mark_box_now(self, name: str) -> tuple[float, float, float, float]:
        if self._mark_live is not None and self._mark_live[0] == name:
            return self._mark_live[1]
        return self._mark_boxes[name]

    def _mark_hit(self, pos) -> tuple[str, str] | None:
        """(watermark, "move" or the corner being grabbed) under a widget-space point. The selected one's corners come first, then the smallest box wins."""
        k = self._scale
        if self._mark_sel in self._mark_boxes:
            x, y, w, h = self._mark_box_now(self._mark_sel)
            for corner, (cx, cy) in {"nw": (x, y), "ne": (x + w, y), "sw": (x, y + h), "se": (x + w, y + h)}.items():
                if abs(pos.x() - cx * k) <= _CROP_HANDLE_RADIUS and abs(pos.y() - cy * k) <= _CROP_HANDLE_RADIUS:
                    return self._mark_sel, corner
        inside = []
        for name in self._mark_boxes:
            x, y, w, h = self._mark_box_now(name)
            if x * k <= pos.x() <= (x + w) * k and y * k <= pos.y() <= (y + h) * k:
                inside.append((w * h, name))
        return (min(inside)[1], "move") if inside else None

    def _mark_drag_to(self, pos) -> None:
        drag = self._mark_drag
        sx, sy, sw, sh = drag["start"]
        dx, dy = (pos.x() - drag["anchor"][0]) / self._scale, (pos.y() - drag["anchor"][1]) / self._scale
        mode = drag["mode"]
        if mode == "move":
            box = (sx + dx, sy + dy, sw, sh)
        else:
            east, south = "e" in mode, "s" in mode
            ox, oy = (sx if east else sx + sw), (sy if south else sy + sh)
            corner_x = (sx + sw if east else sx) + dx
            new_w = max(sw * 0.1, (corner_x - ox) if east else (ox - corner_x))
            k = new_w / sw
            w, h = sw * k, sh * k
            box = (ox if east else ox - w, oy if south else oy - h, w, h)
        drag["live"] = box
        self._mark_live = (drag["name"], box)

    # ------------------------------------------------------------ error marks: coloured, named boxes round faults in the scan
    def set_error_marks(self, shapes: list[dict]) -> None:
        self._err_shapes = list(shapes)
        self.update()

    def set_error_marks_visible(self, visible: bool) -> None:
        self._err_visible = visible
        self.update()

    def set_error_tool(self, kind_id: str | None) -> None:
        """Drag a box on the picture to mark a fault of this kind (None turns it off)."""
        self._err_tool = kind_id
        self._err_drag = None
        if kind_id is not None:
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif self._tool is None and not self._pick_mode:
            self.unsetCursor()
        self.update()

    def _error_mark_at(self, pos) -> int | None:
        """The mark under a widget-space point (the smallest when they overlap)."""
        k = self._scale if self._scale > 0 else 1.0
        point = QPointF(pos.x() / k, pos.y() / k)
        best, best_area = None, None
        for i, shape in enumerate(self._err_shapes):
            poly = QPolygonF([QPointF(x, y) for x, y in shape["points"]])
            if poly.containsPoint(point, Qt.FillRule.OddEvenFill):
                box = poly.boundingRect()
                area = box.width() * box.height()
                if best_area is None or area <= best_area:
                    best, best_area = i, area
        return best

    def _paint_error_marks(self, painter: QPainter) -> None:
        k = self._scale
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        metrics = painter.fontMetrics()
        for shape in self._err_shapes:
            info = error_marks.kind(shape["kind"])
            colour = QColor(info.colour)
            poly = QPolygonF([QPointF(x * k, y * k) for x, y in shape["points"]])
            halo = QColor(255, 255, 255, 215) if error_marks.text_colour(info.colour) == "#ffffff" else QColor(0, 0, 0, 190)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(halo, 4))
            painter.drawPolygon(poly)
            painter.setBrush(QColor(colour.red(), colour.green(), colour.blue(), 45))
            painter.setPen(QPen(colour, 2))
            painter.drawPolygon(poly)
            box = poly.boundingRect()
            tag = QRectF(box.left(), max(0.0, box.top() - metrics.height() - 3), metrics.horizontalAdvance(info.label) + 10, metrics.height() + 2)
            painter.setPen(QPen(halo, 1))
            painter.setBrush(colour)
            painter.drawRect(tag)
            painter.setPen(QColor(error_marks.text_colour(info.colour)))
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, info.label)
        if self._err_drag is not None and self._err_tool is not None:
            colour = QColor(error_marks.kind(self._err_tool).colour)
            (x1, y1), (x2, y2) = self._err_drag
            rect = QRectF(min(x1, x2) * k, min(y1, y2) * k, abs(x2 - x1) * k, abs(y2 - y1) * k)
            painter.setBrush(QColor(colour.red(), colour.green(), colour.blue(), 45))
            painter.setPen(QPen(QColor(255, 255, 255, 215), 4))
            painter.drawRect(rect)
            painter.setPen(QPen(colour, 2, Qt.PenStyle.DashLine))
            painter.drawRect(rect)

    def set_source(self, pixels: np.ndarray | None) -> None:
        self._pixels = pixels

    def set_scale(self, scale: float) -> None:
        self._scale = scale

    def set_split(self, pixels: np.ndarray | None) -> None:
        """Before / after: `pixels` (the same picture before the edit, framed the same way) is shown left of a draggable divider, the edit right of
        it. None turns the split off."""
        if pixels is None:
            self._split = self._split_buf = None
            self._split_drag = False
        else:
            self._split_buf = np.ascontiguousarray(pixels)
            h, w = self._split_buf.shape[:2]
            self._split = QImage(self._split_buf.data, w, h, w * 3, QImage.Format.Format_RGB888)
        self.update()

    def split_active(self) -> bool:
        return self._split is not None

    def set_proof(self, mosaic: np.ndarray | None, top: list[str] | None = None, left: list[str] | None = None) -> None:
        """A test strip / ring-around: `mosaic` is one picture, the same shape as the one on screen, already cut into 5 x 5 patches each printed at its
        own settings; it replaces the picture. `top` / `left` label the columns and rows. None puts the picture back."""
        if mosaic is None:
            self._proof = self._proof_buf = None
            self._proof_hover = None
        else:
            self._proof_buf = np.ascontiguousarray(mosaic)
            h, w = self._proof_buf.shape[:2]
            self._proof = QImage(self._proof_buf.data, w, h, w * 3, QImage.Format.Format_RGB888)
            self._proof_top, self._proof_left = list(top or []), list(left or [])
        if mosaic is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()
        self.update()

    def proof_active(self) -> bool:
        return self._proof is not None

    def _proof_cell_rect(self, row: int, col: int) -> QRectF:
        n = 5
        x0, x1 = round(self.width() * col / n), round(self.width() * (col + 1) / n)
        y0, y1 = round(self.height() * row / n), round(self.height() * (row + 1) / n)
        return QRectF(x0, y0, x1 - x0, y1 - y0)

    def _proof_cell_at(self, pos) -> tuple[int, int] | None:
        for row in range(5):
            for col in range(5):
                if self._proof_cell_rect(row, col).contains(pos):
                    return row, col
        return None

    def _paint_proof(self, painter: QPainter) -> None:
        """The mosaic over the picture, like a print: no grid lines, so the patches read as one picture."""
        painter.drawImage(QRectF(self.rect()), self._proof)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._proof_hover is not None:
            rect = self._proof_cell_rect(*self._proof_hover).adjusted(1, 1, -1, -1)
            painter.setPen(QPen(QColor(0, 0, 0, 170), 3.5))
            painter.drawRect(rect)
            painter.setPen(QPen(QColor(255, 255, 255, 235), 1.5))
            painter.drawRect(rect)
        if min(self.width(), self.height()) / 5 < 34:
            return
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        centre = 2
        for index in range(5):
            for text, box, flags, current in (
                (self._proof_top[index] if index < len(self._proof_top) else "", self._proof_cell_rect(0, index),
                 Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter, index == centre),
                (self._proof_left[index] if index < len(self._proof_left) else "", self._proof_cell_rect(index, 0),
                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, index == centre),
            ):
                if not text:
                    continue
                box = box.adjusted(6, 6, -6, -6)
                painter.setPen(QColor(0, 0, 0, 190))
                painter.drawText(box.translated(1.0, 1.0), flags, text)
                painter.setPen(QColor(255, 210, 90) if current else QColor(255, 255, 255, 235))
                painter.drawText(box, flags, text)

    def _near_divider(self, x: float) -> bool:
        return self._split is not None and abs(x - self._split_pos * self.width()) <= 10

    def _paint_split(self, painter: QPainter) -> None:
        x = round(self._split_pos * self.width())
        h = self.height()
        painter.save()
        painter.setClipRect(0, 0, x, h)
        painter.drawImage(QRectF(self.rect()), self._split)
        painter.restore()
        painter.setPen(QPen(QColor(255, 255, 255, 235), 2))
        painter.drawLine(x, 0, x, h)
        painter.setBrush(QColor(0, 0, 0, 180))
        painter.drawEllipse(QPointF(x, h / 2), 11, 11)
        painter.setPen(QPen(QColor(255, 255, 255, 235), 2))
        painter.drawLine(x - 4, int(h / 2) - 4, x - 7, int(h / 2))
        painter.drawLine(x - 7, int(h / 2), x - 4, int(h / 2) + 4)
        painter.drawLine(x + 4, int(h / 2) - 4, x + 7, int(h / 2))
        painter.drawLine(x + 7, int(h / 2), x + 4, int(h / 2) + 4)
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        for text, at, align in (("BEFORE", 8, Qt.AlignmentFlag.AlignLeft), ("AFTER", self.width() - 8, Qt.AlignmentFlag.AlignRight)):
            width = painter.fontMetrics().horizontalAdvance(text) + 12
            left = at if align == Qt.AlignmentFlag.AlignLeft else at - width
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 160))
            painter.drawRoundedRect(QRectF(left, 8, width, 20), 3, 3)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(QRectF(left, 8, width, 20), Qt.AlignmentFlag.AlignCenter, text)

    def set_overlay(self, rgba: np.ndarray | None) -> None:
        """A (h, w, 4) RGBA wash drawn stretched over the whole image."""
        if rgba is None:
            self._overlay = self._overlay_buf = None
        else:
            self._overlay_buf = np.ascontiguousarray(rgba)
            h, w = self._overlay_buf.shape[:2]
            self._overlay = QImage(self._overlay_buf.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
        self.update()

    def set_clip_overlay(self, rgba: np.ndarray | None) -> None:
        """Clipping marks: an (h, w, 4) RGBA (blue shadows / red highlights),
        stretched over the image and drawn through a checker pattern."""
        if rgba is None:
            self._clip = self._clip_buf = None
        else:
            self._clip_buf = np.ascontiguousarray(rgba)
            h, w = self._clip_buf.shape[:2]
            self._clip = QImage(self._clip_buf.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
        self.update()

    def set_clone_marker(self, source, offset) -> None:
        """The clone tool's marker: source is the picked point (or None), offset the brush-to-source offset once fixed - both in image pixels."""
        self._clone_source, self._clone_offset = source, offset
        self.update()

    def set_range_overlay(self, rgba: np.ndarray | None) -> None:
        """The part of the picture whose brightness is selected on the Exposure graph: an (h, w, 4) green mask, stretched over the image and
        drawn through a grid pattern."""
        if rgba is None:
            self._range = self._range_buf = None
        else:
            self._range_buf = np.ascontiguousarray(rgba)
            h, w = self._range_buf.shape[:2]
            self._range = QImage(self._range_buf.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
        self.update()

    def _paint_range(self, painter: QPainter, region: QRect) -> None:
        img = QImage(region.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.translate(-region.topLeft())
        p.setOpacity(0.16)
        p.drawImage(QRectF(self.rect()), self._range)
        p.setOpacity(1.0)
        lattice = QImage(region.size(), QImage.Format.Format_ARGB32_Premultiplied)
        lattice.fill(Qt.GlobalColor.transparent)
        q = QPainter(lattice)
        q.translate(-region.topLeft())
        q.drawImage(QRectF(self.rect()), self._range)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        q.fillRect(QRect(region.topLeft(), region.size()), self._range_grid)
        q.end()
        p.resetTransform()
        p.drawImage(0, 0, lattice)
        p.end()
        painter.drawImage(region.topLeft(), img)

    def set_zone_overlay(self, rgba: np.ndarray | None) -> None:
        """The zone map: an (h, w, 4) opaque RGBA false-colour picture of the brightness, stretched over the image."""
        if rgba is None:
            self._zone = self._zone_buf = None
        else:
            self._zone_buf = np.ascontiguousarray(rgba)
            h, w = self._zone_buf.shape[:2]
            self._zone = QImage(self._zone_buf.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
        self.update()

    def set_peaking_overlay(self, rgba: np.ndarray | None) -> None:
        """Focus peaking marks: an (h, w, 4) RGBA (blue, green, yellow by how sharp), stretched over the image."""
        if rgba is None:
            self._peak = self._peak_buf = None
        else:
            self._peak_buf = np.ascontiguousarray(rgba)
            h, w = self._peak_buf.shape[:2]
            self._peak = QImage(self._peak_buf.data, w, h, w * 4, QImage.Format.Format_RGBA8888)
        self.update()

    def _paint_clip(self, painter: QPainter, region: QRect) -> None:
        img = QImage(region.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.translate(-region.topLeft())
        p.drawImage(QRectF(self.rect()), self._clip)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.fillRect(QRect(region.topLeft(), region.size()), self._checker)
        p.end()
        painter.drawImage(region.topLeft(), img)

    def set_tool(self, mode: str | None, radius_provider=None) -> None:
        """Heal-brush tools: mode None turns them off."""
        self._tool = mode
        self._tool_radius = radius_provider
        self._stroke = []
        self._painting = False
        if mode is not None:
            self.setCursor(Qt.CursorShape.BlankCursor)
        else:
            self.unsetCursor()
        self.update()

    def _img_pt(self, pos) -> tuple[float, float]:
        scale = self._scale if self._scale > 0 else 1.0
        return (pos.x() / scale, pos.y() / scale)

    def _line_tool(self) -> bool:
        """The click-point tools: "polyline" and "curve" (any number of points, finished by hand; the curve is smoothed through them) and
        "line2" (two points, finishes itself)."""
        return self._tool in ("polyline", "curve", "line2", "straighten", "corners")

    def _finish_polyline(self) -> None:
        stroke, self._stroke = self._stroke, []
        self.update()
        if len(stroke) >= 2:
            if self._tool == "curve":
                stroke = smooth_path(stroke, 2.0)
            self.stroke_completed.emit(stroke)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._mask_active() and self._mask_tool.creation is not None:
            name = {Qt.Key.Key_Escape: "Escape", Qt.Key.Key_Return: "Return", Qt.Key.Key_Enter: "Return", Qt.Key.Key_Backspace: "Backspace"}.get(event.key())
            if name is not None and self._mask_tool.key(name):
                self.update()
                event.accept()
                return
        if self._line_tool():
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._finish_polyline()
                event.accept()
                return
            if key == Qt.Key.Key_Escape:
                self._stroke = []
                self.update()
                event.accept()
                return
            if key == Qt.Key.Key_Backspace:
                self._stroke = self._stroke[:-1]
                self.update()
                event.accept()
                return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._mask_active() and self._mask_button(event) == "left":
            pt = self._mask_pt(event.position())
            if self._mask_tool.press(pt[0], pt[1], "left", self._mask_mods(event), self._mask_tol(), double=True):
                self._mask_taken = True
                self.update()
                event.accept()
                return
        if self._tool in ("polyline", "curve") and event.button() == Qt.MouseButton.LeftButton:
            self._finish_polyline()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def set_pick_mode(self, enabled: bool, cursor: QCursor | None = None) -> None:
        """While enabled, a left-click picks a pixel (pixel_picked) instead of starting the usual click-and-drag pan."""
        self._pick_mode = enabled
        self._pick_cursor = cursor
        if enabled and cursor is not None:
            self.setCursor(cursor)
        else:
            self.unsetCursor()

    def set_crop_mode(self, enabled: bool, cursor: QCursor | None = None, initial_rect=None) -> None:
        """While enabled, dragging defines/moves/resizes a crop rectangle
        (crop_requested on every release) instead of panning. initial_rect
        (x1,y1,x2,y2 in image coords), when given, starts as the active,
        draggable selection - re-entering crop mode on an image that
        already has a crop picks up right where that crop left off,
        instead of forcing a redraw from scratch."""
        self._crop_mode = enabled
        self._cropping = False
        self._crop_handle = None
        self._crop_rect_image = initial_rect if enabled else None
        if enabled and cursor is not None:
            self.setCursor(cursor)
        else:
            self.unsetCursor()
        self.update()

    def set_crop_guide(self, guide: str, orientation: int = 0) -> None:
        """The composition guide drawn inside the crop rectangle."""
        self._guide = CropGuide(guide)
        self._guide_orientation = orientation
        self.update()

    def set_crop_ratio(self, ratio) -> None:
        """Constrain the crop to an aspect ratio: None for free, "original"
        for the frame's own shape, or a number w/h >= 1 (auto-oriented to
        landscape or portrait by the drag). While cropping, an existing
        rectangle snaps to the ratio right away - the largest one that fits
        inside it, same center - and is reported like any other crop."""
        self._crop_ratio = ratio
        if not self._crop_mode or self._pixels is None or ratio is None:
            return
        h, w = self._pixels.shape[:2]
        x1, y1, x2, y2 = self._crop_rect_image or (0, 0, w, h)
        landscape = (x2 - x1) >= (y2 - y1)
        r = self._ratio_value(landscape)
        bw, bh = x2 - x1, y2 - y1
        if bw / max(bh, 1) > r:
            bw = bh * r
        else:
            bh = bw / r
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        rect = (round(cx - bw / 2), round(cy - bh / 2), round(cx + bw / 2), round(cy + bh / 2))
        self._crop_rect_image = rect
        self.update()
        if rect[2] - rect[0] >= 1 and rect[3] - rect[1] >= 1:
            self.crop_requested.emit(*rect)

    def _ratio_value(self, landscape: bool) -> float:
        """The w/h to hold the crop to (needs a ratio to be set)."""
        if self._crop_ratio == "original":
            h, w = self._pixels.shape[:2]
            return w / h
        r = float(self._crop_ratio)
        return r if landscape else 1.0 / r

    def _constrain_to_ratio(self, rect, start_rect, handle: str):
        """rect is the dragged rectangle; returns it held to the ratio."""
        h_img, w_img = self._pixels.shape[:2]
        sx1, sy1, sx2, sy2 = start_rect
        fresh = (sx2 - sx1) == 0 or (sy2 - sy1) == 0
        x1, y1, x2, y2 = rect
        if handle in ("nw", "ne", "sw", "se"):
            ax, ay = (sx2 if "w" in handle else sx1), (sy2 if "n" in handle else sy1)
            mx, my = (x1 if "w" in handle else x2), (y1 if "n" in handle else y2)
            dx, dy = (1 if mx >= ax else -1), (1 if my >= ay else -1)
            bw, bh = abs(mx - ax), abs(my - ay)
            landscape = bw >= bh if fresh else (sx2 - sx1) >= (sy2 - sy1)
            r = self._ratio_value(landscape)
            if bw / max(bh, 1e-6) > r:
                bw = bh * r
            else:
                bh = bw / r
            max_w = (w_img - ax) if dx > 0 else ax
            max_h = (h_img - ay) if dy > 0 else ay
            if bw > max_w:
                bw, bh = max_w, max_w / r
            if bh > max_h:
                bw, bh = max_h * r, max_h
            nx, ny = ax + dx * bw, ay + dy * bh
            return (round(min(ax, nx)), round(min(ay, ny)), round(max(ax, nx)), round(max(ay, ny)))
        landscape = (sx2 - sx1) >= (sy2 - sy1)
        r = self._ratio_value(landscape)
        if handle in ("e", "w"):
            bw = x2 - x1
            bh = bw / r
            cy = (sy1 + sy2) / 2
            limit = 2 * min(cy, h_img - cy)
            if bh > limit:
                bh, bw = limit, limit * r
            if handle == "e":
                return (round(x1), round(cy - bh / 2), round(x1 + bw), round(cy + bh / 2))
            return (round(x2 - bw), round(cy - bh / 2), round(x2), round(cy + bh / 2))
        bh = y2 - y1
        bw = bh * r
        cx = (sx1 + sx2) / 2
        limit = 2 * min(cx, w_img - cx)
        if bw > limit:
            bw, bh = limit, limit / r
        if handle == "s":
            return (round(cx - bw / 2), round(y1), round(cx + bw / 2), round(y1 + bh))
        return (round(cx - bw / 2), round(y2 - bh), round(cx + bw / 2), round(y2))

    def _paint_guide(self, painter: QPainter, rect: QRect) -> None:
        """The composition guide, clipped to the crop rectangle."""
        shapes = guide_shapes(self._guide, rect.width(), rect.height(), self._guide_orientation)
        if not shapes:
            return
        painter.save()
        painter.setClipRect(rect)
        painter.translate(rect.topLeft())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for color, width in ((QColor(0, 0, 0, 110), 2.0), (QColor(255, 255, 255, 200), 1.0)):
            painter.setPen(QPen(color, width))
            for shape in shapes:
                points = [QPointF(x, y) for x, y in shape]
                painter.drawPolyline(points) if len(points) > 2 else painter.drawLine(points[0], points[1])
        painter.restore()

    def set_crop_selection(self, rect) -> None:
        """Replace the crop overlay's rect directly (e.g. Clear Crop), without going through a drag."""
        self._crop_rect_image = rect
        self.update()

    def _to_image_coords(self, wx: float, wy: float) -> tuple[int, int]:
        if self._pixels is None or self._scale <= 0:
            return 0, 0
        h, w = self._pixels.shape[:2]
        return min(max(round(wx / self._scale), 0), w), min(max(round(wy / self._scale), 0), h)

    def _crop_handle_at(self, pos) -> str | None:
        """Which handle (if any) a widget-space point is close enough to
        grab - the 8 compass points around the current crop rect, or
        "move" for anywhere inside its body."""
        if self._crop_rect_image is None or self._scale <= 0:
            return None
        x1, y1, x2, y2 = self._crop_rect_image
        wx1, wy1, wx2, wy2 = x1 * self._scale, y1 * self._scale, x2 * self._scale, y2 * self._scale
        midx, midy = (wx1 + wx2) / 2, (wy1 + wy2) / 2
        handles = {
            "nw": (wx1, wy1), "n": (midx, wy1), "ne": (wx2, wy1),
            "w": (wx1, midy), "e": (wx2, midy),
            "sw": (wx1, wy2), "s": (midx, wy2), "se": (wx2, wy2),
        }
        for name, (hx, hy) in handles.items():
            if abs(pos.x() - hx) <= _CROP_HANDLE_RADIUS and abs(pos.y() - hy) <= _CROP_HANDLE_RADIUS:
                return name
        if wx1 <= pos.x() <= wx2 and wy1 <= pos.y() <= wy2:
            return "move"
        return None

    def _update_crop_drag(self, wx: float, wy: float) -> None:
        if self._crop_drag_start_rect is None or self._scale <= 0 or self._pixels is None:
            return
        h, w = self._pixels.shape[:2]
        dx = (wx - self._crop_drag_anchor[0]) / self._scale
        dy = (wy - self._crop_drag_anchor[1]) / self._scale
        x1, y1, x2, y2 = self._crop_drag_start_rect

        if self._crop_handle == "move":
            rw, rh = x2 - x1, y2 - y1
            x1 = min(max(x1 + dx, 0), w - rw)
            y1 = min(max(y1 + dy, 0), h - rh)
            x2, y2 = x1 + rw, y1 + rh
        else:
            handle = self._crop_handle or ""
            if "w" in handle:
                x1 = min(max(x1 + dx, 0), w)
            if "e" in handle:
                x2 = min(max(x2 + dx, 0), w)
            if "n" in handle:
                y1 = min(max(y1 + dy, 0), h)
            if "s" in handle:
                y2 = min(max(y2 + dy, 0), h)

        rect = (round(x1), round(y1), round(x2), round(y2))
        if self._crop_ratio is not None and self._crop_handle != "move":
            rect = self._constrain_to_ratio((x1, y1, x2, y2), self._crop_drag_start_rect, self._crop_handle or "se")
        self._crop_rect_image = rect

    def _pixel_at(self, pos) -> tuple[int, int, tuple[int, int, int]] | None:
        if self._pixels is None or self._scale <= 0:
            return None
        h, w = self._pixels.shape[:2]
        img_x = int(pos.x() / self._scale)
        img_y = int(pos.y() / self._scale)
        if img_x < 0 or img_y < 0 or img_x >= w or img_y >= h:
            return None
        r, g, b = (int(v) for v in self._pixels[img_y, img_x])
        return img_x, img_y, (r, g, b)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._mask_active() and self._mask_button(event) is not None:
            pt = self._mask_pt(event.position())
            self.setFocus()
            if self._mask_tool.press(pt[0], pt[1], self._mask_button(event), self._mask_mods(event), self._mask_tol()):
                self._mask_taken = True
                self.update()
                event.accept()
                return
        if self._proof is not None:
            if event.button() == Qt.MouseButton.LeftButton:
                cell = self._proof_cell_at(event.position())
                if cell is not None:
                    self.proof_picked.emit(*cell)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._split is not None and self._tool is None and self._near_divider(event.position().x()):
            self._split_drag = True
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton and self._err_visible and self._err_shapes and not self._crop_mode and self._pixels is not None:
            hit = self._error_mark_at(event.position())
            if hit is not None:
                self.error_mark_context.emit(hit, event.globalPosition().toPoint())
                event.accept()
                return
        if event.button() == Qt.MouseButton.LeftButton and self._err_tool is not None and not self._crop_mode and self._tool is None and self._pixels is not None:
            pt = self._img_pt(event.position())
            self._err_drag = [pt, pt]
            self.setFocus()
            self.update()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._mark_can_edit():
            hit = self._mark_hit(event.position())
            if hit is not None:
                name, mode = hit
                self._mark_sel = name
                start = self._mark_box_now(name)
                self._mark_drag = {"name": name, "mode": mode, "start": start, "live": start, "anchor": (event.position().x(), event.position().y())}
                self.update()
                event.accept()
                return
            if self._mark_sel is not None:
                self._mark_sel = None
                self.update()
        if event.button() == Qt.MouseButton.LeftButton and self._crop_mode and self._pixels is not None:
            pos = event.position()
            handle = self._crop_handle_at(pos)
            if handle is None:
                img_pt = self._to_image_coords(pos.x(), pos.y())
                self._crop_rect_image = (img_pt[0], img_pt[1], img_pt[0], img_pt[1])
                handle = "se"
            self._cropping = True
            self._crop_handle = handle
            self._crop_drag_anchor = (pos.x(), pos.y())
            self._crop_drag_start_rect = self._crop_rect_image
            self.update()
            event.accept()
            return
        if self._tool is not None and event.button() == Qt.MouseButton.LeftButton and self._pixels is not None:
            pt = self._img_pt(event.position())
            self.setFocus()
            if self._tool == "clone" and event.modifiers() & Qt.KeyboardModifier.AltModifier:
                self.source_picked.emit(*pt)
            elif self._tool in ("heal", "clone"):
                self._painting = True
                self._stroke = [pt]
            elif self._tool == "smart":
                self.tool_clicked.emit(*pt)
            elif self._tool in ("line2", "straighten"):
                self._stroke.append(pt)
                if len(self._stroke) >= 2:
                    self._finish_polyline()
            elif self._tool == "corners":
                self._stroke.append(pt)
                if len(self._stroke) >= 4:
                    self._finish_polyline()
            else:
                self._stroke.append(pt)
            self.update()
            event.accept()
            return
        if event.button() == Qt.MouseButton.MiddleButton and self._pixels is not None:
            self._dragging = True
            self._drag_button = Qt.MouseButton.MiddleButton
            self._drag_last_pos = event.globalPosition()
            self._mid_origin = event.position()       # a middle click that does not move zooms (like darktable's); dragging with it pans
            self._mid_moved = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._pick_mode:
            picked = self._pixel_at(event.position())
            if picked is not None:
                self.pixel_picked.emit(*picked)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._pixels is not None:
            self._dragging = True
            self._drag_button = Qt.MouseButton.LeftButton
            self._drag_last_pos = event.globalPosition()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def set_loupe(self, on: bool) -> None:
        if on == self._loupe_on:
            return
        old = self._loupe_box()
        self._loupe_on = bool(on)
        if not on:
            self._loupe_pos = None
            self._loupe_value = None
        self.update(old) if old is not None else self.update()

    def _loupe_box(self) -> QRect | None:
        """Where the glass and its badge are drawn now (to repaint when it moves)."""
        if self._loupe_pos is None:
            return None
        r = loupe.RADIUS + 4
        return QRect(round(self._loupe_pos.x() - r), round(self._loupe_pos.y() - r), round(2 * r), round(2 * r + 6 + loupe.BADGE_HEIGHT + 4))

    def _loupe_move(self, pos: QPointF | None) -> None:
        old = self._loupe_box()
        self._loupe_pos = pos
        new = self._loupe_box()
        box = old if new is None else new if old is None else old.united(new)
        if box is not None:
            self.update(box)

    def _paint_loupe(self, painter: QPainter) -> None:
        """The glass: a circle at the cursor with the picture's own pixels at `loupe.MAGNIFICATION` screen pixels each (no smoothing, so running out of resolution looks like running out of
        resolution), and under it the acutance of what it shows."""
        pix = self._pixels
        pos = self._loupe_pos
        if pix is None or pos is None or self._scale <= 0 or pix.ndim != 3:
            return
        ih, iw = pix.shape[:2]
        if not (0 <= pos.x() < iw * self._scale and 0 <= pos.y() < ih * self._scale):
            return
        full = bool(self._loupe_full())
        source = pix
        if not full:                                                    # (NegPy's export view) the photo at full size with this edit, once it has been rendered
            big = self._loupe_export()
            if big is not None and big.ndim == 3:
                source, full = big, True
        sh, sw = source.shape[:2]
        mag = loupe.magnification(full, self.devicePixelRatioF())
        x, y, w, h = loupe.source_window(sw, sh, pos.x() / self._scale / iw * sw, pos.y() / self._scale / ih * sh, loupe.window_side(mag))
        patch = source[y:y + h, x:x + w, :3]
        if patch.dtype != np.uint8:
            patch = (patch >> 8).astype(np.uint8) if patch.dtype == np.uint16 else np.clip(patch * 255.0, 0, 255).astype(np.uint8)
        patch = np.ascontiguousarray(patch)
        glass = QImage(patch.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
        dest = QRectF(pos.x() - loupe.RADIUS, pos.y() - loupe.RADIUS, 2 * loupe.RADIUS, 2 * loupe.RADIUS)
        painter.save()
        clip = QPainterPath()
        clip.addEllipse(dest)
        painter.setClipPath(clip)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawImage(dest, glass)
        painter.restore()
        pen = QPen(QColor(255, 255, 255, 200), 1.5)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(dest)
        self._loupe_value = loupe.acutance(patch)
        label = loupe.figure_text(self._loupe_value, full, (sw, sh), bool(self._loupe_pending()))
        badge_w = max(192.0, painter.fontMetrics().horizontalAdvance(label) + 24.0)      # (NegPy 0.71: the plate fits its text)
        badge = QRectF(dest.center().x() - badge_w / 2.0, dest.bottom() + 6.0, badge_w, loupe.BADGE_HEIGHT)
        painter.setBrush(QColor(0, 0, 0, 170))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(QColor(255, 255, 255, 245))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._loupe_on:
            self._loupe_move(event.position())
        if self._mask_active() and not self._dragging:
            pt = self._mask_pt(event.position())
            buttons = {name for name, flag in (("left", Qt.MouseButton.LeftButton), ("right", Qt.MouseButton.RightButton)) if event.buttons() & flag}
            handled = self._mask_tool.move(pt[0], pt[1], buttons, self._mask_mods(event), self._mask_tol())
            tool = self._mask_tool
            self.setCursor(Qt.CursorShape.CrossCursor if tool.creation is not None else (Qt.CursorShape.PointingHandCursor if tool.hit is not None else Qt.CursorShape.ArrowCursor))
            self.update()
            if self._mask_taken or tool.drag is not None:
                event.accept()
                return
        if self._proof is not None:
            cell = self._proof_cell_at(event.position())
            if cell != self._proof_hover:
                self._proof_hover = cell
                self.update()
            event.accept()
            return
        if self._split_drag:
            self._split_pos = min(1.0, max(0.0, event.position().x() / max(1, self.width())))
            self.update()
            event.accept()
            return
        if self._split is not None and self._tool is None and not self._dragging:
            if self._near_divider(event.position().x()):
                self.setCursor(Qt.CursorShape.SplitHCursor)
            else:
                self.unsetCursor()
        if self._err_drag is not None:
            self._err_drag[1] = self._img_pt(event.position())
            self.update()
        if self._mark_drag is not None:
            self._mark_drag_to(event.position())
            self.update()
            event.accept()
            return
        if self._mark_can_edit() and not self._dragging and not self._cropping:
            hit = self._mark_hit(event.position())
            if hit is None:
                self.unsetCursor()
            else:
                mode = hit[1]
                self.setCursor(Qt.CursorShape.SizeAllCursor if mode == "move" else Qt.CursorShape.SizeFDiagCursor if mode in ("nw", "se") else Qt.CursorShape.SizeBDiagCursor)
        if self._cropping:
            pos = event.position()
            self._update_crop_drag(pos.x(), pos.y())
            self.update()
            return

        if self._dragging:
            pos = event.globalPosition()
            if self._drag_button == Qt.MouseButton.MiddleButton and not self._mid_moved:
                if (event.position() - self._mid_origin).manhattanLength() <= _MIDDLE_CLICK_SLOP:
                    return                 # (still a click: a hand's tremor must not pan the picture or stop it zooming)
                self._mid_moved = True
            dx = pos.x() - self._drag_last_pos.x()
            dy = pos.y() - self._drag_last_pos.y()
            self._drag_last_pos = pos
            self.drag_moved.emit(int(dx), int(dy))
            return

        if self._tool is not None:
            self._hover = event.position()
            if self._painting:
                pt = self._img_pt(event.position())
                last = self._stroke[-1]
                if (pt[0] - last[0]) ** 2 + (pt[1] - last[1]) ** 2 >= 4.0:
                    self._stroke.append(pt)
            self.update()
        super().mouseMoveEvent(event)
        picked = self._pixel_at(event.position())
        if picked is None:
            self.hover_cleared.emit()
            return
        self.pixel_hovered.emit(*picked)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._mask_taken and self._mask_button(event) is not None:
            self._mask_taken = False
            if self._mask_tool is not None:
                pt = self._mask_pt(event.position())
                self._mask_tool.release(pt[0], pt[1], self._mask_button(event), self._mask_mods(event), self._mask_tol())
            self.update()
            event.accept()
            return
        if self._split_drag:
            self._split_drag = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._err_drag is not None:
            (x1, y1), (x2, y2) = self._err_drag
            self._err_drag = None
            self.update()
            if self._pixels is not None:
                height, width = self._pixels.shape[:2]
                x1, x2 = sorted((min(max(x1, 0.0), width), min(max(x2, 0.0), width)))
                y1, y2 = sorted((min(max(y1, 0.0), height), min(max(y2, 0.0), height)))
                if (x2 - x1) * self._scale >= error_marks.MIN_BOX and (y2 - y1) * self._scale >= error_marks.MIN_BOX:
                    self.error_mark_drawn.emit(x1, y1, x2, y2)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._mark_drag is not None:
            drag, self._mark_drag = self._mark_drag, None
            x, y, w, h = drag["live"]
            sx, sy, sw, sh = drag["start"]
            self.update()
            if abs(x - sx) >= 1 or abs(y - sy) >= 1 or abs(w - sw) >= 1:
                self.mark_edited.emit(drag["name"], x + w / 2, y + h / 2, w / sw)
            else:
                self._mark_live = None
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._cropping:
            self._cropping = False
            self._crop_handle = None
            self._crop_drag_anchor = None
            self._crop_drag_start_rect = None
            rect = self._crop_rect_image
            self.update()
            if rect is not None:
                x1, y1, x2, y2 = rect
                if abs(x2 - x1) >= 1 and abs(y2 - y1) >= 1:
                    self.crop_requested.emit(x1, y1, x2, y2)
                else:
                    self._crop_rect_image = None
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._painting:
            self._painting = False
            stroke, self._stroke = self._stroke, []
            end = self._img_pt(event.position())
            if stroke and (end[0] - stroke[-1][0]) ** 2 + (end[1] - stroke[-1][1]) ** 2 > 0.25:
                stroke.append(end)   # the stroke runs to where the button was let go, not just to the last point the moves reported (a fast stroke left its end out)
            self.update()
            if stroke:
                self.stroke_completed.emit(stroke)
            event.accept()
            return
        if event.button() == self._drag_button and self._dragging:
            self._dragging = False
            if event.button() == Qt.MouseButton.MiddleButton and not self._mid_moved:
                self.middle_clicked.emit(self._mid_origin)
            if self._tool is not None:
                self.setCursor(Qt.CursorShape.BlankCursor)
            elif self._err_tool is not None:
                self.setCursor(Qt.CursorShape.CrossCursor)
            elif self._pick_mode and self._pick_cursor is not None:
                self.setCursor(self._pick_cursor)
            else:
                self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover = None
        if self._loupe_on:
            self._loupe_move(None)
            self._loupe_value = None
        if self._tool is not None:
            self.update()
        if not self._dragging:
            self.hover_cleared.emit()

    def _paint_marks(self, painter: QPainter) -> None:
        """A frame round every watermark that can be dragged; the selected one has corner handles and a name tag."""
        k = self._scale
        half = _CROP_HANDLE_RADIUS // 2
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for name in self._mark_boxes:
            x, y, w, h = self._mark_box_now(name)
            rect = QRect(round(x * k), round(y * k), max(1, round(w * k)), max(1, round(h * k)))
            selected = name == self._mark_sel
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 0, 0, 150), 3))
            painter.drawRect(rect)
            painter.setPen(QPen(QColor(90, 170, 255) if selected else QColor(255, 255, 255), 1 if not selected else 2, Qt.PenStyle.SolidLine if selected else Qt.PenStyle.DashLine))
            painter.drawRect(rect)
            if selected:
                painter.setBrush(QColor(255, 255, 255))
                painter.setPen(QPen(QColor(0, 0, 0), 1))
                for hx, hy in ((rect.left(), rect.top()), (rect.right(), rect.top()), (rect.left(), rect.bottom()), (rect.right(), rect.bottom())):
                    painter.drawRect(QRect(round(hx - half), round(hy - half), half * 2, half * 2))
                label = self._mark_labels.get(name, name)
                metrics = painter.fontMetrics()
                tag = QRect(rect.left(), max(0, rect.top() - metrics.height() - 4), metrics.horizontalAdvance(label) + 10, metrics.height() + 2)
                painter.fillRect(tag, QColor(40, 110, 200, 230))
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_tool(self, painter: QPainter) -> None:
        scale = self._scale
        radius = max(1.0, (self._tool_radius() if self._tool_radius else 4.0) * scale)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._stroke:
            pts = [QPointF(x * scale, y * scale) for x, y in self._stroke]
            if self._tool in ("heal", "clone"):
                band = QPen(QColor(255, 200, 0, 90), 2 * radius)
                band.setCapStyle(Qt.PenCapStyle.RoundCap)
                band.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(band)
                if len(pts) == 1:
                    painter.drawPoint(pts[0])
                else:
                    painter.drawPolyline(pts)
            else:
                painter.setPen(QPen(QColor(255, 200, 0, 220), 1.5))
                path = pts + ([self._hover] if self._hover is not None else [])
                if self._tool == "curve" and len(path) > 1:
                    path = [QPointF(x, y) for x, y in smooth_path([(p.x(), p.y()) for p in path], 3.0)]
                if len(path) > 1:
                    painter.drawPolyline(path)
                if self._tool == "corners" and len(pts) >= 3:
                    painter.drawLine(pts[-1], pts[0])
                if self._tool == "corners":
                    painter.setPen(QPen(QColor(255, 255, 255, 255), 1))
                    for number, p in enumerate(pts, 1):
                        painter.drawText(QPointF(p.x() + 6, p.y() - 6), str(number))
                    painter.setPen(QPen(QColor(255, 200, 0, 220), 1.5))
                if self._tool == "line2" and len(pts) == 1 and self._hover is not None and abs(self._hover.x() - pts[0].x()) > 4:
                    slope = (self._hover.y() - pts[0].y()) / (self._hover.x() - pts[0].x())
                    right = float(self.width())
                    painter.setPen(QPen(QColor(255, 200, 0, 120), 1, Qt.PenStyle.DashLine))
                    painter.drawLine(QPointF(0.0, pts[0].y() - slope * pts[0].x()), QPointF(right, pts[0].y() + slope * (right - pts[0].x())))
                painter.setBrush(QColor(255, 200, 0, 220))
                for p in pts:
                    painter.drawEllipse(p, 3, 3)
        if self._tool == "clone" and self._clone_source is not None:
            if self._clone_offset is not None and self._hover is not None:
                at = QPointF(self._hover.x() + self._clone_offset[0] * scale, self._hover.y() + self._clone_offset[1] * scale)
            elif self._clone_offset is None:
                at = QPointF(self._clone_source[0] * scale, self._clone_source[1] * scale)
            else:
                at = None
            if at is not None:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(0, 0, 0, 200), 3))
                painter.drawEllipse(at, radius, radius)
                dashed = QPen(QColor(255, 255, 255, 240), 1.5, Qt.PenStyle.DashLine)
                painter.setPen(dashed)
                painter.drawEllipse(at, radius, radius)
                painter.drawLine(QPointF(at.x() - 4, at.y()), QPointF(at.x() + 4, at.y()))
                painter.drawLine(QPointF(at.x(), at.y() - 4), QPointF(at.x(), at.y() + 4))
        if self._hover is not None and self._tool in ("heal", "smart", "clone"):
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 0, 0, 200), 3))
            painter.drawEllipse(self._hover, radius, radius)
            painter.setPen(QPen(QColor(255, 255, 255, 240), 1.5))
            painter.drawEllipse(self._hover, radius, radius)
        elif self._hover is not None and self._line_tool():
            painter.setPen(QPen(QColor(255, 255, 255, 240), 1.5))
            painter.drawLine(QPointF(self._hover.x() - 6, self._hover.y()), QPointF(self._hover.x() + 6, self._hover.y()))
            painter.drawLine(QPointF(self._hover.x(), self._hover.y() - 6), QPointF(self._hover.x(), self._hover.y() + 6))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._overlay is not None and not self._crop_mode:
            painter = QPainter(self)
            painter.drawImage(QRectF(self.rect()), self._overlay)
            painter.end()
        if self._clip is not None and not self._crop_mode:
            painter = QPainter(self)
            self._paint_clip(painter, event.rect().intersected(self.rect()))
            painter.end()
        if self._range is not None and not self._crop_mode:
            painter = QPainter(self)
            self._paint_range(painter, event.rect().intersected(self.rect()))
            painter.end()
        if self._zone is not None and not self._crop_mode:
            painter = QPainter(self)
            painter.drawImage(QRectF(self.rect()), self._zone)
            painter.end()
        if self._peak is not None and not self._crop_mode:
            painter = QPainter(self)
            painter.drawImage(QRectF(self.rect()), self._peak)
            painter.end()
        if self._mask_show is not None and not self._crop_mode:
            painter = QPainter(self)
            painter.drawImage(QRectF(self.rect()), self._mask_show)
            painter.end()
        if self._mask_tool is not None and self._mask_tool.active and not self._crop_mode and self._scale > 0 and self._pixels is not None:
            painter = QPainter(self)
            self._paint_masks(painter)
            painter.end()
        if self._focus_marks and not self._crop_mode and self._scale > 0 and self._pixels is not None:
            painter = QPainter(self)
            self._paint_focus(painter)
            painter.end()
        if self._split is not None and not self._crop_mode:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_split(painter)
            painter.end()
        if self._proof is not None and not self._crop_mode:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self._paint_proof(painter)
            painter.end()
            return
        if self._tool is not None and not self._crop_mode:
            painter = QPainter(self)
            self._paint_tool(painter)
            painter.end()
        if self._mark_boxes and not self._crop_mode and self._tool is None and self._scale > 0:
            painter = QPainter(self)
            self._paint_marks(painter)
            painter.end()
        if (self._err_shapes or self._err_drag is not None) and (self._err_visible or self._err_tool is not None) and not self._crop_mode and self._scale > 0:
            painter = QPainter(self)
            self._paint_error_marks(painter)
            painter.end()
        if self._loupe_on and self._loupe_pos is not None and not self._crop_mode and self._scale > 0 and self._pixels is not None:
            painter = QPainter(self)
            self._paint_loupe(painter)
            painter.end()
        if not self._crop_mode or self._crop_rect_image is None or self._scale <= 0:
            return

        x1, y1, x2, y2 = self._crop_rect_image
        left, right = sorted((x1 * self._scale, x2 * self._scale))
        top, bottom = sorted((y1 * self._scale, y2 * self._scale))
        rect = QRect(round(left), round(top), round(right - left), round(bottom - top))

        painter = QPainter(self)
        dim = QColor(0, 0, 0, 120)
        full = self.rect()
        painter.fillRect(QRect(0, 0, full.width(), rect.top()), dim)
        painter.fillRect(QRect(0, rect.bottom(), full.width(), full.height() - rect.bottom()), dim)
        painter.fillRect(QRect(0, rect.top(), rect.left(), rect.height()), dim)
        painter.fillRect(QRect(rect.right(), rect.top(), full.width() - rect.right(), rect.height()), dim)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255), 1, Qt.PenStyle.DashLine))
        painter.drawRect(rect)
        self._paint_guide(painter, rect)

        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(QColor(0, 0, 0), 1))
        half = _CROP_HANDLE_RADIUS // 2
        midx, midy = (rect.left() + rect.right()) / 2, (rect.top() + rect.bottom()) / 2
        for hx, hy in (
            (rect.left(), rect.top()), (midx, rect.top()), (rect.right(), rect.top()),
            (rect.left(), midy), (rect.right(), midy),
            (rect.left(), rect.bottom()), (midx, rect.bottom()), (rect.right(), rect.bottom()),
        ):
            painter.drawRect(QRect(round(hx - half), round(hy - half), half * 2, half * 2))
        painter.end()


class _ZoomScrollArea(QScrollArea):
    """A QScrollArea whose wheel turns into zoom instead of the usual
    scroll - panning (once zoomed past the viewport) still works via the
    scrollbars/drag, that's just not what the wheel does here."""

    wheel_zoomed = pyqtSignal(int)
    wheel_filter = None   # a function (QWheelEvent) -> bool: True when something else used the wheel (a mask being sized, say) and the picture is not to zoom

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.wheel_filter is not None and self.wheel_filter(event):
            event.accept()
            return
        self.wheel_zoomed.emit(event.angleDelta().y())
        event.accept()


class ImageView(QWidget):
    """Shows the currently open image in a sunken viewport: centered and
    scaled to fit when first opened or after Reset, then freely zoomable
    with the scroll wheel (panning via the scrollbars once zoomed past the
    viewport). Emits pixel_hovered(x, y, rgb) while the mouse moves over the
    image, and zoom_changed(percent) - percent of the image's actual pixel
    size, the normal photo-viewer convention - whenever the zoom changes."""

    mask_scrolled = pyqtSignal()   # the wheel was used on a mask (so the change can be put in the undo history once it stops)
    pixel_hovered = pyqtSignal(int, int, object)
    hover_cleared = pyqtSignal()
    pixel_picked = pyqtSignal(int, int, object)
    crop_requested = pyqtSignal(int, int, int, int)
    zoom_changed = pyqtSignal(float)
    stroke_completed = pyqtSignal(object)
    proof_picked = pyqtSignal(int, int)
    tool_clicked = pyqtSignal(float, float)
    source_picked = pyqtSignal(float, float)
    mark_edited = pyqtSignal(str, float, float, float)
    error_mark_drawn = pyqtSignal(float, float, float, float)
    error_mark_context = pyqtSignal(int, object)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._viewport = BevelPanel(sunken=True, bg=THEME.bg_input, thickness=1)
        outer.addWidget(self._viewport)

        self._scroll = _ZoomScrollArea()
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.setWidgetResizable(True)
        self._scroll.wheel_zoomed.connect(self._on_wheel_zoom)
        self._scroll.wheel_filter = self._mask_wheel
        self._viewport.layout().addWidget(self._scroll)

        self._label = _ImageLabel()
        self._label.setText(_PLACEHOLDER_TEXT)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setProperty("role", "subtitle")
        self._label.pixel_hovered.connect(self.pixel_hovered)
        self._label.hover_cleared.connect(self.hover_cleared)
        self._label.pixel_picked.connect(self.pixel_picked)
        self._label.crop_requested.connect(self.crop_requested)
        self._label.drag_moved.connect(self._on_drag_moved)
        self._label.middle_clicked.connect(self._on_middle_click)
        self._label.stroke_completed.connect(self.stroke_completed)
        self._label.proof_picked.connect(self.proof_picked)
        self._label.tool_clicked.connect(self.tool_clicked)
        self._label.source_picked.connect(self.source_picked)
        self._label.mark_edited.connect(self.mark_edited)
        self._label.error_mark_drawn.connect(self.error_mark_drawn)
        self._label.error_mark_context.connect(self.error_mark_context)
        self._scroll.setWidget(self._label)

        self._hq_indicator = HqIndicator(self)
        self._export_indicator = ExportIndicator(self)
        self.navigator = ImageNavigator(self)      # the corner map while the picture is zoomed past the window
        self.navigator.center_requested.connect(self.center_on)
        self.navigator.wheeled.connect(self._on_wheel_zoom)
        for bar in (self._scroll.horizontalScrollBar(), self._scroll.verticalScrollBar()):
            bar.valueChanged.connect(self._sync_navigator)
            bar.rangeChanged.connect(self._sync_navigator)
        self.peaking_slider = PeakingSlider(self)
        self._peaking_anchor = None
        self._pixmap: QPixmap | None = None
        self._fit_scale = 1.0
        self._zoom = 1.0

    def set_mask_tool(self, tool) -> None:
        self._label.set_mask_tool(tool)

    def set_mask_display(self, rgba) -> None:
        self._label.set_mask_display(rgba)

    def set_focus_marks(self, marks: list) -> None:
        self._label.set_focus_marks(marks)

    def update_mask_marks(self) -> None:
        self._label.update()

    def _mask_wheel(self, event: QWheelEvent) -> bool:
        """The wheel while masks are drawn or edited: over a shape (or while one is being placed) it sizes it, feathers it, turns it... as darktable's does; elsewhere it zooms."""
        label = self._label
        if not label._mask_active():
            return False
        pos = label.mapFrom(self._scroll.viewport(), event.position().toPoint())
        mods = label._mask_mods(event)
        up = event.angleDelta().y() > 0
        pt = label._mask_pt(QPointF(pos))
        used = label._mask_tool.scroll(pt[0], pt[1], up, mods, label._mask_tol())
        if used:
            label.update()
            self.mask_scrolled.emit()
        return used

    def set_image(self, pixels: np.ndarray) -> None:
        self._pixmap = _rgb_to_pixmap(pixels)
        self._label.set_source(pixels)
        self._scroll.setWidgetResizable(False)
        self._recompute_fit_scale()
        self._zoom = 1.0
        self._apply_zoom()

    def update_pixels(self, pixels: np.ndarray) -> None:
        """Refresh the displayed pixel data in place (e.g. after an
        exposure adjustment) at whatever zoom/pan is already set, unlike
        set_image() - which is for actually opening a different image."""
        if self._pixmap is None:
            return
        old_w = self._pixmap.width()
        self._pixmap = _rgb_to_pixmap(pixels)
        if old_w > 0 and self._pixmap.width() != old_w:
            self._fit_scale *= old_w / self._pixmap.width()
        self._label.set_source(pixels)
        self._apply_zoom()

    def set_overlay(self, rgba: np.ndarray | None) -> None:
        self._label.set_overlay(rgba)

    def set_clip_overlay(self, rgba: np.ndarray | None) -> None:
        self._label.set_clip_overlay(rgba)

    def set_peaking_overlay(self, rgba: np.ndarray | None) -> None:
        self._label.set_peaking_overlay(rgba)

    def set_loupe(self, on: bool) -> None:
        """The grain focuser (Shift+L): a loupe at the cursor showing the picture's own pixels, with an acutance figure."""
        self._label.set_loupe(on)

    def loupe_on(self) -> bool:
        return self._label._loupe_on

    def loupe_figure(self) -> float | None:
        """The acutance last drawn in the glass (None while it is off or the cursor is away)."""
        return self._label._loupe_value if self._label._loupe_pos is not None else None

    def set_loupe_export(self, export, pending) -> None:
        """Where the grain focuser gets the photo's full-size render and whether one is on its way (the controller's `loupe_view` and `loupe_pending`)."""
        self._label._loupe_export = export
        self._label._loupe_pending = pending

    def loupe_repaint(self) -> None:
        self._label.update()

    def set_loupe_resolution(self, full) -> None:
        """`full`: a function that says whether the picture shown is the photo's full resolution (the glass's badge says which)."""
        self._label._loupe_full = full

    def set_zone_overlay(self, rgba: np.ndarray | None) -> None:
        self._label.set_zone_overlay(rgba)

    def set_range_overlay(self, rgba: np.ndarray | None) -> None:
        self._label.set_range_overlay(rgba)

    def set_clone_marker(self, source, offset) -> None:
        self._label.set_clone_marker(source, offset)

    def set_mark_boxes(self, boxes: dict | None, labels: dict | None = None) -> None:
        self._label.set_mark_boxes(boxes, labels)

    def set_error_marks(self, shapes: list[dict]) -> None:
        self._label.set_error_marks(shapes)

    def set_error_marks_visible(self, visible: bool) -> None:
        self._label.set_error_marks_visible(visible)

    def set_error_tool(self, kind_id: str | None) -> None:
        self._label.set_error_tool(kind_id)

    def set_hq_state(self, mode: str, detail: str = "") -> None:
        """The HQ tag in the bottom-right corner: "loading" (a loading bar), "ready" (a yellow HQ tag, with detail beside it) or "off"."""
        if mode == "loading":
            self._hq_indicator.show_loading()
        elif mode == "ready":
            self._hq_indicator.show_ready(detail)
        else:
            self._hq_indicator.hide_indicator()
        self._place_badge()

    def set_export_progress(self, photos_done: int, photos_total: int, fraction: float) -> None:
        """The export tag in the top-left corner: the spinner, bar and "3/12 · 9 left"."""
        self._export_indicator.set_progress(photos_done, photos_total, fraction)
        self._place_badge()

    def set_peaking_slider_visible(self, visible: bool, anchor=None) -> None:
        """Show the focus-peaking level slider above the Peaking button; anchor() gives the x (in this view) to centre it over."""
        self._peaking_anchor = anchor
        self.peaking_slider.setVisible(visible)
        if visible:
            self.peaking_slider.raise_()
        self._place_badge()

    def end_export_progress(self) -> None:
        self._export_indicator.finish()

    def center_on(self, nx: float, ny: float) -> None:
        """Scroll so the point (nx, ny), each 0 to 1 across the picture, is in the middle of the window."""
        if self._pixmap is None:
            return
        hbar, vbar = self._scroll.horizontalScrollBar(), self._scroll.verticalScrollBar()
        size, viewport = self._label.size(), self._scroll.viewport().size()
        hbar.setValue(round(nx * size.width() - viewport.width() / 2))
        vbar.setValue(round(ny * size.height() - viewport.height() / 2))

    def _sync_navigator(self, *_args) -> None:
        """Show the corner map while part of the picture is off screen, hide it otherwise (and while the crop frame is up)."""
        nav = self.navigator
        pixmap = self._pixmap
        visible = QRectF()
        if pixmap is not None and not pixmap.isNull() and not self._label._crop_mode:
            visible = visible_part(QRectF(self._label.geometry()), QRectF(self._scroll.viewport().rect()))
        if not partly_hidden(visible):
            if nav.isVisible():
                nav.hide()
            return
        nav.set_view(pixmap, pixmap.width() / max(1, pixmap.height()), visible)
        nav.set_caption(f"{round(self._fit_scale * self._zoom * 100)}%")
        if not nav.isVisible():
            nav.show()
            nav.wake()
        self._place_badge()
        nav.raise_()

    def _place_badge(self) -> None:
        ind = self._hq_indicator
        nav = self.navigator
        size = nav.sizeHint()
        nav.resize(size)
        right = 16 + (self._scroll.verticalScrollBar().width() if self._scroll.verticalScrollBar().isVisible() else 0)
        bottom = 16 + (self._scroll.horizontalScrollBar().height() if self._scroll.horizontalScrollBar().isVisible() else 0)
        if ind.isVisible():
            bottom += ind.height() + 8
        nav.move(self.width() - size.width() - right, self.height() - size.height() - bottom)
        ind.move(self.width() - ind.width() - 16, self.height() - ind.height() - 16)
        self._export_indicator.move(16, 16)
        slider = self.peaking_slider
        if slider.isVisible():
            x = self._peaking_anchor() if self._peaking_anchor is not None else self.width() // 2
            slider.move(max(8, min(self.width() - slider.width() - 8, x - slider.width() // 2)), self.height() - slider.height() - 12)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_badge()

    def set_tool(self, mode: str | None, radius_provider=None) -> None:
        self._label.set_tool(mode, radius_provider)

    def set_split(self, pixels: np.ndarray | None) -> None:
        self._label.set_split(pixels)

    def set_proof(self, mosaic, top=None, left=None) -> None:
        self._label.set_proof(mosaic, top, left)

    def proof_active(self) -> bool:
        return self._label.proof_active()

    def split_active(self) -> bool:
        return self._label.split_active()

    def set_crop_guide(self, guide: str, orientation: int = 0) -> None:
        self._label.set_crop_guide(guide, orientation)

    def set_crop_ratio(self, ratio) -> None:
        self._label.set_crop_ratio(ratio)

    def set_pick_mode(self, enabled: bool, cursor: QCursor | None = None) -> None:
        """While enabled, a left-click on the image emits pixel_picked
        instead of starting the usual click-and-drag pan - used by the tone
        curve's eyedropper."""
        self._label.set_pick_mode(enabled, cursor)

    def enter_crop_mode(self, preview_pixels: np.ndarray, initial_rect, cursor: QCursor) -> None:
        """Shows preview_pixels (the pre-crop frame) at fit-to-viewport
        zoom, with initial_rect (an existing crop, if any) as the starting,
        draggable selection - so re-opening the Crop tool on an
        already-cropped image picks up where that crop left off, at full
        zoomed-out extent, rather than forcing a redraw from scratch."""
        self._pixmap = _rgb_to_pixmap(preview_pixels)
        self._label.set_source(preview_pixels)
        self._recompute_fit_scale()
        self._zoom = 1.0
        self._apply_zoom()
        self._label.set_crop_mode(True, cursor, initial_rect)
        self._sync_navigator()

    def exit_crop_mode(self, pixels: np.ndarray) -> None:
        """Back to showing the real (post-crop) image - whatever crop was last applied is already baked into pixels."""
        self._label.set_crop_mode(False)
        self.update_pixels(pixels)
        self._sync_navigator()

    def clear_crop_selection(self) -> None:
        """Drops the crop overlay's rect directly (Clear Crop), without a
        drag - a no-op if crop mode isn't currently active."""
        self._label.set_crop_selection(None)

    def follow_crop(self, rect) -> None:
        """While the crop tool is open, moves the crop box to `rect` when the real crop has moved without a drag (a turn or a flip carries the crop with the picture):
        the box stays on the same part of the photo."""
        if rect is not None and self._label._crop_mode and tuple(rect) != self._label._crop_rect_image:
            self._label.set_crop_selection(tuple(rect))

    def reset_crop_mode(self) -> None:
        """Forces crop mode off without needing a frame to switch to - used
        when a new file is opened (set_image() is about to replace the
        whole display anyway)."""
        self._label.set_crop_mode(False)

    def clear(self) -> None:
        self._pixmap = None
        self._label.set_source(None)
        self._label.setMinimumSize(0, 0)
        self._label.setMaximumSize(_NO_MAX, _NO_MAX)
        self._label.setText(_PLACEHOLDER_TEXT)
        self._scroll.setWidgetResizable(True)
        self.navigator.hide()

    def reset_zoom(self) -> None:
        """The bottom-bar Reset button - back to fit-to-viewport, recomputed
        fresh in case the window was resized since the image was opened."""
        if self._pixmap is None:
            return
        self._recompute_fit_scale()
        self._zoom = 1.0
        self._apply_zoom()

    def toggle_fit_100(self, anchor=None) -> None:
        """The Z key: fit to the window, or - when already fitted - the image's actual pixels (100%). `anchor` (a point of the picture, in the label's own pixels: the middle click's) puts that
        spot in the middle of the window when it zooms in, as darktable's middle click does."""
        if self._pixmap is None:
            return
        if abs(self._zoom - 1.0) < 1e-3:
            fx = fy = 0.5
            if anchor is not None and self._label.width() > 0 and self._label.height() > 0:
                fx = min(max(anchor.x() / self._label.width(), 0.0), 1.0)
                fy = min(max(anchor.y() / self._label.height(), 0.0), 1.0)
            self.set_zoom_percent(100)
            viewport = self._scroll.viewport().size()
            self._scroll.horizontalScrollBar().setValue(int(fx * self._label.width() - viewport.width() / 2))
            self._scroll.verticalScrollBar().setValue(int(fy * self._label.height() - viewport.height() / 2))
        else:
            self.reset_zoom()

    def _on_middle_click(self, point) -> None:
        self.toggle_fit_100(point)

    # ------------------------------------------------------------ what a tool has in hand (Esc puts it down)
    def cancel_pending(self) -> bool:
        """Esc, first: throw away what is half drawn (a brush stroke or polyline being laid, a mask shape being made) and keep the tool. True when there was something."""
        label = self._label
        if label._mask_active() and label._mask_tool.creation is not None and label._mask_tool.key("Escape"):
            label.update()
            return True
        if label._line_tool() and label._stroke:
            label._stroke = []
            label.update()
            return True
        return False

    def mask_active(self) -> bool:
        return self._label._mask_active()

    def tool_mode(self) -> str | None:
        return self._label._tool

    def pick_active(self) -> bool:
        return bool(self._label._pick_mode)

    def error_tool_active(self) -> bool:
        return self._label._err_tool is not None

    def set_zoom_percent(self, percent: float) -> None:
        """A preset from the zoom dropdown - an absolute percentage of the
        image's actual pixel size, independent of the current fit baseline."""
        if self._pixmap is None or self._fit_scale <= 0:
            return
        self._zoom = min(_MAX_ZOOM, max(_MIN_ZOOM, (percent / 100) / self._fit_scale))
        self._apply_zoom()


    def _on_wheel_zoom(self, angle_delta_y: int) -> None:
        if self._pixmap is None:
            return
        factor = 1 / _ZOOM_STEP if angle_delta_y > 0 else _ZOOM_STEP
        new_zoom = min(_MAX_ZOOM, max(_MIN_ZOOM, self._zoom * factor))
        if new_zoom == self._zoom:
            return

        hbar, vbar = self._scroll.horizontalScrollBar(), self._scroll.verticalScrollBar()
        viewport_size = self._scroll.viewport().size()
        center_x = hbar.value() + viewport_size.width() / 2
        center_y = vbar.value() + viewport_size.height() / 2
        ratio = new_zoom / self._zoom

        self._zoom = new_zoom
        self._apply_zoom()

        hbar.setValue(int(center_x * ratio - viewport_size.width() / 2))
        vbar.setValue(int(center_y * ratio - viewport_size.height() / 2))

    def _on_drag_moved(self, dx: int, dy: int) -> None:
        hbar, vbar = self._scroll.horizontalScrollBar(), self._scroll.verticalScrollBar()
        hbar.setValue(hbar.value() - dx)
        vbar.setValue(vbar.value() - dy)

    def _recompute_fit_scale(self) -> None:
        if self._pixmap is None or self._pixmap.width() <= 0 or self._pixmap.height() <= 0:
            self._fit_scale = 1.0
            return
        viewport_size = self._scroll.viewport().size()
        if viewport_size.width() <= 0 or viewport_size.height() <= 0:
            self._fit_scale = 1.0
            return
        self._fit_scale = min(
            viewport_size.width() / self._pixmap.width(),
            viewport_size.height() / self._pixmap.height(),
        )

    def _apply_zoom(self) -> None:
        if self._pixmap is None:
            return
        scale = self._fit_scale * self._zoom
        w = max(1, round(self._pixmap.width() * scale))
        h = max(1, round(self._pixmap.height() * scale))
        scaled = self._pixmap.scaled(
            w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self._label.setPixmap(scaled)
        self._label.setFixedSize(scaled.size())
        self._label.set_scale(scale)
        self._sync_navigator()
        self.zoom_changed.emit(scale * 100)
