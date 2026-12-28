from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageOps

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from muta.engines.image_engine import ImageEngine
from muta.ui.editors.image_crop_dialog import _pil_to_pixmap
from muta.ui.editors.image_edit_dialog import _EditPreview
from muta.ui.theme import build_dialog_stylesheet

_SWATCHES = ["#0b0f17", "#111827", "#ffffff", "#e5e7eb", "#1d4ed8", "#047857", "#b91c1c", "#f59e0b"]


class ImageBgDialog(QDialog):
    def __init__(self, image_path: Path, parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Arka Plan Ekle — {image_path.name}")
        self.resize(840, 620)
        self.setStyleSheet(build_dialog_stylesheet(theme))
        self.result_params: dict | None = None

        raw = ImageOps.exif_transpose(Image.open(image_path)).convert("RGBA")
        self._thumb = raw.copy()
        self._thumb.thumbnail((720, 720), Image.Resampling.LANCZOS)
        self._cached_matte: Image.Image | None = None
        self._color = "#111827"
        self._bg_image_path = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        mid = QHBoxLayout()
        mid.setSpacing(14)
        self._preview = _EditPreview(_pil_to_pixmap(self._thumb), self)
        mid.addWidget(self._preview, 1)

        panel = QWidget()
        panel.setFixedWidth(260)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(4, 4, 4, 4)
        pl.setSpacing(10)

        self._chk_remove = QCheckBox("Arka planı otomatik sil (AI)")
        self._chk_remove.toggled.connect(self._update_preview)
        pl.addWidget(self._chk_remove)

        pl.addWidget(QLabel("Arka Plan Türü"))
        self._mode_combo = QComboBox()
        self._mode_combo.addItem("Düz Renk", "color")
        self._mode_combo.addItem("Arka Planı Bulanıklaştır", "blur")
        self._mode_combo.addItem("Özel Görsel Seç", "image")
        self._mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        pl.addWidget(self._mode_combo)

        # Color swatches
        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(5)
        for hex_c in _SWATCHES:
            b = QPushButton("")
            b.setFixedSize(22, 22)
            b.setStyleSheet(f"background:{hex_c}; border:1px solid rgba(255,255,255,0.28); border-radius:6px; padding:0;")
            b.clicked.connect(lambda _=False, c=hex_c: self._pick_swatch(c))
            swatch_row.addWidget(b)
        pl.addLayout(swatch_row)

        btn_color = QPushButton("Renk Seç…")
        btn_color.clicked.connect(self._pick_custom_color)
        pl.addWidget(btn_color)

        self._btn_bg_img = QPushButton("Arka Plan Görseli Seç…")
        self._btn_bg_img.clicked.connect(self._pick_bg_image)
        pl.addWidget(self._btn_bg_img)

        pl.addWidget(QLabel("Bulanıklık"))
        self._blur_slider = QSlider(Qt.Orientation.Horizontal)
        self._blur_slider.setRange(4, 50)
        self._blur_slider.setValue(18)
        self._blur_slider.valueChanged.connect(self._update_preview)
        pl.addWidget(self._blur_slider)

        pl.addWidget(QLabel("Kenar Boşluğu (%)"))
        self._pad_slider = QSlider(Qt.Orientation.Horizontal)
        self._pad_slider.setRange(0, 30)
        self._pad_slider.setValue(0)
        self._pad_slider.valueChanged.connect(self._update_preview)
        pl.addWidget(self._pad_slider)

        pl.addWidget(QLabel("Köşe Yuvarlama"))
        self._rad_slider = QSlider(Qt.Orientation.Horizontal)
        self._rad_slider.setRange(0, 80)
        self._rad_slider.setValue(0)
        self._rad_slider.valueChanged.connect(self._update_preview)
        pl.addWidget(self._rad_slider)

        pl.addStretch()
        mid.addWidget(panel)
        root.addLayout(mid, 1)

        bottom = QHBoxLayout()
        bottom.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Kaydet (Enter)")
        save.setObjectName("Primary")
        save.clicked.connect(self._confirm)
        bottom.addWidget(cancel)
        bottom.addWidget(save)
        root.addLayout(bottom)

        self._update_preview()

    def _on_mode_changed(self) -> None:
        self._update_preview()

    def _pick_swatch(self, hex_c: str) -> None:
        self._color = hex_c
        self._mode_combo.setCurrentIndex(0)
        self._update_preview()

    def _pick_custom_color(self) -> None:
        c = QColorDialog.getColor(QColor(self._color), self, "Arka Plan Rengi")
        if c.isValid():
            self._color = c.name()
            self._mode_combo.setCurrentIndex(0)
            self._update_preview()

    def _pick_bg_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Arka Plan Görseli", "", "Görseller (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            self._bg_image_path = path
            self._mode_combo.setCurrentIndex(2)
            self._update_preview()

    def _current_params(self) -> dict:
        return {
            "mode": str(self._mode_combo.currentData()),
            "color": self._color,
            "blur_radius": self._blur_slider.value(),
            "bg_image_path": self._bg_image_path or None,
            "remove_bg_first": self._chk_remove.isChecked(),
            "padding_pct": self._pad_slider.value(),
            "radius_px": self._rad_slider.value(),
        }

    def _update_preview(self) -> None:
        params = self._current_params()
        if params["remove_bg_first"] and self._cached_matte is None:
            try:
                self._cached_matte = ImageEngine.compute_alpha_matte(self._thumb)
            except Exception:
                self._cached_matte = None
        out = ImageEngine.add_background_pil(self._thumb, matte=self._cached_matte, **params)
        self._preview.set_pixmap(_pil_to_pixmap(out))

    def _confirm(self) -> None:
        self.result_params = self._current_params()
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        super().keyPressEvent(event)
