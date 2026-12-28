from __future__ import annotations

import ctypes
import io
import math
import struct
import sys
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from muta.core.catalog import FeatureCatalog
from muta.ui.icons import ACTION_ICON_NAMES, TOOL_ICON_NAMES, paint_svg

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


@dataclass(frozen=True)
class WheelItem:
    action_type: str  # "convert" | "tool" | "action" | "web"
    item_id: str
    label: str
    icon_name: str = "arrow-up-right"


MODE_TITLES = {
    "convert": "Dönüştür",
    "tools": "Araçlar",
    "social": "Platformlar",
    "pdf_security": "Güvenlik",
    "image_edit": "Düzenle",
    "image_ai": "Yapay Zekâ",
    "image_extra": "QR",
    "actions": "İşlemler",
    "share": "Paylaş",
    "web": "Medya İndir",
}

_SOCIAL_TOOL_IDS = ("cropVertical916", "compressDiscord10MB", "compressWhatsapp25MB")
_SOCIAL_TOOL_LABELS = {
    "cropVertical916": "Shorts 9:16",
    "compressDiscord10MB": "Discord 10MB",
    "compressWhatsapp25MB": "WhatsApp 25MB",
}
_PDF_SECURITY_IDS = ("protectPDF", "unlockPDF")
_IMAGE_EDIT_IDS = ("cropImage", "editImage", "censorImage", "addBackground")
_IMAGE_AI_IDS = ("removeBackground", "upscaleImage", "ocrImage")
_IMAGE_EXTRA_IDS = ("readQRCode", "createQRCode")
_SUBMENU_LABELS = {
    "cropImage": "Kırp",
    "editImage": "Düzenle",
    "censorImage": "Sansürle",
    "addBackground": "Arka Plan",
    "removeBackground": "Arka Plan Sil",
    "upscaleImage": "2× Büyüt",
    "ocrImage": "Metin Oku",
    "readQRCode": "QR Oku",
    "createQRCode": "QR Oluştur",
    "createPDF": "PDF Yap",
    "protectPDF": "Şifrele",
    "unlockPDF": "Kilidi Aç",
}

DEFAULT_CONVERT_ITEMS = [
    WheelItem("convert", "jpg", "JPG", "arrow-up-right"),
    WheelItem("convert", "png", "PNG", "arrow-up-right"),
    WheelItem("convert", "webp", "WEBP", "arrow-up-right"),
    WheelItem("convert", "pdf", "PDF", "file"),
    WheelItem("convert", "mp4", "MP4", "film"),
    WheelItem("convert", "mp3", "MP3", "volume"),
]

DEFAULT_TOOL_ITEMS = [
    WheelItem("tool", "compress", "Sıkıştır", "compress"),
    WheelItem("tool", "cropImage", "Kırp", "crop"),
    WheelItem("tool", "removeMetadata", "Meta Sil", "shield"),
    WheelItem("tool", "organizePDF", "PDF Düzenle", "file"),
    WheelItem("tool", "readQRCode", "QR Oku", "qr"),
    WheelItem("tool", "muteVideo", "Sessize", "mute"),
]

WEB_ITEMS = [
    WheelItem("web", "photos", "Fotoğraf İndir", "image"),
    WheelItem("web", "video", "Video İndir", "download"),
    WheelItem("web", "audio", "Ses (MP3)", "volume"),
    WheelItem("web", "thumbnail", "Küçük Resim", "image"),
]

SHARE_ITEMS = [
    WheelItem("action", "share_clipboard", "Panoya Kopyala", "copy"),
    WheelItem("action", "share_print", "Yazdır", "printer"),
    WheelItem("action", "share_bluetooth", "Bluetooth", "bluetooth"),
    WheelItem("action", "share_email", "E-posta", "mail"),
    WheelItem("action", "share_reveal", "Klasörde Göster", "folder"),
]


_TICK_CACHE: dict[int, bytes] = {}


