from __future__ import annotations

import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path
import py7zr


def _ensure_safe_member(root: Path, member_name: str) -> None:
    resolved_root = root.resolve()
    dest = (resolved_root / member_name).resolve()
    if not dest.is_relative_to(resolved_root):
        raise ValueError(f"Güvensiz arşiv yolu engellendi: {member_name}")


def _unique_arcname(used: set[str], name: str) -> str:
    if name not in used:
        used.add(name)
        return name
    p = Path(name)
    idx = 2
    while True:
        cand = str(p.with_name(f"{p.stem} ({idx}){p.suffix}"))
        if cand not in used:
            used.add(cand)
            return cand
        idx += 1


class ArchiveEngine:
    @staticmethod
    def extract(input_path: Path, out_dir: Path) -> Path:
        target_folder = out_dir / input_path.stem
        target_folder.mkdir(parents=True, exist_ok=True)
        ext = input_path.suffix.lower().lstrip(".")

        if ext == "zip":
            with zipfile.ZipFile(input_path, "r") as zf:
                for member in zf.infolist():
                    _ensure_safe_member(target_folder, member.filename)
                zf.extractall(target_folder)
        elif ext == "7z":
            with py7zr.SevenZipFile(input_path, mode="r") as zf:
                for name in zf.getnames():
                    _ensure_safe_member(target_folder, name)
                zf.extractall(path=target_folder)
        elif ext == "tar":
            with tarfile.open(input_path, "r:*") as tf:
                for member in tf.getmembers():
                    _ensure_safe_member(target_folder, member.name)
                tf.extractall(target_folder, filter="data")
        elif ext == "rar":
            import subprocess
            import sys

            tar_bin = shutil.which("tar.exe") or shutil.which("tar")
            if not tar_bin:
                raise RuntimeError("RAR açmak için sistemde tar.exe bulunamadı.")
            kw: dict = {"capture_output": True, "text": True, "timeout": 120}
            if sys.platform == "win32":
                kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run([tar_bin, "-xf", str(input_path), "-C", str(target_folder)], **kw)
            if proc.returncode != 0:
                raise RuntimeError(f"RAR arşivi açılamadı: {(proc.stderr or '').strip() or 'bilinmeyen hata'}")
        else:
            raise ValueError(f"Desteklenmeyen arşiv formatı: .{ext}")

        return target_folder

    @staticmethod
    def convert_archive(input_path: Path, target_format: str, out_dir: Path) -> Path:
        fmt = target_format.lower().lstrip(".")
        if fmt not in ("zip", "7z", "tar"):
            raise ValueError(f"Desteklenmeyen arşiv hedef formatı: .{fmt}")
        out_path = out_dir / f"{input_path.stem}.{fmt}"
        with tempfile.TemporaryDirectory(prefix="muta_arc_") as tmp:
            extracted = ArchiveEngine.extract(input_path, Path(tmp))
            files = [p for p in extracted.rglob("*") if p.is_file()]
            if fmt == "zip":
                used: set[str] = set()
                with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                    for f in files:
                        rel = str(f.relative_to(extracted)).replace("\\", "/")
                        zf.write(f, arcname=_unique_arcname(used, rel))
            elif fmt == "7z":
                with py7zr.SevenZipFile(out_path, "w") as zf:
                    for f in files:
                        rel = str(f.relative_to(extracted)).replace("\\", "/")
                        zf.write(f, arcname=rel)
            elif fmt == "tar":
                with tarfile.open(out_path, "w") as tf:
                    for f in files:
                        rel = str(f.relative_to(extracted)).replace("\\", "/")
                        tf.add(f, arcname=rel)
        return out_path

    @staticmethod
    def create_zip(input_paths: list[Path], out_dir: Path) -> Path:
        if not input_paths:
            raise ValueError("Arşivlemek için en az bir dosya seçin.")
        name = f"{input_paths[0].stem}.zip" if len(input_paths) == 1 else f"{input_paths[0].stem}_archive.zip"
        out_path = out_dir / name
        used_names: set[str] = set()
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for p in input_paths:
                if p.is_dir():
                    for child in p.rglob("*"):
                        if child.is_file():
                            rel = str(child.relative_to(p.parent)).replace("\\", "/")
                            zf.write(child, arcname=_unique_arcname(used_names, rel))
                elif p.is_file():
                    zf.write(p, arcname=_unique_arcname(used_names, p.name))
        return out_path
