from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRectF, QThread, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSlider,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from muta.core.toolchain import Toolchain
from muta.ui.theme import build_dialog_stylesheet, get_palette

_NUM_FRAMES = 8
_ZOOM_LEVELS = (1, 2, 4, 8, 16, 32)
_DEFAULT_FPS = 30.0
_SEC_STEPS = (0.5, 1.0, 2.0, 5.0, 10.0)
_FRAME_STEPS = (1, 5, 10, 20)

_DIALOG_QSS = build_dialog_stylesheet("muta-blue")


def _fmt_time(sec: float, tenths: bool = False) -> str:
    s = max(0.0, sec)
    mins = int(s // 60)
    rem = s - mins * 60
    whole = int(rem)
    if tenths:
        dec = int((rem - whole) * 10)
        return f"{mins:02d}:{whole:02d}.{dec}"
    hrs, mins = divmod(mins, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{whole:02d}"
    return f"{mins:02d}:{whole:02d}"


def _fmt_sec_step(step: float) -> str:
    if float(step).is_integer():
        return f"{int(step)} sn"
    return f"{step:.1f} sn"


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


def _find_ffmpeg() -> str | None:
    try:
        tc = Toolchain()
        status = tc.status()
        ff = status.get("ffmpeg")
        if ff and ff.available and ff.path:
            return ff.path
    except Exception:
        pass
    import shutil

    return shutil.which("ffmpeg")


class _TitleBarWidget(QWidget):
    def __init__(self, title_text: str, on_close, parent: QWidget | None = None, accent_hex: str = "#60a5e8", text_hex: str = "#eef4fc") -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(44)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 10, 0)
        lay.setSpacing(8)

        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color: {accent_hex}; font-size: 11px;")
        lay.addWidget(self._dot)

        self._title_lbl = QLabel(title_text)
        self._title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {text_hex};")
        lay.addWidget(self._title_lbl, 1)

        min_btn = QPushButton("—")
        min_btn.setObjectName("WinClose")
        min_btn.setFixedSize(30, 30)
        min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        min_btn.clicked.connect(lambda: self.window().showMinimized() if self.window() is not None else None)
        lay.addWidget(min_btn)

        max_btn = QPushButton("□")
        max_btn.setObjectName("WinClose")
        max_btn.setFixedSize(30, 30)
        max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        max_btn.clicked.connect(self._toggle_maximize)
        lay.addWidget(max_btn)

        close_btn = QPushButton("×")
        close_btn.setObjectName("WinClose")
        close_btn.setFixedSize(30, 30)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(on_close)
        lay.addWidget(close_btn)

    def _toggle_maximize(self) -> None:
        win = self.window()
        if win is None:
            return
        if win.isMaximized():
            win.showNormal()
        else:
            win.showMaximized()

    def mouseDoubleClickEvent(self, _event: QMouseEvent) -> None:
        self._toggle_maximize()

    def apply_theme(self, accent_hex: str, text_hex: str) -> None:
        self._dot.setStyleSheet(f"color: {accent_hex}; font-size: 11px;")
        self._title_lbl.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {text_hex};")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            if win is not None and win.windowHandle() is not None:
                win.windowHandle().startSystemMove()
                event.accept()
                return
        super().mousePressEvent(event)


class _FrameExtractWorker(QThread):
    frame_ready = Signal(int, QPixmap)

    def __init__(self, media_path: Path, duration: float, count: int = _NUM_FRAMES, parent=None) -> None:
        super().__init__(parent)
        self._media_path = media_path
        self._duration = max(0.5, duration)
        self._count = count
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        ffmpeg = _find_ffmpeg()
        if not ffmpeg or not self._media_path.is_file():
            return
        kw: dict = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "stdin": subprocess.DEVNULL,
        }
        if sys.platform == "win32":
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW

        for i in range(self._count):
            if self._cancelled:
                return
            t = (self._duration * i) / max(1, self._count - 1)
            if i == self._count - 1:
                t = max(0.0, self._duration - 0.15)
            cmd = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{t:.2f}",
                "-i",
                str(self._media_path),
                "-frames:v",
                "1",
                "-vf",
                "scale=320:-1",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "-",
            ]
            try:
                proc = subprocess.run(cmd, timeout=6, **kw)
                if proc.returncode == 0 and proc.stdout:
                    pix = QPixmap()
                    if pix.loadFromData(proc.stdout, "PNG") and not pix.isNull():
                        self.frame_ready.emit(i, pix)
            except Exception:
                continue