def _build_tick_wav(volume: int) -> bytes:
    vol_pct = max(0, min(100, int(volume)))
    if vol_pct in _TICK_CACHE:
        return _TICK_CACHE[vol_pct]
    vol = vol_pct / 100.0
    if vol <= 0.0:
        return b""
    sample_rate = 22050
    duration = 0.032
    freq = 980.0
    n_samples = int(sample_rate * duration)
    amp = int(32767 * 0.55 * vol)
    frames = bytearray()
    for i in range(n_samples):
        env = math.sin(math.pi * i / n_samples)
        sig = math.sin(2.0 * math.pi * freq * i / sample_rate) + 0.35 * math.sin(
            2.0 * math.pi * (freq * 2.0) * i / sample_rate
        )
        val = max(-32767, min(32767, int(amp * env * sig * 0.74)))
        frames.extend(struct.pack("<h", val))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    data = buf.getvalue()
    _TICK_CACHE[vol_pct] = data
    return data


def _play_tick(volume: int = 70) -> None:
    if sys.platform != "win32" or volume <= 0:
        return
    try:
        import winsound

        wav_bytes = _build_tick_wav(volume)
        if wav_bytes:
            winsound.PlaySound(
                wav_bytes,
                winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
    except Exception:
        pass


def _set_win32_passthrough(hwnd: int, enable: bool) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        u32 = ctypes.windll.user32
        style = u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        new_style = (style | WS_EX_TRANSPARENT) if enable else (style & ~WS_EX_TRANSPARENT)
        if new_style != style:
            u32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
    except Exception:
        pass


def _ensure_win32_topmost_noactivate(hwnd: int) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        ctypes.windll.user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:
        pass


def _clamp_wheel_origin(x: int, y: int, size: int) -> tuple[int, int]:
    """Çarkı imleç merkezli konumlandırır ve monitör kenarından taşmasını önler."""
    left = int(x - size / 2)
    top = int(y - size / 2)
    screen = QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        margin = 8
        min_x = avail.left() + margin
        max_x = max(min_x, avail.right() - size - margin)
        min_y = avail.top() + margin
        max_y = max(min_y, avail.bottom() - size - margin)
        left = max(min_x, min(left, max_x))
        top = max(min_y, min(top, max_y))
    return left, top


def build_wheel_items(catalog: FeatureCatalog, mode: str, files: list[Path]) -> list[WheelItem]:
    if mode == "web":
        return list(WEB_ITEMS)
    if mode == "share":
        return list(SHARE_ITEMS)
    if mode == "actions":
        items: list[WheelItem] = []
        for a in catalog.file_actions:
            if a["id"] == "share":
                items.append(WheelItem("mode", "share", "Paylaş ▸", "share"))
            else:
                items.append(WheelItem("action", a["id"], a["label"], ACTION_ICON_NAMES.get(a["id"], "pin")))
        return items
    if mode == "convert":
        if files:
            targets = catalog.conversion_targets(files)
            if targets:
                return [WheelItem("convert", fmt, fmt.upper(), "arrow-up-right") for fmt in targets[:8]]
        return list(DEFAULT_CONVERT_ITEMS)
    if mode == "social":
        if files:
            tools = dict(catalog.available_tools(files))
            present = [tid for tid in _SOCIAL_TOOL_IDS if tid in tools]
            if present:
                return [
                    WheelItem(
                        "tool",
                        tid,
                        _SOCIAL_TOOL_LABELS.get(tid, tools[tid]),
                        TOOL_ICON_NAMES.get(tid, "share"),
                    )
                    for tid in present
                ]
        return [
            WheelItem("tool", tid, _SOCIAL_TOOL_LABELS[tid], TOOL_ICON_NAMES.get(tid, "share"))
            for tid in _SOCIAL_TOOL_IDS
        ]
    if mode in ("pdf_security", "image_edit", "image_ai", "image_extra"):
        group_map = {
            "pdf_security": _PDF_SECURITY_IDS,
            "image_edit": _IMAGE_EDIT_IDS,
            "image_ai": _IMAGE_AI_IDS,
            "image_extra": _IMAGE_EXTRA_IDS,
        }
        ids = group_map[mode]
        tools_dict = dict(catalog.available_tools(files)) if files else {}
        present = [tid for tid in ids if tid in tools_dict] or list(ids)
        return [
            WheelItem(
                "tool",
                tid,
                _SUBMENU_LABELS.get(tid, tools_dict.get(tid, catalog.tool_label(tid))),
                TOOL_ICON_NAMES.get(tid, "settings"),
            )
            for tid in present
        ]
    if mode == "tools":
        if files:
            tools = catalog.available_tools(files)
            if tools:
                drill_item = WheelItem("mode", "convert", "Dönüştür ▸", "arrow-up-right")
                tool_ids = {tid for tid, _ in tools}
                grouped_specs = [
                    (_SOCIAL_TOOL_IDS, "social", "Platformlar ▸", "share"),
                    (_PDF_SECURITY_IDS, "pdf_security", "Güvenlik ▸", "lock"),
                    (_IMAGE_EXTRA_IDS, "image_extra", "QR ▸", "qr"),
                ]
                hidden: set[str] = set()
                group_items: list[WheelItem] = []
                # For images, collapse studio-handled tools cleanly into a single "Stüdyo" slice
                is_image_studio = {"editImage", "cropImage", "censorImage", "addBackground"}.issubset(tool_ids)
                if is_image_studio:
                    hidden.update(("cropImage", "censorImage", "addBackground", "removeBackground", "upscaleImage", "createPDF"))
                for ids, sub_mode, label, icon in grouped_specs:
                    present_count = sum(1 for tid in ids if tid in tool_ids)
                    if present_count >= 2 or (sub_mode == "social" and present_count >= 1):
                        hidden.update(ids)
                        group_items.append(WheelItem("mode", sub_mode, label, icon))

                filtered = [(tid, lbl) for tid, lbl in tools if tid not in hidden]
                tool_items: list[WheelItem] = []
                slots = max(0, 7 - len(group_items))
                for tid, label in filtered[:slots]:
                    tool_items.append(
                        WheelItem(
                            "tool",
                            tid,
                            "EXIF Sil" if tid == "removeMetadata" else ("Stüdyo" if tid == "editImage" and is_image_studio else label),
                            TOOL_ICON_NAMES.get(tid, "settings"),
                        )
                    )
                return [drill_item, *group_items, *tool_items]
        return list(DEFAULT_TOOL_ITEMS)
    return list(DEFAULT_CONVERT_ITEMS)


def _extract_web_url(mime) -> str | None:
    if mime is None:
        return None
    if mime.hasUrls():
        for u in mime.urls():
            if not u.isLocalFile():
                s = u.toString().strip()
                if s.startswith(("http://", "https://")):
                    return s
    if mime.hasText():
        t = mime.text().strip()
        if t.startswith(("http://", "https://")) and "\n" not in t and " " not in t:
            return t
    return None


def paint_precision_wheel(
    painter: QPainter,
    size: int,
    items: list[WheelItem],
    hovered_index: int,
    center_title: str,
    center_sub: str = "ESC iptal",
    glass: bool = True,
    show_icons: bool = True,
    accent_rgb: tuple[int, int, int] = (96, 165, 232),
) -> None:
    ar, ag, ab = accent_rgb
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    cx = size / 2.0
    cy = size / 2.0
    outer_r = size * 0.465
    inner_r = size * 0.185
    count = max(1, len(items))
    step_deg = 360.0 / count

    # Precision anodized graphite outer disc
    grad = QRadialGradient(QPointF(cx, cy), outer_r)
    if glass:
        grad.setColorAt(0.0, QColor(25, 26, 31, 240))
        grad.setColorAt(1.0, QColor(15, 16, 20, 232))
    else:
        grad.setColorAt(0.0, QColor(25, 26, 30, 255))
        grad.setColorAt(1.0, QColor(16, 17, 20, 255))

    painter.setBrush(grad)
    painter.setPen(QPen(QColor(255, 255, 255, 28), 1.2))
    painter.drawEllipse(QPointF(cx, cy), outer_r, outer_r)

    # Precision camera-dial outer tick marks (Muta signature detail)
    painter.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
    for i in range(24):
        ang = math.radians(i * 15.0)
        t1 = outer_r - (4.5 if i % 2 == 0 else 2.5)
        t2 = outer_r - 0.5
        painter.drawLine(
            QPointF(cx + t1 * math.cos(ang), cy + t1 * math.sin(ang)),
            QPointF(cx + t2 * math.cos(ang), cy + t2 * math.sin(ang)),
        )

    outer_rect = QRectF(cx - outer_r + 5, cy - outer_r + 5, (outer_r - 5) * 2, (outer_r - 5) * 2)
    inner_rect = QRectF(cx - inner_r, cy - inner_r, inner_r * 2, inner_r * 2)

    for idx, item in enumerate(items):
        start_qt = 90.0 - idx * step_deg
        span_qt = -step_deg

        path = QPainterPath()
        path.arcMoveTo(outer_rect, start_qt)
        path.arcTo(outer_rect, start_qt, span_qt)
        path.arcTo(inner_rect, start_qt + span_qt, -span_qt)
        path.closeSubpath()

        hovered = idx == hovered_index
        if hovered:
            painter.setBrush(QColor(ar, ag, ab, 52))
            painter.setPen(QPen(QColor(ar, ag, ab, 245), 1.6))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        painter.drawPath(path)

        mid_deg = idx * step_deg + step_deg / 2.0
        mid_rad = math.radians(mid_deg - 90.0)
        label_r = (inner_r + outer_r - 5) * 0.525
        lx = cx + math.cos(mid_rad) * label_r
        ly = cy + math.sin(mid_rad) * label_r

        fg = QColor(min(255, ar + 30), min(255, ag + 35), min(255, ab + 35)) if hovered else QColor(216, 216, 224)
        if show_icons and size >= 220:
            ic_sz = max(14.0, size * 0.056)
            ic_rect = QRectF(lx - ic_sz / 2.0, ly - ic_sz - 2.0, ic_sz, ic_sz)
            paint_svg(painter, item.icon_name, ic_rect, fg, stroke_width=1.6)
            painter.setPen(fg)
            painter.setFont(QFont("Segoe UI Variable", 9, QFont.Weight.DemiBold if hovered else QFont.Weight.Normal))
            painter.drawText(QRectF(lx - 48, ly + 3, 96, 18), Qt.AlignmentFlag.AlignCenter, item.label)
        else:
            painter.setPen(fg)
            painter.setFont(QFont("Segoe UI Variable", 8, QFont.Weight.DemiBold if hovered else QFont.Weight.Normal))
            painter.drawText(QRectF(lx - 42, ly - 9, 84, 18), Qt.AlignmentFlag.AlignCenter, item.label)

    # Center precision dial hub
    painter.setBrush(QColor(13, 14, 17, 252))
    painter.setPen(QPen(QColor(255, 255, 255, 34), 1.1))
    painter.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(ar, ag, ab, 130), 1.0))
    painter.drawEllipse(QPointF(cx, cy), inner_r - 5, inner_r - 5)

    painter.setPen(QColor(237, 237, 237))
    painter.setFont(QFont("Segoe UI Variable", 9 if size >= 240 else 8, QFont.Weight.DemiBold))
    if center_sub and size >= 240:
        painter.drawText(QRectF(cx - inner_r, cy - 16, inner_r * 2, 18), Qt.AlignmentFlag.AlignCenter, center_title)
        painter.setPen(QColor(124, 124, 133))
        painter.setFont(QFont("Cascadia Code", 7))
        painter.drawText(QRectF(cx - inner_r, cy + 3, inner_r * 2, 14), Qt.AlignmentFlag.AlignCenter, center_sub)
    else:
        painter.drawText(QRectF(cx - inner_r, cy - 10, inner_r * 2, 20), Qt.AlignmentFlag.AlignCenter, center_title)


