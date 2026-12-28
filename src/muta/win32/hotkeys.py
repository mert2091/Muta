from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_D = 0x44
HOTKEY_ID_WEB_DOWNLOAD = 7701
HOTKEY_ID_TOGGLE_WHEEL = 7702


def parse_hotkey_spec(spec: str) -> tuple[int, int] | None:
    """Parse specs like 'F2', 'F1', 'Alt+W', 'Ctrl+Shift+X' into (modifiers, vk_code)."""
    raw = (spec or "").strip()
    if not raw:
        return None
    parts = [p.strip().upper() for p in raw.split("+") if p.strip()]
    if not parts:
        return None
    mods = MOD_NOREPEAT
    key_part = parts[-1]
    for mod in parts[:-1]:
        if mod in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif mod == "SHIFT":
            mods |= MOD_SHIFT
        elif mod == "ALT":
            mods |= MOD_ALT
        else:
            return None

    vk: int | None = None
    if key_part.startswith("F") and key_part[1:].isdigit():
        num = int(key_part[1:])
        if 1 <= num <= 12:
            vk = 0x70 + (num - 1)
    elif len(key_part) == 1 and "A" <= key_part <= "Z":
        vk = ord(key_part)
    elif len(key_part) == 1 and "0" <= key_part <= "9":
        vk = ord(key_part)

    if vk is None:
        return None
    return (mods, vk)


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_uint),
        ("pt_x", ctypes.c_long),
        ("pt_y", ctypes.c_long),
    ]


class GlobalHotkeyFilter(QAbstractNativeEventFilter):
    """Windows `RegisterHotKey` üzerinden web indirme ve çark aç/kapa kısayollarını yakalar."""

    def __init__(self, on_web_download, on_toggle_wheel=None) -> None:
        super().__init__()
        self._on_web_download = on_web_download
        self._on_toggle_wheel = on_toggle_wheel

    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32" and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = _MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                if msg.wParam == HOTKEY_ID_WEB_DOWNLOAD:
                    self._on_web_download()
                    return True, 0
                if msg.wParam == HOTKEY_ID_TOGGLE_WHEEL and self._on_toggle_wheel is not None:
                    self._on_toggle_wheel()
                    return True, 0
        return False, 0


class GlobalHotkeyManager(QObject):
    web_download_triggered = Signal()
    wheel_toggle_triggered = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._registered = False
        self._toggle_registered = False
        self._hwnd = 0
        self.event_filter = GlobalHotkeyFilter(
            self.web_download_triggered.emit,
            self.wheel_toggle_triggered.emit,
        )

    def register(self, hwnd: int) -> bool:
        if sys.platform != "win32" or not hwnd:
            return False
        self._hwnd = hwnd
        ok = bool(
            ctypes.windll.user32.RegisterHotKey(
                hwnd,
                HOTKEY_ID_WEB_DOWNLOAD,
                MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT,
                VK_D,
            )
        )
        self._registered = ok
        return ok

    def register_toggle_hotkey(self, spec: str) -> bool:
        if sys.platform != "win32" or not self._hwnd:
            return False
        if self._toggle_registered:
            ctypes.windll.user32.UnregisterHotKey(self._hwnd, HOTKEY_ID_TOGGLE_WHEEL)
            self._toggle_registered = False
        parsed = parse_hotkey_spec(spec)
        if parsed is None:
            return False
        mods, vk = parsed
        ok = bool(
            ctypes.windll.user32.RegisterHotKey(
                self._hwnd,
                HOTKEY_ID_TOGGLE_WHEEL,
                mods,
                vk,
            )
        )
        self._toggle_registered = ok
        return ok

    def unregister(self) -> None:
        if sys.platform == "win32" and self._hwnd:
            if self._registered:
                ctypes.windll.user32.UnregisterHotKey(self._hwnd, HOTKEY_ID_WEB_DOWNLOAD)
                self._registered = False
            if self._toggle_registered:
                ctypes.windll.user32.UnregisterHotKey(self._hwnd, HOTKEY_ID_TOGGLE_WHEEL)
                self._toggle_registered = False
