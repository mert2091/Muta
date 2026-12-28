from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from muta.core.catalog import file_category

_PRESET_VALUES = {
    "balanced": (75, 28, 100),
    "small": (55, 32, 85),
    "high": (90, 23, 100),
}


class CompressDialog(QDialog):
    def __init__(self, files: list[Path], default_quality: int = 75, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Sıkıştır — {files[0].name}" + (f" (+{len(files)-1})" if len(files) > 1 else ""))
        self.resize(480, 390)
        self.quality = default_quality
        self.scale_percent = 100
        self.target_kb: int | None = None
        self.crf = 28
        self.preset = "balanced"
        self.reduce_images = False
        self.overwrite_original = False

        cat = file_category(files[0])
        total_kb = sum(p.stat().st_size for p in files if p.exists()) / 1024.0

        root = QVBoxLayout(self)
        root.setSpacing(12)

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setVerticalSpacing(11)
        form.addRow("Seçili Dosya:", QLabel(f"{len(files)} dosya ({total_kb:.1f} KB)"))

        self._preset_combo = QComboBox()
        self._preset_combo.addItem("Dengeli (önerilen)", "balanced")
        self._preset_combo.addItem("Küçük boyut", "small")
        self._preset_combo.addItem("Yüksek kalite", "high")
        self._preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        form.addRow("Sıkıştırma ön ayarı:", self._preset_combo)

        self._q_slider = QSlider(Qt.Orientation.Horizontal)
        self._q_slider.setRange(15, 95)
        self._q_slider.setValue(default_quality)
        self._q_label = QLabel(f"%{default_quality}")
        self._q_slider.valueChanged.connect(lambda v: self._q_label.setText(f"%{v}"))
        q_row = QHBoxLayout()
        q_row.addWidget(self._q_slider, 1)
        q_row.addWidget(self._q_label)

        self._scale_slider = QSlider(Qt.Orientation.Horizontal)
        self._scale_slider.setRange(25, 100)
        self._scale_slider.setValue(100)
        self._scale_label = QLabel("%100")
        self._scale_slider.valueChanged.connect(lambda v: self._scale_label.setText(f"%{v}"))
        s_row = QHBoxLayout()
        s_row.addWidget(self._scale_slider, 1)
        s_row.addWidget(self._scale_label)

        self._target_spin = QSpinBox()
        self._target_spin.setRange(0, 50000)
        self._target_spin.setSingleStep(50)
        self._target_spin.setSpecialValueText("0 (otomatik)")
        self._target_spin.setSuffix(" KB")

        self._crf_slider = QSlider(Qt.Orientation.Horizontal)
        self._crf_slider.setRange(18, 36)
        self._crf_slider.setValue(28)
        self._crf_label = QLabel("CRF 28")
        self._crf_slider.valueChanged.connect(lambda v: self._crf_label.setText(f"CRF {v}"))
        c_row = QHBoxLayout()
        c_row.addWidget(self._crf_slider, 1)
        c_row.addWidget(self._crf_label)

        self._reduce_pdf_cb = QCheckBox("PDF gömülü görsel kalitesini düşür")
        self._overwrite_cb = QCheckBox("Orijinal dosyayı güncelle (kopya yerine)")

        if cat == "image":
            form.addRow("Kalite (%):", q_row)
            form.addRow("Boyut ölçeği:", s_row)
            form.addRow("Hedef boyut (KB):", self._target_spin)
        elif cat in ("video", "audio"):
            form.addRow("Video sıkıştırma (CRF):", c_row)
        elif cat == "pdf":
            form.addRow("Görsel kalitesi (%):", q_row)
            form.addRow("", self._reduce_pdf_cb)
        else:
            form.addRow("Yöntem:", QLabel("Kayıpsız akış ve nesne temizliği"))

        form.addRow("", self._overwrite_cb)

        root.addWidget(card)
        root.addStretch()

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        self._ok_btn = QPushButton("Yeni kopya kaydet")
        self._ok_btn.setObjectName("Primary")
        self._ok_btn.clicked.connect(self._accept)
        self._overwrite_cb.toggled.connect(
            lambda checked: self._ok_btn.setText("Orijinali güncelle" if checked else "Yeni kopya kaydet")
        )
        btns.addWidget(cancel)
        btns.addWidget(self._ok_btn)
        root.addLayout(btns)

    def _on_preset_changed(self) -> None:
        preset = str(self._preset_combo.currentData() or "balanced")
        q, crf, scale = _PRESET_VALUES.get(preset, (75, 28, 100))
        self._q_slider.setValue(q)
        self._crf_slider.setValue(crf)
        self._scale_slider.setValue(scale)
        if preset == "small":
            self._reduce_pdf_cb.setChecked(True)

    def _accept(self) -> None:
        self.quality = self._q_slider.value()
        self.scale_percent = self._scale_slider.value()
        t_val = self._target_spin.value()
        self.target_kb = t_val if t_val > 0 else None
        self.crf = self._crf_slider.value()
        self.preset = str(self._preset_combo.currentData() or "balanced")
        self.reduce_images = self._reduce_pdf_cb.isChecked()
        self.overwrite_original = self._overwrite_cb.isChecked()
        self.accept()