class WheelOverlay(QWidget):
    """Sıfır-emoji, 1.5px Lucide vektör ikonlu imleç çarkı.

    İki biçimde çalışır:
    1. `open_pending_ole(x, y, mode)`: Masaüstünde dosya/link sürüklerken Shift/Ctrl/Alt
       ile çağrılır. Görünmez (opaklık 0.02) ama hit-test edilebilir biçimde imleçte açılır;
       gerçek dosya/link OLE `dragEnterEvent` gelince tam görünür (`1.0`) olur.
       Dosya taşımayan sürüklemelerde `WS_EX_TRANSPARENT` ile alttaki uygulamaya geçer.
    2. `open_at(x, y, mode, files)`: Uygulamadaki "Çarkı Aç" butonu veya `Ctrl+Space` ile
       çağrılır. Doğrudan görünür açılır; tıklama veya klavye ile seçilir, dışarı tıklayınca kapanır.
    """

    item_activated = Signal(str, str, list)  # action_type, item_id, list[Path] | list[str]

    def __init__(self, catalog: FeatureCatalog, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._mode = "convert"
        self._style_mode = "glass"
        self._accent_rgb: tuple[int, int, int] = (96, 165, 232)
        self._chords: dict[str, str] = {"Shift": "convert", "Ctrl": "tools", "Alt": "actions"}
        self._sound_feedback = True
        self._sound_volume = 70
        self._revealed = False
        self._ole_session = False
        self._ever_activated = False
        self._opened_at = 0.0
        self._items: list[WheelItem] = list(DEFAULT_CONVERT_ITEMS)
        self._preselected_files: list[Path] = []
        self._dragged_files: list[Path] = []
        self._dragged_url: str | None = None
        self._hovered_index: int = -1
        self._size = 330
        self._dwell_mode: str | None = None
        self._dwell_timer = QTimer(self)
        self._dwell_timer.setSingleShot(True)
        self._dwell_timer.setInterval(350)
        self._dwell_timer.timeout.connect(self._on_dwell_timeout)
        self._ctrl_was_down = False
        self._mod_was_down = False
        self._parent_mode = "tools"
        self._hold_to_keep = False
        self._ctrl_poll_timer = QTimer(self)
        self._ctrl_poll_timer.setInterval(40)
        self._ctrl_poll_timer.timeout.connect(self._poll_ctrl_back)

        self.setFixedSize(self._size, self._size)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

    def set_accent_rgb(self, rgb: tuple[int, int, int]) -> None:
        self._accent_rgb = rgb
        if self.isVisible():
            self.update()

    def set_hold_to_keep(self, enabled: bool) -> None:
        self._hold_to_keep = bool(enabled)

    def dismiss_from_drag(self) -> None:
        if self._ole_session:
            self.hide()

    def _chord_is_down(self, chord: str) -> bool:
        if sys.platform != "win32" or not chord:
            return False
        parts = [p.strip().lower() for p in chord.split("+") if p.strip()]
        if not parts:
            return False
        vk_map = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}
        try:
            for p in parts:
                vk = vk_map.get(p)
                if vk is None:
                    return False
                if not bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000):
                    return False
            return True
        except Exception:
            return False

    def _chord_for_mode(self, mode: str) -> str:
        for ch, m in self._chords.items():
            if m == mode:
                return ch
        return "Ctrl"

    def _any_wheel_modifier_down(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.windll.user32
            return any(bool(user32.GetAsyncKeyState(vk) & 0x8000) for vk in (0x11, 0x10, 0x12))
        except Exception:
            return False

    def _poll_ctrl_back(self) -> None:
        if not self.isVisible() or not self._revealed or sys.platform != "win32":
            self._ctrl_was_down = False
            self._mod_was_down = False
            if not self.isVisible():
                self._ctrl_poll_timer.stop()
            return
        parent_chord = self._chord_for_mode(self._parent_mode)
        ctrl_down = self._chord_is_down(parent_chord) or self._chord_is_down("Ctrl")
        mod_down = self._any_wheel_modifier_down()
        if self._hold_to_keep and self._mod_was_down and not mod_down:
            if (time.monotonic() - self._opened_at) > 0.2:
                self._ctrl_was_down = False
                self._mod_was_down = False
                self._ctrl_poll_timer.stop()
                self.hide()
                return
        if not self._hold_to_keep and ctrl_down and not self._ctrl_was_down:
            target = self._parent_mode if self._parent_mode else "tools"
            if self._mode != target and (time.monotonic() - self._opened_at) > 0.15:
                self.switch_mode(target)
        self._ctrl_was_down = ctrl_down
        self._mod_was_down = mod_down

    def hideEvent(self, event) -> None:
        self._ctrl_poll_timer.stop()
        self._ctrl_was_down = False
        self._mod_was_down = False
        super().hideEvent(event)

    def set_chords(self, chord_convert: str, chord_tools: str, chord_actions: str) -> None:
        self._chords = {
            chord_convert: "convert",
            chord_tools: "tools",
            chord_actions: "actions",
        }

    @property
    def is_revealed(self) -> bool:
        return self._revealed

    def open_pending_ole(
        self,
        x: int,
        y: int,
        mode: str = "convert",
        scale: float = 1.0,
        style: str = "glass",
        sound_feedback: bool = True,
    ) -> None:
        self._size = max(260, min(440, int(330 * scale)))
        self.setFixedSize(self._size, self._size)
        self._preselected_files = []
        self._dragged_files = []
        self._dragged_url = None
        self._mode = mode
        self._parent_mode = mode if mode in ("tools", "actions", "convert") else "tools"
        self._style_mode = style
        self._sound_feedback = sound_feedback
        self._revealed = False
        self._ole_session = True
        self._items = build_wheel_items(self._catalog, mode, [])
        self._hovered_index = -1

        left, top = _clamp_wheel_origin(x, y, self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowOpacity(0.02)
        self.move(left, top)
        self.show()
        hwnd = int(self.winId())
        _set_win32_passthrough(hwnd, False)
        _ensure_win32_topmost_noactivate(hwnd)
        self.update()

    def open_at(
        self,
        x: int,
        y: int,
        mode: str = "tools",
        files: list[Path] | None = None,
        scale: float = 1.0,
        style: str = "glass",
        sound_feedback: bool = True,
        sound_volume: int = 70,
    ) -> None:
        self._size = max(260, min(440, int(330 * scale)))
        self.setFixedSize(self._size, self._size)
        self._preselected_files = list(files or [])
        self._dragged_files = []
        self._dragged_url = None
        self._mode = mode
        self._parent_mode = mode if mode in ("tools", "actions", "convert") else "tools"
        self._style_mode = style
        self._sound_feedback = sound_feedback
        self._sound_volume = sound_volume
        self._revealed = True
        self._ole_session = False
        self._ever_activated = False
        self._opened_at = time.monotonic()
        self._items = build_wheel_items(self._catalog, mode, self._preselected_files)
        self._hovered_index = 0 if self._items else -1

        left, top = _clamp_wheel_origin(x, y, self._size)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.setWindowOpacity(1.0)
        self.move(left, top)
        self.show()
        hwnd = int(self.winId())
        _set_win32_passthrough(hwnd, False)
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self._ctrl_was_down = False
        if sys.platform == "win32":
            try:
                self._ctrl_was_down = bool(ctypes.windll.user32.GetAsyncKeyState(0x11) & 0x8000)
            except Exception:
                self._ctrl_was_down = False
        self._ctrl_poll_timer.start()
        self.update()

    def _reveal(self) -> None:
        if not self._revealed:
            self._revealed = True
            self.setWindowOpacity(1.0)
            self._ctrl_was_down = self._chord_is_down(self._chord_for_mode(self._parent_mode)) or self._chord_is_down("Ctrl")
            self._mod_was_down = self._any_wheel_modifier_down()
            self._ctrl_poll_timer.start()
            self.update()

    def switch_mode(self, mode: str) -> None:
        if mode == self._mode:
            return
        prev_mode = self._mode
        if prev_mode in ("tools", "actions", "convert") and mode in ("platforms", "share", "convert"):
            self._parent_mode = prev_mode
        elif mode in ("tools", "actions"):
            self._parent_mode = mode
        self._mode = mode
        if self._ole_session:
            _set_win32_passthrough(int(self.winId()), False)
        active_files = self._dragged_files if self._dragged_files else self._preselected_files
        if self._dragged_url and not active_files:
            self._items = list(WEB_ITEMS)
        else:
            self._items = build_wheel_items(self._catalog, mode, active_files)
        self._hovered_index = -1
        self.update()

    def _slice_index_for_pos(self, pos: QPointF) -> int:
        if not self._items:
            return -1
        cx = self._size / 2.0
        cy = self._size / 2.0
        dx = pos.x() - cx
        dy = pos.y() - cy
        dist = math.hypot(dx, dy)
        if dist < self._size * 0.185 or dist > self._size * 0.47:
            return -1
        angle = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
        return int(angle // (360.0 / len(self._items))) % len(self._items)

    def _on_dwell_timeout(self) -> None:
        if self._dwell_mode and self.isVisible():
            target = self._dwell_mode
            self._dwell_mode = None
            self.switch_mode(target)

    def _set_hover(self, idx: int) -> None:
        if idx != self._hovered_index:
            self._hovered_index = idx
            if 0 <= idx < len(self._items) and self._items[idx].action_type == "mode":
                self._dwell_mode = self._items[idx].item_id
                if self._ole_session and self._revealed:
                    self._dwell_timer.start()
            else:
                self._dwell_mode = None
                self._dwell_timer.stop()
            if idx >= 0 and self._sound_feedback and self._revealed:
                _play_tick(self._sound_volume)
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if not self._revealed:
            # While hidden (opacity 0.02), fill solid dark backing so Windows
            # UpdateLayeredWindow hit-testing catches OLE DragEnter across the entire disc.
            painter.fillRect(self.rect(), QColor(14, 16, 20, 255))
            return
        title = MODE_TITLES.get("web" if (self._dragged_url and not self._dragged_files) else self._mode, "Pera")
        paint_precision_wheel(
            painter,
            self._size,
            self._items,
            self._hovered_index,
            title,
            center_sub="Shift · Ctrl · Alt",
            glass=(self._style_mode == "glass"),
            show_icons=True,
            accent_rgb=self._accent_rgb,
        )

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowDeactivate and not self._ole_session:
            if (time.monotonic() - self._opened_at) > 0.25 and self.isVisible():
                self._dwell_timer.stop()
                self.hide()
        elif event.type() == QEvent.Type.ActivationChange and not self._ole_session:
            if self.isActiveWindow():
                self._ever_activated = True
            elif self._ever_activated and (time.monotonic() - self._opened_at) > 0.25 and self.isVisible():
                self._dwell_timer.stop()
                self.hide()
        super().changeEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._set_hover(self._slice_index_for_pos(event.position()))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        dist = math.hypot(pos.x() - self._size / 2.0, pos.y() - self._size / 2.0)
        if dist < self._size * 0.185 and self._mode not in ("tools", "actions", "web"):
            self.switch_mode("tools")
            return
        idx = self._slice_index_for_pos(pos)
        if 0 <= idx < len(self._items):
            item = self._items[idx]
            if item.action_type == "mode":
                self.switch_mode(item.item_id)
                return
            if self._preselected_files:
                files = list(self._preselected_files)
                self.hide()
                self.item_activated.emit(item.action_type, item.item_id, files)
                return
        self.hide()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        # Pressing Ctrl inside ANY sub-wheel always returns to the main ("tools") wheel
        if event.key() == Qt.Key.Key_Control and self._mode != "tools":
            self.switch_mode("tools")
            return
        # Allow switching wheel mode in-place using user's configured modifier chords
        if event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt):
            mods = event.modifiers()
            parts: list[str] = []
            if (mods & Qt.KeyboardModifier.ControlModifier) or event.key() == Qt.Key.Key_Control:
                parts.append("Ctrl")
            if (mods & Qt.KeyboardModifier.ShiftModifier) or event.key() == Qt.Key.Key_Shift:
                parts.append("Shift")
            if (mods & Qt.KeyboardModifier.AltModifier) or event.key() == Qt.Key.Key_Alt:
                parts.append("Alt")
            chord = "+".join(parts)
            target_mode = self._chords.get(chord)
            if target_mode:
                self.switch_mode(target_mode)
            return
        if event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Tab):
            if self._items:
                self._set_hover((self._hovered_index + 1) % len(self._items))
            return
        if event.key() == Qt.Key.Key_Left:
            if self._items:
                self._set_hover((self._hovered_index - 1) % len(self._items))
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if 0 <= self._hovered_index < len(self._items):
                item = self._items[self._hovered_index]
                if item.action_type == "mode":
                    self.switch_mode(item.item_id)
                    return
                if self._preselected_files:
                    files = list(self._preselected_files)
                    self.hide()
                    self.item_activated.emit(item.action_type, item.item_id, files)
            return
        super().keyPressEvent(event)

    def _handle_drag_payload(self, event: QDragEnterEvent | QDragMoveEvent) -> bool:
        mime = event.mimeData()
        files: list[Path] = []
        if mime is not None and mime.hasUrls():
            files = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile() and u.toLocalFile()]
        if files:
            if files != self._dragged_files:
                self._dragged_files = files
                self._dragged_url = None
                self._items = build_wheel_items(self._catalog, self._mode, files)
            self._reveal()
            self._set_hover(self._slice_index_for_pos(event.position()))
            event.acceptProposedAction()
            return True

        url = _extract_web_url(mime)
        if url:
            if url != self._dragged_url:
                self._dragged_url = url
                self._dragged_files = []
                self._items = list(WEB_ITEMS)
            self._reveal()
            self._set_hover(self._slice_index_for_pos(event.position()))
            event.acceptProposedAction()
            return True

        return False

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._handle_drag_payload(event):
            return
        event.ignore()
        if self._ole_session and not self._revealed:
            _set_win32_passthrough(int(self.winId()), True)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if not self._revealed:
            if not self._handle_drag_payload(event):
                event.ignore()
                return
            return
        self._set_hover(self._slice_index_for_pos(event.position()))
        event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        self._dwell_timer.stop()
        mime = event.mimeData()
        files = [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile() and u.toLocalFile()] if (mime and mime.hasUrls()) else []
        url = _extract_web_url(mime) if not files else None
        idx = self._slice_index_for_pos(event.position())
        if files and 0 <= idx < len(self._items):
            item = self._items[idx]
            if item.action_type == "mode":
                # Drill into the target sub-wheel (e.g. "Dönüştür ▸") and keep it interactive
                event.acceptProposedAction()
                self._preselected_files = list(files)
                self._dragged_files = []
                self._ole_session = False
                self._ever_activated = False
                self._opened_at = time.monotonic()
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
                self.switch_mode(item.item_id)
                self._hovered_index = 0 if self._items else -1
                self.raise_()
                self.activateWindow()
                self.setFocus()
                self.update()
                return
            self.hide()
            event.acceptProposedAction()
            self.item_activated.emit(item.action_type, item.item_id, files)
        elif url and 0 <= idx < len(self._items):
            item = self._items[idx]
            self.hide()
            event.acceptProposedAction()
            self.item_activated.emit("web", item.item_id, [url])
        else:
            self.hide()
            event.ignore()
