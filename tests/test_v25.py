from __future__ import annotations

import os
from pathlib import Path

import pymupdf
from PIL import Image
from PySide6.QtWidgets import QApplication

from muta.core.catalog import FeatureCatalog
from muta.core.settings import AppSettings
from muta.engines.image_engine import ImageEngine
from muta.engines.pdf_engine import PDFEngine
from muta.ui.editors.media_trim_dialog import MediaTrimDialog
from muta.ui.wheel_overlay import WheelOverlay


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_settings_v25_defaults():
    s = AppSettings()
    assert s.show_live_preview is True
    assert s.show_result_toast is True


def test_wheel_dwell_interval_reverted_to_350():
    _ensure_qapp()
    cat = FeatureCatalog.load()
    w = WheelOverlay(cat)
    assert w._dwell_timer.interval() == 350
    w.close()


def test_catalog_v25_additions():
    cat = FeatureCatalog.load()
    assert "pdf" in cat.conversion_targets([Path("doc.docx")])
    assert "zip" in cat.conversion_targets([Path("pack.rar")])
    tools_img = [tid for tid, _ in cat.available_tools([Path("a.png")])]
    assert "removeBackground" in tools_img
    assert "upscaleImage" in tools_img
    assert "ocrImage" in tools_img
    tools_pdf = [tid for tid, _ in cat.available_tools([Path("a.pdf")])]
    assert "protectPDF" in tools_pdf
    assert "unlockPDF" in tools_pdf
    tools_vid = [tid for tid, _ in cat.available_tools([Path("v.mp4")])]
    assert "cropVertical916" in tools_vid
    assert "compressDiscord10MB" in tools_vid
    assert "compressWhatsapp25MB" in tools_vid


def test_image_upscale_and_remove_bg(tmp_path: Path):
    src = tmp_path / "sample.png"
    img = Image.new("RGB", (40, 30), (255, 255, 255))
    for y in range(10, 20):
        for x in range(15, 25):
            img.putpixel((x, y), (20, 180, 100))
    img.save(src)

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    up = ImageEngine.upscale_2x(src, out_dir)
    with Image.open(up) as im:
        assert im.size == (80, 60)

    nobg = ImageEngine.remove_background(src, out_dir)
    with Image.open(nobg) as im:
        assert im.mode == "RGBA"
        assert im.getpixel((0, 0))[3] == 0
        assert im.getpixel((20, 15))[3] == 255


def test_pdf_protect_and_unlock_roundtrip(tmp_path: Path):
    src = tmp_path / "plain.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Gizli test")
    doc.save(str(src))
    doc.close()

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    locked = PDFEngine.protect_pdf(src, out_dir, "1234")
    chk = pymupdf.open(str(locked))
    assert chk.needs_pass
    chk.close()

    unlocked = PDFEngine.unlock_pdf(locked, out_dir, "1234")
    chk2 = pymupdf.open(str(unlocked))
    assert not chk2.needs_pass
    chk2.close()


def test_media_trim_hover_snap_and_deep_zoom(tmp_path: Path):
    _ensure_qapp()
    dummy = tmp_path / "clip.mp4"
    dlg = MediaTrimDialog(dummy, 30.0)
    dlg._strip.set_playhead(4.0)
    dlg._strip._hover_sec = 12.5
    dlg.set_in_at_cursor()
    assert abs(dlg._start_spin.value() - 12.5) < 0.1
    assert abs(dlg._strip.playhead_sec - 4.0) < 0.01

    dlg.set_in_at_playhead()
    assert abs(dlg._start_spin.value() - 4.0) < 0.1

    dlg._strip.set_zoom(16)
    assert dlg._strip.zoom == 16
    dlg._strip.set_zoom(32)
    assert dlg._strip.zoom == 32
    dlg.close()
