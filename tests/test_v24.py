from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from muta.core.settings import AppSettings
from muta.ui.editors.media_trim_dialog import MediaTrimDialog
from muta.ui.wheel_overlay import _build_tick_wav


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_settings_v24_defaults():
    s = AppSettings()
    assert s.trim_in_hotkey == "I"
    assert s.trim_out_hotkey == "O"


def test_tick_wav_valid_riff():
    wav = _build_tick_wav(70)
    assert wav.startswith(b"RIFF")
    assert len(wav) > 100


def test_media_trim_dialog_v24_features(tmp_path: Path):
    _ensure_qapp()
    dummy = tmp_path / "clip.mp4"
    dlg = MediaTrimDialog(dummy, 30.0, trim_in_key="I", trim_out_key="O")
    assert bool(dlg.windowFlags() & Qt.WindowType.FramelessWindowHint)

    # Playhead snap In/Out without moving playhead
    dlg._on_seek_requested(5.0)
    dlg.set_in_at_playhead()
    assert abs(dlg._start_spin.value() - 5.0) < 0.1
    assert abs(dlg._strip.playhead_sec - 5.0) < 0.1

    dlg._on_seek_requested(18.5)
    dlg.set_out_at_playhead()
    assert abs(dlg._end_spin.value() - 18.5) < 0.1

    # Mute / volume
    dlg._toggle_mute()
    assert dlg._muted is True
    assert dlg._mute_btn.text() == "🔇"
    dlg._toggle_mute()
    assert dlg._muted is False

    # Right-click step updates
    dlg._set_sec_step(5.0)
    assert dlg._btn_bsec.text() == "−5 sn"
    assert dlg._btn_fsec.text() == "+5 sn"
    dlg._set_frame_step(10)
    assert dlg._btn_bfrm.text() == "−10 kare"
    assert dlg._btn_ffrm.text() == "+10 kare"
    dlg.close()
