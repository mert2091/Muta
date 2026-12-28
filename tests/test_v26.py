from __future__ import annotations

import os
import zipfile
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from muta.core.catalog import FeatureCatalog, file_category
from muta.engines.image_engine import ImageEngine
from muta.engines.router import ConversionRouter
from muta.ui.editors.media_trim_dialog import MediaTrimDialog
from muta.ui.wheel_overlay import build_wheel_items


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_pdf_multi_vs_single_output_folder(tmp_path: Path):
    router = ConversionRouter()
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    # 2-page PDF -> JPG goes into named subfolder
    multi_pdf = tmp_path / "rapor.pdf"
    doc = pymupdf.open()
    for _ in range(2):
        p = doc.new_page()
        p.insert_text((72, 72), "Sayfa")
    doc.save(str(multi_pdf))
    doc.close()

    res_multi = router.convert([multi_pdf], "jpg", output_dir=out_dir)
    assert len(res_multi.outputs) == 1
    assert res_multi.outputs[0].is_dir()
    assert res_multi.outputs[0].name == "rapor"
    assert len(list(res_multi.outputs[0].glob("*.jpg"))) == 2

    # 1-page PDF -> JPG stays as a single file
    single_pdf = tmp_path / "tek.pdf"
    doc2 = pymupdf.open()
    p2 = doc2.new_page()
    p2.insert_text((72, 72), "Tek Sayfa")
    doc2.save(str(single_pdf))
    doc2.close()

    res_single = router.convert([single_pdf], "jpg", output_dir=out_dir)
    assert len(res_single.outputs) == 1
    assert res_single.outputs[0].is_file()
    assert res_single.outputs[0].suffix == ".jpg"


def test_folder_category_and_zip_convert(tmp_path: Path):
    folder = tmp_path / "belgeler"
    folder.mkdir()
    (folder / "not.txt").write_text("selam", encoding="utf-8")
    (folder / "alt").mkdir()
    (folder / "alt" / "veri.txt").write_text("123", encoding="utf-8")

    cat = FeatureCatalog.load()
    assert file_category(folder) == "folder"
    assert cat.conversion_targets([folder]) == ["zip"]
    assert [tid for tid, _ in cat.available_tools([folder])] == ["createArchive"]

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    router = ConversionRouter()
    res = router.convert([folder], "zip", output_dir=out_dir)
    assert len(res.outputs) == 1
    zpath = res.outputs[0]
    assert zpath.suffix == ".zip"
    with zipfile.ZipFile(zpath, "r") as zf:
        names = zf.namelist()
        assert any(n.endswith("not.txt") for n in names)
        assert any(n.endswith("veri.txt") for n in names)


def test_wheel_groups_platform_tools():
    cat = FeatureCatalog.load()
    video = Path("clip.mp4")
    items = build_wheel_items(cat, "tools", [video])
    item_ids = [it.item_id for it in items]
    assert "social" in item_ids
    assert "cropVertical916" not in item_ids
    assert "compressDiscord10MB" not in item_ids
    assert "compressWhatsapp25MB" not in item_ids

    social_items = build_wheel_items(cat, "social", [video])
    icons = {it.item_id: it.icon_name for it in social_items}
    assert icons["cropVertical916"] == "youtube-shorts"
    assert icons["compressDiscord10MB"] == "discord"
    assert icons["compressWhatsapp25MB"] == "whatsapp"


def test_trim_dialog_ctrl_io_vs_bare_io(tmp_path: Path):
    _ensure_qapp()
    dlg = MediaTrimDialog(tmp_path / "clip.mp4", 40.0)
    dlg._strip.set_playhead(6.0)
    dlg._strip._hover_sec = 18.0

    # Bare I -> hover cursor (18.0)
    ev_i = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_I, Qt.KeyboardModifier.NoModifier, "i")
    dlg.keyPressEvent(ev_i)
    assert abs(dlg._start_spin.value() - 18.0) < 0.1

    # Ctrl+I (note: Qt sends "\t" as text when Control is held) -> playhead line (6.0)
    ev_ctrl_i = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier, "\t")
    dlg.keyPressEvent(ev_ctrl_i)
    assert abs(dlg._start_spin.value() - 6.0) < 0.1

    # Bare O -> hover cursor (24.0)
    dlg._strip._hover_sec = 24.0
    dlg._strip.set_playhead(30.0)
    ev_o = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_O, Qt.KeyboardModifier.NoModifier, "o")
    dlg.keyPressEvent(ev_o)
    assert abs(dlg._end_spin.value() - 24.0) < 0.1

    # Ctrl+O -> playhead line (30.0)
    ev_ctrl_o = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier, "")
    dlg.keyPressEvent(ev_ctrl_o)
    assert abs(dlg._end_spin.value() - 30.0) < 0.1
    dlg.close()


def test_upscale_2x_enhances_sharpness(tmp_path: Path):
    src = tmp_path / "edge.png"
    img = Image.new("RGB", (60, 40), (220, 220, 225))
    for y in range(10, 30):
        for x in range(15, 45):
            img.putpixel((x, y), (30, 80, 180))
    img = img.filter(ImageFilter.GaussianBlur(radius=0.8))
    img.save(src)

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    up = ImageEngine.upscale_2x(src, out_dir)
    with Image.open(up) as out_im:
        assert out_im.size == (120, 80)
        plain = img.resize((120, 80), Image.Resampling.LANCZOS).convert("L")
        sharp = out_im.convert("L")
        lap_plain = float(np.std(np.diff(np.asarray(plain, dtype=np.float32), axis=1)))
        lap_sharp = float(np.std(np.diff(np.asarray(sharp, dtype=np.float32), axis=1)))
        assert lap_sharp > lap_plain
