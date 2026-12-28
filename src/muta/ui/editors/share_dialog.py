from __future__ import annotations

import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muta.ui.theme import build_dialog_stylesheet, get_palette, make_frameless_titlebar


class ShareDialog(QDialog):
    def __init__(self, files: list[Path], parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self._files = [p for p in files if p.exists()]
        self.setWindowTitle("Paylaş")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setFixedWidth(360)
        pal = get_palette(theme)
        self.setStyleSheet(build_dialog_stylesheet(theme) + f"\nQDialog {{ border: 1px solid {pal['hairline_strong']}; }}")
        self.selected_action: str = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(make_frameless_titlebar(self, "Paylaş", theme=theme))

        lay = QVBoxLayout()
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(9)
        outer.addLayout(lay, 1)

        title = QLabel(
            self._files[0].name if len(self._files) == 1 else f"{len(self._files)} dosya seçili"
        )
        title.setStyleSheet(f"font-size: 13.5px; font-weight: 700; color: {pal['text']};")
        lay.addWidget(title)

        sub = QLabel("Göndermek istediğin yolu seç:")
        sub.setObjectName("Muted")
        lay.addWidget(sub)

        for label, cb in [
            ("Panoya Kopyala (WhatsApp / Discord)", self._copy_clipboard),
            ("Yazdır", self._print_file),
            ("Bluetooth ile Gönder", self._send_bluetooth),
            ("E-posta ile Gönder", self._send_email),
            ("Klasörde Göster", self._reveal),
        ]:
            btn = QPushButton(label)
            btn.setMinimumHeight(38)
            btn.setStyleSheet("text-align:left; padding: 8px 14px;")
            btn.clicked.connect(cb)
            lay.addWidget(btn)

        cancel = QPushButton("Kapat")
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)

    def _copy_clipboard(self) -> None:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(p)) for p in self._files])
        QApplication.clipboard().setMimeData(mime)
        self.selected_action = "clipboard"
        self.accept()

    def _print_file(self) -> None:
        if self._files and sys.platform == "win32":
            try:
                os.startfile(str(self._files[0]), "print")  # type: ignore[attr-defined]
            except Exception:
                pass
        self.selected_action = "print"
        self.accept()

    def _send_bluetooth(self) -> None:
        if self._files and sys.platform == "win32":
            try:
                subprocess.Popen(["fsquirt.exe", "-send", str(self._files[0])])
            except Exception:
                pass
        self.selected_action = "bluetooth"
        self.accept()

    def _send_email(self) -> None:
        self._copy_clipboard()
        name = self._files[0].name if self._files else "Dosya"
        subj = urllib.parse.quote(name)
        body = urllib.parse.quote(f"{name} panoya kopyalandı — Ctrl+V ile e-postaya ekleyebilirsin.")
        QDesktopServices.openUrl(QUrl(f"mailto:?subject={subj}&body={body}"))
        self.selected_action = "email"
        self.accept()

    def _reveal(self) -> None:
        if self._files and sys.platform == "win32":
            try:
                subprocess.Popen(["explorer.exe", f"/select,{os.path.normpath(str(self._files[0]))}"])
            except Exception:
                pass
        self.selected_action = "reveal"
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)
