from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class _StagedItem:
    staged_path: Path
    destination_dir: Path


class ExportTransaction:
    """Atomik çıktı yönetimi.

    Tüm çıktılar önce geçici çalışma alanına yazılır. Yalnızca işlem tamamen
    başarılı olduğunda benzersiz adlarla hedef klasöre taşınır; hata veya iptal
    durumunda hedef klasörde yarım/bozuk dosya bırakılmaz.
    """

    def __init__(self) -> None:
        self._root = Path(tempfile.mkdtemp(prefix="muta_tx_"))
        self._items: list[_StagedItem] = []
        self._published = False

    def make_staging_dir(self, label: str = "stage") -> Path:
        d = self._root / f"{label}_{len(self._items)}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def record(self, staged_path: Path, destination_dir: Path) -> None:
        if not staged_path.exists():
            raise FileNotFoundError(f"Geçici çıktı bulunamadı: {staged_path}")
        self._items.append(_StagedItem(staged_path=staged_path, destination_dir=destination_dir))

    @staticmethod
    def _unique_target(dest_dir: Path, name: str) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        candidate = dest_dir / name
        if not candidate.exists():
            return candidate
        stem = candidate.stem
        suffix = candidate.suffix
        index = 2
        while True:
            alt = dest_dir / f"{stem} ({index}){suffix}"
            if not alt.exists():
                return alt
            index += 1

    def publish(self) -> list[Path]:
        published_paths: list[Path] = []
        try:
            for item in self._items:
                target = self._unique_target(item.destination_dir, item.staged_path.name)
                shutil.move(str(item.staged_path), str(target))
                published_paths.append(target)
            self._published = True
            return published_paths
        except Exception:
            # Roll back already-moved outputs on partial failure
            for p in published_paths:
                try:
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
                    elif p.exists():
                        p.unlink(missing_ok=True)
                except OSError:
                    pass
            raise

    def cleanup(self) -> None:
        if self._root.exists():
            shutil.rmtree(self._root, ignore_errors=True)

    def __enter__(self) -> "ExportTransaction":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.cleanup()
