from __future__ import annotations

from pathlib import Path
import pymupdf
from pypdf import PdfReader, PdfWriter


def parse_page_ranges(spec: str, total_pages: int) -> list[list[int]]:
    """'1-3, 5, 7-9' biçimindeki sayfa aralıklarını 0-indeksli gruplara böler."""
    groups: list[list[int]] = []
    for part in spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            a_str, b_str = token.split("-", 1)
            a, b = int(a_str.strip()), int(b_str.strip())
            if a < 1 or b > total_pages or a > b:
                raise ValueError(f"Geçersiz sayfa aralığı: {token} (toplam {total_pages})")
            groups.append(list(range(a - 1, b)))
        else:
            p = int(token)
            if p < 1 or p > total_pages:
                raise ValueError(f"Geçersiz sayfa numarası: {p} (toplam {total_pages})")
            groups.append([p - 1])
    if not groups:
        raise ValueError("En az bir sayfa veya aralık belirtin.")
    return groups


class PDFEngine:
    @staticmethod
    def page_count(input_path: Path) -> int:
        return len(PdfReader(str(input_path)).pages)

    @staticmethod
    def render_thumbnails(input_path: Path, max_width: int = 160) -> list[bytes]:
        doc = pymupdf.open(str(input_path))
        thumbs: list[bytes] = []
        try:
            for page in doc:
                zoom = max_width / max(1.0, page.rect.width)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                thumbs.append(pix.tobytes("png"))
        finally:
            doc.close()
        return thumbs

    @staticmethod
    def merge(input_paths: list[Path], out_dir: Path) -> Path:
        if len(input_paths) < 2:
            raise ValueError("PDF birleştirmek için en az 2 dosya gerekir.")
        writer = PdfWriter()
        for p in input_paths:
            reader = PdfReader(str(p))
            for page in reader.pages:
                writer.add_page(page)
        out_path = out_dir / f"{input_paths[0].stem}_merged.pdf"
        with out_path.open("wb") as f:
            writer.write(f)
        return out_path

    @staticmethod
    def split(
        input_path: Path,
        out_dir: Path,
        every_n: int = 1,
        ranges_spec: str | None = None,
    ) -> list[Path]:
        reader = PdfReader(str(input_path))
        total = len(reader.pages)
        if ranges_spec and ranges_spec.strip():
            groups = parse_page_ranges(ranges_spec, total)
        else:
            step = max(1, every_n)
            groups = [list(range(i, min(i + step, total))) for i in range(0, total, step)]

        outputs: list[Path] = []
        for idx, page_indices in enumerate(groups, start=1):
            writer = PdfWriter()
            for pi in page_indices:
                writer.add_page(reader.pages[pi])
            suffix = f"part_{idx:03d}" if len(page_indices) > 1 else f"page_{page_indices[0] + 1:03d}"
            page_path = out_dir / f"{input_path.stem}_{suffix}.pdf"
            with page_path.open("wb") as f:
                writer.write(f)
            outputs.append(page_path)
        return outputs

    @staticmethod
    def organize(input_path: Path, page_specs: list[tuple[int, int]], out_dir: Path) -> Path:
        """PDF sayfalarını yeniden sıralar, döndürür, çoğaltır veya siler.

        page_specs: [(source_zero_based_index, rotation_degrees), ...]
        """
        if not page_specs:
            raise ValueError("En az bir sayfa kalmalıdır.")
        reader = PdfReader(str(input_path))
        writer = PdfWriter()
        for page_idx, rot in page_specs:
            page = reader.pages[page_idx]
            if rot % 360 != 0:
                page.rotate(rot % 360)
            writer.add_page(page)
        out_path = out_dir / f"{input_path.stem}_organized.pdf"
        with out_path.open("wb") as f:
            writer.write(f)
        return out_path

    @staticmethod
    def render_to_images(input_path: Path, target_format: str, out_dir: Path, dpi: int = 150) -> list[Path]:
        ext = target_format.lower().lstrip(".")
        if ext not in ("png", "jpg", "jpeg", "webp"):
            raise ValueError(f"PDF yalnızca PNG, JPG veya WEBP olarak dışa aktarılabilir: {target_format}")
        norm_ext = "jpg" if ext == "jpeg" else ext
        doc = pymupdf.open(str(input_path))
        outputs: list[Path] = []
        try:
            scale = dpi / 72.0
            mat = pymupdf.Matrix(scale, scale)
            for idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(matrix=mat, alpha=False)
                out_path = out_dir / f"{input_path.stem}_page_{idx:03d}.{norm_ext}"
                if norm_ext == "webp":
                    from PIL import Image
                    import io
                    with Image.open(io.BytesIO(pix.tobytes("png"))) as im:
                        im.save(out_path, format="WEBP", quality=88)
                else:
                    pix.save(str(out_path))
                outputs.append(out_path)
        finally:
            doc.close()
        return outputs

    @staticmethod
    def to_text(input_path: Path, out_dir: Path) -> Path:
        out_path = out_dir / f"{input_path.stem}.txt"
        doc = pymupdf.open(str(input_path))
        try:
            parts = [page.get_text("text") for page in doc]
        finally:
            doc.close()
        out_path.write_text("\n\n".join(parts), encoding="utf-8")
        return out_path

    @staticmethod
    def to_html(input_path: Path, out_dir: Path) -> Path:
        out_path = out_dir / f"{input_path.stem}.html"
        doc = pymupdf.open(str(input_path))
        try:
            parts = [page.get_text("html") for page in doc]
        finally:
            doc.close()
        body = "\n<hr/>\n".join(parts)
        out_path.write_text(f"<!doctype html><html><meta charset='utf-8'><body>{body}</body></html>", encoding="utf-8")
        return out_path

    @staticmethod
    def to_docx(input_path: Path, out_dir: Path) -> Path:
        from docx import Document

        out_path = out_dir / f"{input_path.stem}.docx"
        pdf_doc = pymupdf.open(str(input_path))
        word_doc = Document()
        try:
            total = len(pdf_doc)
            for idx, page in enumerate(pdf_doc):
                blocks = page.get_text("blocks")
                blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                wrote_any = False
                for b in blocks:
                    if len(b) >= 7 and b[6] != 0:
                        continue
                    text = (b[4] or "").strip()
                    if not text:
                        continue
                    lines = [" ".join(ln.split()) for ln in text.splitlines() if ln.strip()]
                    if lines:
                        word_doc.add_paragraph(" ".join(lines))
                        wrote_any = True
                if not wrote_any:
                    raw = page.get_text("text").strip()
                    if raw:
                        word_doc.add_paragraph(raw)
                if idx < total - 1:
                    word_doc.add_page_break()
        finally:
            pdf_doc.close()
        word_doc.save(str(out_path))
        return out_path

    @staticmethod
    def convert_doc(input_path: Path, target_format: str, out_dir: Path) -> Path:
        fmt = target_format.lower().lstrip(".")
        raw = input_path.read_text(encoding="utf-8", errors="replace")
        src_ext = input_path.suffix.lower().lstrip(".")
        if fmt == "pdf":
            out_path = out_dir / f"{input_path.stem}.pdf"
            import html as html_lib
            if src_ext == "html":
                html_body = raw
            else:
                escaped = html_lib.escape(raw).replace("\n", "<br/>")
                html_body = f"<html><body style='font-family:sans-serif;font-size:11pt;line-height:1.4'>{escaped}</body></html>"
            story = pymupdf.Story(html=html_body)
            writer = pymupdf.DocumentWriter(str(out_path))
            mediabox = pymupdf.paper_rect("a4")
            where = mediabox + (36, 36, -36, -36)
            more = True
            while more:
                dev = writer.begin_page(mediabox)
                more, _ = story.place(where)
                story.draw(dev, None)
                writer.end_page()
            writer.close()
            return out_path
        if fmt in ("txt", "md"):
            out_path = out_dir / f"{input_path.stem}.{fmt}"
            if src_ext == "html" and fmt == "txt":
                import re
                plain = re.sub(r"<[^>]+>", "", raw)
                out_path.write_text(plain, encoding="utf-8")
            else:
                out_path.write_text(raw, encoding="utf-8")
            return out_path
        if fmt == "html":
            import html as html_lib
            out_path = out_dir / f"{input_path.stem}.html"
            escaped = html_lib.escape(raw).replace("\n", "<br/>\n")
            out_path.write_text(f"<!doctype html><html><meta charset='utf-8'><body><pre style='font-family:sans-serif;white-space:pre-wrap'>{escaped}</pre></body></html>", encoding="utf-8")
            return out_path
        raise ValueError(f"Desteklenmeyen belge hedef formatı: .{fmt}")

    @staticmethod
    def compress(
        input_path: Path,
        out_dir: Path,
        preset: str = "balanced",
        quality: int = 75,
        reduce_images: bool = False,
    ) -> Path:
        out_path = out_dir / f"{input_path.stem}_compressed.pdf"
        doc = pymupdf.open(str(input_path))
        try:
            if reduce_images or preset == "small":
                import io
                from PIL import Image

                img_q = max(25, min(90, int(quality if preset != "small" else min(quality, 58))))
                seen_xrefs: set[int] = set()
                for page in doc:
                    for info in page.get_images(full=True):
                        xref = info[0]
                        if xref in seen_xrefs:
                            continue
                        seen_xrefs.add(xref)
                        try:
                            extracted = doc.extract_image(xref)
                            raw_bytes = extracted.get("image")
                            if not raw_bytes or len(raw_bytes) < 20_000:
                                continue
                            with Image.open(io.BytesIO(raw_bytes)) as im:
                                if im.mode not in ("RGB", "L"):
                                    im = im.convert("RGB")
                                if preset == "small" and max(im.size) > 1600:
                                    im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                                buf = io.BytesIO()
                                im.save(buf, format="JPEG", quality=img_q, optimize=True)
                                if len(buf.getvalue()) < len(raw_bytes):
                                    page.replace_image(xref, stream=buf.getvalue())
                        except Exception:
                            continue
            doc.save(str(out_path), garbage=4, deflate=True, clean=True)
        finally:
            doc.close()
        return out_path

    @staticmethod
    def protect_pdf(input_path: Path, out_dir: Path, password: str) -> Path:
        if not password:
            raise ValueError("Şifre boş olamaz.")
        out_path = out_dir / f"{input_path.stem}_locked.pdf"
        doc = pymupdf.open(str(input_path))
        try:
            doc.save(
                str(out_path),
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw=password,
                owner_pw=password,
                garbage=3,
                deflate=True,
            )
        finally:
            doc.close()
        return out_path

    @staticmethod
    def unlock_pdf(input_path: Path, out_dir: Path, password: str = "") -> Path:
        out_path = out_dir / f"{input_path.stem}_unlocked.pdf"
        doc = pymupdf.open(str(input_path))
        try:
            if doc.needs_pass:
                if not password or not doc.authenticate(password):
                    raise ValueError("PDF şifresi yanlış veya girilmedi.")
            doc.save(str(out_path), garbage=3, deflate=True)
        finally:
            doc.close()
        return out_path

    @staticmethod
    def office_to_pdf(input_path: Path, out_dir: Path) -> Path:
        import sys

        if sys.platform != "win32":
            raise RuntimeError("Word/PowerPoint → PDF dönüştürme yalnız Windows üzerinde desteklenir.")
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore

        ext = input_path.suffix.lower().lstrip(".")
        out_path = (out_dir / f"{input_path.stem}.pdf").resolve()
        src_abs = str(input_path.resolve())
        pythoncom.CoInitialize()
        app_obj = None
        doc_obj = None
        try:
            if ext in ("doc", "docx"):
                try:
                    app_obj = win32com.client.DispatchEx("Word.Application")
                except Exception as exc:
                    raise RuntimeError("Microsoft Word kurulu değil veya başlatılamadı.") from exc
                app_obj.Visible = False
                doc_obj = app_obj.Documents.Open(src_abs, ReadOnly=True)
                doc_obj.SaveAs(str(out_path), FileFormat=17)  # wdFormatPDF
            elif ext in ("ppt", "pptx"):
                try:
                    app_obj = win32com.client.DispatchEx("PowerPoint.Application")
                except Exception as exc:
                    raise RuntimeError("Microsoft PowerPoint kurulu değil veya başlatılamadı.") from exc
                doc_obj = app_obj.Presentations.Open(src_abs, WithWindow=False, ReadOnly=True)
                doc_obj.SaveAs(str(out_path), 32)  # ppSaveAsPDF
            else:
                raise ValueError(f"Desteklenmeyen Office formatı: .{ext}")
        finally:
            try:
                if doc_obj is not None:
                    doc_obj.Close()
            except Exception:
                pass
            try:
                if app_obj is not None:
                    app_obj.Quit()
            except Exception:
                pass
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass
        return out_path
