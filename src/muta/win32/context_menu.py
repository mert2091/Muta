from __future__ import annotations

import sys
from pathlib import Path

_BASE_KEY = r"Software\Classes\*\shell\Muta"


def _resolve_command_base(exe_cmd: str | None = None) -> str:
    if exe_cmd:
        return exe_cmd
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pyw) if pyw.is_file() else sys.executable
    return f'"{exe}" -m muta.main'


def _resolve_icon_path() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / "assets" / "muta.ico"  # type: ignore[attr-defined]
    else:
        p = Path(__file__).resolve().parents[3] / "assets" / "muta.ico"
    if p.is_file():
        return str(p)
    return sys.executable


def _delete_tree(winreg, root, subkey: str) -> None:
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            children: list[str] = []
            idx = 0
            while True:
                try:
                    children.append(winreg.EnumKey(key, idx))
                    idx += 1
                except OSError:
                    break
        for child in children:
            _delete_tree(winreg, root, f"{subkey}\\{child}")
        winreg.DeleteKey(root, subkey)
    except FileNotFoundError:
        return


def set_windows_context_menu(enabled: bool, exe_cmd: str | None = None) -> bool:
    """HKCU altında yönetici izni gerektirmeden WinRAR tarzı Muta sağ tık menüsü kurar/kaldırır."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        root = winreg.HKEY_CURRENT_USER
        if not enabled:
            _delete_tree(winreg, root, _BASE_KEY)
            return True

        cmd_base = _resolve_command_base(exe_cmd)
        icon_path = _resolve_icon_path()

        _delete_tree(winreg, root, _BASE_KEY)
        with winreg.CreateKey(root, _BASE_KEY) as parent:
            winreg.SetValueEx(parent, "MUIVerb", 0, winreg.REG_SZ, "Muta")
            winreg.SetValueEx(parent, "Icon", 0, winreg.REG_SZ, icon_path)
            winreg.SetValueEx(parent, "SubCommands", 0, winreg.REG_SZ, "")

        items = [
            ("01_open", "Muta ile Aç", f'{cmd_base} --open "%1"'),
            ("02_jpg", "JPG'ye Dönüştür", f'{cmd_base} --quick-convert jpg "%1"'),
            ("03_png", "PNG'ye Dönüştür", f'{cmd_base} --quick-convert png "%1"'),
            ("04_webp", "WEBP'ye Dönüştür", f'{cmd_base} --quick-convert webp "%1"'),
            ("05_pdf", "PDF'ye Dönüştür", f'{cmd_base} --quick-convert pdf "%1"'),
            ("06_compress", "Sıkıştır", f'{cmd_base} --quick-tool compress "%1"'),
        ]
        for sub_id, label, command in items:
            sub_path = f"{_BASE_KEY}\\shell\\{sub_id}"
            with winreg.CreateKey(root, sub_path) as sub_key:
                winreg.SetValueEx(sub_key, "", 0, winreg.REG_SZ, label)
            with winreg.CreateKey(root, f"{sub_path}\\command") as cmd_key:
                winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, command)
        return True
    except Exception:
        return False
