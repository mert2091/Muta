from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from muta import __version__
from muta.core.catalog import FeatureCatalog, file_category
from muta.core.settings import AppSettings, THEME_ACCENTS_RGB, VALID_THEMES
from muta.engines.router import ConversionRouter
from muta.ui.theme import get_palette


def test_version_updated() -> None:
    assert __version__ == "3.3.1"


def test_catalog_recognizes_rar_and_office_docs(tmp_path: Path) -> None:
    for ext in ("rar", "zip", "7z", "tar"):
        f = tmp_path / f"sample.{ext}"
        f.write_bytes(b"data")
        assert file_category(f) == "archive"
    for ext in ("docx", "doc", "pptx", "ppt", "txt", "md", "html", "rtf"):
        f = tmp_path / f"sample.{ext}"
        f.write_bytes(b"data")
        assert file_category(f) == "doc"


def _make_file(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"output")
    return path


def test_router_platform_trim_uses_media_trim_and_handles_none_options(tmp_path: Path) -> None:
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"fake")

    mock_media = MagicMock()
    mock_media.probe_duration.return_value = 30.0
    mock_media.trim.side_effect = lambda _src, _s, _e, stage: _make_file(stage / "clip_trimmed.mp4")
    mock_media.crop_vertical_916.side_effect = lambda _src, stage: _make_file(stage / "clip_916.mp4")

    router = ConversionRouter()
    router.media = mock_media  # type: ignore[assignment]

    # options=None must not crash
    res_none = router.run_tool("cropVertical916", [src], output_dir=tmp_path, options=None)
    assert res_none.outputs
    mock_media.trim.assert_not_called()

    # With start/end options, trim(src, start, end, out_dir) must be called
    res_trim = router.run_tool(
        "cropVertical916",
        [src],
        output_dir=tmp_path,
        options={"start": 2.0, "end": 10.0},
    )
    assert res_trim.outputs
    mock_media.trim.assert_called_once()
    call_args = mock_media.trim.call_args[0]
    assert call_args[0] == src
    assert call_args[1] == pytest.approx(2.0)
    assert call_args[2] == pytest.approx(10.0)
    assert isinstance(call_args[3], Path)


def test_seasonal_themes_and_defaults() -> None:
    s = AppSettings()
    assert s.wheel_toggle_hotkey == "F6"
    assert s.seasonal_effects is True

    for t in ("winter", "christmas", "newyear"):
        assert t in VALID_THEMES
        assert t in THEME_ACCENTS_RGB

    p_blue = get_palette("muta-blue")
    p_winter = get_palette("winter")
    p_xmas = get_palette("christmas")
    p_ny = get_palette("newyear")

    assert p_winter["accent"] == "#5ce1f2"
    assert p_xmas["accent"] == "#f45b69"
    assert p_ny["accent"] == "#f2c96b"
    assert p_winter["bg"] != p_blue["bg"]
    assert p_xmas["bg"] != p_winter["bg"]
    assert p_ny["bg"] != p_xmas["bg"]


def test_wheel_dismiss_from_drag_keeps_interactive_subwheel() -> None:
    from PySide6.QtWidgets import QApplication
    from muta.ui.wheel_overlay import WheelOverlay

    app = QApplication.instance() or QApplication([])
    assert app is not None
    wheel = WheelOverlay(FeatureCatalog.load())
    wheel._ole_session = False
    wheel.show()
    wheel.dismiss_from_drag()
    assert wheel.isVisible() is True

    wheel._ole_session = True
    wheel.dismiss_from_drag()
    assert wheel.isVisible() is False


