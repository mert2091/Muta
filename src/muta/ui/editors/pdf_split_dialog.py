from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from muta.engines.pdf_engine import PDFEngine


class PdfSplitDialog(QDialog):
    def __init__(self, pdf_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"PDF'yi Böl — {pdf_path.name}")
        self.resize(450, 260)
        self.every_n = 1
        self.ranges_spec: str | None = None

        try:
            total = PDFEngine.page_count(pdf_path)
        except Exception:
            total = 1

        root = QVBoxLayout(self)
        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.addRow("Belge:", QLabel(f"{pdf_path.name} ({total} sayfa)"))

        self._every_spin = QSpinBox()
        self._every_spin.setRange(1, max(1, total))
        self._every_spin.setValue(1)
        self._every_spin.setSuffix(" sayfa")
        form.addRow("Her N sayfada bir böl:", self._every_spin)

        self._ranges_edit = QLineEdit()
        self._ranges_edit.setPlaceholderText("Opsiyonel özel aralık: ör. 1-3, 5, 7-9")
        form.addRow("Özel sayfa aralığı:", self._ranges_edit)

        root.addWidget(card)
        hint = QLabel("Özel aralık girilirse yukarıdaki 'Her N sayfa' yerine aralıklar kullanılır.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        root.addWidget(hint)
        root.addStretch()

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Yeni Kopyalar Kaydet")
        ok.setObjectName("Primary")
        ok.clicked.connect(self._accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        root.addLayout(btns)

    def _accept(self) -> None:
        self.every_n = self._every_spin.value()
        txt = self._ranges_edit.text().strip()
        self.ranges_spec = txt if txt else None
        self.accept()
