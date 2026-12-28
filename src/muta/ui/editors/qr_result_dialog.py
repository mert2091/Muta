from __future__ import annotations

import webbrowser
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class QrResultDialog(QDialog):
    def __init__(
        self,
        codes: list[str],
        saved_txt_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("QR Kodlarını Oku")
        self.resize(520, 310)
        self._codes = codes

        root = QVBoxLayout(self)
        if codes:
            hdr = QLabel(f"{len(codes)} adet QR / barkod içeriği bulundu:")
            hdr.setStyleSheet("font-weight: 700;")
            root.addWidget(hdr)
            self._text = QPlainTextEdit("\n".join(codes))
            self._text.setReadOnly(True)
            root.addWidget(self._text, 1)
        else:
            lbl = QLabel("QR kodu okunamadı. Daha yüksek çözünürlüklü veya daha net bir görsel deneyin.")
            lbl.setWordWrap(True)
            root.addWidget(lbl)
            root.addStretch()
            self._text = None

        if saved_txt_path and saved_txt_path.exists():
            note = QLabel(f"Metin dosyası kaydedildi: {saved_txt_path.name}")
            note.setObjectName("Muted")
            root.addWidget(note)

        btns = QHBoxLayout()
        if codes:
            copy_btn = QPushButton("Kopyala")
            copy_btn.setObjectName("Primary")
            copy_btn.clicked.connect(lambda: QApplication.clipboard().setText("\n".join(codes)))
            btns.addWidget(copy_btn)
            first_url = next((c for c in codes if c.startswith(("http://", "https://"))), None)
            if first_url:
                open_btn = QPushButton("Bağlantıyı Aç")
                open_btn.clicked.connect(lambda: webbrowser.open(first_url))
                btns.addWidget(open_btn)
        btns.addStretch()
        close_btn = QPushButton("Kapat")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        root.addLayout(btns)
