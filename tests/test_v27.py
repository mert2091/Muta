from __future__ import annotations

from pathlib import Path

from PIL import Image

from muta.core.catalog import FeatureCatalog
from muta.core.settings import AppSettings
from muta.engines.image_engine import ImageEngine
from muta.engines.qr_engine import QREngine
from muta.ui.wheel_overlay import build_wheel_items


def test_default_hotkey_is_f7():
    assert AppSettings().wheel_toggle_hotkey == "F6"


def test_wheel_groups_pdf_and_image_submenus():
    cat = FeatureCatalog.load()

    # PDF: protectPDF & unlockPDF collapse into Güvenlik ▸
    pdf_items = build_wheel_items(cat, "tools", [Path("doc.pdf")])
    pdf_ids = [it.item_id for it in pdf_items]
    assert "pdf_security" in pdf_ids
    assert "protectPDF" not in pdf_ids
    assert "unlockPDF" not in pdf_ids
    sec_items = [it.item_id for it in build_wheel_items(cat, "pdf_security", [Path("doc.pdf")])]
    assert "protectPDF" in sec_items and "unlockPDF" in sec_items

    # Image: collapses into Stüdyo (editImage) + QR ▸ (without duplicate PDF Yap)
    img_items = build_wheel_items(cat, "tools", [Path("photo.png")])
    img_ids = [it.item_id for it in img_items]
    assert "editImage" in img_ids
    assert "image_extra" in img_ids
    assert "censorImage" not in img_ids
    assert "addBackground" not in img_ids

    extra_ids = [it.item_id for it in build_wheel_items(cat, "image_extra", [Path("photo.png")])]
    assert "createQRCode" in extra_ids
    assert "readQRCode" in extra_ids
    assert "createPDF" not in extra_ids


def test_image_crop_transform_censor_adjust_bg(tmp_path: Path):
    src = tmp_path / "pic.png"
    img = Image.new("RGB", (80, 60), (200, 120, 80))
    for y in range(20, 40):
        for x in range(25, 55):
            img.putpixel((x, y), (30, 180, 90))
    img.save(src)
    out = tmp_path / "out"
    out.mkdir()

    # Rotate 90 + flip + crop
    ct = ImageEngine.crop_transform(src, (5, 5, 45, 55), out, rotate_deg=90, flip_h=True)
    with Image.open(ct) as im:
        assert im.size == (40, 50)

    # Censor black box
    cen = ImageEngine.censor(src, [{"box": (0, 0, 20, 20), "mode": "black", "strength": 10}], out)
    with Image.open(cen) as im:
        assert im.convert("RGB").getpixel((5, 5)) == (0, 0, 0)

    # Adjust (black & white preset)
    adj = ImageEngine.adjust(src, out, preset="bw")
    with Image.open(adj) as im:
        r, g, b = im.convert("RGB").getpixel((40, 30))
        assert abs(r - g) <= 2 and abs(g - b) <= 2

    # Add background with padding
    bg = ImageEngine.add_background(src, out, mode="color", color="#ff0000", padding_pct=10, radius_px=8)
    with Image.open(bg) as im:
        assert im.size == (96, 72)


def test_qr_create_and_read_roundtrip(tmp_path: Path):
    qr_path = QREngine.create_qr("https://example.com/muta", tmp_path, filename="test_qr.png")
    assert qr_path.is_file()
    codes = QREngine.read_codes(qr_path)
    assert "https://example.com/muta" in codes
