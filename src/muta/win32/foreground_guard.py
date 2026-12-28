from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

MONITOR_DEFAULTTONEAREST = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
GUI_INMOVESIZE = 0x00000002
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
QUNS_BUSY = 2
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", _RECT),
    ]


_IGNORED_FULLSCREEN_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "TaskListThumbnailWnd",
    "Windows.UI.Core.CoreWindow",
    "ApplicationFrameWindow",
    "CabinetWClass",
}

_IGNORED_FULLSCREEN_PROCS = {
    "explorer",
    "searchhost",
    "shellexperiencehost",
    "startmenuexperiencehost",
    "nvidia overlay",
    "nvcontainer",
}


class ForegroundGuard:
    """Ön plandaki uygulamanın tam ekran veya hariç tutulmuş olup olmadığını kontrol eder.

    - Tam ekran oyun / D3D video öndeyken çark açılmaz.
    - Masaüstü / Explorer / normal pencerelerde yanlış pozitif vermez.
    - Pencere başlığı taşınırken (`GUI_INMOVESIZE`) çark açılmaz.
    - Hariç tutulan işlem adları (ör. Valorant, Photoshop) eşleşirse çark açılmaz.
    """

    @staticmethod
    def in_move_size() -> bool:
        if sys.platform != "win32":
            return False
        info = _GUITHREADINFO()
        info.cbSize = ctypes.sizeof(_GUITHREADINFO)
        ok = ctypes.windll.user32.GetGUIThreadInfo(0, ctypes.byref(info))
        return bool(ok and (info.flags & GUI_INMOVESIZE))

    @staticmethod
    def foreground_process_name() -> str:
        if sys.platform != "win32":
            return ""
        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        hwnd = u32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD(0)
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        proc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not proc:
            return ""
        try:
            buf_len = wintypes.DWORD(260)
            buf = ctypes.create_unicode_buffer(260)
            if k32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(buf_len)):
                return Path(buf.value).stem
            return ""
        finally:
            k32.CloseHandle(proc)

    @staticmethod
    def is_foreground_fullscreen() -> bool:
        if sys.platform != "win32":
            return False
        try:
            state = ctypes.c_int(0)
            hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
            if hr == 0 and state.value in (QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE):
                return True
        except Exception:
            pass

        u32 = ctypes.windll.user32
        hwnd = u32.GetForegroundWindow()
        if not hwnd:
            return False

        cls_buf = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(hwnd, cls_buf, 64)
        if cls_buf.value in _IGNORED_FULLSCREEN_CLASSES:
            return False

        proc_name = ForegroundGuard.foreground_process_name().lower()
        if proc_name in _IGNORED_FULLSCREEN_PROCS:
            return False

        # Normal windows with titlebars/borders are maximized, not exclusive borderless fullscreen
        style = u32.GetWindowLongW(hwnd, GWL_STYLE)
        if (style & WS_CAPTION) == WS_CAPTION and (style & WS_THICKFRAME):
            return False

        rect = _RECT()
        if not u32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False
        mon = u32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        if not mon:
            return False
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        return (
            rect.left <= m.left
            and rect.top <= m.top
            and rect.right >= m.right
            and rect.bottom >= m.bottom
        )

    @staticmethod
    def matches_excluded(process_name: str, excluded_apps: list[str]) -> bool:
        if not process_name:
            return False
        norm = process_name.strip().lower()
        if norm.endswith(".exe"):
            norm = norm[:-4]
        for entry in excluded_apps:
            clean = entry.strip().lower()
            if clean.endswith(".exe"):
                clean = clean[:-4]
            if clean and norm == clean:
                return True
        return False

    def should_pause(self, excluded_apps: list[str], pause_on_fullscreen: bool = True) -> bool:
        if self.in_move_size():
            return True
        if pause_on_fullscreen and self.is_foreground_fullscreen():
            return True
        proc = self.foreground_process_name()
        if self.matches_excluded(proc, excluded_apps):
            return True
        return False
