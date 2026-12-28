from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

AVAILABLE_CHORDS = [
    "Ctrl",
    "Shift",
    "Alt",
    "Ctrl+Shift",
    "Ctrl+Alt",
    "Shift+Alt",
]

VALID_THEMES = (
    "muta-blue",
    "dark",
    "neon",
    "summit",
    "light",
    "winter",
    "christmas",
    "newyear",
    "spring",
    "summer",
    "autumn",
)

VALID_COOKIE_BROWSERS = (
    "none",
    "chrome",
    "edge",
    "brave",
    "firefox",
)

THEME_ACCENTS_RGB: dict[str, tuple[int, int, int]] = {
    "muta-blue": (96, 165, 232), # Muta Glacier Blue (#60A5E8)
    "dark": (52, 236, 160),      # Electric Emerald (#34ECA0)
    "neon": (211, 245, 29),      # Neon Lime (#D3F51D)
    "summit": (96, 165, 232),    # Glacier Blue (#60A5E8)
    "light": (4, 120, 87),       # Deep Emerald
    "winter": (92, 225, 242),    # Arctic Frost Cyan (#5CE1F2)
    "christmas": (244, 91, 105), # Northern Pine & Cranberry (#F45B69)
    "newyear": (242, 201, 107),  # Midnight & Champagne 2027 (#F2C96B)
    "spring": (244, 114, 182),   # Sakura Pink
    "summer": (56, 189, 248),    # Ocean Sky
    "autumn": (251, 146, 60),    # Maple Amber
}


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        root = Path(base) / "Muta"
    else:
        root = Path.home() / ".muta"
    root.mkdir(parents=True, exist_ok=True)
    return root


def detect_windows_system_theme() -> str:
    if sys.platform != "win32":
        return "dark"
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(val) == 1 else "dark"
    except Exception:
        return "dark"


def set_windows_autostart(
    enabled: bool,
    command_path: str | None = None,
    *,
    background: bool = True,
) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                bg_flag = " --background" if background else ""
                if command_path:
                    cmd = command_path
                elif getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"{bg_flag}'
                else:
                    pyw = Path(sys.executable).with_name("pythonw.exe")
                    exe = str(pyw) if pyw.is_file() else sys.executable
                    cmd = f'"{exe}" -m muta.main{bg_flag}'
                winreg.SetValueEx(key, "Muta", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "Muta")
                except FileNotFoundError:
                    pass

        if enabled:
            _ensure_startup_approved("Muta")
        return True
    except Exception:
        return False


def _ensure_startup_approved(app_name: str = "Muta") -> None:
    """Görev Yöneticisi tarafından devre dışı bırakılan başlangıç kaydını yeniden etkinleştirir."""
    if sys.platform != "win32":
        return
    try:
        import winreg

        approved_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            approved_path,
            0,
            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE,
        ) as key:
            try:
                val, _ = winreg.QueryValueEx(key, app_name)
            except FileNotFoundError:
                return
            if isinstance(val, (bytes, bytearray)) and (len(val) == 0 or val[0] != 0x02):
                winreg.SetValueEx(key, app_name, 0, winreg.REG_BINARY, b"\x02" + b"\x00" * 11)
    except Exception:
        pass


def get_windows_autostart_status(app_name: str = "Muta") -> dict[str, object]:
    """Windows başlangıç kaydının ve StartupApproved durumunun özetini döndürür."""
    if sys.platform != "win32":
        return {"registered": False, "command": "", "approved": True}
    import winreg

    registered = False
    command = ""
    approved = True
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_QUERY_VALUE,
        ) as key:
            val, _ = winreg.QueryValueEx(key, app_name)
            if isinstance(val, str) and val.strip():
                registered = True
                command = val
    except Exception:
        pass

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run",
            0,
            winreg.KEY_QUERY_VALUE,
        ) as key:
            val, _ = winreg.QueryValueEx(key, app_name)
            if isinstance(val, (bytes, bytearray)) and len(val) > 0:
                approved = val[0] == 0x02
    except Exception:
        pass

    return {"registered": registered, "command": command, "approved": approved}


@dataclass
class AppSettings:
    language: str = "tr"
    theme: str = "muta-blue"  # "muta-blue" | "dark" | "neon" | "summit" | "light" | "winter" | "christmas" | "newyear" | ...
    seasonal_effects: bool = True
    global_wheel_enabled: bool = True
    wheel_hold_to_keep: bool = False
    wheel_toggle_hotkey: str = "F6"
    trim_in_hotkey: str = "I"
    trim_out_hotkey: str = "O"
    batch_download_subfolder: bool = True
    context_menu_enabled: bool = False
    chord_tools: str = "Ctrl"
    chord_convert: str = "Shift"
    chord_actions: str = "Alt"
    wheel_style: str = "glass"  # "glass" | "flat"
    wheel_scale: float = 1.0
    sound_feedback: bool = True
    sound_volume: int = 70
    photo_studio_window_size: str = "fullscreen"  # "compact" | "large" | "fullscreen"
    video_studio_window_size: str = "compact"  # "compact" | "large" | "fullscreen"
    show_live_preview: bool = True
    show_result_toast: bool = True
    subtle_animations: bool = True
    keep_in_tray: bool = True
    launch_at_login: bool = False
    auto_check_updates: bool = True
    pause_on_fullscreen: bool = True
    excluded_apps: list[str] = field(
        default_factory=lambda: [
            "Valorant",
            "VALORANT-Win64-Shipping",
            "League of Legends",
            "FactoryGameSteam-Win64-Shipping",
            "FortniteClient-Win64-Shipping",
        ]
    )
    output_mode: str = "alongside"  # "alongside" | "custom" | "ask"
    custom_output_dir: str = ""
    web_download_dir: str = field(default_factory=lambda: str(Path.home() / "Downloads"))
    web_cookies_browser: str = "none"  # "none" | "chrome" | "edge" | "brave" | "firefox"
    image_quality: int = 88
    webp_quality: int = 85
    video_crf: int = 24
    audio_bitrate: str = "192k"
    keep_metadata: bool = True
    # Muta v2.0 — Gömülü 32x indirme motoru özellikleri
    download_connections: int = 32
    speed_limit_mbps: int = 0  # 0 = sınırsız
    game_mode_enabled: bool = True
    game_mode_limit_mbps: int = 2
    auto_categorize_downloads: bool = True
    auto_extract_zip: bool = False
    post_download_action: str = "none"  # "none" | "sleep" | "shutdown"
    hf_token: str = ""

    def resolved_theme(self) -> str:
        if self.theme == "system":
            return detect_windows_system_theme()
        return self.theme if self.theme in VALID_THEMES else "dark"

    def accent_rgb(self) -> tuple[int, int, int]:
        return THEME_ACCENTS_RGB.get(self.resolved_theme(), THEME_ACCENTS_RGB["dark"])


class SettingsStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data_dir() / "settings.json")
        self.value = self._load()

    def _load(self) -> AppSettings:
        if not self.path.is_file():
            return AppSettings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if "prism_connections" in raw and "download_connections" not in raw:
                raw["download_connections"] = raw["prism_connections"]
            defaults = asdict(AppSettings())
            defaults.update({k: v for k, v in raw.items() if k in defaults})
            return AppSettings(**defaults)
        except Exception:
            return AppSettings()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(asdict(self.value), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
