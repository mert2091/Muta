from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from muta.core.settings import app_data_dir


@dataclass
class LibraryEntry:
    timestamp: str
    operation: str
    inputs: list[str]
    outputs: list[str]


class LibraryStore:
    """Son 50 başarılı işlemi `%LOCALAPPDATA%/Muta/library.json` içinde saklar."""

    MAX_ENTRIES = 50

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data_dir() / "library.json")
        self._entries: list[LibraryEntry] = self._load()

    def _load(self) -> list[LibraryEntry]:
        if not self.path.is_file():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return [LibraryEntry(**item) for item in raw[: self.MAX_ENTRIES]]
        except Exception:
            return []

    @property
    def entries(self) -> list[LibraryEntry]:
        return list(self._entries)

    def add(self, operation: str, inputs: list[Path | str], outputs: list[Path]) -> LibraryEntry:
        entry = LibraryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            inputs=[str(p) for p in inputs],
            outputs=[str(p) for p in outputs],
        )
        self._entries.insert(0, entry)
        self._entries = self._entries[: self.MAX_ENTRIES]
        self._save()
        return entry

    def clear(self) -> None:
        self._entries.clear()
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([asdict(e) for e in self._entries], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
