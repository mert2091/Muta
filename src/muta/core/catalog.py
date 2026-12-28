from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "avif", "bmp", "tiff", "tif", "heic", "heif", "ico"}
VIDEO_EXTS = {"mp4", "mov", "mkv", "webm", "avi", "gif"}
AUDIO_EXTS = {"mp3", "wav", "m4a", "aac", "flac", "ogg", "opus", "wma", "aiff"}
PDF_EXTS = {"pdf"}
ARCHIVE_EXTS = {"zip", "7z", "tar", "rar"}
DOC_EXTS = {"txt", "md", "html", "rtf", "docx", "doc", "pptx", "ppt"}


def file_ext(path: str | Path) -> str:
    return Path(path).suffix.lstrip(".").lower()


def file_category(path: str | Path) -> str:
    if Path(path).is_dir():
        return "folder"
    ext = file_ext(path)
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in PDF_EXTS:
        return "pdf"
    if ext in ARCHIVE_EXTS:
        return "archive"
    if ext in DOC_EXTS:
        return "doc"
    return "other"


@dataclass(frozen=True)
class FeatureCatalog:
    version: str
    conversion_matrix: dict[str, list[str]]
    single_tools: dict[str, list[str]]
    multiple_tools: dict[str, list[str]]
    tool_names: dict[str, str]
    file_actions: list[dict[str, str]]

    @classmethod
    def load(cls, path: Path | None = None) -> "FeatureCatalog":
        if path is None:
            if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
                path = Path(sys._MEIPASS) / "catalog" / "feature_catalog.json"  # type: ignore[attr-defined]
            else:
                path = Path(__file__).resolve().parents[3] / "catalog" / "feature_catalog.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            version=data["version"],
            conversion_matrix=data["conversionMatrix"],
            single_tools=data["singleTools"],
            multiple_tools=data["multipleTools"],
            tool_names=data["toolNames"],
            file_actions=data["fileActions"],
        )

    def conversion_targets(self, paths: Iterable[str | Path]) -> list[str]:
        path_list = list(paths)
        if not path_list:
            return []
        if any(Path(p).is_dir() for p in path_list):
            return ["zip"]
        exts = [file_ext(p) for p in path_list]
        sets = [set(self.conversion_matrix.get(e, [])) for e in exts]
        common = set.intersection(*sets) if sets else set()
        # Keep deterministic order from the first extension's list
        first_order = self.conversion_matrix.get(exts[0], [])
        return [fmt for fmt in first_order if fmt in common]

    def available_tools(self, paths: Iterable[str | Path]) -> list[tuple[str, str]]:
        path_list = list(paths)
        if not path_list:
            return []
        if any(Path(p).is_dir() for p in path_list):
            return [("createArchive", self.tool_label("createArchive"))]
        exts = [file_ext(p) for p in path_list]
        if len(path_list) == 1:
            ids = list(self.single_tools.get(exts[0], []))
        else:
            sets = [set(self.multiple_tools.get(e, ["createArchive"])) for e in exts]
            common = set.intersection(*sets) if sets else set()
            first_order = self.multiple_tools.get(exts[0], ["createArchive"])
            ids = [tid for tid in first_order if tid in common]
            if "createArchive" not in ids:
                ids.append("createArchive")
        return [(tid, self.tool_names.get(tid, tid)) for tid in ids]

    def tool_label(self, tool_id: str) -> str:
        return self.tool_names.get(tool_id, tool_id)
