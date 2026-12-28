"""Muta taşınabilir Windows derleme betiği (PyInstaller)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent
    extra_data: list[str] = []
    try:
        import zxingcpp  # type: ignore

        zxing_libs = Path(zxingcpp.__file__).resolve().parent.parent / "zxing_cpp.libs"
        if zxing_libs.is_dir():
            extra_data.extend(["--add-data", f"{zxing_libs};zxing_cpp.libs"])
    except Exception:
        pass
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        "Muta",
        "--icon",
        str(root / "assets" / "muta.ico"),
        "--paths",
        str(root / "src"),
        "--add-data",
        f"{root / 'assets' / 'muta.ico'};assets",
        "--add-data",
        f"{root / 'assets' / 'muta-d2-tray.svg'};assets",
        "--add-data",
        f"{root / 'catalog' / 'feature_catalog.json'};catalog",
        "--add-data",
        f"{root / 'frontend' / 'dist'};frontend_dist",
        "--add-data",
        f"{root / 'bin' / 'engine' / 'muta-engine.exe'};engine",
        "--add-data",
        f"{root / 'bin' / 'engine' / 'muta-native-host.exe'};engine",
        "--add-data",
        f"{root / 'bin' / 'engine' / 'portable.txt'};engine",
        "--add-data",
        f"{root / 'bin' / 'engine' / 'THIRD-PARTY-LICENSES.txt'};engine",
        "--add-data",
        f"{root / 'bin' / 'engine' / 'extension'};engine/extension",
        *extra_data,
        "--hidden-import",
        "PySide6.QtWebEngineWidgets",
        "--hidden-import",
        "PySide6.QtWebChannel",
        "--hidden-import",
        "PySide6.QtNetwork",
        "--hidden-import",
        "PySide6.QtMultimedia",
        "--hidden-import",
        "PySide6.QtMultimediaWidgets",
        "--hidden-import",
        "pillow_heif",
        "--hidden-import",
        "pymupdf",
        "--hidden-import",
        "zxingcpp",
        "--hidden-import",
        "onnxruntime",
        "--hidden-import",
        "numpy",
        "--hidden-import",
        "qrcode",
        str(root / "src" / "muta" / "main.py"),
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(root))


if __name__ == "__main__":
    raise SystemExit(main())
