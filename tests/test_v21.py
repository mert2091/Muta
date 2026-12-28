from __future__ import annotations

from pathlib import Path

import pymupdf
from docx import Document

from muta.core.catalog import FeatureCatalog
from muta.core.settings import AppSettings, THEME_ACCENTS_RGB, VALID_THEMES
from muta.engines.pdf_engine import PDFEngine
from muta.engines.router import ConversionRouter
from muta.ui.wheel_overlay import build_wheel_items


def test_new_themes_and_defaults():
    assert "neon" in VALID_THEMES
    assert "summit" in VALID_THEMES
    assert THEME_ACCENTS_RGB["neon"] == (211, 245, 29)
    assert THEME_ACCENTS_RGB["summit"] == (96, 165, 232)
    s = AppSettings()
    assert s.global_wheel_enabled is True
    assert s.context_menu_enabled is False


def test_pdf_to_docx_conversion(tmp_path: Path):
    pdf_path = tmp_path / "sample.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Merhaba Muta PDF testi")
    doc.save(str(pdf_path))
    doc.close()

    router = ConversionRouter()
    res = router.convert([pdf_path], "docx", output_dir=tmp_path / "out")
    assert len(res.outputs) == 1
    out_docx = res.outputs[0]
    assert out_docx.suffix == ".docx"
    assert out_docx.is_file()

    loaded = Document(str(out_docx))
    full_text = "\n".join(p.text for p in loaded.paragraphs)
    assert "Merhaba Muta" in full_text


def test_pdf_compress_presets(tmp_path: Path):
    pdf_path = tmp_path / "compress_me.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Sikistirma testi " * 20)
    doc.save(str(pdf_path))
    doc.close()

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    out_small = PDFEngine.compress(pdf_path, out_dir, preset="small", quality=50, reduce_images=True)
    assert out_small.is_file()
    assert out_small.stat().st_size > 0


def test_pdf_catalog_includes_docx_first():
    cat = FeatureCatalog.load()
    targets = cat.conversion_targets([Path("rapor.pdf")])
    assert "docx" in targets
    assert targets[0] == "docx"


def test_wheel_tools_has_convert_drilldown(tmp_path: Path):
    cat = FeatureCatalog.load()
    pdf_path = tmp_path / "a.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
    items = build_wheel_items(cat, "tools", [pdf_path])
    assert any(it.action_type == "mode" and it.item_id == "convert" for it in items)
