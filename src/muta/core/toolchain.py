from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ToolInfo:
    name: str
    path: Path | None
    source: str

    @property
    def available(self) -> bool:
        return self.path is not None and self.path.is_file()


class Toolchain:
    """Bilgisayarda zaten kurulu araçları (ffmpeg, ffprobe, yt-dlp) otomatik algılar.

    Öncelik sırası:
    1. Muta'un kendi `.venv/Scripts` klasörü
    2. Sistem `PATH` (WinGet Gyan.FFmpeg dahil)
    3. Bilinen yerel kurulumlar (ör. `scratch/video/.venv/Scripts`, `%LOCALAPPDATA%`)
    """

    TOOL_NAMES = ("ffmpeg", "ffprobe", "yt-dlp", "gallery-dl")

    def __init__(self, extra_search_dirs: list[Path] | None = None) -> None:
        self._extra_dirs = list(extra_search_dirs or [])
        self._extra_dirs.extend(self._default_known_dirs())

    @staticmethod
    def _default_known_dirs() -> list[Path]:
        dirs: list[Path] = []
        # Current Python interpreter Scripts dir (own .venv)
        py_scripts = Path(sys.executable).resolve().parent
        dirs.append(py_scripts)

        # User's existing isolated video venv (yt-dlp already installed there)
        home = Path.home()
        video_venv = home / ".gemini" / "antigravity" / "scratch" / "video" / ".venv" / "Scripts"
        if video_venv.is_dir():
            dirs.append(video_venv)

        # LocalAppData Muta tools dir (for future on-demand downloads)
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            dirs.append(Path(local_app) / "Muta" / "tools")
        return dirs

    @staticmethod
    def _exe_name(name: str) -> str:
        return f"{name}.exe" if sys.platform == "win32" else name

    def find(self, name: str) -> ToolInfo:
        exe = self._exe_name(name)

        # 1. Own interpreter directory first
        own = Path(sys.executable).resolve().parent / exe
        if own.is_file():
            return ToolInfo(name=name, path=own, source="venv")

        # 2. System PATH
        found_in_path = shutil.which(name)
        if found_in_path:
            return ToolInfo(name=name, path=Path(found_in_path), source="PATH")

        # 3. Known local directories
        for d in self._extra_dirs:
            candidate = d / exe
            if candidate.is_file():
                return ToolInfo(name=name, path=candidate, source=str(d))

        return ToolInfo(name=name, path=None, source="missing")

    def status(self) -> dict[str, ToolInfo]:
        return {name: self.find(name) for name in self.TOOL_NAMES}

    def require(self, name: str) -> Path:
        info = self.find(name)
        if not info.available or info.path is None:
            raise FileNotFoundError(
                f"'{name}' aracı bulunamadı. Kurulum veya PATH ayarını kontrol edin."
            )
        return info.path

    def version_text(self, name: str) -> str | None:
        info = self.find(name)
        if not info.available or info.path is None:
            return None
        flag = "-version" if name in ("ffmpeg", "ffprobe") else "--version"
        try:
            creation = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            out = subprocess.check_output(
                [str(info.path), flag],
                stderr=subprocess.STDOUT,
                text=True,
                timeout=5,
                creationflags=creation,
            )
            first = out.strip().splitlines()[0] if out.strip() else ""
            return first[:90]
        except Exception:
            return None
