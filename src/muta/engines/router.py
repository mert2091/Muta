from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import Any

from muta.core.catalog import file_category
from muta.core.toolchain import Toolchain
from muta.core.transaction import ExportTransaction
from muta.engines.archive_engine import ArchiveEngine
from muta.engines.image_engine import ImageEngine
from muta.engines.media_engine import MediaEngine
from muta.engines.pdf_engine import PDFEngine
from muta.engines.qr_engine import QREngine
from muta.engines.web_download_engine import WebDownloadEngine


@dataclass
class ConversionResult:
    operation: str
    outputs: list[Path]
    extra_text: str = ""
    qr_codes: list[str] | None = None


class ConversionRouter:
    """Tüm dönüştürme ve araç işlemlerini atomik `ExportTransaction` içinde yürütür."""

    def __init__(self, toolchain: Toolchain | None = None) -> None:
        self.toolchain = toolchain or Toolchain()
        self.media = MediaEngine(self.toolchain)
        self.web = WebDownloadEngine(self.toolchain)

    def convert(
        self,
        inputs: list[Path],
        target_format: str,
        output_dir: Path | None = None,
        quality: int = 88,
        keep_metadata: bool = True,
        video_crf: int = 23,
        audio_bitrate: str = "192k",
    ) -> ConversionResult:
        if not inputs:
            raise ValueError("En az bir dosya seçin.")
        fmt = target_format.lower().lstrip(".")
        with ExportTransaction() as tx:
            for src in inputs:
                dest = output_dir or src.parent
                stage = tx.make_staging_dir("convert")
                cat = file_category(src)
                if src.is_dir() and fmt == "zip":
                    tx.record(ArchiveEngine.create_zip([src], stage), dest)
                elif cat == "image":
                    out = ImageEngine.convert(
                        src,
                        fmt,
                        stage,
                        quality=quality,
                        keep_metadata=keep_metadata,
                    )
                    tx.record(out, dest)
                elif cat == "pdf" and fmt in ("png", "jpg", "jpeg", "webp"):
                    outs = PDFEngine.render_to_images(src, fmt, stage)
                    if len(outs) > 1:
                        folder = stage / src.stem
                        folder.mkdir(parents=True, exist_ok=True)
                        for p in outs:
                            shutil.move(str(p), str(folder / p.name))
                        tx.record(folder, dest)
                    elif outs:
                        tx.record(outs[0], dest)
                elif cat == "pdf" and fmt == "docx":
                    tx.record(PDFEngine.to_docx(src, stage), dest)
                elif cat == "pdf" and fmt == "txt":
                    tx.record(PDFEngine.to_text(src, stage), dest)
                elif cat == "pdf" and fmt == "html":
                    tx.record(PDFEngine.to_html(src, stage), dest)
                elif cat == "archive":
                    tx.record(ArchiveEngine.convert_archive(src, fmt, stage), dest)
                elif cat == "doc":
                    src_ext = src.suffix.lower().lstrip(".")
                    if src_ext in ("docx", "doc", "pptx", "ppt") and fmt == "pdf":
                        tx.record(PDFEngine.office_to_pdf(src, stage), dest)
                    else:
                        tx.record(PDFEngine.convert_doc(src, fmt, stage), dest)
                elif cat in ("video", "audio"):
                    out = self.media.convert(
                        src,
                        fmt,
                        stage,
                        video_crf=video_crf,
                        audio_bitrate=audio_bitrate,
                    )
                    tx.record(out, dest)
                else:
                    raise ValueError(f"{src.name} dosyası .{fmt} formatına dönüştürülemiyor.")
            published = tx.publish()
        return ConversionResult(operation=f"Dönüştür → {fmt.upper()}", outputs=published)

    def run_tool(
        self,
        tool_id: str,
        inputs: list[Path],
        output_dir: Path | None = None,
        options: dict[str, Any] | None = None,
    ) -> ConversionResult:
        if not inputs:
            raise ValueError("En az bir dosya seçin.")
        opts = options or {}
        dest_default = output_dir or inputs[0].parent
        extra_text = ""
        qr_codes: list[str] | None = None

        with ExportTransaction() as tx:
            if tool_id == "createPDF":
                stage = tx.make_staging_dir("create_pdf")
                tx.record(ImageEngine.create_pdf(inputs, stage), dest_default)
            elif tool_id == "mergePDF":
                stage = tx.make_staging_dir("merge_pdf")
                tx.record(PDFEngine.merge(inputs, stage), dest_default)
            elif tool_id == "splitPDF":
                every_n = int(opts.get("every_n", 1))
                ranges_spec = opts.get("ranges_spec")
                for src in inputs:
                    stage = tx.make_staging_dir("split_pdf")
                    outs = PDFEngine.split(src, stage, every_n=every_n, ranges_spec=ranges_spec)
                    if len(outs) > 1:
                        folder = stage / src.stem
                        folder.mkdir(parents=True, exist_ok=True)
                        for p in outs:
                            shutil.move(str(p), str(folder / p.name))
                        tx.record(folder, output_dir or src.parent)
                    elif outs:
                        tx.record(outs[0], output_dir or src.parent)
            elif tool_id == "organizePDF":
                page_specs = opts.get("page_specs")
                if not page_specs:
                    raise ValueError("Düzenlenecek sayfa listesi belirtilmedi.")
                stage = tx.make_staging_dir("org_pdf")
                tx.record(PDFEngine.organize(inputs[0], page_specs, stage), dest_default)
            elif tool_id == "extractArchive":
                for src in inputs:
                    stage = tx.make_staging_dir("extract")
                    tx.record(ArchiveEngine.extract(src, stage), output_dir or src.parent)
            elif tool_id == "createArchive":
                stage = tx.make_staging_dir("zip")
                tx.record(ArchiveEngine.create_zip(inputs, stage), dest_default)
            elif tool_id == "readQRCode":
                stage = tx.make_staging_dir("qr")
                scan_paths: list[Path] = []
                for p in inputs:
                    if file_category(p) == "pdf":
                        scan_paths.extend(PDFEngine.render_to_images(p, "png", stage, dpi=180))
                    else:
                        scan_paths.append(p)
                out, codes = QREngine.export_text(scan_paths, stage)
                qr_codes = codes
                if codes and opts.get("save_txt", True):
                    tx.record(out, dest_default)
                extra_text = "\n".join(codes) if codes else "QR / barkod bulunamadı."
            elif tool_id == "joinVideos":
                stage = tx.make_staging_dir("join")
                tx.record(self.media.join_videos(inputs, stage), dest_default)
            elif tool_id == "compress":
                overwrite = bool(opts.get("overwrite_original", False))
                preset = str(opts.get("preset", "balanced"))
                reduce_images = bool(opts.get("reduce_images", False))
                for src in inputs:
                    stage = tx.make_staging_dir("compress")
                    cat = file_category(src)
                    if src.is_dir():
                        out = ArchiveEngine.create_zip([src], stage)
                    elif cat == "image":
                        out = ImageEngine.compress(
                            src,
                            stage,
                            quality=int(opts.get("quality", 72)),
                            target_kb=opts.get("target_kb"),
                            scale_percent=int(opts.get("scale_percent", 100)),
                        )
                    elif cat == "pdf":
                        out = PDFEngine.compress(
                            src,
                            stage,
                            preset=preset,
                            quality=int(opts.get("quality", 75)),
                            reduce_images=reduce_images,
                        )
                    elif cat in ("video", "audio"):
                        out = self.media.compress(src, stage, crf=int(opts.get("crf", 28)))
                    else:
                        raise ValueError(f"Sıkıştırma desteklenmiyor: {src.name}")
                    if overwrite and src.is_file():
                        tmp_target = src.with_name(f".{src.stem}.muta_tmp{src.suffix}")
                        shutil.copy2(str(out), str(tmp_target))
                        tmp_target.replace(src)
                        tx._published_override = getattr(tx, "_published_override", [])  # type: ignore[attr-defined]
                        tx._published_override.append(src)  # type: ignore[attr-defined]
                    else:
                        tx.record(out, output_dir or src.parent)
            elif tool_id == "removeMetadata":
                for src in inputs:
                    stage = tx.make_staging_dir("meta")
                    if file_category(src) != "image":
                        raise ValueError(f"Metadata silme şu an görsellerde desteklenir: {src.name}")
                    tx.record(ImageEngine.remove_metadata(src, stage), output_dir or src.parent)
            elif tool_id == "cropImage":
                box = opts.get("box")
                rotate_deg = int(opts.get("rotate_deg", 0))
                flip_h = bool(opts.get("flip_h", False))
                overwrite = bool(opts.get("overwrite", False))
                if not box and not rotate_deg and not flip_h:
                    raise ValueError("Kırpma alanı (box) belirtilmedi.")
                for src in inputs:
                    stage = tx.make_staging_dir("crop")
                    out = ImageEngine.crop_transform(
                        src,
                        tuple(box) if box else None,
                        stage,
                        rotate_deg=rotate_deg,
                        flip_h=flip_h,
                        overwrite=overwrite,
                    )
                    if overwrite:
                        tx._published_override = getattr(tx, "_published_override", [])  # type: ignore[attr-defined]
                        tx._published_override.append(out)  # type: ignore[attr-defined]
                    else:
                        tx.record(out, output_dir or src.parent)
            elif tool_id == "censorImage":
                regions = opts.get("regions") or []
                if not regions:
                    raise ValueError("Sansürlenecek alan seçilmedi.")
                for src in inputs:
                    stage = tx.make_staging_dir("censor")
                    tx.record(ImageEngine.censor(src, regions, stage), output_dir or src.parent)
            elif tool_id == "editImage":
                for src in inputs:
                    stage = tx.make_staging_dir("edit")
                    tx.record(
                        ImageEngine.adjust(
                            src,
                            stage,
                            brightness=float(opts.get("brightness", 1.0)),
                            contrast=float(opts.get("contrast", 1.0)),
                            saturation=float(opts.get("saturation", 1.0)),
                            sharpness=float(opts.get("sharpness", 1.0)),
                            warmth=float(opts.get("warmth", 0.0)),
                            preset=str(opts.get("preset", "original")),
                        ),
                        output_dir or src.parent,
                    )
            elif tool_id == "addBackground":
                for src in inputs:
                    stage = tx.make_staging_dir("bg")
                    tx.record(
                        ImageEngine.add_background(
                            src,
                            stage,
                            mode=str(opts.get("mode", "color")),
                            color=str(opts.get("color", "#111827")),
                            blur_radius=int(opts.get("blur_radius", 18)),
                            bg_image_path=opts.get("bg_image_path"),
                            remove_bg_first=bool(opts.get("remove_bg_first", False)),
                            padding_pct=int(opts.get("padding_pct", 0)),
                            radius_px=int(opts.get("radius_px", 0)),
                        ),
                        output_dir or src.parent,
                    )
            elif tool_id == "createQRCode":
                qr_text = str(opts.get("text") or "").strip()
                if not qr_text:
                    raise ValueError("QR kod içeriği boş olamaz.")
                stage = tx.make_staging_dir("qr_gen")
                stem = inputs[0].stem if inputs else "muta"
                tx.record(QREngine.create_qr(qr_text, stage, filename=f"{stem}_qr.png"), dest_default)
            elif tool_id == "photoStudio":
                from muta.engines.photo_studio_engine import export_photo_studio

                studio_state = opts.get("state")
                overwrite = bool(opts.get("overwrite", False))
                if studio_state is None:
                    raise ValueError("Fotoğraf Stüdyosu durumu eksik.")
                stage = tx.make_staging_dir("studio")
                out = export_photo_studio(inputs[0], studio_state, stage, overwrite=overwrite)
                if overwrite:
                    tx._published_override = getattr(tx, "_published_override", [])  # type: ignore[attr-defined]
                    tx._published_override.append(out)  # type: ignore[attr-defined]
                else:
                    tx.record(out, output_dir or inputs[0].parent)
            elif tool_id == "muteVideo":
                for src in inputs:
                    stage = tx.make_staging_dir("mute")
                    tx.record(self.media.mute_video(src, stage), output_dir or src.parent)
            elif tool_id in ("trimVideo", "trimAudio"):
                start = float(opts.get("start", 0.0))
                end = float(opts.get("end", 0.0))
                for src in inputs:
                    stage = tx.make_staging_dir("trim")
                    tx.record(self.media.trim(src, start, end, stage), output_dir or src.parent)
            elif tool_id == "changeVideoSpeed":
                factor = float(opts.get("factor", 2.0))
                for src in inputs:
                    stage = tx.make_staging_dir("speed")
                    tx.record(self.media.change_speed(src, factor, stage), output_dir or src.parent)
            elif tool_id == "normalizeAudio":
                for src in inputs:
                    stage = tx.make_staging_dir("norm")
                    tx.record(self.media.normalize_audio(src, stage), output_dir or src.parent)
            elif tool_id == "removeBackground":
                for src in inputs:
                    stage = tx.make_staging_dir("nobg")
                    tx.record(ImageEngine.remove_background(src, stage), output_dir or src.parent)
            elif tool_id == "upscaleImage":
                for src in inputs:
                    stage = tx.make_staging_dir("up2x")
                    tx.record(ImageEngine.upscale_2x(src, stage), output_dir or src.parent)
            elif tool_id == "ocrImage":
                for src in inputs:
                    stage = tx.make_staging_dir("ocr")
                    tx.record(ImageEngine.ocr_image(src, stage), output_dir or src.parent)
            elif tool_id == "protectPDF":
                password = str(opts.get("password") or "")
                if not password:
                    raise ValueError("PDF şifrelemek için bir şifre girin.")
                for src in inputs:
                    stage = tx.make_staging_dir("lockpdf")
                    tx.record(PDFEngine.protect_pdf(src, stage, password), output_dir or src.parent)
            elif tool_id == "unlockPDF":
                password = str(opts.get("password") or "")
                for src in inputs:
                    stage = tx.make_staging_dir("unlockpdf")
                    tx.record(PDFEngine.unlock_pdf(src, stage, password), output_dir or src.parent)
            elif tool_id in ("cropVertical916", "compressDiscord10MB", "compressWhatsapp25MB"):
                start_opt = opts.get("start")
                end_opt = opts.get("end")
                for src in inputs:
                    stage = tx.make_staging_dir("platform")
                    work_src = src
                    if start_opt is not None and end_opt is not None and float(end_opt) > float(start_opt):
                        try:
                            dur = self.media.probe_duration(src)
                        except Exception:
                            dur = float(end_opt)
                        if float(start_opt) > 0.05 or float(end_opt) < max(0.5, dur - 0.1):
                            trim_stage = tx.make_staging_dir("trim_pre")
                            work_src = self.media.trim(src, float(start_opt), float(end_opt), trim_stage)
                    if tool_id == "cropVertical916":
                        tx.record(self.media.crop_vertical_916(work_src, stage), output_dir or src.parent)
                    elif tool_id == "compressDiscord10MB":
                        tx.record(self.media.compress_to_target_mb(work_src, stage, 10.0), output_dir or src.parent)
                    else:
                        tx.record(self.media.compress_to_target_mb(work_src, stage, 25.0), output_dir or src.parent)
            else:
                raise ValueError(f"Bilinmeyen araç: {tool_id}")
            published = tx.publish()
            override = getattr(tx, "_published_override", None)
            if override:
                published = list(override) + published
        return ConversionResult(operation=tool_id, outputs=published, extra_text=extra_text, qr_codes=qr_codes)

    def download_web(
        self,
        url: str,
        output_dir: Path,
        mode: str = "video",
        max_height: int | None = None,
        audio_only: bool = False,
        cookies_browser: str = "none",
        selected_items: list[int] | None = None,
    ) -> ConversionResult:
        mode_labels = {
            "photos": "Fotoğraf",
            "video": "Video",
            "audio": "Ses · MP3",
            "thumbnail": "Küçük Resim",
        }
        with ExportTransaction() as tx:
            stage = tx.make_staging_dir("webdl")
            files = self.web.download(
                url,
                stage,
                mode=mode,
                max_height=max_height,
                audio_only=audio_only,
                cookies_browser=cookies_browser,
                selected_items=selected_items,
            )
            for f in files:
                tx.record(f, output_dir)
            published = tx.publish()
        label = mode_labels.get(mode, mode)
        return ConversionResult(operation=f"Sosyal Medya ({label})", outputs=published)
