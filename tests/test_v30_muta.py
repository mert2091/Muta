from __future__ import annotations

import os
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from muta.core.catalog import FeatureCatalog
from muta.core.settings import AppSettings
from muta.engines.photo_studio_engine import (
    FILTER_PRESETS,
    RELIGHT_PRESETS,
    PhotoEditState,
    compute_normal_map,
    export_photo_studio,
    render_photo_studio,
)
from muta.ui.wheel_overlay import WheelOverlay


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_muta_defaults_and_assets():
    s = AppSettings()
    assert s.theme == "muta-blue"
    assert s.resolved_theme() == "muta-blue"
    assert s.accent_rgb() == (96, 165, 232)
    assert s.wheel_toggle_hotkey == "F6"
    root = Path(__file__).resolve().parents[1]
    assert (root / "assets" / "muta.ico").is_file()
    assert (root / "assets" / "muta-d2-icon.svg").is_file()
    assert (root / "assets" / "muta-d2-tray.svg").is_file()


def test_wheel_ctrl_returns_from_submenu():
    _ensure_qapp()
    cat = FeatureCatalog.load()
    w = WheelOverlay(cat)
    w._preselected_files = [Path("demo.pdf")]
    w.switch_mode("pdf_security")
    assert w._mode == "pdf_security"
    ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier)
    w.keyPressEvent(ev)
    assert w._mode == "tools"
    w.close()


def test_photo_studio_engine_pipeline(tmp_path: Path):
    img = Image.new("RGB", (120, 90), (140, 150, 170))
    for y in range(25, 65):
        for x in range(35, 85):
            img.putpixel((x, y), (220, 180, 150))

    arr = np.asarray(img, dtype=np.float32) / 255.0
    nmap = compute_normal_map(arr)
    assert nmap.shape == (90, 120, 3)

    assert len(FILTER_PRESETS) == 12
    assert "cyberpunk" in RELIGHT_PRESETS

    state = PhotoEditState(
        straighten_deg=8.0,
        auto_enhance=0.5,
        brightness=12.0,
        contrast=15.0,
        relight_intensity=0.8,
        filter_id="cinematic",
        filter_strength=0.9,
        censor_regions=[{"box_norm": (0.0, 0.0, 0.2, 0.2), "mode": "black", "strength": 10}],
        markup_strokes=[{"tool": "pen", "color": "#60a5e8", "width": 4, "points": [(0.1, 0.8), (0.8, 0.8)]}],
        upscale_2x=True,
    )
    src = tmp_path / "portrait.png"
    img.save(src)
    out = export_photo_studio(src, state, tmp_path / "out")
    assert out.is_file()
    with Image.open(out) as res:
        assert res.width > 120 and res.height > 90