class _FilmstripTrimmer(QWidget):
    rangeChanged = Signal(float, float, str)  # start_sec, end_sec, active_handle
    seekRequested = Signal(float)
    zoomRequested = Signal(int)  # +1 or -1

    def __init__(self, duration: float, count: int = _NUM_FRAMES, parent: QWidget | None = None, accent_hex: str = "#60a5e8") -> None:
        super().__init__(parent)
        self._accent_hex = accent_hex
        self._duration = max(0.5, duration)
        self._count = count
        self._frames: list[QPixmap | None] = [None] * count
        self._start = 0.0
        self._end = self._duration
        self._playhead = 0.0
        self._hover_sec: float | None = None
        self._zoom = 1
        self._base_width = 660
        self._dragging: str | None = None
        self.setFixedHeight(98)
        self.setFixedWidth(self._base_width)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

    @property
    def zoom(self) -> int:
        return self._zoom

    @property
    def playhead_sec(self) -> float:
        return self._playhead

    @property
    def hover_sec(self) -> float | None:
        return self._hover_sec

    def set_base_width(self, w: int) -> None:
        self._base_width = max(320, int(w))
        self.setFixedWidth(self._base_width * self._zoom)
        self.update()

    def set_zoom(self, level: int) -> None:
        clamped = min(_ZOOM_LEVELS, key=lambda x: abs(x - int(level)))
        self._zoom = clamped
        self.setFixedWidth(self._base_width * self._zoom)
        self.update()

    def set_accent_hex(self, accent_hex: str) -> None:
        self._accent_hex = accent_hex
        self.update()

    def set_frame(self, idx: int, pix: QPixmap) -> None:
        if 0 <= idx < self._count:
            self._frames[idx] = pix
            self.update()

    def set_range(self, start_sec: float, end_sec: float) -> None:
        self._start = max(0.0, min(start_sec, self._duration - 0.1))
        self._end = max(self._start + 0.1, min(end_sec, self._duration))
        self.update()

    def set_playhead(self, sec: float) -> None:
        self._playhead = max(0.0, min(sec, self._duration))
        self.update()

    def _pad_x(self) -> float:
        return 10.0

    def _ruler_h(self) -> float:
        return 22.0

    def _x_for_sec(self, sec: float) -> float:
        pad = self._pad_x()
        usable = max(1.0, self.width() - pad * 2)
        return pad + (sec / self._duration) * usable

    def _sec_for_x(self, x: float) -> float:
        pad = self._pad_x()
        usable = max(1.0, self.width() - pad * 2)
        ratio = max(0.0, min(1.0, (x - pad) / usable))
        return ratio * self._duration

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pad = self._pad_x()
        ruler_h = self._ruler_h()
        w = max(1.0, self.width() - pad * 2)
        track = QRectF(pad, ruler_h + 2, w, self.height() - ruler_h - 6)

        # Ruler background
        p.fillRect(QRectF(0, 0, self.width(), ruler_h), QColor("#0e131d"))
        p.setPen(QPen(QColor(196, 214, 240, 26), 1))
        p.drawLine(0, int(ruler_h), self.width(), int(ruler_h))

        raw_step = self._duration / max(4, 8 * self._zoom)
        for nice in (0.5, 1, 2, 5, 10, 15, 20, 30, 60, 120):
            if nice >= raw_step:
                step = nice
                break
        else:
            step = 120

        font = QFont("Cascadia Code", 7)
        p.setFont(font)
        t = 0.0
        while t <= self._duration + 0.001:
            tx = self._x_for_sec(min(t, self._duration))
            p.setPen(QPen(QColor(139, 152, 174, 150), 1))
            p.drawLine(int(tx), int(ruler_h - 8), int(tx), int(ruler_h))
            lbl = _fmt_time(t, tenths=(step < 1))
            p.setPen(QColor(139, 152, 174, 215))
            p.drawText(QRectF(tx - 24, 1, 48, ruler_h - 9), Qt.AlignmentFlag.AlignCenter, lbl)
            t += step

        # Filmstrip frame tiles
        tile_count = max(self._count, self._count * self._zoom)
        tile_w = track.width() / tile_count
        p.fillRect(track, QColor("#121824"))

        for i in range(tile_count):
            rx = track.x() + i * tile_w
            rect = QRectF(rx, track.y(), tile_w, track.height())
            src_idx = min(self._count - 1, int((i / tile_count) * self._count))
            pix = self._frames[src_idx]
            if pix is not None and not pix.isNull():
                scaled = pix.scaled(
                    max(1, int(rect.width()) + 1),
                    max(1, int(rect.height()) + 1),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                sx = max(0, (scaled.width() - int(rect.width())) // 2)
                sy = max(0, (scaled.height() - int(rect.height())) // 2)
                p.drawPixmap(rect.toRect(), scaled, QRectF(sx, sy, rect.width(), rect.height()).toRect())
            else:
                shade = 22 + (i % 3) * 6
                p.fillRect(rect.adjusted(1, 1, -1, -1), QColor(shade, shade + 10, shade + 24))
                if self._zoom >= 4:
                    sec_i = (i / tile_count) * self._duration
                    p.setPen(QColor(199, 209, 224, 165))
                    p.drawText(
                        rect.adjusted(3, 0, -2, -3),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                        f"K#{int(sec_i * _DEFAULT_FPS)}",
                    )

            if i > 0:
                p.setPen(QPen(QColor(11, 15, 23, 150), 1))
                p.drawLine(int(rx), int(track.y()), int(rx), int(track.bottom()))

        x1 = self._x_for_sec(self._start)
        x2 = self._x_for_sec(self._end)
        xp = self._x_for_sec(self._playhead)

        # Dimmed cut regions
        p.fillRect(QRectF(track.x(), track.y(), max(0.0, x1 - track.x()), track.height()), QColor(5, 8, 13, 185))
        p.fillRect(QRectF(x2, track.y(), max(0.0, track.right() - x2), track.height()), QColor(5, 8, 13, 185))

        # Active selection border
        accent = QColor(getattr(self, "_accent_hex", "#60a5e8"))
        p.setPen(QPen(accent, 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(x1, track.y(), max(1.0, x2 - x1), track.height()))

        # Draggable start/end handles
        for hx in (x1, x2):
            handle = QRectF(hx - 6.5, track.y() - 2, 13, track.height() + 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent)
            p.drawRoundedRect(handle, 5, 5)
            p.setBrush(QColor("#051122"))
            p.drawRoundedRect(QRectF(hx - 1.0, handle.center().y() - 10, 2.0, 20), 1, 1)

        # Subtle hover guide under the mouse cursor
        if self._hover_sec is not None:
            hx_m = self._x_for_sec(self._hover_sec)
            hc = QColor(accent)
            hc.setAlpha(165)
            pen = QPen(hc, 1.4, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawLine(int(hx_m), int(ruler_h), int(hx_m), int(track.bottom()))

        # Independent moving white vertical playhead cursor + top triangle
        white = QColor("#ffffff")
        p.setPen(QPen(white, 2.0))
        p.drawLine(int(xp), int(ruler_h - 10), int(xp), int(track.bottom() + 2))
        tri = QPolygonF([
            QPointF(xp - 6.5, ruler_h - 14),
            QPointF(xp + 6.5, ruler_h - 14),
            QPointF(xp, ruler_h - 3),
        ])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(white)
        p.drawPolygon(tri)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x = event.position().x()
        y = event.position().y()
        x1 = self._x_for_sec(self._start)
        x2 = self._x_for_sec(self._end)
        if y >= self._ruler_h():
            if abs(x - x1) <= 10:
                self._dragging = "start"
                self._apply_x(x)
                return
            if abs(x - x2) <= 10:
                self._dragging = "end"
                self._apply_x(x)
                return
        self._dragging = "playhead"
        self._apply_x(x)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        x = event.position().x()
        self._hover_sec = self._sec_for_x(x)
        if self._dragging is None:
            x1 = self._x_for_sec(self._start)
            x2 = self._x_for_sec(self._end)
            if abs(x - x1) <= 10 or abs(x - x2) <= 10:
                self.setCursor(Qt.CursorShape.SizeHorCursor)
            else:
                self.setCursor(Qt.CursorShape.CrossCursor)
            self.update()
            return
        self._apply_x(x)

    def leaveEvent(self, event) -> None:
        self._hover_sec = None
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging = None

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoomRequested.emit(1)
            event.accept()
            return
        if delta < 0:
            self.zoomRequested.emit(-1)
            event.accept()
            return
        super().wheelEvent(event)

    def _apply_x(self, x: float) -> None:
        sec = self._sec_for_x(x)
        if self._dragging == "start":
            self._start = max(0.0, min(sec, self._end - 0.1))
            self.update()
            self.rangeChanged.emit(self._start, self._end, "start")
        elif self._dragging == "end":
            self._end = max(self._start + 0.1, min(sec, self._duration))
            self.update()
            self.rangeChanged.emit(self._start, self._end, "end")
        else:
            self._playhead = max(0.0, min(sec, self._duration))
            self.update()
            self.seekRequested.emit(self._playhead)


class _DragOutButton(QPushButton):
    """Draggable pill button: drag >6px to export trimmed/converted file directly to Desktop/Discord."""

    dragTriggered = Signal()

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._press_pos: QPoint | None = None
        self._dragged = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if (event.position().toPoint() - self._press_pos).manhattanLength() >= 6:
                self._press_pos = None
                self._dragged = True
                self.setDown(False)
                self.dragTriggered.emit()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        was_dragged = self._dragged
        self._press_pos = None
        self._dragged = False
        if was_dragged:
            event.accept()
            return
        super().mouseReleaseEvent(event)


class MediaTrimDialog(QDialog):
    def __init__(
        self,
        media_path: Path,
        duration_sec: float,
        parent: QWidget | None = None,
        trim_in_key: str = "I",
        trim_out_key: str = "O",
        theme: str = "muta-blue",
        platform_mode: str = "",
        on_drag_export=None,
        window_size: str = "compact",
    ) -> None:
        super().__init__(parent)
        self._platform_mode = (platform_mode or "").strip()
        self._on_drag_export = on_drag_export
        self._media_path = media_path
        self._window_size = (window_size or "compact").strip().lower()
        self._first_show = True
        title_map = {
            "shorts_916": f"Shorts 9:16 Stüdyosu — {media_path.name}",
            "discord_10mb": f"Discord <10 MB Stüdyosu — {media_path.name}",
            "whatsapp_25mb": f"WhatsApp <25 MB Stüdyosu — {media_path.name}",
        }
        dlg_title = title_map.get(self._platform_mode, f"Medya Kes — {media_path.name}")
        self.setWindowTitle(dlg_title)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setMinimumSize(680, 560)
        pal = get_palette(theme)
        self._accent_hex = pal["accent"]
        self.setStyleSheet(build_dialog_stylesheet(theme) + f"\nQDialog {{ border: 1px solid {pal['hairline_strong']}; border-radius: 14px; }}\nQScrollArea {{ background-color: {pal['inspector']}; border: 1px solid {pal['hairline_strong']}; border-radius: 10px; }}")

        self._duration = max(0.5, float(duration_sec or 30.0))
        self.start_sec = 0.0
        self.end_sec = self._duration
        self._trim_in_key = (trim_in_key or "I").strip().upper()
        self._trim_out_key = (trim_out_key or "O").strip().upper()
        self._sec_step = 1.0
        self._frame_step = 1
        self._muted = False
        self._volume = 85
        self._frames: list[QPixmap | None] = [None] * _NUM_FRAMES
        self._worker: _FrameExtractWorker | None = None
        self._player = None
        self._audio = None
        self._video_widget = None
        self._is_playing = False
        self._video_drag_pos: QPoint | None = None
        self._drag_in_progress = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Unified Frameless Dark Title Bar
        self._titlebar = _TitleBarWidget(dlg_title, self.reject, self, accent_hex=pal["accent"], text_hex=pal["text"])
        outer.addWidget(self._titlebar)

        body = QVBoxLayout()
        body.setContentsMargins(18, 12, 18, 16)
        body.setSpacing(10)
        outer.addLayout(body, 1)

        # 16:9 Preview Container (QVideoWidget when available, QLabel fallback)
        self._stage = QWidget()
        self._stage.setMinimumHeight(215)
        self._stage.setStyleSheet(
            f"background-color: {pal['card']}; border: 1px solid {pal['hairline_strong']}; border-radius: 12px;"
        )
        self._stage_stack = QStackedLayout(self._stage)
        self._stage_stack.setContentsMargins(0, 0, 0, 0)

        self._preview = QLabel("Kare önizlemesi yükleniyor…")
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setStyleSheet(f"color: {pal['muted']}; font-size: 12.5px; border: none;")
        if self._on_drag_export is not None:
            self._stage.setCursor(Qt.CursorShape.OpenHandCursor)
            self._preview.setCursor(Qt.CursorShape.OpenHandCursor)
            self._stage.installEventFilter(self)
            self._preview.installEventFilter(self)
        self._stage_stack.addWidget(self._preview)

        self._init_media_player(media_path)
        body.addWidget(self._stage, 1)

        # Transport, Volume & Zoom Bar
        transport = QHBoxLayout()
        transport.setSpacing(5)

        self._btn_bsec = QPushButton("−1 sn")
        self._btn_bsec.setToolTip("Sağ tık: saniye adımı değiştir")
        self._btn_bsec.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._btn_bsec.customContextMenuRequested.connect(lambda p: self._open_sec_menu(self._btn_bsec, p))
        self._btn_bsec.clicked.connect(lambda: self._step_playhead(-self._sec_step))

        self._btn_bfrm = QPushButton("−1 kare")
        self._btn_bfrm.setToolTip("Sağ tık: kare adımı değiştir")
        self._btn_bfrm.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._btn_bfrm.customContextMenuRequested.connect(lambda p: self._open_frame_menu(self._btn_bfrm, p))
        self._btn_bfrm.clicked.connect(lambda: self._step_playhead(-self._frame_step / _DEFAULT_FPS))

        self._play_btn = QPushButton("▶ Oynat")
        self._play_btn.setObjectName("Primary")
        self._play_btn.clicked.connect(self._toggle_play)

        self._btn_ffrm = QPushButton("+1 kare")
        self._btn_ffrm.setToolTip("Sağ tık: kare adımı değiştir")
        self._btn_ffrm.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._btn_ffrm.customContextMenuRequested.connect(lambda p: self._open_frame_menu(self._btn_ffrm, p))
        self._btn_ffrm.clicked.connect(lambda: self._step_playhead(self._frame_step / _DEFAULT_FPS))

        self._btn_fsec = QPushButton("+1 sn")
        self._btn_fsec.setToolTip("Sağ tık: saniye adımı değiştir")
        self._btn_fsec.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._btn_fsec.customContextMenuRequested.connect(lambda p: self._open_sec_menu(self._btn_fsec, p))
        self._btn_fsec.clicked.connect(lambda: self._step_playhead(self._sec_step))

        for b in (self._btn_bsec, self._btn_bfrm, self._play_btn, self._btn_ffrm, self._btn_fsec):
            transport.addWidget(b)

        transport.addStretch()

        # Audio Mute + Volume Slider
        self._mute_btn = QPushButton("🔊")
        self._mute_btn.setFixedWidth(34)
        self._mute_btn.setToolTip("Sesi aç / kapat")
        self._mute_btn.clicked.connect(self._toggle_mute)
        self._vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(self._volume)
        self._vol_slider.setFixedWidth(84)
        self._vol_slider.valueChanged.connect(self._on_volume_changed)
        transport.addWidget(self._mute_btn)
        transport.addWidget(self._vol_slider)

        transport.addSpacing(8)

        # Zoom controls
        btn_zout = QPushButton("−")
        btn_zout.setFixedWidth(28)
        btn_zout.clicked.connect(lambda: self._step_zoom(-1))
        self._zoom_badge = QLabel("1×")
        self._zoom_badge.setObjectName("ZoomBadge")
        btn_zin = QPushButton("+")
        btn_zin.setFixedWidth(28)
        btn_zin.clicked.connect(lambda: self._step_zoom(1))

        transport.addWidget(btn_zout)
        transport.addWidget(self._zoom_badge)
        transport.addWidget(btn_zin)
        body.addLayout(transport)

        # Zoomable Filmstrip inside ScrollArea
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(False)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFixedHeight(108)

        self._strip = _FilmstripTrimmer(self._duration, count=_NUM_FRAMES, accent_hex=self._accent_hex)
        self._strip.rangeChanged.connect(self._on_strip_changed)
        self._strip.seekRequested.connect(self._on_seek_requested)
        self._strip.zoomRequested.connect(self._step_zoom)
        self._scroll.setWidget(self._strip)
        body.addWidget(self._scroll)

        # Readout cards
        stats_row = QHBoxLayout()
        stats_row.setSpacing(10)
        self._start_val, start_card = self._make_stat_card("Başlangıç", _fmt_time(0.0, True), False)
        self._end_val, end_card = self._make_stat_card("Bitiş", _fmt_time(self._duration, True), False)
        self._dur_val, dur_card = self._make_stat_card("Seçili Süre", _fmt_time(self._duration, True), True)
        stats_row.addWidget(start_card, 1)
        stats_row.addWidget(end_card, 1)
        stats_row.addWidget(dur_card, 1)
        body.addLayout(stats_row)

        # In/Out snap buttons + Fine SpinBoxes
        spins = QHBoxLayout()
        self._btn_set_in = QPushButton(f"[ Başlangıç ({self._trim_in_key})")
        self._btn_set_in.clicked.connect(self.set_in_at_playhead)
        self._btn_set_out = QPushButton(f"Bitiş ({self._trim_out_key}) ]")
        self._btn_set_out.clicked.connect(self.set_out_at_playhead)
        spins.addWidget(self._btn_set_in)
        spins.addWidget(self._btn_set_out)
        spins.addSpacing(8)

        self._start_spin = QDoubleSpinBox()
        self._start_spin.setRange(0.0, max(0.0, self._duration - 0.1))
        self._start_spin.setSingleStep(0.5)
        self._start_spin.setValue(0.0)
        self._start_spin.valueChanged.connect(self._on_spin_changed)
        self._end_spin = QDoubleSpinBox()
        self._end_spin.setRange(0.1, self._duration)
        self._end_spin.setSingleStep(0.5)
        self._end_spin.setValue(self._duration)
        self._end_spin.valueChanged.connect(self._on_spin_changed)
        self._start_spin.installEventFilter(self)
        self._end_spin.installEventFilter(self)
        spins.addWidget(self._start_spin)
        spins.addWidget(QLabel("–"))
        spins.addWidget(self._end_spin)
        spins.addStretch()

        self._playhead_lbl = QLabel("İmleç: 00:00.0")
        self._playhead_lbl.setObjectName("Muted")
        spins.addWidget(self._playhead_lbl)
        body.addLayout(spins)

        # Footer buttons
        btns = QHBoxLayout()
        self._kb_hint = QLabel(
            "9:16 dikey kırpma · Videoyu sürükle → Masaüstüne at"
            if self._platform_mode == "shorts_916"
            else "Videoyu tut sürükle → Masaüstüne at (yalnız seçili aralık)"
        )
        self._kb_hint.setObjectName("Muted")
        btns.addWidget(self._kb_hint)
        btns.addStretch()
        if self._on_drag_export is not None:
            drag_btn = _DragOutButton("⠿ Masaüstüne At")
            drag_btn.setToolTip("Tıkla: seçili aralığı Masaüstüne kaydet. Basılı tutup sürükle: istediğin klasöre veya uygulamaya bırak.")
            drag_btn.dragTriggered.connect(self._perform_drag_export)
            drag_btn.clicked.connect(self._save_range_to_desktop)
            btns.addWidget(drag_btn)
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        ok_label_map = {
            "shorts_916": "9:16 Oluştur",
            "discord_10mb": "10 MB Sıkıştır",
            "whatsapp_25mb": "25 MB Sıkıştır",
        }
        ok = QPushButton(ok_label_map.get(self._platform_mode, "Seçili Aralığı Kes (Enter)"))
        ok.setObjectName("Primary")
        ok.clicked.connect(self._confirm)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        btns.addWidget(QSizeGrip(self))
        body.addLayout(btns)

        if media_path.is_file():
            self._worker = _FrameExtractWorker(media_path, self._duration, _NUM_FRAMES, self)
            self._worker.frame_ready.connect(self._on_frame_ready)
            self._worker.start()

        self.apply_window_size(self._window_size)

    def apply_window_size(self, mode: str) -> None:
        m = (mode or "compact").strip().lower()
        if m not in ("compact", "large", "fullscreen"):
            m = "compact"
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
                w = min(1120, max(680, avail.width() - 60))
                h = min(780, max(560, avail.height() - 60))
            else:
                w = min(760, max(680, avail.width() - 40))
                h = min(620, max(560, avail.height() - 40))
            x = avail.x() + max(0, (avail.width() - w) // 2)
            y = avail.y() + max(0, (avail.height() - h) // 2)
            self.setGeometry(x, y, w, h)
        else:
            self.resize(1120, 780) if m == "large" else self.resize(760, 620)

    def apply_theme(self, theme: str) -> None:
        pal = get_palette(theme)
        self._accent_hex = pal["accent"]
        self.setStyleSheet(
            build_dialog_stylesheet(theme)
            + f"\nQDialog {{ border: 1px solid {pal['hairline_strong']}; border-radius: 14px; }}"
            + f"\nQScrollArea {{ background-color: {pal['inspector']}; border: 1px solid {pal['hairline_strong']}; border-radius: 10px; }}"
        )
        self._titlebar.apply_theme(pal["accent"], pal["text"])
        self._stage.setStyleSheet(
            f"background-color: {pal['card']}; border: 1px solid {pal['hairline_strong']}; border-radius: 12px;"
        )
        self._preview.setStyleSheet(f"color: {pal['muted']}; font-size: 12.5px; border: none;")
        self._strip.set_accent_hex(pal["accent"])
        self.update()

    def _export_range_bg(self, start_s: float, end_s: float) -> Path | None:
        if self._on_drag_export is None or end_s <= start_s:
            return None
        box: dict = {"path": None, "done": False}

        def _work() -> None:
            try:
                res = self._on_drag_export(start_s, end_s, self._platform_mode)
                if res is not None:
                    box["path"] = Path(res)
            except Exception:
                box["path"] = None
            finally:
                box["done"] = True

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        t = threading.Thread(target=_work, daemon=True)
        t.start()
        try:
            while not box["done"]:
                QApplication.processEvents()
                time.sleep(0.02)
        finally:
            QApplication.restoreOverrideCursor()
        return box["path"]

    def _perform_drag_export(self) -> None:
        if self._on_drag_export is None or self._drag_in_progress:
            return
        start_s = float(self._start_spin.value())
        end_s = float(self._end_spin.value())
        self.start_sec = start_s
        self.end_sec = end_s
        if end_s <= start_s:
            return
        self._drag_in_progress = True
        try:
            out_path = self._export_range_bg(start_s, end_s)
            if out_path is not None and out_path.exists():
                drag = QDrag(self)
                mime = QMimeData()
                mime.setUrls([QUrl.fromLocalFile(str(out_path))])
                drag.setMimeData(mime)
                thumb = next((f for f in self._frames if f is not None and not f.isNull()), None)
                if thumb is not None:
                    scaled = thumb.scaled(120, 68, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    drag.setPixmap(scaled)
                    drag.setHotSpot(QPoint(scaled.width() // 2, scaled.height() // 2))
                drag.exec(Qt.DropAction.CopyAction)
        finally:
            self._drag_in_progress = False

    def _save_range_to_desktop(self) -> None:
        if self._on_drag_export is None or self._drag_in_progress:
            return
        start_s = float(self._start_spin.value())
        end_s = float(self._end_spin.value())
        self.start_sec = start_s
        self.end_sec = end_s
        if end_s <= start_s:
            return
        self._drag_in_progress = True
        try:
            out_path = self._export_range_bg(start_s, end_s)
            if out_path is None or not out_path.exists():
                self._kb_hint.setText("Seçili aralık dışa aktarılamadı.")
                return
            desktop = Path.home() / "Desktop"
            desktop.mkdir(parents=True, exist_ok=True)
            s_tag = f"{int(start_s // 60):02d}{int(start_s % 60):02d}"
            e_tag = f"{int(end_s // 60):02d}{int(end_s % 60):02d}"
            ext = out_path.suffix or self._media_path.suffix
            dest = desktop / f"{self._media_path.stem}_{s_tag}-{e_tag}{ext}"
            counter = 2
            while dest.exists():
                dest = desktop / f"{self._media_path.stem}_{s_tag}-{e_tag}_{counter}{ext}"
                counter += 1
            shutil.copy2(out_path, dest)
            self._kb_hint.setText(f"✓ Masaüstüne kaydedildi: {dest.name}")
        finally:
            self._drag_in_progress = False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _set_dwm_rounded_corners(int(self.winId()))
        if getattr(self, "_first_show", False):
            self._first_show = False
            QTimer.singleShot(0, lambda: self.apply_window_size(self._window_size))

    def _init_media_player(self, media_path: Path) -> None:
        if not media_path.is_file():
            return
        app = QApplication.instance()
        platform = app.platformName().lower() if app is not None else os.environ.get("QT_QPA_PLATFORM", "").lower()
        if platform == "offscreen":
            return
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget

            self._video_widget = QVideoWidget(self._stage)
            if self._on_drag_export is not None:
                self._video_widget.setCursor(Qt.CursorShape.OpenHandCursor)
                self._video_widget.installEventFilter(self)
            self._audio = QAudioOutput(self)
            self._audio.setVolume(self._volume / 100.0)
            self._player = QMediaPlayer(self)
            self._player.setAudioOutput(self._audio)
            self._player.setVideoOutput(self._video_widget)
            self._player.setSource(QUrl.fromLocalFile(str(media_path.resolve())))
            self._player.positionChanged.connect(self._on_player_position)
            self._player.playbackStateChanged.connect(self._on_playback_state)
            self._stage_stack.addWidget(self._video_widget)
            self._stage_stack.setCurrentWidget(self._video_widget)
        except Exception:
            self._player = None
            self._audio = None
            self._video_widget = None

    def _set_sec_step(self, step: float) -> None:
        self._sec_step = max(0.5, float(step))
        lbl = _fmt_sec_step(self._sec_step)
        self._btn_bsec.setText(f"−{lbl}")
        self._btn_fsec.setText(f"+{lbl}")

    def _set_frame_step(self, frames: int) -> None:
        self._frame_step = max(1, int(frames))
        self._btn_bfrm.setText(f"−{self._frame_step} kare")
        self._btn_ffrm.setText(f"+{self._frame_step} kare")

    def _open_sec_menu(self, widget: QWidget, pos: QPoint) -> None:
        menu = QMenu(self)
        for val in _SEC_STEPS:
            act = menu.addAction(_fmt_sec_step(val))
            act.triggered.connect(lambda _=False, v=val: self._set_sec_step(v))
        menu.exec(widget.mapToGlobal(pos))

    def _open_frame_menu(self, widget: QWidget, pos: QPoint) -> None:
        menu = QMenu(self)
        for val in _FRAME_STEPS:
            act = menu.addAction(f"{val} kare")
            act.triggered.connect(lambda _=False, v=val: self._set_frame_step(v))
        menu.exec(widget.mapToGlobal(pos))

    def _toggle_mute(self) -> None:
        self._muted = not self._muted
        self._mute_btn.setText("🔇" if self._muted or self._volume == 0 else "🔊")
        if self._audio is not None:
            self._audio.setMuted(self._muted)

    def _on_volume_changed(self, value: int) -> None:
        self._volume = max(0, min(100, int(value)))
        if self._muted and self._volume > 0:
            self._muted = False
        self._mute_btn.setText("🔇" if self._muted or self._volume == 0 else "🔊")
        if self._audio is not None:
            self._audio.setMuted(self._muted)
            self._audio.setVolume(self._volume / 100.0)

    def set_in_at_cursor(self) -> None:
        target = self._strip.hover_sec if self._strip.hover_sec is not None else self._strip.playhead_sec
        self._apply_in(target)

    def set_out_at_cursor(self) -> None:
        target = self._strip.hover_sec if self._strip.hover_sec is not None else self._strip.playhead_sec
        self._apply_out(target)

    def set_in_at_playhead(self) -> None:
        self._apply_in(self._strip.playhead_sec)

    def set_out_at_playhead(self) -> None:
        self._apply_out(self._strip.playhead_sec)

    def _apply_in(self, target: float) -> None:
        sec = max(0.0, min(target, self._end_spin.value() - 0.1))
        self.start_sec = round(sec, 1)
        self.end_sec = round(self._end_spin.value(), 1)
        self._start_spin.blockSignals(True)
        self._start_spin.setValue(self.start_sec)
        self._start_spin.blockSignals(False)
        self._strip.set_range(sec, self._end_spin.value())
        self._update_readouts(sec, self._end_spin.value())

    def _apply_out(self, target: float) -> None:
        sec = max(self._start_spin.value() + 0.1, min(target, self._duration))
        self.start_sec = round(self._start_spin.value(), 1)
        self.end_sec = round(sec, 1)
        self._end_spin.blockSignals(True)
        self._end_spin.setValue(self.end_sec)
        self._end_spin.blockSignals(False)
        self._strip.set_range(self._start_spin.value(), sec)
        self._update_readouts(self._start_spin.value(), sec)

    def _match_trim_hotkey(self, event: QKeyEvent) -> str | None:
        key_name = QKeySequence(event.key()).toString().upper()
        if not key_name:
            key_name = event.text().strip().upper()
        if not key_name:
            return None
        has_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if key_name == self._trim_in_key:
            return "in_playhead" if has_ctrl else "in_cursor"
        if key_name == self._trim_out_key:
            return "out_playhead" if has_ctrl else "out_cursor"
        return None

    def eventFilter(self, obj, event) -> bool:
        if self._on_drag_export is not None and obj in (self._stage, self._preview, self._video_widget):
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._video_drag_pos = event.position().toPoint()
            elif event.type() == QEvent.Type.MouseMove and self._video_drag_pos is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    if (event.position().toPoint() - self._video_drag_pos).manhattanLength() >= 10:
                        self._video_drag_pos = None
                        self._perform_drag_export()
                        return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._video_drag_pos = None
        if event.type() == QEvent.Type.KeyPress and obj in (self._start_spin, self._end_spin):
            action = self._match_trim_hotkey(event)
            if action == "in_playhead":
                self.set_in_at_playhead()
                return True
            if action == "out_playhead":
                self.set_out_at_playhead()
                return True
            if action == "in_cursor":
                self.set_in_at_cursor()
                return True
            if action == "out_cursor":
                self.set_out_at_cursor()
                return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        vw = max(320, self._scroll.viewport().width() - 4)
        self._strip.set_base_width(vw)

    def _make_stat_card(self, label: str, value: str, accent: bool) -> tuple[QLabel, QWidget]:
        card = QWidget()
        card.setObjectName("StatCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 7, 12, 7)
        lay.setSpacing(2)
        lbl = QLabel(label)
        lbl.setObjectName("StatLabel")
        val = QLabel(value)
        val.setObjectName("StatValueAccent" if accent else "StatValue")
        lay.addWidget(lbl)
        lay.addWidget(val)
        return val, card

    def _on_frame_ready(self, idx: int, pix: QPixmap) -> None:
        if 0 <= idx < len(self._frames):
            self._frames[idx] = pix
        self._strip.set_frame(idx, pix)
        if idx == 0 and self._player is None:
            self._show_preview_for(self._strip.playhead_sec)

    def _show_preview_for(self, sec: float) -> None:
        if self._player is not None or not any(self._frames):
            return
        idx = int(round((sec / self._duration) * (_NUM_FRAMES - 1)))
        idx = max(0, min(_NUM_FRAMES - 1, idx))
        pix = self._frames[idx] or next((f for f in self._frames if f is not None), None)
        if pix is not None and not pix.isNull():
            scaled = pix.scaled(
                max(120, self._preview.width() - 8),
                max(90, self._preview.height() - 8),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._preview.setPixmap(scaled)

    def _on_player_position(self, pos_ms: int) -> None:
        sec = max(0.0, min(self._duration, pos_ms / 1000.0))
        if self._is_playing and sec >= self._end_spin.value():
            self._player.setPosition(int(self._start_spin.value() * 1000))
            return
        self._strip.set_playhead(sec)
        self._playhead_lbl.setText(f"İmleç: {_fmt_time(sec, True)}")

    def _on_playback_state(self, state) -> None:
        try:
            from PySide6.QtMultimedia import QMediaPlayer

            self._is_playing = state == QMediaPlayer.PlaybackState.PlayingState
        except Exception:
            self._is_playing = False
        self._play_btn.setText("⏸ Duraklat" if self._is_playing else "▶ Oynat")

    def _toggle_play(self) -> None:
        if self._player is None:
            return
        if self._is_playing:
            self._player.pause()
        else:
            cur = self._strip.playhead_sec
            if cur < self._start_spin.value() or cur >= self._end_spin.value():
                self._player.setPosition(int(self._start_spin.value() * 1000))
            self._player.play()

    def _on_seek_requested(self, sec: float) -> None:
        sec = max(0.0, min(self._duration, sec))
        self._strip.set_playhead(sec)
        self._playhead_lbl.setText(f"İmleç: {_fmt_time(sec, True)}")
        if self._player is not None:
            self._player.setPosition(int(sec * 1000))
        else:
            self._show_preview_for(sec)

    def _step_playhead(self, delta_sec: float) -> None:
        target = max(0.0, min(self._duration, self._strip.playhead_sec + delta_sec))
        self._on_seek_requested(target)

    def _step_zoom(self, direction: int) -> None:
        idx = _ZOOM_LEVELS.index(self._strip.zoom)
        next_idx = max(0, min(len(_ZOOM_LEVELS) - 1, idx + (1 if direction > 0 else -1)))
        new_zoom = _ZOOM_LEVELS[next_idx]
        self._strip.set_zoom(new_zoom)
        self._zoom_badge.setText(f"{new_zoom}×")
        px = int((self._strip.playhead_sec / self._duration) * self._strip.width())
        half = self._scroll.viewport().width() // 2
        self._scroll.horizontalScrollBar().setValue(max(0, px - half))

    def _update_readouts(self, start_s: float, end_s: float) -> None:
        self._start_val.setText(_fmt_time(start_s, True))
        self._end_val.setText(_fmt_time(end_s, True))
        self._dur_val.setText(_fmt_time(max(0.0, end_s - start_s), True))

    def _on_strip_changed(self, start_s: float, end_s: float, _active_handle: str) -> None:
        self.start_sec = round(start_s, 1)
        self.end_sec = round(end_s, 1)
        self._start_spin.blockSignals(True)
        self._end_spin.blockSignals(True)
        self._start_spin.setValue(self.start_sec)
        self._end_spin.setValue(self.end_sec)
        self._start_spin.blockSignals(False)
        self._end_spin.blockSignals(False)
        self._update_readouts(start_s, end_s)

    def _on_spin_changed(self) -> None:
        s = self._start_spin.value()
        e = self._end_spin.value()
        if e <= s:
            e = min(self._duration, s + 0.1)
            self._end_spin.blockSignals(True)
            self._end_spin.setValue(e)
            self._end_spin.blockSignals(False)
        self.start_sec = round(s, 1)
        self.end_sec = round(e, 1)
        self._strip.set_range(s, e)
        self._update_readouts(s, e)

    def _confirm(self) -> None:
        if self._end_spin.value() <= self._start_spin.value():
            return
        self.start_sec = self._start_spin.value()
        self.end_sec = self._end_spin.value()
        self.accept()

    def closeEvent(self, event) -> None:
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(800)
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        action = self._match_trim_hotkey(event)
        if action == "in_playhead":
            self.set_in_at_playhead()
            event.accept()
            return
        if action == "out_playhead":
            self.set_out_at_playhead()
            event.accept()
            return
        if action == "in_cursor":
            self.set_in_at_cursor()
            event.accept()
            return
        if action == "out_cursor":
            self.set_out_at_cursor()
            event.accept()
            return
        if key == Qt.Key.Key_Space:
            self._toggle_play()
            event.accept()
            return
        if key == Qt.Key.Key_Left:
            step = (
                -self._frame_step / _DEFAULT_FPS
                if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                else -self._sec_step
            )
            self._step_playhead(step)
            event.accept()
            return
        if key == Qt.Key.Key_Right:
            step = (
                self._frame_step / _DEFAULT_FPS
                if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                else self._sec_step
            )
            self._step_playhead(step)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        if key == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)
