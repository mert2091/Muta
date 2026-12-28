from __future__ import annotations

import io
from pathlib import Path
from PIL import Image, ImageOps

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from muta.ui.theme import build_dialog_stylesheet, get_palette

_EDITOR_QSS = build_dialog_stylesheet("muta-blue")


def _pil_to_pixmap(img: Image.Image) -> QPixmap:
    buf = io.BytesIO()
    work = img if img.mode in ("RGB", "RGBA") else img.convert("RGBA")
    work.save(buf, format="PNG")
    pix = QPixmap()
    pix.loadFromData(buf.getvalue(), "PNG")
    return pix


class _CropCanvas(QWidget):
    _HANDLE_R = 8

    def __init__(self, image_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._base_img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGBA")
        self._rotate_deg = 0
        self._flip_h = False
        self._pixmap = _pil_to_pixmap(self._base_img)
        self._orig_w = max(1, self._pixmap.width())
        self._orig_h = max(1, self._pixmap.height())

        # Crop box in normalized image coordinates [0..1]
        self._norm_box = QRectF(0.08, 0.08, 0.84, 0.84)
        self._ratio: float | None = None
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._img_rect = QRectF()

        self._drag_mode: str | None = None  # "move" | "pan" | "n"|"s"|"e"|"w"|"nw"|"ne"|"sw"|"se"
        self._drag_start = QPointF()
        self._box_start = QRectF()
        self._pan_start = QPointF()
        self.setMinimumSize(580, 400)
        self.setMouseTracking(True)

    @property
    def rotate_deg(self) -> int:
        return self._rotate_deg

    @property
    def flip_h(self) -> bool:
        return self._flip_h

    @property
    def orig_size(self) -> tuple[int, int]:
        return (self._orig_w, self._orig_h)

    def _rebuild_pixmap(self) -> None:
        work = self._base_img
        if self._rotate_deg % 360:
            work = work.rotate(-(self._rotate_deg % 360), expand=True)
        if self._flip_h:
            work = ImageOps.mirror(work)
        self._pixmap = _pil_to_pixmap(work)
        self._orig_w = max(1, self._pixmap.width())
        self._orig_h = max(1, self._pixmap.height())
        self._norm_box = QRectF(0.08, 0.08, 0.84, 0.84)
        if self._ratio is not None:
            self._apply_aspect_ratio(self._ratio)
        self.update()

    def rotate_90(self) -> None:
        self._rotate_deg = (self._rotate_deg + 90) % 360
        self._rebuild_pixmap()

    def toggle_flip_h(self) -> None:
        self._flip_h = not self._flip_h
        self._rebuild_pixmap()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.6, min(4.0, float(zoom)))
        if self._zoom <= 1.01:
            self._pan = QPointF(0.0, 0.0)
        self.update()

    def reset_view(self) -> None:
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self.update()

    def set_aspect_ratio(self, ratio: float | None) -> None:
        self._ratio = ratio
        if ratio is not None:
            self._apply_aspect_ratio(ratio)
        self.update()

    def _apply_aspect_ratio(self, ratio: float) -> None:
        cx = self._norm_box.center().x()
        cy = self._norm_box.center().y()
        img_aspect = self._orig_w / max(1.0, self._orig_h)
        target_norm = ratio / img_aspect
        nw = min(0.92, max(0.15, self._norm_box.width()))
        nh = nw / target_norm
        if nh > 0.92:
            nh = 0.92
            nw = nh * target_norm
        if nw > 0.92:
            nw = 0.92
            nh = nw / target_norm
        x = max(0.0, min(1.0 - nw, cx - nw / 2.0))
        y = max(0.0, min(1.0 - nh, cy - nh / 2.0))
        self._norm_box = QRectF(x, y, nw, nh)

    def _compute_img_rect(self) -> QRectF:
        pad = 24.0
        avail_w = max(50.0, self.width() - pad * 2)
        avail_h = max(50.0, self.height() - pad * 2)
        scale = min(avail_w / self._orig_w, avail_h / self._orig_h) * self._zoom
        dw = self._orig_w * scale
        dh = self._orig_h * scale
        dx = (self.width() - dw) / 2.0 + self._pan.x()
        dy = (self.height() - dh) / 2.0 + self._pan.y()
        return QRectF(dx, dy, dw, dh)

    def _crop_screen_rect(self) -> QRectF:
        r = self._img_rect
        return QRectF(
            r.left() + self._norm_box.left() * r.width(),
            r.top() + self._norm_box.top() * r.height(),
            self._norm_box.width() * r.width(),
            self._norm_box.height() * r.height(),
        )

    def crop_box_pixels(self) -> tuple[int, int, int, int]:
        x1 = int(round(self._norm_box.left() * self._orig_w))
        y1 = int(round(self._norm_box.top() * self._orig_h))
        x2 = int(round(self._norm_box.right() * self._orig_w))
        y2 = int(round(self._norm_box.bottom() * self._orig_h))
        x1 = max(0, min(x1, self._orig_w - 1))
        y1 = max(0, min(y1, self._orig_h - 1))
        x2 = max(x1 + 1, min(x2, self._orig_w))
        y2 = max(y1 + 1, min(y2, self._orig_h))
        return (x1, y1, x2, y2)

    def _hit_test(self, pos: QPointF) -> str | None:
        sr = self._crop_screen_rect()
        hr = self._HANDLE_R + 4
        handles = {
            "nw": sr.topLeft(),
            "ne": sr.topRight(),
            "sw": sr.bottomLeft(),
            "se": sr.bottomRight(),
            "n": QPointF(sr.center().x(), sr.top()),
            "s": QPointF(sr.center().x(), sr.bottom()),
            "w": QPointF(sr.left(), sr.center().y()),
            "e": QPointF(sr.right(), sr.center().y()),
        }
        for name, pt in handles.items():
            if abs(pos.x() - pt.x()) <= hr and abs(pos.y() - pt.y()) <= hr:
                return name
        if sr.contains(pos):
            return "move"
        return "pan"

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0d121c"))
        if self._pixmap.isNull():
            return
        self._img_rect = self._compute_img_rect()
        p.drawPixmap(self._img_rect.toRect(), self._pixmap)

        sr = self._crop_screen_rect()
        ir = self._img_rect

        # Dim outside region
        dim = QColor(5, 8, 13, 175)
        p.fillRect(QRectF(ir.left(), ir.top(), ir.width(), max(0.0, sr.top() - ir.top())), dim)
        p.fillRect(QRectF(ir.left(), sr.bottom(), ir.width(), max(0.0, ir.bottom() - sr.bottom())), dim)
        p.fillRect(QRectF(ir.left(), sr.top(), max(0.0, sr.left() - ir.left()), sr.height()), dim)
        p.fillRect(QRectF(sr.right(), sr.top(), max(0.0, ir.right() - sr.right()), sr.height()), dim)

        # Rule of thirds grid
        p.setPen(QPen(QColor(255, 255, 255, 85), 1.0, Qt.PenStyle.SolidLine))
        for i in (1, 2):
            gx = sr.left() + sr.width() * i / 3.0
            gy = sr.top() + sr.height() * i / 3.0
            p.drawLine(QPointF(gx, sr.top()), QPointF(gx, sr.bottom()))
            p.drawLine(QPointF(sr.left(), gy), QPointF(sr.right(), gy))

        # Accent border
        accent = QColor(getattr(self, "_accent_hex", "#60a5e8"))
        p.setPen(QPen(accent, 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(sr)

        # 8 crisp handles
        pts = [
            sr.topLeft(), sr.topRight(), sr.bottomLeft(), sr.bottomRight(),
            QPointF(sr.center().x(), sr.top()), QPointF(sr.center().x(), sr.bottom()),
            QPointF(sr.left(), sr.center().y()), QPointF(sr.right(), sr.center().y()),
        ]
        for pt in pts:
            p.setPen(QPen(QColor("#051122"), 1.2))
            p.setBrush(accent)
            p.drawEllipse(pt, 5.5, 5.5)
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        if event.button() == Qt.MouseButton.RightButton or event.button() == Qt.MouseButton.MiddleButton:
            self._drag_mode = "pan"
            self._drag_start = pos
            self._pan_start = QPointF(self._pan)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_mode = self._hit_test(pos)
            self._drag_start = pos
            self._box_start = QRectF(self._norm_box)
            self._pan_start = QPointF(self._pan)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        if self._drag_mode is None:
            hit = self._hit_test(pos)
            cursor_map = {
                "nw": Qt.CursorShape.SizeFDiagCursor,
                "se": Qt.CursorShape.SizeFDiagCursor,
                "ne": Qt.CursorShape.SizeBDiagCursor,
                "sw": Qt.CursorShape.SizeBDiagCursor,
                "n": Qt.CursorShape.SizeVerCursor,
                "s": Qt.CursorShape.SizeVerCursor,
                "e": Qt.CursorShape.SizeHorCursor,
                "w": Qt.CursorShape.SizeHorCursor,
                "move": Qt.CursorShape.SizeAllCursor,
                "pan": Qt.CursorShape.OpenHandCursor,
            }
            self.setCursor(cursor_map.get(hit or "", Qt.CursorShape.ArrowCursor))
            return

        if self._drag_mode == "pan":
            self._pan = self._pan_start + (pos - self._drag_start)
            self.update()
            return

        ir = self._img_rect
        dx = (pos.x() - self._drag_start.x()) / max(1.0, ir.width())
        dy = (pos.y() - self._drag_start.y()) / max(1.0, ir.height())
        b = QRectF(self._box_start)
        min_sz = 0.05

        if self._drag_mode == "move":
            nx = max(0.0, min(1.0 - b.width(), b.left() + dx))
            ny = max(0.0, min(1.0 - b.height(), b.top() + dy))
            self._norm_box = QRectF(nx, ny, b.width(), b.height())
        else:
            left, top, right, bottom = b.left(), b.top(), b.right(), b.bottom()
            if "w" in self._drag_mode:
                left = max(0.0, min(right - min_sz, left + dx))
            if "e" in self._drag_mode:
                right = min(1.0, max(left + min_sz, right + dx))
            if "n" in self._drag_mode:
                top = max(0.0, min(bottom - min_sz, top + dy))
            if "s" in self._drag_mode:
                bottom = min(1.0, max(top + min_sz, bottom + dy))

            if self._ratio is not None:
                img_aspect = self._orig_w / max(1.0, self._orig_h)
                target_norm = self._ratio / img_aspect
                nw = max(min_sz, right - left)
                nh = nw / target_norm
                if "n" in self._drag_mode:
                    top = max(0.0, bottom - nh)
                else:
                    bottom = min(1.0, top + nh)
                nh = bottom - top
                nw = nh * target_norm
                if "w" in self._drag_mode:
                    left = max(0.0, right - nw)
                else:
                    right = min(1.0, left + nw)

            self._norm_box = QRectF(left, top, max(min_sz, right - left), max(min_sz, bottom - top))
        self.update()

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_mode = None
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        step = 0.15 if event.angleDelta().y() > 0 else -0.15
        self.set_zoom(self._zoom + step)
        parent = self.window()
        if hasattr(parent, "_sync_zoom_slider"):
            parent._sync_zoom_slider(self._zoom)
        event.accept()


class ImageCropDialog(QDialog):
    def __init__(self, image_path: Path, parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Görseli Kırp — {image_path.name}")
        self.resize(820, 620)
        self.setStyleSheet(build_dialog_stylesheet(theme))
        self._accent_hex = get_palette(theme)["accent"]
        self.result_box: tuple[int, int, int, int] | None = None
        self.result_rotate_deg: int = 0
        self.result_flip_h: bool = False
        self.result_overwrite: bool = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        top = QHBoxLayout()
        lbl = QLabel("Kenarları sürükle · Sağ tık sürükle: kaydır · Scroll: yakınlaştır")
        lbl.setObjectName("Muted")
        top.addWidget(lbl)
        top.addStretch()

        btn_rot = QPushButton("↻ 90°")
        btn_rot.clicked.connect(lambda: self._canvas.rotate_90())
        btn_flip = QPushButton("⇄ Ayna")
        btn_flip.clicked.connect(lambda: self._canvas.toggle_flip_h())
        top.addWidget(btn_rot)
        top.addWidget(btn_flip)

        self._ratio_combo = QComboBox()
        self._ratio_combo.addItem("Serbest", None)
        self._ratio_combo.addItem("1:1 Kare", 1.0)
        self._ratio_combo.addItem("16:9 Yatay", 16.0 / 9.0)
        self._ratio_combo.addItem("9:16 Hikaye", 9.0 / 16.0)
        self._ratio_combo.addItem("4:5 Instagram", 4.0 / 5.0)
        self._ratio_combo.addItem("4:3", 4.0 / 3.0)
        self._ratio_combo.addItem("3:2", 3.0 / 2.0)
        self._ratio_combo.addItem("2:3", 2.0 / 3.0)
        self._ratio_combo.currentIndexChanged.connect(self._on_ratio)
        top.addWidget(self._ratio_combo)
        layout.addLayout(top)

        self._canvas = _CropCanvas(image_path, self)
        self._canvas._accent_hex = self._accent_hex
        layout.addWidget(self._canvas, 1)

        bottom = QHBoxLayout()
        z_lbl = QLabel("Yakınlaştır")
        z_lbl.setObjectName("Muted")
        self._zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self._zoom_slider.setRange(60, 350)
        self._zoom_slider.setValue(100)
        self._zoom_slider.setFixedWidth(150)
        self._zoom_slider.valueChanged.connect(lambda v: self._canvas.set_zoom(v / 100.0))
        btn_reset = QPushButton("Sıfırla")
        btn_reset.clicked.connect(self._reset_zoom)
        self._overwrite_chk = QCheckBox("Orijinalin üstüne yaz")
        bottom.addWidget(z_lbl)
        bottom.addWidget(self._zoom_slider)
        bottom.addWidget(btn_reset)
        bottom.addSpacing(12)
        bottom.addWidget(self._overwrite_chk)
        bottom.addStretch()

        cancel_btn = QPushButton("İptal")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Kırp ve Kaydet (Enter)")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._confirm)
        bottom.addWidget(cancel_btn)
        bottom.addWidget(save_btn)
        layout.addLayout(bottom)

    def _sync_zoom_slider(self, zoom: float) -> None:
        self._zoom_slider.blockSignals(True)
        self._zoom_slider.setValue(int(round(zoom * 100)))
        self._zoom_slider.blockSignals(False)

    def _reset_zoom(self) -> None:
        self._canvas.reset_view()
        self._sync_zoom_slider(1.0)

    def _on_ratio(self) -> None:
        self._canvas.set_aspect_ratio(self._ratio_combo.currentData())

    def _confirm(self) -> None:
        self.result_box = self._canvas.crop_box_pixels()
        self.result_rotate_deg = self._canvas.rotate_deg
        self.result_flip_h = self._canvas.flip_h
        self.result_overwrite = self._overwrite_chk.isChecked()
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm()
            return
        super().keyPressEvent(event)
