from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageOps

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from muta.engines.image_engine import ImageEngine
from muta.ui.editors.image_crop_dialog import _pil_to_pixmap
from muta.ui.theme import build_dialog_stylesheet


class _EditPreview(QWidget):
    def __init__(self, pix: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pix = pix
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._pan_start = QPointF()
        self._drag_start: QPointF | None = None
        self.setMinimumSize(500, 380)

    def set_pixmap(self, pix: QPixmap) -> None:
        self._pix = pix
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0d121c"))
        if not self._pix.isNull():
            pw, ph = self._pix.width(), self._pix.height()
            pad = 16.0
            scale = min((self.width() - pad * 2) / max(1, pw), (self.height() - pad * 2) / max(1, ph)) * self._zoom
            dw, dh = pw * scale, ph * scale
            r = QRectF((self.width() - dw) / 2.0 + self._pan.x(), (self.height() - dh) / 2.0 + self._pan.y(), dw, dh)
            p.drawPixmap(r.toRect(), self._pix)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position()
            self._pan_start = QPointF(self._pan)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is not None:
            self._pan = self._pan_start + (event.position() - self._drag_start)
            self.update()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_start = None

    def wheelEvent(self, event: QWheelEvent) -> None:
        self._zoom = max(0.6, min(4.0, self._zoom + (0.15 if event.angleDelta().y() > 0 else -0.15)))
        self.update()
        event.accept()


class ImageEditDialog(QDialog):
    def __init__(self, image_path: Path, parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Fotoğrafı Düzenle — {image_path.name}")
        self.resize(860, 620)
        self.setStyleSheet(build_dialog_stylesheet(theme))
        self.result_params: dict | None = None

        raw = ImageOps.exif_transpose(Image.open(image_path)).convert("RGBA")
        self._thumb = raw.copy()
        self._thumb.thumbnail((800, 800), Image.Resampling.LANCZOS)
        self._orig_pix = _pil_to_pixmap(self._thumb)
        self._preset = "original"

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Presets row
        presets_row = QHBoxLayout()
        presets_row.setSpacing(6)
        for pid, label in [
            ("original", "Orijinal"),
            ("vivid", "Canlı"),
            ("bw", "Siyah-Beyaz"),
            ("sepia", "Sepya"),
            ("cool", "Soğuk"),
            ("cinematic", "Sinematik"),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, p=pid: self._set_preset(p))
            presets_row.addWidget(btn)
        presets_row.addStretch()
        self._orig_btn = QPushButton("Orijinali Gör")
        self._orig_btn.setCheckable(True)
        self._orig_btn.toggled.connect(self._update_preview)
        presets_row.addWidget(self._orig_btn)
        root.addLayout(presets_row)

        # Middle split: Preview + Sliders
        mid = QHBoxLayout()
        mid.setSpacing(14)
        self._preview = _EditPreview(self._orig_pix, self)
        mid.addWidget(self._preview, 1)

        panel = QWidget()
        panel.setFixedWidth(250)
        grid = QGridLayout(panel)
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setSpacing(10)

        self._sliders: dict[str, QSlider] = {}
        self._val_labels: dict[str, QLabel] = {}
        specs = [
            ("brightness", "Parlaklık", 30, 180, 100),
            ("contrast", "Kontrast", 30, 180, 100),
            ("saturation", "Doygunluk", 0, 200, 100),
            ("sharpness", "Keskinlik", 0, 250, 100),
            ("warmth", "Sıcaklık", -50, 50, 0),
        ]
        for row_idx, (key, title, lo, hi, default) in enumerate(specs):
            tl = QLabel(title)
            vl = QLabel(str(default))
            vl.setObjectName("Muted")
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(lo, hi)
            sl.setValue(default)
            sl.valueChanged.connect(lambda v, k=key: self._on_slider(k, v))
            grid.addWidget(tl, row_idx * 2, 0)
            grid.addWidget(vl, row_idx * 2, 1, Qt.AlignmentFlag.AlignRight)
            grid.addWidget(sl, row_idx * 2 + 1, 0, 1, 2)
            self._sliders[key] = sl
            self._val_labels[key] = vl

        btn_reset = QPushButton("Ayarları Sıfırla")
        btn_reset.clicked.connect(self._reset_all)
        grid.addWidget(btn_reset, len(specs) * 2, 0, 1, 2)
        grid.setRowStretch(len(specs) * 2 + 1, 1)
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

    def _on_slider(self, key: str, value: int) -> None:
        self._val_labels[key].setText(str(value))
        self._update_preview()

    def _set_preset(self, preset: str) -> None:
        self._preset = preset
        self._update_preview()

    def _reset_all(self) -> None:
        self._preset = "original"
        defaults = {"brightness": 100, "contrast": 100, "saturation": 100, "sharpness": 100, "warmth": 0}
        for k, v in defaults.items():
            self._sliders[k].blockSignals(True)
            self._sliders[k].setValue(v)
            self._val_labels[k].setText(str(v))
            self._sliders[k].blockSignals(False)
        self._update_preview()

    def _current_params(self) -> dict:
        return {
            "brightness": self._sliders["brightness"].value() / 100.0,
            "contrast": self._sliders["contrast"].value() / 100.0,
            "saturation": self._sliders["saturation"].value() / 100.0,
            "sharpness": self._sliders["sharpness"].value() / 100.0,
            "warmth": float(self._sliders["warmth"].value()),
            "preset": self._preset,
        }

    def _update_preview(self) -> None:
        if self._orig_btn.isChecked():
            self._preview.set_pixmap(self._orig_pix)
            return
        params = self._current_params()
        im = ImageEngine.apply_adjust_pil(self._thumb, **params)
        self._preview.set_pixmap(_pil_to_pixmap(im))

    def _confirm(self) -> None:
        self.result_params = self._current_params()
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        super().keyPressEvent(event)