def test_media_trim_syncs_range_and_drag_export_uses_selected_range(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QApplication
    from muta.ui.editors.media_trim_dialog import MediaTrimDialog

    app = QApplication.instance() or QApplication([])
    assert app is not None

    fake_video = tmp_path / "sample.mp4"
    fake_video.write_bytes(b"video")

    calls: list[tuple[float, float, str]] = []

    def _on_drag(s: float, e: float, mode: str) -> None:
        calls.append((s, e, mode))
        return None

    dlg = MediaTrimDialog(fake_video, duration_sec=60.0, on_drag_export=_on_drag)
    dlg._apply_in(12.4)
    dlg._apply_out(28.7)
    assert dlg.start_sec == pytest.approx(12.4)
    assert dlg.end_sec == pytest.approx(28.7)

    dlg._perform_drag_export()
    assert len(calls) == 1
    assert calls[0][0] == pytest.approx(12.4)
    assert calls[0][1] == pytest.approx(28.7)

    dlg._start_spin.setValue(5.0)
    dlg._end_spin.setValue(18.5)
    assert dlg.start_sec == pytest.approx(5.0)
    assert dlg.end_sec == pytest.approx(18.5)
    dlg.close()


def test_media_trim_live_apply_theme(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QApplication
    from muta.ui.editors.media_trim_dialog import MediaTrimDialog

    app = QApplication.instance() or QApplication([])
    assert app is not None

    fake_video = tmp_path / "sample.mp4"
    fake_video.write_bytes(b"video")

    dlg = MediaTrimDialog(fake_video, duration_sec=30.0, theme="muta-blue")
    dlg.apply_theme("christmas")
    assert dlg._accent_hex == "#f45b69"
    assert dlg._strip._accent_hex == "#f45b69"

    dlg.apply_theme("winter")
    assert dlg._accent_hex == "#5ce1f2"
    assert dlg._strip._accent_hex == "#5ce1f2"
    dlg.close()


def test_studio_window_size_defaults_and_apply(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QApplication
    from muta.ui.editors.media_trim_dialog import MediaTrimDialog

    s = AppSettings()
    assert s.photo_studio_window_size == "fullscreen"
    assert s.video_studio_window_size == "compact"

    app = QApplication.instance() or QApplication([])
    assert app is not None
    fake_video = tmp_path / "sample.mp4"
    fake_video.write_bytes(b"video")

    dlg = MediaTrimDialog(fake_video, duration_sec=30.0, window_size="compact")
    assert dlg._window_size == "compact"
    dlg.apply_window_size("large")
    assert dlg._window_size == "large"
    assert dlg.width() >= 680
    assert dlg.height() >= 560
    dlg.apply_window_size("compact")
    assert dlg._window_size == "compact"
    dlg.close()


def test_photo_studio_pan_clamp_sizes_and_no_upscale(tmp_path: Path) -> None:
    from PIL import Image
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QApplication
    from muta.ui.editors.photo_studio_dialog import PhotoStudioDialog

    app = QApplication.instance() or QApplication([])
    assert app is not None

    img_path = tmp_path / "portrait.png"
    Image.new("RGB", (400, 500), (120, 140, 180)).save(img_path)

    dlg = PhotoStudioDialog(img_path, initial_tab="adjust", window_size="compact")
    assert dlg._chk_upscale is None
    assert dlg._window_size == "compact"

    # Pan must stay locked at (0, 0) at 100% zoom
    dlg._canvas._pan = QPointF(250.0, -180.0)
    dlg._canvas.set_zoom(1.0)
    assert dlg._canvas._pan.x() == pytest.approx(0.0)
    assert dlg._canvas._pan.y() == pytest.approx(0.0)

    # Pan must be clamped when zoomed in
    dlg._canvas.resize(600, 500)
    dlg._canvas.set_zoom(2.0)
    dlg._canvas._pan = QPointF(5000.0, -5000.0)
    dlg._canvas._clamp_pan()
    assert abs(dlg._canvas._pan.x()) < 5000.0
    assert abs(dlg._canvas._pan.y()) < 5000.0

    dlg.apply_window_size("large")
    assert dlg._window_size == "large"
    dlg.close()




