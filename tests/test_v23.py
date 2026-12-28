from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import QApplication

from muta.core.settings import AppSettings
from muta.ui.editors.media_trim_dialog import MediaTrimDialog
from muta.win32.hotkeys import MOD_ALT, MOD_NOREPEAT, parse_hotkey_spec


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_parse_hotkey_spec():
    assert parse_hotkey_spec("F2") == (MOD_NOREPEAT, 0x71)
    assert parse_hotkey_spec("F1") == (MOD_NOREPEAT, 0x70)
    assert parse_hotkey_spec("Alt+W") == (MOD_NOREPEAT | MOD_ALT, ord("W"))
    assert parse_hotkey_spec("") is None


def test_settings_v23_defaults():
    s = AppSettings()
    assert s.wheel_toggle_hotkey == "F6"
    assert s.batch_download_subfolder is True


def test_media_trim_dialog_zoom_and_playhead(tmp_path: Path):
    _ensure_qapp()
    dummy = tmp_path / "clip.mp4"
    dlg = MediaTrimDialog(dummy, 20.0)
    assert dlg.start_sec == 0.0
    assert dlg.end_sec == 20.0
    dlg._step_playhead(2.5)
    assert abs(dlg._strip.playhead_sec - 2.5) < 0.01
    dlg._step_zoom(1)
    assert dlg._strip.zoom == 2
    dlg._strip.set_zoom(4)
    assert dlg._strip.zoom == 4
    dlg.close()
