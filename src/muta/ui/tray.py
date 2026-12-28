from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget


def _icon_file_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS) / "assets"  # type: ignore[attr-defined]
    else:
        base = Path(__file__).resolve().parents[3] / "assets"
    return base / "muta.ico"


def make_app_icon() -> QIcon:
    """Muta D2 İkili Ejderha Çarkı simgesi."""
    ico = _icon_file_path()
    if ico.is_file():
        loaded = QIcon(str(ico))
        if not loaded.isNull():
            return loaded
    pix = QPixmap(64, 64)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor(9, 14, 24))
    p.setPen(QPen(QColor(96, 165, 232, 160), 2.5))
    p.drawRoundedRect(4, 4, 56, 56, 15, 15)
    p.setBrush(QColor(96, 165, 232))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(32, 32), 14, 14)
    p.setBrush(QColor(9, 14, 24))
    p.drawEllipse(QPointF(32, 32), 7, 7)
    p.end()
    return QIcon(pix)


class TrayManager:
    def __init__(
        self,
        parent: QWidget,
        on_show,
        on_shelf,
        on_settings,
        on_toggle_wheel,
        on_quit,
    ) -> None:
        self.tray = QSystemTrayIcon(make_app_icon(), parent)
        self.tray.setToolTip("Muta — Sürükle & Çark Dosya Aracı")

        menu = QMenu(parent)
        act_show = QAction("Muta'yı Göster", menu)
        act_show.triggered.connect(on_show)
        act_shelf = QAction("Dosya Rafını Aç", menu)
        act_shelf.triggered.connect(on_shelf)
        act_settings = QAction("Ayarlar", menu)
        act_settings.triggered.connect(on_settings)
        self.act_wheel = QAction("Masaüstü Çarkı Aktif", menu)
        self.act_wheel.setCheckable(True)
        self.act_wheel.setChecked(True)
        self.act_wheel.triggered.connect(on_toggle_wheel)
        act_quit = QAction("Çıkış", menu)
        act_quit.triggered.connect(on_quit)

        menu.addAction(act_show)
        menu.addAction(act_shelf)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(self.act_wheel)
        menu.addSeparator()
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: on_show()
            if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger)
            else None
        )

    def show(self) -> None:
        self.tray.show()

    def hide(self) -> None:
        self.tray.hide()

    def notify(self, title: str, message: str) -> None:
        if self.tray.isVisible():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 3000)
