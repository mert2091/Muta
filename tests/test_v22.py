from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtWidgets import QApplication, QListWidget

from muta.core.settings import AppSettings, SettingsStore
from muta.ui.editors.media_trim_dialog import MediaTrimDialog
from muta.ui.editors.pdf_organize_dialog import PdfOrganizeDialog
from muta.ui.main_window import _SOCIAL_PLATFORMS


def _ensure_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_default_download_dir_is_downloads():
    s = AppSettings()
    p = Path(s.web_download_dir)
    assert p.name == "Downloads"
    assert "Muta" not in str(p)


def test_social_platforms_includes_youtube():
    assert "youtube" in _SOCIAL_PLATFORMS


def test_pdf_organize_dialog_supports_internal_move(tmp_path: Path):
    _ensure_qapp()
    dummy_pdf = tmp_path / "missing.pdf"
    dlg = PdfOrganizeDialog(dummy_pdf)
    assert dlg._list.dragDropMode() == QListWidget.DragDropMode.InternalMove
    assert dlg._list.dragEnabled() is True
    assert dlg._list.acceptDrops() is True
    dlg.close()


def test_media_trim_dialog_initializes_cleanly(tmp_path: Path):
    _ensure_qapp()
    dummy_media = tmp_path / "dummy.mp4"
    dlg = MediaTrimDialog(dummy_media, 12.0)
    assert dlg.start_sec == 0.0
    assert dlg.end_sec == 12.0
    dlg.close()
