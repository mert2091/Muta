from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muta.engines.image_engine import ImageEngine


class MetadataConfirmDialog(QDialog):
    def __init__(self, files: list[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Meta Verileri Sil — {files[0].name}")
        self.resize(460, 290)

        root = QVBoxLayout(self)
        intro = QLabel(
            "EXIF, GPS konumu, kamera bilgisi ve gömülü etiketler kaldırılarak temiz bir kopya oluşturulur. "
            "Orijinal dosya korunur."
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        info = ImageEngine.inspect_metadata(files[0])
        for k, v in info.items():
            form.addRow(f"{k}:", QLabel(v))
        if len(files) > 1:
            form.addRow("Toplam Dosya:", QLabel(f"{len(files)} görsel"))
        root.addWidget(card)
        root.addStretch()

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Meta Verileri Temizle")
        ok.setObjectName("Primary")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        root.addLayout(btns)
