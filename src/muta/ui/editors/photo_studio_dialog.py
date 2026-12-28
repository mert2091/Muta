from __future__ import annotations

import copy
import ctypes
import io
import math
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import QMimeData, QPoint, QPointF, QRectF, QSize, QTimer, QUrl, Qt
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QGuiApplication,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSlider,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from muta.engines.image_engine import ImageEngine
from muta.engines.photo_studio_engine import (
    FILTER_PRESETS,
    RELIGHT_PRESETS,
    PhotoEditState,
    RelightNode,
    apply_filter_preset,
    compute_normal_map,
    render_photo_studio,
)
from muta.ui.theme import build_dialog_stylesheet, get_palette

_STUDIO_QSS = build_dialog_stylesheet("muta-blue")


def _set_dwm_rounded_corners(hwnd: int) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.wintypes.HWND(hwnd),
            33,
            ctypes.byref(pref),
            ctypes.sizeof(pref),
        )
    except Exception:
        pass


class _NoWheelSlider(QSlider):
    """Prevents mouse-wheel sidebar scrolling from accidentally modifying slider values."""

    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Horizontal, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class _CollapsibleSection(QFrame):
    """Floating rounded island card with collapsible header for Photo Studio."""

    def __init__(self, title: str, expanded: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("IslandCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 10)
        outer.setSpacing(6)

        self._title_text = title
        self._btn = QPushButton(f"{'▾' if expanded else '▸'}  {title}")
        self._btn.setCheckable(True)
        self._btn.setChecked(expanded)
        self._btn.setStyleSheet(
            "QPushButton { background: transparent; border: none;"
            " text-align: left; padding: 3px 0px; font-size: 11px; font-weight: 700; color: #c4d3e8; border-radius: 0px; }"
            "QPushButton:hover { color: #eef4fc; background: transparent; }"
            "QPushButton:checked { background: transparent; border: none; color: #eef4fc; }"
        )
        self._btn.toggled.connect(self._toggle)
        outer.addWidget(self._btn)

        self._body = QWidget()
        self._body.setObjectName("IslandBody")
        self.body_layout = QVBoxLayout(self._body)
        self.body_layout.setContentsMargins(0, 4, 0, 2)
        self.body_layout.setSpacing(8)
        self._body.setVisible(expanded)
        outer.addWidget(self._body)

    def _toggle(self, checked: bool) -> None:
        self._btn.setText(f"{'▾' if checked else '▸'}  {self._title_text}")
        self._body.setVisible(checked)


def _make_island_card(title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("IslandCard")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(12, 10, 12, 12)
    lay.setSpacing(8)
    if title:
        lbl = QLabel(title)
        lbl.setObjectName("Section")
        lbl.setStyleSheet("margin-top: 0px;")
        lay.addWidget(lbl)
    return card, lay


class _UnifiedTopBar(QWidget):
    """Frameless unified top bar supporting window dragging and double-click maximize."""

    def __init__(self, win: QDialog, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._win = win
        self._drag_offset: QPoint | None = None
        self.setObjectName("TopBar")
        self.setFixedHeight(50)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._win.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if self._win.isMaximized():
                return
            self._win.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_offset = None

    def mouseDoubleClickEvent(self, _event: QMouseEvent) -> None:
        if self._win.isMaximized():
            self._win.showNormal()
        else:
            self._win.showMaximized()


def _aspect_icon(ratio: float | None, color: str = "#93c5fd") -> QIcon:
    pix = QPixmap(20, 20)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 1.6))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if ratio is None or ratio < 0:
        w, h = 14, 12
        p.setPen(QPen(QColor(color), 1.4, Qt.PenStyle.DashLine))
    elif ratio >= 1.0:
        w = 15
        h = max(6, int(round(w / ratio)))
    else:
        h = 15
        w = max(6, int(round(h * ratio)))
    p.drawRoundedRect(int((20 - w) / 2), int((20 - h) / 2), w, h, 2, 2)
    p.end()
    return QIcon(pix)

_ASPECT_RATIOS: list[tuple[str, float | None]] = [
    ("Serbest", None),
    ("Orijinal", -1.0),
    ("1:1 Kare", 1.0),
    ("16:9 Yatay", 16.0 / 9.0),
    ("9:16 Dikey", 9.0 / 16.0),
    ("4:5 IG", 4.0 / 5.0),
    ("4:3", 4.0 / 3.0),
    ("3:2", 3.0 / 2.0),
    ("2:3", 2.0 / 3.0),
]

_BG_SWATCHES = ["#090e18", "#111827", "#ffffff", "#e5e7eb", "#2563eb", "#047857", "#b91c1c", "#f59e0b"]
_INK_SWATCHES = ["#60a5e8", "#f87171", "#fbbf24", "#34d399", "#ffffff", "#090e18"]
_TAB_NAMES = ["Kırp", "İyileştir", "Stil Ver", "Arka Plan", "İşaretle"]
_TAB_IDS = ["crop", "adjust", "filter", "bg", "markup"]


def _pil_to_pix(im: Image.Image) -> QPixmap:
    buf = io.BytesIO()
    work = im if im.mode in ("RGB", "RGBA") else im.convert("RGBA")
    work.save(buf, format="PNG")
    pix = QPixmap()
    pix.loadFromData(buf.getvalue(), "PNG")
    return pix


class _StudioCanvas(QWidget):
    def __init__(self, dialog: "PhotoStudioDialog") -> None:
        super().__init__(dialog)
        self._dlg = dialog
        self._pix = QPixmap()
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._img_rect = QRectF()
        self._mode = "crop"
        self._drag_kind: str | None = None
        self._drag_start = QPointF()
        self._pan_start = QPointF()
        self._box_start = QRectF()
        self._active_censor: tuple[float, float, float, float] | None = None
        self._active_stroke: list[tuple[float, float]] = []
        self._active_light_idx = -1
        self._hover_pos: QPointF | None = None
        self._ratio: float | None = None
        self.setMinimumSize(520, 400)
        self.setMouseTracking(True)

    def set_pixmap(self, pix: QPixmap) -> None:
        self._pix = pix
        self.update()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.update()

    def set_aspect_ratio(self, ratio: float | None) -> None:
        self._ratio = ratio
        if ratio is not None:
            st = self._dlg._state
            iw, ih = self._dlg._preview_base.size
            target_r = (iw / max(1.0, ih)) if ratio < 0 else ratio
            norm_r = target_r / max(0.01, iw / max(1.0, ih))
            x1, y1, x2, y2 = st.crop_norm
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            nw = min(0.96, max(0.18, x2 - x1))
            nh = nw / norm_r
            if nh > 0.96:
                nh = 0.96
                nw = nh * norm_r
            if nw > 0.96:
                nw = 0.96
                nh = nw / norm_r
            self._dlg._push_undo()
            st.crop_norm = (
                max(0.0, min(1.0 - nw, cx - nw / 2.0)),
                max(0.0, min(1.0 - nh, cy - nh / 2.0)),
                max(0.0, min(1.0 - nw, cx - nw / 2.0)) + nw,
                max(0.0, min(1.0 - nh, cy - nh / 2.0)) + nh,
            )
            self._dlg._schedule_render()
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.7, min(4.0, float(zoom)))
        self._clamp_pan()
        self.update()

    def _clamp_pan(self) -> None:
        if self._zoom <= 1.01 or self._pix.isNull():
            self._pan = QPointF(0.0, 0.0)
            return
        pw, ph = self._pix.width(), self._pix.height()
        pad = 16.0
        scale = min((self.width() - pad * 2) / max(1, pw), (self.height() - pad * 2) / max(1, ph)) * self._zoom
        dw, dh = pw * scale, ph * scale
        max_x = max(0.0, (dw - self.width()) / 2.0 + 24.0)
        max_y = max(0.0, (dh - self.height()) / 2.0 + 24.0)
        self._pan = QPointF(
            max(-max_x, min(max_x, self._pan.x())),
            max(-max_y, min(max_y, self._pan.y())),
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._clamp_pan()

    def _compute_img_rect(self) -> QRectF:
        if self._pix.isNull():
            return QRectF()
        self._clamp_pan()
        pw, ph = self._pix.width(), self._pix.height()
        pad = 16.0
        scale = min((self.width() - pad * 2) / max(1, pw), (self.height() - pad * 2) / max(1, ph)) * self._zoom
        dw, dh = pw * scale, ph * scale
        return QRectF(
            (self.width() - dw) / 2.0 + self._pan.x(),
            (self.height() - dh) / 2.0 + self._pan.y(),
            dw,
            dh,
        )

    def _to_norm(self, pt: QPointF) -> tuple[float, float]:
        r = self._img_rect
        nx = (pt.x() - r.left()) / max(1.0, r.width())
        ny = (pt.y() - r.top()) / max(1.0, r.height())
        return (max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny)))

    def _crop_screen_rect(self) -> QRectF:
        x1, y1, x2, y2 = self._dlg._state.crop_norm
        r = self._img_rect
        return QRectF(r.left() + x1 * r.width(), r.top() + y1 * r.height(), (x2 - x1) * r.width(), (y2 - y1) * r.height())

    def _hit_crop(self, pt: QPointF) -> str | None:
        sr = self._crop_screen_rect()
        hr = 16.0
        handles = {
            "nw": sr.topLeft(), "ne": sr.topRight(), "sw": sr.bottomLeft(), "se": sr.bottomRight(),
            "n": QPointF(sr.center().x(), sr.top()), "s": QPointF(sr.center().x(), sr.bottom()),
            "w": QPointF(sr.left(), sr.center().y()), "e": QPointF(sr.right(), sr.center().y()),
        }
        for name, hp in handles.items():
            if abs(pt.x() - hp.x()) <= hr and abs(pt.y() - hp.y()) <= hr:
                return name
        if sr.contains(pt):
            return "crop_move"
        return None

    def _hit_light(self, pt: QPointF) -> int:
        if self._dlg._state.relight_intensity <= 1e-3:
            return -1
        r = self._img_rect
        for idx, lt in enumerate(self._dlg._state.lights):
            if not lt.enabled:
                continue
            lx = r.left() + lt.x * r.width()
            ly = r.top() + lt.y * r.height()
            if math.hypot(pt.x() - lx, pt.y() - ly) <= 18.0:
                return idx
        return -1

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(self._dlg._bg_hex))
        if self._pix.isNull():
            p.end()
            return
        self._img_rect = self._compute_img_rect()
        p.drawPixmap(self._img_rect.toRect(), self._pix)

        # Crop overlay (visible only on Crop tab)
        if self._mode == "crop":
            sr = self._crop_screen_rect()
            ir = self._img_rect
            dim = QColor(5, 8, 15, 165)
            p.fillRect(QRectF(ir.left(), ir.top(), ir.width(), max(0.0, sr.top() - ir.top())), dim)
            p.fillRect(QRectF(ir.left(), sr.bottom(), ir.width(), max(0.0, ir.bottom() - sr.bottom())), dim)
            p.fillRect(QRectF(ir.left(), sr.top(), max(0.0, sr.left() - ir.left()), sr.height()), dim)
            p.fillRect(QRectF(sr.right(), sr.top(), max(0.0, ir.right() - sr.right()), sr.height()), dim)

            # Thirds grid
            p.setPen(QPen(QColor(255, 255, 255, 80), 1.0))
            for i in (1, 2):
                gx = sr.left() + sr.width() * i / 3.0
                gy = sr.top() + sr.height() * i / 3.0
                p.drawLine(QPointF(gx, sr.top()), QPointF(gx, sr.bottom()))
                p.drawLine(QPointF(sr.left(), gy), QPointF(sr.right(), gy))

            accent = QColor(self._dlg._accent_hex)
            p.setPen(QPen(accent, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sr)

            for hp in (
                sr.topLeft(), sr.topRight(), sr.bottomLeft(), sr.bottomRight(),
                QPointF(sr.center().x(), sr.top()), QPointF(sr.center().x(), sr.bottom()),
                QPointF(sr.left(), sr.center().y()), QPointF(sr.right(), sr.center().y()),
            ):
                p.setPen(QPen(QColor("#051122"), 1.2))
                p.setBrush(accent)
                p.drawEllipse(hp, 6.5, 6.5)

        # Relight draggable handles (visible on Adjust tab when intensity > 0)
        if self._mode == "adjust" and self._dlg._state.relight_intensity > 1e-3:
            r = self._img_rect
            for idx, lt in enumerate(self._dlg._state.lights):
                if not lt.enabled:
                    continue
                lx = r.left() + lt.x * r.width()
                ly = r.top() + lt.y * r.height()
                c = QColor(lt.color)
                p.setPen(QPen(QColor("#eef4fc"), 2.0))
                p.setBrush(QColor(c.red(), c.green(), c.blue(), 190))
                p.drawEllipse(QPointF(lx, ly), 13.0, 13.0)
                p.setPen(QColor("#051122"))
                p.setFont(QFont("Segoe UI Variable", 9, QFont.Weight.Bold))
                p.drawText(QRectF(lx - 13, ly - 13, 26, 26), Qt.AlignmentFlag.AlignCenter, str(idx + 1))

        # Active censor drag rectangle
        if self._active_censor is not None:
            x1, y1, x2, y2 = self._active_censor
            r = self._img_rect
            rect = QRectF(r.left() + x1 * r.width(), r.top() + y1 * r.height(), (x2 - x1) * r.width(), (y2 - y1) * r.height())
            p.setPen(QPen(QColor("#60a5e8"), 2.0, Qt.PenStyle.DashLine))
            p.setBrush(QColor(96, 165, 232, 45))
            p.drawRect(rect)

        # Active ink preview stroke
        if len(self._active_stroke) >= 2:
            r = self._img_rect
            path = QPainterPath()
            p0 = self._active_stroke[0]
            path.moveTo(r.left() + p0[0] * r.width(), r.top() + p0[1] * r.height())
            for nx, ny in self._active_stroke[1:]:
                path.lineTo(r.left() + nx * r.width(), r.top() + ny * r.height())
            col = QColor(self._dlg._ink_color)
            if self._dlg._ink_tool == "highlighter":
                col.setAlpha(120)
            p.setPen(QPen(col, max(2, self._dlg._ink_width), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        # Brush cursor circle preview on markup tab
        if self._mode == "markup" and self._hover_pos is not None and self._img_rect.contains(self._hover_pos):
            r_px = max(3.0, self._dlg._ink_width * 0.65)
            cc = QColor(self._dlg._ink_color)
            p.setPen(QPen(QColor("#ffffff"), 1.4))
            cc.setAlpha(60)
            p.setBrush(cc)
            p.drawEllipse(self._hover_pos, r_px, r_px)

        # Subtle drag-to-desktop hint
        p.setPen(QColor(150, 170, 200, 145))
        p.setFont(QFont("Segoe UI Variable", 8))
        p.drawText(
            QRectF(14, self.height() - 24, max(220, self.width() - 28), 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "Fotoğrafı sürükle (veya Ctrl+Shift) → Masaüstüne at",
        )

        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pt = event.position()
        if event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            if self._zoom > 1.01:
                self._drag_kind = "pan"
                self._drag_start = pt
                self._pan_start = QPointF(self._pan)
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return

        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier) and self._img_rect.contains(pt):
            self._drag_kind = "drag_out"
            self._drag_start = pt
            return

        if self._mode == "crop":
            hit = self._hit_crop(pt)
            if hit:
                self._dlg._push_undo()
                self._drag_kind = hit
                self._drag_start = pt
                x1, y1, x2, y2 = self._dlg._state.crop_norm
                self._box_start = QRectF(x1, y1, x2 - x1, y2 - y1)
                return
        elif self._mode == "adjust":
            li = self._hit_light(pt)
            if li >= 0:
                self._drag_kind = "light"
                self._active_light_idx = li
                return
        elif self._mode == "bg" and self._dlg._censor_draw_active:
            self._drag_kind = "censor"
            nx, ny = self._to_norm(pt)
            self._drag_start = QPointF(nx, ny)
            self._active_censor = (nx, ny, nx, ny)
            self.update()
            return
        elif self._mode == "markup":
            self._drag_kind = "markup"
            self._active_stroke = [self._to_norm(pt)]
            self.update()
            return

        if self._zoom <= 1.01 and self._img_rect.contains(pt) and self._mode in ("adjust", "filter", "bg"):
            self._drag_kind = "drag_out"
            self._drag_start = pt
            return

        if self._zoom > 1.01:
            self._drag_kind = "pan"
            self._drag_start = pt
            self._pan_start = QPointF(self._pan)

    def leaveEvent(self, _event) -> None:
        self._hover_pos = None
        if self._mode == "markup":
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pt = event.position()
        self._hover_pos = pt
        if self._drag_kind is None:
            if self._mode == "markup":
                self.update()
            return
        if self._drag_kind == "drag_out":
            if (pt - self._drag_start).manhattanLength() >= 10:
                self._drag_kind = None
                self._dlg._perform_drag_export()
            return
        if self._drag_kind == "pan":
            self._pan = self._pan_start + (pt - self._drag_start)
            self._clamp_pan()
            self.update()
        elif self._drag_kind == "light" and self._active_light_idx >= 0:
            nx, ny = self._to_norm(pt)
            lt = self._dlg._state.lights[self._active_light_idx]
            lt.x = nx
            lt.y = ny
            self._dlg._schedule_render()
        elif self._drag_kind == "censor":
            sx, sy = self._drag_start.x(), self._drag_start.y()
            ex, ey = self._to_norm(pt)
            self._active_censor = (min(sx, ex), min(sy, ey), max(sx, ex), max(sy, ey))
            self.update()
        elif self._drag_kind == "markup":
            self._active_stroke.append(self._to_norm(pt))
            self.update()
        elif self._drag_kind in ("crop_move", "n", "s", "e", "w", "nw", "ne", "sw", "se"):
            ir = self._img_rect
            dx = (pt.x() - self._drag_start.x()) / max(1.0, ir.width())
            dy = (pt.y() - self._drag_start.y()) / max(1.0, ir.height())
            b = self._box_start
            min_s = 0.08
            if self._drag_kind == "crop_move":
                nx = max(0.0, min(1.0 - b.width(), b.left() + dx))
                ny = max(0.0, min(1.0 - b.height(), b.top() + dy))
                self._dlg._state.crop_norm = (nx, ny, nx + b.width(), ny + b.height())
            else:
                left, top, right, bottom = b.left(), b.top(), b.right(), b.bottom()
                if "w" in self._drag_kind:
                    left = max(0.0, min(right - min_s, left + dx))
                if "e" in self._drag_kind:
                    right = min(1.0, max(left + min_s, right + dx))
                if "n" in self._drag_kind:
                    top = max(0.0, min(bottom - min_s, top + dy))
                if "s" in self._drag_kind:
                    bottom = min(1.0, max(top + min_s, bottom + dy))
                if self._ratio is not None:
                    iw, ih = self._dlg._preview_base.size
                    target_r = (iw / max(1.0, ih)) if self._ratio < 0 else self._ratio
                    norm_r = target_r / max(0.01, iw / max(1.0, ih))
                    nw = max(min_s, right - left)
                    nh = max(min_s, bottom - top)
                    if self._drag_kind in ("n", "s"):
                        nw = nh * norm_r
                        if nw > 1.0:
                            nw = 1.0
                            nh = max(min_s, nw / norm_r)
                        cx = (left + right) * 0.5
                        left = max(0.0, min(1.0 - nw, cx - nw * 0.5))
                        right = left + nw
                        if "n" in self._drag_kind:
                            top = max(0.0, bottom - nh)
                        else:
                            bottom = min(1.0, top + nh)
                    else:
                        nh = nw / max(0.01, norm_r)
                        if nh > 1.0:
                            nh = 1.0
                            nw = max(min_s, nh * norm_r)
                        if self._drag_kind in ("e", "w"):
                            cy = (top + bottom) * 0.5
                            top = max(0.0, min(1.0 - nh, cy - nh * 0.5))
                            bottom = top + nh
                        elif "n" in self._drag_kind:
                            top = max(0.0, bottom - nh)
                            nw = min(nw, (bottom - top) * norm_r)
                        else:
                            bottom = min(1.0, top + nh)
                            nw = min(nw, (bottom - top) * norm_r)
                        if "w" in self._drag_kind:
                            left = max(0.0, right - nw)
                        else:
                            right = min(1.0, left + nw)
                self._dlg._state.crop_norm = (left, top, right, bottom)
            self.update()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        if self._drag_kind == "censor" and self._active_censor:
            x1, y1, x2, y2 = self._active_censor
            if (x2 - x1) > 0.015 and (y2 - y1) > 0.015:
                self._dlg._push_undo()
                self._dlg._state.censor_regions.append({
                    "box_norm": (x1, y1, x2, y2),
                    "mode": self._dlg._censor_mode,
                    "strength": self._dlg._censor_strength,
                })
                self._dlg._schedule_render()
        elif self._drag_kind == "markup" and len(self._active_stroke) >= 2:
            self._dlg._push_undo()
            self._dlg._state.markup_strokes.append({
                "tool": self._dlg._ink_tool,
                "color": self._dlg._ink_color,
                "width": self._dlg._ink_width,
                "points": list(self._active_stroke),
            })
            self._dlg._schedule_render()
        self._active_censor = None
        self._active_stroke = []
        self._drag_kind = None
        self._active_light_idx = -1
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.set_zoom(self._zoom + (0.15 if event.angleDelta().y() > 0 else -0.15))
        event.accept()


class PhotoStudioDialog(QDialog):
    def __init__(
        self,
        image_path: Path,
        initial_tab: str = "crop",
        parent: QWidget | None = None,
        theme: str = "muta-blue",
        auto_censor: bool = False,
        window_size: str = "fullscreen",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Fotoğraf Stüdyosu — {image_path.name}")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self._window_size = (window_size or "fullscreen").strip().lower()
        self._first_show = True
        self.setMinimumSize(860, 560)
        pal = get_palette(theme)
        self._accent_hex = pal["accent"]
        self._bg_hex = "#060911" if theme != "light" else pal["bg"]
        sidebar_bg = "#0c1424" if theme in ("muta-blue", "summit", "winter") else pal["inspector"]
        self.setStyleSheet(self._compose_qss(theme, pal, sidebar_bg))

        self.result_state: PhotoEditState | None = None
        self.result_overwrite: bool = False

        self._image_path = image_path
        self._full_base = ImageOps.exif_transpose(Image.open(image_path)).convert("RGBA")
        self._preview_base = self._full_base.copy()
        self._preview_base.thumbnail((960, 960), Image.Resampling.LANCZOS)
        self._thumb_small = self._full_base.copy()
        self._thumb_small.thumbnail((160, 120), Image.Resampling.LANCZOS)

        self._cached_normal: np.ndarray | None = None
        self._cached_matte: Image.Image | None = None
        self._state = PhotoEditState()
        self._undo_stack: list[PhotoEditState] = []
        self._redo_stack: list[PhotoEditState] = []
        self._showing_original = False

        # Sub-tool states
        self._censor_draw_active = bool(auto_censor)
        self._censor_mode = "blur"
        self._censor_strength = 20
        self._ink_tool = "pen"
        self._ink_color = "#60a5e8"
        self._ink_width = 5
        self._state_sliders: list[tuple[QSlider, QLabel, object]] = []
        self._chk_upscale: QCheckBox | None = None
        self._bg_combo: QComboBox | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Unified Frameless Top Bar (Windows Photos style — no OS grey bar)
        topbar = _UnifiedTopBar(self, self)
        tl = QHBoxLayout(topbar)
        tl.setContentsMargins(14, 0, 8, 0)
        tl.setSpacing(5)

        self._title_dot = QLabel("●")
        self._title_dot.setStyleSheet(f"color: {pal['accent']}; font-size: 11px; margin-right: 4px;")
        tl.addWidget(self._title_dot)

        title_lbl = QLabel(f"Fotoğraf Stüdyosu — {image_path.name}")
        title_lbl.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        tl.addWidget(title_lbl)

        tl.addStretch()

        self._btn_undo = QPushButton("↶")
        self._btn_undo.setToolTip("Geri Al (Ctrl+Z)")
        self._btn_undo.clicked.connect(self._undo)
        self._btn_redo = QPushButton("↷")
        self._btn_redo.setToolTip("İleri Al (Ctrl+Y)")
        self._btn_redo.clicked.connect(self._redo)
        self._btn_orig = QPushButton("Orijinal")
        self._btn_orig.setCheckable(True)
        self._btn_orig.toggled.connect(self._toggle_original)
        btn_reset = QPushButton("Sıfırla")
        btn_reset.clicked.connect(self._reset_all)
        self._chk_overwrite = QCheckBox("Üstüne Yaz")
        btn_save = QPushButton("Kaydet")
        btn_save.setObjectName("Primary")
        btn_save.clicked.connect(self._confirm)

        b_min = QPushButton("—")
        b_min.setFixedSize(28, 28)
        b_min.setObjectName("WinClose")
        b_min.clicked.connect(self.showMinimized)

        b_max = QPushButton("□")
        b_max.setFixedSize(28, 28)
        b_max.setObjectName("WinClose")
        b_max.clicked.connect(lambda: self.showNormal() if self.isMaximized() else self.showMaximized())

        b_cls = QPushButton("×")
        b_cls.setFixedSize(28, 28)
        b_cls.setObjectName("WinClose")
        b_cls.clicked.connect(self.reject)

        for w in (self._btn_undo, self._btn_redo, self._btn_orig, btn_reset, self._chk_overwrite, btn_save, b_min, b_max, b_cls):
            tl.addWidget(w)
        root.addWidget(topbar)

        # Body: Canvas + Right Sidebar
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self._canvas = _StudioCanvas(self)
        body.addWidget(self._canvas, 1)

        side = QWidget()
        side.setObjectName("SidePanel")
        side.setFixedWidth(356)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 10, 10, 4)
        sl.setSpacing(10)

        # Floating rounded mode-tab island card (Windows Photos style)
        tab_card = QFrame()
        tab_card.setObjectName("IslandCard")
        tab_lay = QHBoxLayout(tab_card)
        tab_lay.setContentsMargins(5, 5, 5, 5)
        tab_lay.setSpacing(3)
        self._tab_btns: dict[str, QPushButton] = {}
        for tid, label in zip(_TAB_IDS, _TAB_NAMES):
            b = QPushButton(label)
            b.setObjectName("TabBtn")
            b.setCheckable(True)
            b.setStyleSheet("padding: 6px 6px; font-size: 11px; font-weight: 600;")
            b.clicked.connect(lambda _=False, t=tid: self._select_tab(t))
            tab_lay.addWidget(b, 1)
            self._tab_btns[tid] = b
        sl.addWidget(tab_card)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setStyleSheet("background: transparent;")
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent;")
        self._stack.addWidget(self._build_crop_tab())
        self._stack.addWidget(self._build_adjust_tab())
        self._stack.addWidget(self._build_filter_tab())
        self._stack.addWidget(self._build_bg_tab())
        self._stack.addWidget(self._build_markup_tab())
        scroll.setWidget(self._stack)
        sl.addWidget(scroll, 1)
        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch()
        grip_row.addWidget(QSizeGrip(self))
        sl.addLayout(grip_row)
        body.addWidget(side)
        root.addLayout(body, 1)

        self._select_tab(initial_tab if initial_tab in _TAB_IDS else "crop")
        self.apply_window_size(self._window_size)
        self._schedule_render()

    def _compose_qss(self, theme: str, pal: dict[str, str], sidebar_bg: str) -> str:
        return (
            build_dialog_stylesheet(theme)
            + f"\nQDialog {{ border: 1px solid {pal['hairline_strong']}; border-radius: 12px; }}"
            + f"\nQWidget#SidePanel {{ background-color: {sidebar_bg}; border-left: 1px solid {pal['hairline_strong']}; }}"
            + f"\nQFrame#IslandCard {{ background-color: {pal['card']}; border: 1px solid {pal['hairline']}; border-radius: 14px; }}"
            + "\nQWidget#IslandBody, QWidget#TabPage, QSlider, QLabel { background: transparent; }"
            + "\nQFrame#IslandCard QLabel, QFrame#IslandCard QSlider, QFrame#IslandCard QCheckBox { background: transparent; }"
            + f"\nQToolButton {{ background: {pal['raised']}; color: {pal['text']}; border: 1px solid {pal['hairline']}; border-radius: 10px; padding: 4px; font-size: 10.5px; font-weight: 600; }}"
            + f"\nQToolButton:hover {{ background: {pal['hover']}; border-color: {pal['hairline_strong']}; }}"
            + f"\nQToolButton:checked {{ background: {pal['accent_soft']}; border: 1.5px solid {pal['accent_border']}; color: {pal['accent_text']}; }}"
        )

    def _perform_drag_export(self) -> None:
        if getattr(self, "_drag_export_busy", False):
            return
        self._drag_export_busy = True
        box: dict = {"path": None, "done": False}
        state_copy = copy.deepcopy(self._state)
        base_copy = self._full_base.copy()
        out_dir = Path(tempfile.gettempdir()) / "Muta_DragOut"
        out_dir.mkdir(parents=True, exist_ok=True)
        dest = out_dir / f"{self._image_path.stem}_edited.png"

        def _render_bg() -> None:
            try:
                matte = None
                if state_copy.bg_mode != "none":
                    matte = ImageEngine.compute_alpha_matte(base_copy)
                out_im = render_photo_studio(base_copy, state_copy, cached_matte=matte)
                out_im.save(dest, format="PNG")
                box["path"] = dest
            except Exception:
                box["path"] = None
            finally:
                box["done"] = True

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        t = threading.Thread(target=_render_bg, daemon=True)
        t.start()
        try:
            while not box["done"]:
                QApplication.processEvents()
                time.sleep(0.02)
        finally:
            QApplication.restoreOverrideCursor()

        try:
            out_path: Path | None = box["path"]
            if out_path is not None and out_path.exists():
                drag = QDrag(self)
                mime = QMimeData()
                mime.setUrls([QUrl.fromLocalFile(str(out_path))])
                drag.setMimeData(mime)
                thumb = _pil_to_pix(self._thumb_small).scaled(
                    112, 84, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                if not thumb.isNull():
                    drag.setPixmap(thumb)
                    drag.setHotSpot(QPoint(thumb.width() // 2, thumb.height() // 2))
                drag.exec(Qt.DropAction.CopyAction)
        finally:
            self._drag_export_busy = False

    def apply_window_size(self, mode: str) -> None:
        m = (mode or "fullscreen").strip().lower()
        if m not in ("compact", "large", "fullscreen"):
            m = "fullscreen"
        self._window_size = m
        screen = QGuiApplication.primaryScreen()
        if m == "fullscreen":
            if screen is not None:
                self.setGeometry(screen.availableGeometry())
            self.showMaximized()
            return
        if self.isMaximized():
            self.showNormal()
        if screen is not None:
            avail = screen.availableGeometry()
            if m == "large":
                w = min(1340, max(860, avail.width() - 40))
                h = min(840, max(560, avail.height() - 40))
            else:
                w = min(960, max(860, avail.width() - 60))
                h = min(640, max(560, avail.height() - 60))
            x = avail.x() + max(0, (avail.width() - w) // 2)
            y = avail.y() + max(0, (avail.height() - h) // 2)
            self.setGeometry(x, y, w, h)
        else:
            self.resize(1340, 840) if m == "large" else self.resize(960, 640)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _set_dwm_rounded_corners(int(self.winId()))
        if getattr(self, "_first_show", False):
            self._first_show = False
            QTimer.singleShot(0, lambda: self.apply_window_size(self._window_size))

    def apply_theme(self, theme: str) -> None:
        pal = get_palette(theme)
        self._accent_hex = pal["accent"]
        self._bg_hex = "#060911" if theme != "light" else pal["bg"]
        sidebar_bg = "#0c1424" if theme in ("muta-blue", "summit", "winter") else pal["inspector"]
        self.setStyleSheet(self._compose_qss(theme, pal, sidebar_bg))
        if getattr(self, "_title_dot", None) is not None:
            self._title_dot.setStyleSheet(f"color: {pal['accent']}; font-size: 11px; margin-right: 4px;")
        self._canvas.update()
        self.update()

    def _push_undo(self) -> None:
        self._undo_stack.append(copy.deepcopy(self._state))
        if len(self._undo_stack) > 25:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _invalidate_geo_caches(self) -> None:
        self._cached_matte = None
        self._cached_normal = None

    def _sync_ui_from_state(self) -> None:
        st = self._state
        for sl, vl, getter in getattr(self, "_state_sliders", []):
            try:
                val = int(round(getter(st)))
                sl.blockSignals(True)
                sl.setValue(val)
                sl.blockSignals(False)
                vl.setText(str(val))
            except Exception:
                pass
        for k, b in getattr(self, "_filter_btns", {}).items():
            b.setChecked(k == st.filter_id)
        for k, b in getattr(self, "_relight_btns", {}).items():
            b.setChecked(k == st.relight_preset)
        for k, b in getattr(self, "_bg_mode_btns", {}).items():
            b.setChecked(k == st.bg_mode)
        if getattr(self, "_bg_combo", None) is not None:
            idx = self._bg_combo.findData(st.bg_mode)
            if idx >= 0:
                self._bg_combo.blockSignals(True)
                self._bg_combo.setCurrentIndex(idx)
                self._bg_combo.blockSignals(False)
        if getattr(self, "_chk_upscale", None) is not None:
            self._chk_upscale.blockSignals(True)
            self._chk_upscale.setChecked(bool(st.upscale_2x))
            self._chk_upscale.blockSignals(False)

    def _undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(copy.deepcopy(self._state))
        self._state = self._undo_stack.pop()
        self._invalidate_geo_caches()
        self._sync_ui_from_state()
        self._schedule_render()

    def _redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(copy.deepcopy(self._state))
        self._state = self._redo_stack.pop()
        self._invalidate_geo_caches()
        self._sync_ui_from_state()
        self._schedule_render()

    def _reset_all(self) -> None:
        self._push_undo()
        self._state = PhotoEditState()
        self._invalidate_geo_caches()
        self._sync_ui_from_state()
        self._schedule_render()

    def _toggle_original(self, checked: bool) -> None:
        self._showing_original = checked
        if checked:
            self._canvas.set_pixmap(_pil_to_pix(self._preview_base))
        else:
            self._schedule_render()

    def _select_tab(self, tab_id: str) -> None:
        for tid, btn in self._tab_btns.items():
            btn.setChecked(tid == tab_id)
        self._stack.setCurrentIndex(_TAB_IDS.index(tab_id))
        self._canvas.set_mode(tab_id)
        self._schedule_render()

    def _schedule_render(self) -> None:
        if self._showing_original:
            return
        base = self._preview_base
        # On Crop tab, show uncropped base so handles stay aligned with full frame
        if self._canvas._mode == "crop":
            tmp_state = copy.deepcopy(self._state)
            tmp_state.crop_norm = (0.0, 0.0, 1.0, 1.0)
            out = render_photo_studio(base, tmp_state, cached_normal=self._cached_normal, cached_matte=self._cached_matte)
        else:
            if self._state.relight_intensity > 1e-3 and self._cached_normal is None:
                arr = np.asarray(base.convert("RGB"), dtype=np.float32) / 255.0
                self._cached_normal = compute_normal_map(arr)
            if self._state.bg_mode != "none" and self._cached_matte is None:
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    self._cached_matte = ImageEngine.compute_alpha_matte(base)
                except Exception:
                    self._cached_matte = None
                finally:
                    QApplication.restoreOverrideCursor()
            out = render_photo_studio(base, self._state, cached_normal=self._cached_normal, cached_matte=self._cached_matte)
        self._canvas.set_pixmap(_pil_to_pix(out))

    # --- Helper for labeled slider ---
    def _make_slider(self, parent_lay: QVBoxLayout, label: str, lo: int, hi: int, val: int, on_change, state_getter=None) -> QSlider:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 2, 0)
        tl = QLabel(label)
        vl = QLabel(str(val))
        vl.setObjectName("Muted")
        vl.setMinimumWidth(30)
        vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(tl)
        row.addStretch()
        row.addWidget(vl)
        parent_lay.addLayout(row)
        sl = _NoWheelSlider(Qt.Orientation.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(val)
        sl.sliderPressed.connect(self._push_undo)
        sl.valueChanged.connect(lambda v: (vl.setText(str(v)), on_change(v)))
        if state_getter is not None:
            self._state_sliders.append((sl, vl, state_getter))
        parent_lay.addWidget(sl)
        return sl

    # --- Tab 1: Crop & Straighten ---
    def _build_crop_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TabPage")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 6, 8)
        lay.setSpacing(10)

        c1, l1 = _make_island_card("DÖNDÜR & AYNA")
        row = QHBoxLayout()
        b_rot = QPushButton("↻ 90°")
        b_rot.clicked.connect(lambda: (self._push_undo(), setattr(self._state, "rotate_deg", (self._state.rotate_deg + 90) % 360), self._invalidate_geo_caches(), self._schedule_render()))
        b_fh = QPushButton("⇄ Yatay")
        b_fh.clicked.connect(lambda: (self._push_undo(), setattr(self._state, "flip_h", not self._state.flip_h), self._invalidate_geo_caches(), self._schedule_render()))
        b_fv = QPushButton("⇅ Dikey")
        b_fv.clicked.connect(lambda: (self._push_undo(), setattr(self._state, "flip_v", not self._state.flip_v), self._invalidate_geo_caches(), self._schedule_render()))
        row.addWidget(b_rot); row.addWidget(b_fh); row.addWidget(b_fv)
        l1.addLayout(row)
        self._make_slider(
            l1,
            "Düzleştir (°)",
            -45,
            45,
            0,
            lambda v: (setattr(self._state, "straighten_deg", float(v)), self._invalidate_geo_caches(), self._schedule_render()),
            state_getter=lambda s: s.straighten_deg,
        )
        lay.addWidget(c1)

        c2, l2 = _make_island_card("EN-BOY ORANI")
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, (lbl, ratio) in enumerate(_ASPECT_RATIOS):
            btn = QPushButton(lbl)
            btn.setIcon(_aspect_icon(ratio, self._accent_hex))
            btn.setIconSize(QSize(18, 18))
            btn.setStyleSheet("text-align: left; padding: 6px 8px; font-size: 11.5px;")
            btn.clicked.connect(lambda _=False, r=ratio: self._canvas.set_aspect_ratio(r))
            grid.addWidget(btn, i // 2, i % 2)
        l2.addLayout(grid)
        lay.addWidget(c2)

        c3, l3 = _make_island_card("GÖRÜNÜM")
        self._make_slider(l3, "Yakınlaştır (%)", 70, 350, 100, lambda v: self._canvas.set_zoom(v / 100.0))
        lay.addWidget(c3)
        lay.addStretch()
        return w

    # --- Tab 2: Enhance & Relight (Floating Island Cards) ---
    def _build_adjust_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TabPage")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 6, 8)
        lay.setSpacing(10)

        sec_auto = _CollapsibleSection("OTOMATİK GELİŞTİR", expanded=True)
        self._make_slider(sec_auto.body_layout, "✦  Otomatik Yoğunluk", 0, 100, 0, lambda v: (setattr(self._state, "auto_enhance", v / 100.0), self._schedule_render()), state_getter=lambda s: s.auto_enhance * 100.0)
        lay.addWidget(sec_auto)

        sec_light = _CollapsibleSection("IŞIK", expanded=True)
        for key, title, lo, hi in [
            ("brightness", "☀  Parlaklık", -100, 100),
            ("exposure", "◐  Pozlama", -100, 100),
            ("contrast", "◑  Kontrast", -100, 100),
            ("highlights", "△  Parlak Alanlar", -100, 100),
            ("shadows", "▽  Gölgeler", -100, 100),
            ("vignette", "◎  Vinyet", 0, 100),
        ]:
            self._make_slider(sec_light.body_layout, title, lo, hi, 0, lambda v, k=key: (setattr(self._state, k, float(v)), self._schedule_render()), state_getter=lambda s, k=key: getattr(s, k))
        lay.addWidget(sec_light)

        sec_color = _CollapsibleSection("RENK & NETLİK", expanded=False)
        for key, title, lo, hi in [
            ("saturation", "◈  Doygunluk", -100, 100),
            ("warmth", "♨  Sıcaklık", -100, 100),
            ("sharpness", "◇  Keskinlik", 0, 100),
        ]:
            self._make_slider(sec_color.body_layout, title, lo, hi, 0, lambda v, k=key: (setattr(self._state, k, float(v)), self._schedule_render()), state_getter=lambda s, k=key: getattr(s, k))
        lay.addWidget(sec_color)

        sec_relight = _CollapsibleSection("IŞIKLANDIRMA (RELIGHT)", expanded=True)
        self._relight_btns: dict[str, QToolButton] = {}
        pgrid = QGridLayout(); pgrid.setSpacing(6)
        rl_base_arr = np.asarray(self._thumb_small.convert("RGB"), dtype=np.float32) / 255.0
        rl_norm = compute_normal_map(rl_base_arr)
        for i, (pid, (label, intensity, nodes)) in enumerate(RELIGHT_PRESETS.items()):
            tb = QToolButton()
            tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tb.setText(label)
            tb.setCheckable(True)
            tb.setIconSize(QSize(74, 50))
            tb.setFixedSize(86, 78)
            st_prev = PhotoEditState()
            st_prev.relight_preset = pid
            st_prev.relight_intensity = intensity
            if nodes:
                st_prev.lights = [RelightNode(enabled=en, x=x, y=y, color=col, brightness=br, softness=sf) for en, x, y, col, br, sf in nodes]
            im_prev = render_photo_studio(self._thumb_small, st_prev, cached_normal=rl_norm)
            tb.setIcon(QIcon(_pil_to_pix(im_prev)))
            tb.clicked.connect(lambda _=False, p=pid, inten=intensity, nd=nodes: self._apply_relight_preset(p, inten, nd))
            self._relight_btns[pid] = tb
            pgrid.addWidget(tb, i // 3, i % 3)
        sec_relight.body_layout.addLayout(pgrid)
        self._relight_slider = self._make_slider(sec_relight.body_layout, "Işık Yoğunluğu", 0, 100, 0, lambda v: (setattr(self._state, "relight_intensity", v / 100.0), self._schedule_render()), state_getter=lambda s: s.relight_intensity * 100.0)
        hint = QLabel("İpucu: Yoğunluk > 0 iken fotoğraftaki 1-2-3 ışık toplarını sürükle.")
        hint.setWordWrap(True); hint.setObjectName("Muted"); sec_relight.body_layout.addWidget(hint)
        lay.addWidget(sec_relight)
        lay.addStretch()
        return w

    def _apply_relight_preset(self, pid: str, intensity: float, nodes: list) -> None:
        self._push_undo()
        self._state.relight_preset = pid
        self._state.relight_intensity = intensity
        for k, btn in getattr(self, "_relight_btns", {}).items():
            btn.setChecked(k == pid)
        sl = getattr(self, "_relight_slider", None)
        if sl is not None:
            sl.blockSignals(True)
            sl.setValue(int(round(intensity * 100)))
            sl.blockSignals(False)
        if nodes:
            self._state.lights = [
                RelightNode(enabled=en, x=x, y=y, color=col, brightness=br, softness=sf)
                for en, x, y, col, br, sf in nodes
            ]
        self._schedule_render()

    # --- Tab 3: Filters (3-Column Visual Island Card) ---
    def _build_filter_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TabPage")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 2, 6, 8)
        lay.setSpacing(10)

        c1, l1 = _make_island_card("YOĞUNLUK")
        self._make_slider(l1, "Filtre Yoğunluğu", 0, 100, 100, lambda v: (setattr(self._state, "filter_strength", v / 100.0), self._schedule_render()), state_getter=lambda s: s.filter_strength * 100.0)
        lay.addWidget(c1)

        c2, l2 = _make_island_card("STİLLER")
        arr = np.asarray(self._thumb_small.convert("RGB"), dtype=np.float32) / 255.0
        self._filter_btns: dict[str, QToolButton] = {}
        grid = QGridLayout(); grid.setSpacing(6)
        for i, (fid, label) in enumerate(FILTER_PRESETS):
            f_arr = apply_filter_preset(arr, fid, 1.0)
            f_im = Image.fromarray((np.clip(f_arr, 0, 1) * 255).astype(np.uint8), mode="RGB")
            btn = QToolButton()
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setText(label)
            btn.setCheckable(True)
            btn.setChecked(fid == self._state.filter_id)
            btn.setIcon(QIcon(_pil_to_pix(f_im)))
            btn.setIconSize(QSize(74, 52))
            btn.setFixedSize(86, 80)
            btn.clicked.connect(lambda _=False, f=fid: self._select_filter(f))
            self._filter_btns[fid] = btn
            grid.addWidget(btn, i // 3, i % 3)
        l2.addLayout(grid)
        lay.addWidget(c2)
        lay.addStretch()
        return w

    def _select_filter(self, fid: str) -> None:
        self._push_undo()
        self._state.filter_id = fid
        for k, b in getattr(self, "_filter_btns", {}).items():
            b.setChecked(k == fid)
        self._schedule_render()

    # --- Tab 4: Background & Censor (Directly Visible Mode Cards) ---
    def _build_bg_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TabPage")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        s = QLabel("ARKA PLAN (AI)"); s.setObjectName("Section"); lay.addWidget(s)
        bg_combo = QComboBox()
        self._bg_combo = bg_combo
        bg_modes = [
            ("Değiştirme", "none"),
            ("Kaldır (PNG)", "remove"),
            ("Bulanıklaştır", "blur"),
            ("Düz Renk", "color"),
            ("Özel Görsel", "image"),
        ]
        for label, val in bg_modes:
            bg_combo.addItem(label, val)
        bg_combo.hide()

        self._bg_mode_btns: dict[str, QPushButton] = {}
        mgrid = QGridLayout(); mgrid.setSpacing(6)
        def _set_bg(val: str) -> None:
            self._state.bg_mode = val
            for k, b in self._bg_mode_btns.items():
                b.setChecked(k == val)
            idx = next((ii for ii, (_, vv) in enumerate(bg_modes) if vv == val), 0)
            bg_combo.blockSignals(True)
            bg_combo.setCurrentIndex(idx)
            bg_combo.blockSignals(False)
            self._schedule_render()

        for i, (label, val) in enumerate(bg_modes):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(val == self._state.bg_mode)
            b.clicked.connect(lambda _=False, v=val: _set_bg(v))
            self._bg_mode_btns[val] = b
            mgrid.addWidget(b, i // 2, i % 2)
        lay.addLayout(mgrid)
        bg_combo.currentIndexChanged.connect(lambda: _set_bg(str(bg_combo.currentData())))

        sw_row = QHBoxLayout(); sw_row.setSpacing(4)
        for c in _BG_SWATCHES:
            b = QPushButton("")
            b.setFixedSize(22, 22)
            b.setStyleSheet(f"background:{c}; border:1px solid rgba(255,255,255,0.28); border-radius:6px; padding:0;")
            b.clicked.connect(lambda _=False, hx=c: (setattr(self._state, "bg_color", hx), bg_combo.setCurrentIndex(3), self._schedule_render()))
            sw_row.addWidget(b)
        lay.addLayout(sw_row)

        b_col = QPushButton("Özel Renk Seç…")
        b_col.clicked.connect(lambda: self._pick_bg_color(bg_combo))
        b_img = QPushButton("Arka Plan Görseli Seç…")
        b_img.clicked.connect(lambda: self._pick_bg_image(bg_combo))
        lay.addWidget(b_col); lay.addWidget(b_img)

        self._make_slider(lay, "Arka Plan Bulanıklığı", 4, 50, 18, lambda v: (setattr(self._state, "bg_blur_radius", int(v)), self._schedule_render()), state_getter=lambda s: s.bg_blur_radius)

        s2 = QLabel("SANSÜRLEME (KUTU ÇİZ)"); s2.setObjectName("Section"); lay.addWidget(s2)
        chk_cen = QCheckBox("Sansür kutusu çizme aktif")
        chk_cen.setChecked(self._censor_draw_active)
        chk_cen.toggled.connect(lambda c: setattr(self, "_censor_draw_active", c))
        lay.addWidget(chk_cen)
        cm = QComboBox()
        cm.addItem("Bulanıklaştır", "blur"); cm.addItem("Pikselleştir", "pixelate"); cm.addItem("Siyah Kutu", "black")
        cm.currentIndexChanged.connect(lambda: setattr(self, "_censor_mode", str(cm.currentData())))
        lay.addWidget(cm)
        self._make_slider(lay, "Sansür Gücü", 6, 48, 20, lambda v: setattr(self, "_censor_strength", int(v)))
        b_clr = QPushButton("Sansürleri Temizle")
        b_clr.clicked.connect(lambda: (self._push_undo(), self._state.censor_regions.clear(), self._schedule_render()))
        lay.addWidget(b_clr)
        lay.addStretch()
        return w

    def _pick_bg_color(self, combo: QComboBox) -> None:
        c = QColorDialog.getColor(QColor(self._state.bg_color), self, "Arka Plan Rengi")
        if c.isValid():
            self._state.bg_color = c.name()
            combo.setCurrentIndex(3)
            self._schedule_render()

    def _pick_bg_image(self, combo: QComboBox) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Arka Plan Görseli", "", "Görseller (*.png *.jpg *.jpeg *.webp *.bmp)")
        if p:
            self._state.bg_image_path = p
            combo.setCurrentIndex(4)
            self._schedule_render()

    # --- Tab 5: Markup / Draw ---
    def _build_markup_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("TabPage")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        s = QLabel("ÇİZİM ARACI"); s.setObjectName("Section"); lay.addWidget(s)
        row = QHBoxLayout()
        b_pen = QPushButton("Kalem")
        b_hl = QPushButton("Fosforlu")
        b_pen.clicked.connect(lambda: setattr(self, "_ink_tool", "pen"))
        b_hl.clicked.connect(lambda: setattr(self, "_ink_tool", "highlighter"))
        row.addWidget(b_pen); row.addWidget(b_hl)
        lay.addLayout(row)

        s2 = QLabel("RENK"); s2.setObjectName("Section"); lay.addWidget(s2)
        sw = QHBoxLayout(); sw.setSpacing(6)
        for c in _INK_SWATCHES:
            b = QPushButton("")
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background:{c}; border:1px solid rgba(255,255,255,0.35); border-radius:13px; padding:0;")
            b.clicked.connect(lambda _=False, hx=c: setattr(self, "_ink_color", hx))
            sw.addWidget(b)
        lay.addLayout(sw)

        self._make_slider(lay, "Kalınlık", 2, 24, 5, lambda v: setattr(self, "_ink_width", int(v)))
        b_clr = QPushButton("Çizimleri Temizle")
        b_clr.clicked.connect(lambda: (self._push_undo(), self._state.markup_strokes.clear(), self._schedule_render()))
        lay.addWidget(b_clr)
        lay.addStretch()
        return w

    def _confirm(self) -> None:
        self.result_state = copy.deepcopy(self._state)
        self.result_overwrite = self._chk_overwrite.isChecked()
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() == Qt.Key.Key_Z:
                self._undo(); return
            if event.key() == Qt.Key.Key_Y:
                self._redo(); return
        if event.key() == Qt.Key.Key_Escape:
            self.reject(); return
        super().keyPressEvent(event)
