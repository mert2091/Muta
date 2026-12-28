from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, QUrl, Signal
from PySide6.QtGui import QDrag, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


from muta.ui.theme import build_dialog_stylesheet, get_palette, make_frameless_titlebar


class _DraggableShelfList(QListWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDragEnabled(True)

    def startDrag(self, supportedActions) -> None:
        items = self.selectedItems()
        if not items:
            return
        urls = [QUrl.fromLocalFile(i.data(Qt.ItemDataRole.UserRole)) for i in items]
        mime = QMimeData()
        mime.setUrls(urls)
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class FloatShelf(QWidget):
    """Her zaman üstte kalan, farklı klasörlerden dosya biriktirme rafı."""

    open_wheel_requested = Signal(list)

    def __init__(self, parent: QWidget | None = None, theme: str = "muta-blue") -> None:
        super().__init__(parent)
        self.setWindowTitle("Muta — Dosya Rafı")
        self.resize(290, 340)
        self.setAcceptDrops(True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setObjectName("ThemedRoot")
        self.apply_theme(theme)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(make_frameless_titlebar(self, "Muta — Dosya Rafı", theme=theme))

        layout = QVBoxLayout()
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        outer.addLayout(layout, 1)

        hdr = QHBoxLayout()
        title = QLabel("Dosya Rafı")
        title.setStyleSheet("font-weight: 700; font-size: 13px;")
        self._count_lbl = QLabel("0 dosya")
        self._count_lbl.setObjectName("Muted")
        hdr.addWidget(title)
        hdr.addStretch()
        hdr.addWidget(self._count_lbl)
        layout.addLayout(hdr)

        hint = QLabel("Farklı klasörlerden dosyaları buraya bırakıp tek seferde işleyin.")
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        layout.addWidget(hint)

        self._list = _DraggableShelfList(self)
        layout.addWidget(self._list, 1)

        btns = QHBoxLayout()
        wheel_btn = QPushButton("Çarkı Aç")
        wheel_btn.setObjectName("Primary")
        wheel_btn.clicked.connect(self._emit_wheel)
        clear_btn = QPushButton("Temizle")
        clear_btn.clicked.connect(self._clear)
        btns.addWidget(wheel_btn)
        btns.addWidget(clear_btn)
        layout.addLayout(btns)

    def apply_theme(self, theme: str = "muta-blue") -> None:
        self.setStyleSheet(build_dialog_stylesheet(theme))

    def _clear(self) -> None:
        self._list.clear()
        self._count_lbl.setText("0 dosya")

    def add_files(self, files: list[Path]) -> None:
        existing = {
            self._list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self._list.count())
        }
        for p in files:
            key = str(p)
            if key not in existing:
                item = QListWidgetItem(p.name)
                item.setToolTip(key)
                item.setData(Qt.ItemDataRole.UserRole, key)
                self._list.addItem(item)
        self._count_lbl.setText(f"{self._list.count()} dosya")
        self.show()
        self.raise_()

    def _emit_wheel(self) -> None:
        paths = [
            Path(self._list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self._list.count())
        ]
        if paths:
            self.open_wheel_requested.emit(paths)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        files = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if files:
            self.add_files(files)
            event.acceptProposedAction()
