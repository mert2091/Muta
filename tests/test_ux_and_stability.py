from __future__ import annotations

import uuid
from pathlib import Path

from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QCursor, QDragEnterEvent
from PySide6.QtWidgets import QApplication

from muta.core.catalog import FeatureCatalog
from muta.core.settings import AppSettings, VALID_THEMES
from muta.core.single_instance import SingleInstanceGuard
from muta.ui.wheel_overlay import WheelOverlay
from muta.win32.global_drag import _cursor_pos


def _ensure_app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_single_instance_notifies_primary() -> None:
    app = _ensure_app()
    name = f"Muta_Test_{uuid.uuid4().hex[:10]}"
    primary = SingleInstanceGuard(name)
    secondary = SingleInstanceGuard(name)

    triggered: list[bool] = []
    primary.activation_requested.connect(lambda: triggered.append(True))

    assert primary.start_listening() is True
    try:
        assert secondary.try_notify_existing(timeout_ms=500) is True
        loop = QEventLoop()
        QTimer.singleShot(120, loop.quit)
        loop.exec()
        assert len(triggered) == 1
    finally:
        primary.close()


def test_wheel_hidden_until_real_file_drag_and_keeps_files_on_switch(tmp_path: Path) -> None:
    _ensure_app()
    sample = tmp_path / "demo.png"
    sample.write_bytes(b"fake")

    catalog = FeatureCatalog.load()
    wheel = WheelOverlay(catalog)
    wheel.open_pending_ole(300, 300, mode="convert", sound_feedback=False)
    try:
        assert wheel.isVisible()
        assert wheel.is_revealed is False
        assert wheel.windowOpacity() <= 0.05

        # Plain text drag (not a URL/file) must NOT reveal the wheel
        plain_mime = QMimeData()
        plain_mime.setText("just plain selected text")
        ev_plain = QDragEnterEvent(
            QPointF(165, 165),
            Qt.DropAction.CopyAction,
            plain_mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
        )
        wheel.dragEnterEvent(ev_plain)
        assert wheel.is_revealed is False

        # Real file drag MUST reveal the wheel to full opacity and populate PNG targets
        file_mime = QMimeData()
        file_mime.setUrls([QUrl.fromLocalFile(str(sample))])
        ev_file = QDragEnterEvent(
            QPointF(165, 165),
            Qt.DropAction.CopyAction,
            file_mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
        )
        wheel.dragEnterEvent(ev_file)
        assert wheel.is_revealed is True
        assert wheel.windowOpacity() >= 0.99
        assert any(it.item_id == "jpg" for it in wheel._items)

        # Switching mode mid-drag keeps the dragged file's real tool items (Studio + QR submenu)
        wheel.switch_mode("tools")
        assert any(it.item_id == "editImage" for it in wheel._items)
    finally:
        wheel.hide()


def test_cursor_pos_matches_qt_logical_coords() -> None:
    _ensure_app()
    qp = QCursor.pos()
    assert _cursor_pos() == (int(qp.x()), int(qp.y()))


def test_seasonal_themes_resolve_and_have_accents() -> None:
    for theme in VALID_THEMES:
        s = AppSettings(theme=theme)
        assert s.resolved_theme() == theme
        r, g, b = s.accent_rgb()
        assert 0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255
    assert AppSettings(theme="system").resolved_theme() in ("dark", "light")


def test_multiframe_odd_gif_converts_to_mp4_png_webp(tmp_path: Path) -> None:
    from PIL import Image
    from muta.engines.router import ConversionRouter

    # Odd dimensions (65x37) + 3 frames to catch libx264 odd-size & image2 multiframe bugs
    frames = [
        Image.new("RGB", (65, 37), (255, 80, 40)),
        Image.new("RGB", (65, 37), (40, 180, 255)),
        Image.new("RGB", (65, 37), (60, 220, 120)),
    ]
    gif_path = tmp_path / "odd_anim.gif"
    frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=80, loop=0)

    router = ConversionRouter()
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    res_mp4 = router.convert([gif_path], "mp4", output_dir=out_dir)
    assert res_mp4.outputs[0].exists() and res_mp4.outputs[0].stat().st_size > 100

    res_png = router.convert([gif_path], "png", output_dir=out_dir)
    assert res_png.outputs[0].exists() and res_png.outputs[0].stat().st_size > 50

    res_webp = router.convert([gif_path], "webp", output_dir=out_dir)
    assert res_webp.outputs[0].exists() and res_webp.outputs[0].stat().st_size > 50


def test_exif_keep_metadata_respected_on_convert(tmp_path: Path) -> None:
    from PIL import Image
    from muta.engines.image_engine import ImageEngine

    src = tmp_path / "photo.jpg"
    img = Image.new("RGB", (80, 60), (120, 140, 180))
    exif = img.getexif()
    exif[0x010F] = "MutaCam"  # Make tag
    img.save(src, format="JPEG", exif=exif.tobytes())

    kept_dir = tmp_path / "kept"
    stripped_dir = tmp_path / "stripped"
    kept_dir.mkdir()
    stripped_dir.mkdir()

    kept = ImageEngine.convert(src, "webp", kept_dir, keep_metadata=True)
    stripped = ImageEngine.convert(src, "webp", stripped_dir, keep_metadata=False)

    with Image.open(kept) as im_k:
        assert im_k.getexif().get(0x010F) == "MutaCam"
    with Image.open(stripped) as im_s:
        assert im_s.getexif().get(0x010F) is None


def test_archive_sibling_prefix_zipslip_and_duplicate_names(tmp_path: Path) -> None:
    import zipfile
    import pytest
    from muta.engines.archive_engine import ArchiveEngine

    # 1. Sibling prefix attack: target folder is `out/safe`, evil entry targets `out/safe_evil/pwn.txt`
    evil_zip = tmp_path / "safe.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../safe_evil/pwn.txt", "blocked")

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    with pytest.raises(ValueError):
        ArchiveEngine.extract(evil_zip, out_dir)

    # 2. Duplicate basename files from two folders should both survive inside created ZIP
    d1 = tmp_path / "a"
    d2 = tmp_path / "b"
    d1.mkdir()
    d2.mkdir()
    f1 = d1 / "rapor.txt"
    f2 = d2 / "rapor.txt"
    f1.write_text("bir", encoding="utf-8")
    f2.write_text("iki", encoding="utf-8")

    created = ArchiveEngine.create_zip([f1, f2], out_dir)
    with zipfile.ZipFile(created, "r") as zf:
        assert sorted(zf.namelist()) == ["rapor (2).txt", "rapor.txt"]

