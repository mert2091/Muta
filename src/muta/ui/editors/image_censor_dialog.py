from __future__ import annotations

import io
from pathlib import Path
from PIL import Image, ImageFilter, ImageOps

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from muta.ui.editors.image_crop_dialog import _pil_to_pixmap
from muta.ui.theme import build_dialog_stylesheet, get_palette


class _CensorCanvas(QWidget):
    def __init__(self, image_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._base_img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGBA")
        self._orig_w, self._orig_h = self._base_img.size
        self._regions: list[dict] = []
        self._active_box: tuple[int, int, int, int] | None = None
        self._mode = "blur"
        self._strength = 20
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._img_rect = QRectF()
        self._drag_mode: str | None = None
        self._start_pt = QPointF()
        self._pan_start = QPointF()
        self._preview_pix = _pil_to_pixmap(self._base_img)
        self.setMinimumSize(580, 400)
        self.setCursor(Qt.CursorShape.CrossCursor)

    @property
    def regions(self) -> list[dict]:
        return list(self._regions)

    def set_mode(self, mode: str) -> None:
        self._mode = mode

    def set_strength(self, strength: int) -> None:
        self._strength = max(4, min(60, int(strength)))

    def undo(self) -> None:
        if self._regions:
            self._regions.pop()
            self._rebuild_preview()

    def clear_all(self) -> None:
        self._regions.clear()
        self._rebuild_preview()

    def _rebuild_preview(self) -> None:
        img = self._base_img.copy()
        w, h = img.size
        for reg in self._regions:
            x1, y1, x2, y2 = reg["box"]
            x1 = max(0, min(x1, w - 1))
            y1 = max(0, min(y1, h - 1))
            x2 = max(x1 + 1, min(x2, w))
            y2 = max(y1 + 1, min(y2, h))
            patch = img.crop((x1, y1, x2, y2))
            mode = reg["mode"]
            strength = reg["strength"]
            if mode == "black":
                patch = Image.new("RGBA", patch.size, (0, 0, 0, 255))
            elif mode == "pixelate":
                block = max(4, strength // 2)
                pw, ph = patch.size
                patch = patch.resize((max(1, pw // block), max(1, ph // block)), Image.Resampling.BILINEAR).resize(
                    (pw, ph), Image.Resampling.NEAREST
                )
            else:
                patch = patch.filter(ImageFilter.GaussianBlur(radius=strength))
            img.paste(patch, (x1, y1))
        self._preview_pix = _pil_to_pixmap(img)
        self.update()

    def _screen_to_img(self, pt: QPointF) -> tuple[int, int]:
        ir = self._img_rect
        rx = (pt.x() - ir.left()) / max(1.0, ir.width())
        ry = (pt.y() - ir.top()) / max(1.0, ir.height())
        rx = max(0.0, min(1.0, rx))
        ry = max(0.0, min(1.0, ry))
        return (int(round(rx * self._orig_w)), int(round(ry * self._orig_h)))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0d121c"))
        pad = 20.0
        scale = min((self.width() - pad * 2) / self._orig_w, (self.height() - pad * 2) / self._orig_h) * self._zoom
        dw, dh = self._orig_w * scale, self._orig_h * scale
        self._img_rect = QRectF((self.width() - dw) / 2.0 + self._pan.x(), (self.height() - dh) / 2.0 + self._pan.y(), dw, dh)
        p.drawPixmap(self._img_rect.toRect(), self._preview_pix)
        if self._active_box:
            x1, y1, x2, y2 = self._active_box
            ir = self._img_rect
            rect = QRectF(
                ir.left() + (x1 / self._orig_w) * ir.width(),
                ir.top() + (y1 / self._orig_h) * ir.height(),
                ((x2 - x1) / self._orig_w) * ir.width(),
                ((y2 - y1) / self._orig_h) * ir.height(),
            )
            accent = QColor(getattr(self, "_accent_hex", "#60a5e8"))
            p.setPen(QPen(accent, 2.0, Qt.PenStyle.DashLine))
            fill = QColor(accent)
            fill.setAlpha(38)
            p.setBrush(fill)
            p.drawRect(rect)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._drag_mode = "pan"
            self._start_pt = event.position()
            self._pan_start = QPointF(self._pan)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_mode = "draw"
            self._start_pt = event.position()
            x, y = self._screen_to_img(self._start_pt)
            self._active_box = (x, y, x, y)
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_mode == "pan":
            self._pan = self._pan_start + (event.position() - self._start_pt)
            self.update()
        elif self._drag_mode == "draw":
            x1, y1 = self._screen_to_img(self._start_pt)
            x2, y2 = self._screen_to_img(event.position())
            self._active_box = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
            self.update()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        if self._drag_mode == "draw" and self._active_box:
            x1, y1, x2, y2 = self._active_box
            if (x2 - x1) >= 8 and (y2 - y1) >= 8:
                self._regions.append({"box": (x1, y1, x2, y2), "mode": self._mode, "strength": self._strength})
                self._rebuild_preview()
        self._active_box = None
        self._drag_mode = None
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        self._zoom = max(0.6, min(4.0, self._zoom + (0.15 if event.angleDelta().y() > 0 else -0.15)))
        self.update()
        event.accept()


class ImageCensorDialog(QDialog):
    def __init__(self, image_path: Path, parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Fotoğrafı Sansürle — {image_path.name}")
        self.resize(820, 620)
        self.setStyleSheet(build_dialog_stylesheet(theme))
        self._accent_hex = get_palette(theme)["accent"]
        self.result_regions: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hint = QLabel("Fareyle kutu çizerek sansürle · Scroll: zoom · Sağ tık: kaydır")
        hint.setObjectName("Muted")
        top.addWidget(hint)
        top.addStretch()

        self._mode_combo = QComboBox()
        self._mode_combo.addItem("Bulanıklaştır (Blur)", "blur")
        self._mode_combo.addItem("Pikselleştir (Mozaik)", "pixelate")
        self._mode_combo.addItem("Siyah Kutu", "black")
        self._mode_combo.currentIndexChanged.connect(lambda: self._canvas.set_mode(self._mode_combo.currentData()))
        top.addWidget(self._mode_combo)

        s_lbl = QLabel("Güç")
        s_lbl.setObjectName("Muted")
        self._strength_slider = QSlider(Qt.Orientation.Horizontal)
        self._strength_slider.setRange(6, 48)
        self._strength_slider.setValue(20)
        self._strength_slider.setFixedWidth(120)
        self._strength_slider.valueChanged.connect(lambda v: self._canvas.set_strength(v))
        top.addWidget(s_lbl)
        top.addWidget(self._strength_slider)
        layout.addLayout(top)

        self._canvas = _CensorCanvas(image_path, self)
        self._canvas._accent_hex = self._accent_hex
        layout.addWidget(self._canvas, 1)

        bottom = QHBoxLayout()
        btn_undo = QPushButton("Geri Al")
        btn_undo.clicked.connect(self._canvas.undo)
        btn_clear = QPushButton("Temizle")
        btn_clear.clicked.connect(self._canvas.clear_all)
        bottom.addWidget(btn_undo)
        bottom.addWidget(btn_clear)
        bottom.addStretch()

        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Kaydet (Enter)")
        save.setObjectName("Primary")
        save.clicked.connect(self._confirm)
        bottom.addWidget(cancel)
        bottom.addWidget(save)
        layout.addLayout(bottom)

    def _confirm(self) -> None:
        if not self._canvas.regions:
            return
        self.result_regions = self._canvas.regions
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        super().keyPressEvent(event)
