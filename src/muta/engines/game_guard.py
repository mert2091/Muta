from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

DEFAULT_GAME_PROCESSES = {
    "valorant.exe",
    "valorant-win64-shipping.exe",
    "league of legends.exe",
    "factorygamesteam-win64-shipping.exe",
    "factorygame-win64-shipping.exe",
    "cs2.exe",
    "r5apex.exe",
    "fortniteclient-win64-shipping.exe",
}

FRIENDLY_GAME_NAMES = {
    "valorant.exe": "Valorant",
    "valorant-win64-shipping.exe": "Valorant",
    "league of legends.exe": "League of Legends",
    "factorygamesteam-win64-shipping.exe": "Satisfactory",
    "factorygame-win64-shipping.exe": "Satisfactory",
    "cs2.exe": "Counter-Strike 2",
    "r5apex.exe": "Apex Legends",
    "fortniteclient-win64-shipping.exe": "Fortnite",
}


def list_running_process_names() -> set[str]:
    """Fast, zero-dependency Win32 process snapshot."""
    if sys.platform != "win32":
        return set()

    TH32CS_SNAPPROCESS = 0x00000002

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    names: set[str] = set()
    kernel32 = ctypes.windll.kernel32
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == wintypes.HANDLE(-1).value or not snap:
        return names
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                if entry.szExeFile:
                    names.add(entry.szExeFile.lower())
                if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    except Exception:
        pass
    finally:
        kernel32.CloseHandle(snap)
    return names


def detect_running_game(extra_names: list[str] | None = None) -> str | None:
    """Returns a friendly display name for the first active game process, or None."""
    targets = set(DEFAULT_GAME_PROCESSES)
    if extra_names:
        for raw in extra_names:
            clean = (raw or "").strip().lower()
            if not clean:
                continue
            targets.add(clean if clean.endswith(".exe") else f"{clean}.exe")

    running = list_running_process_names()
    for proc in sorted(targets):
        if proc in running:
            return FRIENDLY_GAME_NAMES.get(proc, proc.replace(".exe", ""))
    return None
