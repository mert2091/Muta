from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QCursor

from muta.core.settings import AppSettings, SettingsStore
from muta.win32.foreground_guard import ForegroundGuard

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_ESCAPE = 0x1B
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
SM_SWAPBUTTON = 23


def _key_down(vk: int) -> bool:
    if sys.platform != "win32":
        return False
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def _primary_mouse_down() -> bool:
    if sys.platform != "win32":
        return False
    swapped = bool(ctypes.windll.user32.GetSystemMetrics(SM_SWAPBUTTON))
    return _key_down(VK_RBUTTON if swapped else VK_LBUTTON)


def _cursor_pos() -> tuple[int, int]:
    """Qt mantıksal (DPI ölçekli) imleç koordinatını döndürür.

    Not: Ham Win32 GetCursorPos() %125/%150 DPI ekranlarda fiziksel piksel
    döndürdüğü için QWidget.move() ile uyuşmaz ve çark imlecin uzağında açılır.
    QCursor.pos() her zaman QWidget.move() ile birebir aynı koordinat uzayındadır.
    """
    pt = QCursor.pos()
    return (int(pt.x()), int(pt.y()))


def active_chord_name(ctrl: bool, shift: bool, alt: bool) -> str | None:
    parts: list[str] = []
    if ctrl:
        parts.append("Ctrl")
    if shift:
        parts.append("Shift")
    if alt:
        parts.append("Alt")
    return "+".join(parts) if parts else None


def resolve_wheel_mode(
    ctrl: bool,
    shift: bool,
    alt: bool,
    settings: AppSettings | None = None,
) -> str | None:
    """Kullanıcının atadığı kısayol kombinasyonuna göre çark modunu çözer."""
    chord = active_chord_name(ctrl, shift, alt)
    if not chord:
        return None
    if settings is None:
        mapping = {"Shift": "convert", "Ctrl": "tools", "Alt": "actions"}
    else:
        mapping = {
            settings.chord_convert: "convert",
            settings.chord_tools: "tools",
            settings.chord_actions: "actions",
        }
    return mapping.get(chord)


class GlobalDragController(QObject):
    """40 ms aralıkla birincil fare, atanmış kısayollar ve ESC iptalini izler.

    Önemli korumalar:
    1. Çark DPI-doğru (`QCursor.pos()`) imleç konumunda OLE-drag bekleme modunda
       (opaklık 0.02) açılır; yalnızca Windows gerçek bir dosya veya bağlantı
       sürüklemesi (`dragEnterEvent`) gönderdiğinde görünür olur. Boş masaüstünde
       seçim kutusu çizerken görünmez.
    2. Dosya taşımayan sürüklemelerde (metin seçimi, pencere taşıma vb.) çark
       `WS_EX_TRANSPARENT` geçiş moduna geçerek alttaki uygulamayı engellemez.
    3. Sürükleme sırasında `ESC` basıldığında çark anında kapanır ve fare tuşu
       bırakılana kadar o sürükleme için tekrar açılmaz.
    """

    wheel_requested = Signal(str, int, int)  # mode, x, y (Qt logical coords)
    wheel_mode_changed = Signal(str)  # mode
    wheel_dismissed = Signal()

    def __init__(self, settings: SettingsStore, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._guard = ForegroundGuard()
        self._down = False
        self._opened = False
        self._cancelled_drag = False
        self._opened_mode: str | None = None
        self._start_pos = (0, 0)

        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._poll)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        if self._opened:
            self._reset_and_dismiss()

    def _poll(self) -> None:
        cfg = self._settings.value
        if not cfg.global_wheel_enabled:
            if self._opened:
                self._reset_and_dismiss()
            return

        held = _primary_mouse_down()
        x, y = _cursor_pos()

        # Immediate ESC cancellation at any time during drag
        if self._down and _key_down(VK_ESCAPE):
            self._cancelled_drag = True
            if self._opened:
                self._opened = False
                self._opened_mode = None
                self.wheel_dismissed.emit()
            return

        if not held:
            if self._down:
                self._down = False
                self._cancelled_drag = False
                if self._opened:
                    self._opened = False
                    self._opened_mode = None
                    # Give OLE drop 160 ms to complete cleanly before hiding
                    QTimer.singleShot(160, self.wheel_dismissed.emit)
            return

        if not self._down:
            self._down = True
            self._cancelled_drag = False
            self._start_pos = (x, y)
            self._opened = False
            self._opened_mode = None
            return

        if self._cancelled_drag:
            return

        mode = resolve_wheel_mode(
            _key_down(VK_CONTROL),
            _key_down(VK_SHIFT),
            _key_down(VK_MENU),
            cfg,
        )

        if self._opened:
            if mode is not None and mode != self._opened_mode:
                self._opened_mode = mode
                self.wheel_mode_changed.emit(mode)
            return

        if abs(x - self._start_pos[0]) + abs(y - self._start_pos[1]) < 8:
            return

        if mode is None:
            return

        if self._guard.should_pause(cfg.excluded_apps, cfg.pause_on_fullscreen):
            return

        self._opened = True
        self._opened_mode = mode
        self.wheel_requested.emit(mode, x, y)

    def _reset_and_dismiss(self) -> None:
        self._down = False
        self._opened = False
        self._cancelled_drag = False
        self._opened_mode = None
        self.wheel_dismissed.emit()
