from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QSize, Qt, QUrl
from PySide6.QtGui import QDrag, QDragLeaveEvent, QGuiApplication, QIcon, QMouseEvent, QPixmap, QTransform
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from muta.engines.pdf_engine import PDFEngine
from muta.ui.theme import build_dialog_stylesheet, get_palette, make_frameless_titlebar


def _export_pdf_pages(source_pdf: Path, page_specs: list[tuple[int, int]], out_path: Path) -> Path:
    import fitz  # pymupdf

    src = fitz.open(str(source_pdf))
    dst = fitz.open()
    try:
        for page_idx, rot in page_specs:
            if 0 <= page_idx < len(src):
                dst.insert_pdf(src, from_page=page_idx, to_page=page_idx)
                if rot:
                    page = dst[-1]
                    page.set_rotation((page.rotation + rot) % 360)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        dst.save(str(out_path))
    finally:
        dst.close()
        src.close()
    return out_path


class _PdfPageListWidget(QListWidget):
    """Internal reorder + smooth edge auto-scroll + drag selected pages out as a separate PDF."""

    def __init__(self, dialog: "PdfOrganizeDialog", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dlg = dialog
        self._press_pos: QPoint | None = None
        self._external_drag_active = False

        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Snap)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setAutoScroll(True)
        self.setAutoScrollMargin(56)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setIconSize(QSize(156, 202))
        self.setGridSize(QSize(188, 246))
        self.setSpacing(12)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._press_pos is not None
            and not self._external_drag_active
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and self.selectedItems()
        ):
            pos = event.position().toPoint()
            # Trigger native external drag when cursor is dragged outside the list viewport
            if not self.viewport().rect().adjusted(-4, -4, 4, 4).contains(pos):
                if (pos - self._press_pos).manhattanLength() >= QApplication.startDragDistance():
                    self._start_external_pdf_drag()
                    return
        super().mouseMoveEvent(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        super().dragLeaveEvent(event)

    def _start_external_pdf_drag(self) -> None:
        specs = self._dlg.selected_page_specs()
        if not specs or not self._dlg.pdf_path.is_file():
            return
        self._external_drag_active = True
        try:
            drag_dir = Path(tempfile.gettempdir()) / "Muta_PdfDragOut"
            drag_dir.mkdir(parents=True, exist_ok=True)
            stem = self._dlg.pdf_path.stem
            if len(specs) == 1:
                out_name = f"{stem}_sayfa_{specs[0][0] + 1}.pdf"
            else:
                out_name = f"{stem}_{len(specs)}_sayfa.pdf"
            out_pdf = drag_dir / out_name
            _export_pdf_pages(self._dlg.pdf_path, specs, out_pdf)

            drag = QDrag(self)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(out_pdf))])
            drag.setMimeData(mime)

            first_item = self.selectedItems()[0]
            thumb = first_item.icon().pixmap(96, 124)
            if not thumb.isNull():
                drag.setPixmap(thumb)
                drag.setHotSpot(QPoint(thumb.width() // 2, thumb.height() // 2))

            drag.exec(Qt.DropAction.CopyAction)
        except Exception:
            pass
        finally:
            self._press_pos = None
            self._external_drag_active = False


class PdfOrganizeDialog(QDialog):
    def __init__(self, pdf_path: Path, parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.setWindowTitle(f"PDF'yi Düzenle — {pdf_path.name}")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(1040, max(720, avail.width() - 80))
            h = min(680, max(480, avail.height() - 80))
            self.resize(w, h)
            self.move(
                avail.x() + (avail.width() - w) // 2,
                avail.y() + (avail.height() - h) // 2,
            )
        else:
            self.resize(960, 620)
        self.setMinimumSize(680, 440)
        pal = get_palette(theme)
        self.setStyleSheet(build_dialog_stylesheet(theme) + f"\nQDialog {{ border: 1px solid {pal['hairline_strong']}; }}")
        self.result_page_specs: list[tuple[int, int]] = []
        self._raw_pixmaps: list[QPixmap] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(make_frameless_titlebar(self, f"PDF'yi Düzenle — {pdf_path.name}", theme=theme, show_minmax=True))

        root = QVBoxLayout()
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        outer.addLayout(root, 1)

        top = QHBoxLayout()
        self._info_label = QLabel("Sayfalar yükleniyor…")
        self._info_label.setObjectName("Muted")
        self._info_label.setWordWrap(True)
        top.addWidget(self._info_label, 1)
        root.addLayout(top)

        self._list = _PdfPageListWidget(self, self)
        self._list.model().rowsMoved.connect(lambda *_: self._update_count())
        root.addWidget(self._list, 1)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        for label, slot in (
            ("← Sola", lambda: self._move(-1)),
            ("Sağa →", lambda: self._move(1)),
            ("↺ -90°", lambda: self._rotate_selected(-90)),
            ("↻ +90°", lambda: self._rotate_selected(90)),
            ("⧉ Çoğalt", self._duplicate_selected),
            ("✕ Sil", self._remove_selected),
            ("Seçiliyi PDF Çıkar", self._export_selected_as_pdf),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(slot)
            bar.addWidget(btn)

        bar.addStretch()
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Yeni PDF Olarak Kaydet")
        save.setObjectName("Primary")
        save.clicked.connect(self._confirm)
        bar.addWidget(cancel)
        bar.addWidget(save)
        root.addLayout(bar)

        self._load_pages(pdf_path)

    def selected_page_specs(self) -> list[tuple[int, int]]:
        items = self._list.selectedItems()
        ordered = sorted(items, key=lambda it: self._list.row(it))
        return [tuple(it.data(Qt.ItemDataRole.UserRole)) for it in ordered]

    def _load_pages(self, pdf_path: Path) -> None:
        if not pdf_path.is_file():
            self._update_count()
            return
        thumbs = PDFEngine.render_thumbnails(pdf_path, max_width=170)
        for idx, png_bytes in enumerate(thumbs):
            pix = QPixmap()
            pix.loadFromData(png_bytes, "PNG")
            self._raw_pixmaps.append(pix)
            item = QListWidgetItem(QIcon(pix), f"Sayfa {idx + 1}")
            item.setData(Qt.ItemDataRole.UserRole, (idx, 0))
            self._list.addItem(item)
        self._update_count()

    def _update_count(self) -> None:
        self._info_label.setText(
            f"Toplam {self._list.count()} sayfa · Sayfaları sürükleyip sırala veya pencere dışına (masaüstüne) bırakıp ayrı PDF olarak çıkar."
        )

    def _move(self, delta: int) -> None:
        row = self._list.currentRow()
        if row < 0:
            return
        target = row + delta
        if target < 0 or target >= self._list.count():
            return
        item = self._list.takeItem(row)
        self._list.insertItem(target, item)
        self._list.setCurrentRow(target)
        self._update_count()

    def _rotate_selected(self, delta: int = 90) -> None:
        for item in self._list.selectedItems():
            src_idx, rot = item.data(Qt.ItemDataRole.UserRole)
            rot = (rot + delta) % 360
            item.setData(Qt.ItemDataRole.UserRole, (src_idx, rot))
            pix = self._raw_pixmaps[src_idx]
            if rot:
                pix = pix.transformed(QTransform().rotate(rot), Qt.TransformationMode.SmoothTransformation)
            item.setIcon(QIcon(pix))
            suffix = f" ({rot}°)" if rot else ""
            item.setText(f"Sayfa {src_idx + 1}{suffix}")

    def _duplicate_selected(self) -> None:
        items = self._list.selectedItems()
        if not items:
            return
        for item in items:
            row = self._list.row(item)
            clone = QListWidgetItem(item.icon(), item.text())
            clone.setData(Qt.ItemDataRole.UserRole, item.data(Qt.ItemDataRole.UserRole))
            self._list.insertItem(row + 1, clone)
        self._update_count()

    def _remove_selected(self) -> None:
        if self._list.count() <= 1:
            return
        for item in list(self._list.selectedItems()):
            if self._list.count() <= 1:
                break
            self._list.takeItem(self._list.row(item))
        self._update_count()

    def _export_selected_as_pdf(self) -> None:
        specs = self.selected_page_specs()
        if not specs or not self.pdf_path.is_file():
            return
        stem = self.pdf_path.stem
        default_name = (
            f"{stem}_sayfa_{specs[0][0] + 1}.pdf"
            if len(specs) == 1
            else f"{stem}_{len(specs)}_sayfa.pdf"
        )
        default_path = str(self.pdf_path.parent / default_name)
        dest, _ = QFileDialog.getSaveFileName(self, "Seçili Sayfaları Kaydet", default_path, "PDF (*.pdf)")
        if not dest:
            return
        _export_pdf_pages(self.pdf_path, specs, Path(dest))

    def _confirm(self) -> None:
        self.result_page_specs = [
            tuple(self._list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self._list.count())
        ]
        if self.result_page_specs:
            self.accept()
