from __future__ import annotations

import io
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muta.ui.theme import build_dialog_stylesheet, get_palette, make_frameless_titlebar


class QrCreateDialog(QDialog):
    def __init__(self, initial_text: str = "", parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.setWindowTitle("QR Kod Oluştur")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(440, 510)
        pal = get_palette(theme)
        self.setStyleSheet(build_dialog_stylesheet(theme) + f"\nQDialog {{ border: 1px solid {pal['hairline_strong']}; }}")
        self.result_text: str = ""
        self._current_pix = QPixmap()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(make_frameless_titlebar(self, "QR Kod Oluştur", theme=theme))

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(12)
        outer.addLayout(layout, 1)

        lbl = QLabel("QR koda dönüştürülecek metin veya bağlantı:")
        layout.addWidget(lbl)

        self._input = QLineEdit()
        self._input.setPlaceholderText("https://... veya herhangi bir metin")
        self._input.setText(initial_text)
        self._input.setStyleSheet(
            f"background:{pal['card']}; color:{pal['text']}; border:1px solid {pal['hairline_strong']};"
            "border-radius:9px; padding:9px 12px; font-size:13px;"
        )
        self._input.textChanged.connect(self._render_preview)
        layout.addWidget(self._input)

        self._preview = QLabel("Metin yazdığında QR kod burada görünür")
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setMinimumSize(280, 280)
        self._preview.setStyleSheet(
            f"background:{pal['inspector']}; border:1px solid {pal['hairline']}; border-radius:12px; color:{pal['muted']};"
        )
        layout.addWidget(self._preview, 1)

        btns = QHBoxLayout()
        btn_copy = QPushButton("Panoya Kopyala")
        btn_copy.clicked.connect(self._copy_qr)
        btns.addWidget(btn_copy)
        btns.addStretch()

        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        save = QPushButton("PNG Kaydet")
        save.setObjectName("Primary")
        save.clicked.connect(self._confirm)
        btns.addWidget(cancel)
        btns.addWidget(save)
        layout.addLayout(btns)

        if initial_text:
            self._render_preview(initial_text)

    def _render_preview(self, text: str) -> None:
        payload = text.strip()
        if not payload:
            self._current_pix = QPixmap()
            self._preview.clear()
            self._preview.setText("Metin yazdığında QR kod burada görünür")
            return
        try:
            import qrcode

            qr = qrcode.QRCode(border=3, box_size=8)
            qr.add_data(payload)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            pix = QPixmap()
            pix.loadFromData(buf.getvalue(), "PNG")
            self._current_pix = pix
            self._preview.setPixmap(
                pix.scaled(260, 260, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
            )
        except Exception as exc:
            self._preview.setText(f"Önizleme hatası: {exc}")

    def _copy_qr(self) -> None:
        if not self._current_pix.isNull():
            QApplication.clipboard().setPixmap(self._current_pix)

    def _confirm(self) -> None:
        txt = self._input.text().strip()
        if not txt:
            return
        self.result_text = txt
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        super().keyPressEvent(event)
