from __future__ import annotations

# Unslop Graphite (dark) & Warm Porcelain (light) neutral ramps.
# Quiet chrome, off-white primary CTA on dark, hairline borders, one amber focal accent.
PALETTES = {
    "muta-blue": {
        "deep": "#090e18",
        "bg": "#090e18",
        "inspector": "#0d1422",
        "card": "#111a2c",
        "raised": "#19253d",
        "hover": "#223150",
        "hairline": "rgba(176, 206, 248, 0.12)",
        "hairline_strong": "rgba(176, 206, 248, 0.20)",
        "text": "#eef4fc",
        "secondary": "#c4d3e8",
        "muted": "#879ab8",
        "primary_bg": "#60a5e8",
        "primary_hover": "#7db8f0",
        "primary_text": "#051122",
        "accent": "#60a5e8",
        "accent_text": "#93c5fd",
        "accent_soft": "rgba(96, 165, 232, 0.18)",
        "accent_border": "rgba(96, 165, 232, 0.60)",
        "positive": "#60a5e8",
        "danger": "#f87171",
    },
    "dark": {
        "deep": "#0e131d",
        "bg": "#0b0f17",
        "inspector": "#0e131d",
        "card": "#121824",
        "raised": "#1a2233",
        "hover": "#232e44",
        "hairline": "rgba(196, 214, 240, 0.09)",
        "hairline_strong": "rgba(196, 214, 240, 0.16)",
        "text": "#eef2f8",
        "secondary": "#c7d1e0",
        "muted": "#8b98ae",
        "primary_bg": "#34eca0",
        "primary_hover": "#53f2b0",
        "primary_text": "#04150d",
        "accent": "#34eca0",
        "accent_text": "#6ee7b7",
        "accent_soft": "rgba(52, 236, 160, 0.14)",
        "accent_border": "rgba(52, 236, 160, 0.60)",
        "positive": "#34eca0",
        "danger": "#f87171",
    },
    "neon": {
        "deep": "#0d0f0b",
        "bg": "#0b0d09",
        "inspector": "#0f120c",
        "card": "#141810",
        "raised": "#1d2318",
        "hover": "#262e20",
        "hairline": "rgba(211, 245, 29, 0.12)",
        "hairline_strong": "rgba(211, 245, 29, 0.22)",
        "text": "#f3f7ec",
        "secondary": "#cfd9be",
        "muted": "#93a07e",
        "primary_bg": "#d3f51d",
        "primary_hover": "#e0f952",
        "primary_text": "#0d1202",
        "accent": "#d3f51d",
        "accent_text": "#e5fb6e",
        "accent_soft": "rgba(211, 245, 29, 0.16)",
        "accent_border": "rgba(211, 245, 29, 0.58)",
        "positive": "#d3f51d",
        "danger": "#f87171",
    },
    "winter": {
        "deep": "#071016",
        "bg": "#071016",
        "inspector": "#0b1720",
        "card": "#0f202c",
        "raised": "#162c3c",
        "hover": "#1f3b50",
        "hairline": "rgba(165, 236, 250, 0.12)",
        "hairline_strong": "rgba(165, 236, 250, 0.22)",
        "text": "#eef9fc",
        "secondary": "#c4e2ec",
        "muted": "#84a8b8",
        "primary_bg": "#5ce1f2",
        "primary_hover": "#88ecfa",
        "primary_text": "#04161c",
        "accent": "#5ce1f2",
        "accent_text": "#b6f5ff",
        "accent_soft": "rgba(92, 225, 242, 0.15)",
        "accent_border": "rgba(92, 225, 242, 0.46)",
        "positive": "#34d399",
        "danger": "#f87171",
    },
    "christmas": {
        "deep": "#08110d",
        "bg": "#08110d",
        "inspector": "#0c1913",
        "card": "#10221a",
        "raised": "#173025",
        "hover": "#204032",
        "hairline": "rgba(214, 236, 222, 0.11)",
        "hairline_strong": "rgba(214, 236, 222, 0.20)",
        "text": "#f2f7f4",
        "secondary": "#cadcd1",
        "muted": "#8aa696",
        "primary_bg": "#f45b69",
        "primary_hover": "#ff7783",
        "primary_text": "#1b0508",
        "accent": "#f45b69",
        "accent_text": "#f6c46a",
        "accent_soft": "rgba(244, 91, 105, 0.16)",
        "accent_border": "rgba(244, 91, 105, 0.48)",
        "positive": "#4ade80",
        "danger": "#fb7185",
    },
    "newyear": {
        "deep": "#0a0913",
        "bg": "#0a0913",
        "inspector": "#100e1d",
        "card": "#151326",
        "raised": "#1e1b36",
        "hover": "#292548",
        "hairline": "rgba(242, 201, 107, 0.13)",
        "hairline_strong": "rgba(242, 201, 107, 0.24)",
        "text": "#f7f4fc",
        "secondary": "#dad3ea",
        "muted": "#9a92b2",
        "primary_bg": "#f2c96b",
        "primary_hover": "#f8da8b",
        "primary_text": "#181103",
        "accent": "#f2c96b",
        "accent_text": "#fdeab8",
        "accent_soft": "rgba(242, 201, 107, 0.16)",
        "accent_border": "rgba(242, 201, 107, 0.48)",
        "positive": "#34d399",
        "danger": "#f87171",
    },
    "light": {
        "deep": "#f1f0ec",
        "bg": "#f7f6f2",
        "inspector": "#f3f2ee",
        "card": "#ffffff",
        "raised": "#ebe9e3",
        "hover": "#e2dfd7",
        "hairline": "rgba(23, 23, 23, 0.09)",
        "hairline_strong": "rgba(23, 23, 23, 0.16)",
        "text": "#171717",
        "secondary": "#525252",
        "muted": "#737373",
        "primary_bg": "#047857",
        "primary_hover": "#059669",
        "primary_text": "#ffffff",
        "accent": "#047857",
        "accent_text": "#047857",
        "accent_soft": "rgba(4, 120, 87, 0.12)",
        "accent_border": "rgba(4, 120, 87, 0.55)",
        "positive": "#16a34a",
        "danger": "#dc2626",
    },
}


def get_palette(theme: str = "muta-blue") -> dict[str, str]:
    key = (theme or "muta-blue").strip().lower()
    if key == "summit":
        return PALETTES["muta-blue"]
    return PALETTES.get(key, PALETTES["muta-blue"])


def build_dialog_stylesheet(theme: str = "muta-blue") -> str:
    p = get_palette(theme)
    return f"""
    QDialog, QWidget#ThemedRoot {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
        font-size: 12.5px;
    }}
    QWidget#TitleBar, QWidget#TopBar {{
        background-color: {p['inspector']};
        border-bottom: 1px solid {p['hairline']};
    }}
    QWidget#SidePanel {{
        background-color: {p['card']};
        border-left: 1px solid {p['hairline']};
    }}
    QWidget#StatCard {{
        background-color: {p['card']};
        border: 1px solid {p['hairline']};
        border-radius: 10px;
    }}
    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QLabel {{
        color: {p['text']};
        background: transparent;
    }}
    QLabel#Muted {{
        color: {p['muted']};
        font-size: 11.5px;
    }}
    QLabel#Section {{
        color: {p['muted']};
        font-size: 11px;
        font-weight: 700;
        margin-top: 6px;
    }}
    QLabel#StatLabel {{
        color: {p['muted']};
        font-size: 11px;
    }}
    QLabel#StatValue {{
        color: {p['text']};
        font-family: "Cascadia Code", Consolas, monospace;
        font-size: 13.5px;
        font-weight: 600;
    }}
    QLabel#StatValueAccent {{
        color: {p['accent']};
        font-family: "Cascadia Code", Consolas, monospace;
        font-size: 13.5px;
        font-weight: 600;
    }}
    QLabel#ZoomBadge {{
        color: {p['accent']};
        background-color: {p['accent_soft']};
        border: 1px solid {p['accent_border']};
        border-radius: 7px;
        padding: 4px 8px;
        font-family: "Cascadia Code", Consolas, monospace;
        font-size: 12px;
        font-weight: 700;
    }}
    QPushButton {{
        background-color: {p['raised']};
        color: {p['text']};
        border: 1px solid {p['hairline_strong']};
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {p['hover']};
    }}
    QPushButton:checked {{
        background-color: {p['accent_soft']};
        border-color: {p['accent_border']};
        color: {p['accent_text']};
    }}
    QPushButton#TabBtn {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 5px 10px;
        color: {p['muted']};
    }}
    QPushButton#TabBtn:hover {{
        color: {p['text']};
        background-color: {p['raised']};
    }}
    QPushButton#TabBtn:checked {{
        background-color: {p['accent_soft']};
        border-color: {p['accent_border']};
        color: {p['accent_text']};
    }}
    QPushButton#WinClose {{
        background-color: transparent;
        color: {p['muted']};
        border: none;
        border-radius: 8px;
        font-size: 15px;
        padding: 0;
    }}
    QPushButton#WinClose:hover {{
        background-color: rgba(248, 113, 113, 0.18);
        color: {p['danger']};
    }}
    QPushButton#Primary {{
        background-color: {p['primary_bg']};
        color: {p['primary_text']};
        border-color: {p['primary_bg']};
        padding: 7px 14px;
        font-weight: 700;
    }}
    QPushButton#Primary:hover {{
        background-color: {p['primary_hover']};
    }}
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
        background-color: {p['inspector']};
        color: {p['text']};
        border: 1px solid {p['hairline_strong']};
        border-radius: 8px;
        padding: 5px 9px;
        font-size: 12px;
    }}
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border-color: {p['accent']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['card']};
        color: {p['text']};
        selection-background-color: {p['accent_soft']};
        selection-color: {p['accent_text']};
        border: 1px solid {p['hairline_strong']};
    }}
    QListWidget {{
        background-color: {p['card']};
        border: 1px solid {p['hairline']};
        border-radius: 12px;
        padding: 8px;
        outline: none;
        color: {p['text']};
    }}
    QListWidget::item {{
        background-color: {p['raised']};
        border: 1px solid {p['hairline']};
        border-radius: 9px;
        padding: 6px;
        color: {p['text']};
    }}
    QListWidget::item:hover {{
        background-color: {p['hover']};
        border: 1px solid {p['hairline_strong']};
    }}
    QListWidget::item:selected {{
        background-color: {p['accent_soft']};
        border: 1.5px solid {p['accent_border']};
        color: {p['text']};
    }}
    QMenu {{
        background-color: {p['card']};
        color: {p['text']};
        border: 1px solid {p['hairline_strong']};
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 5px 14px;
        border-radius: 5px;
        font-size: 12px;
    }}
    QMenu::item:selected {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {p['raised']};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p['accent']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        width: 12px;
        height: 12px;
        margin: -4px 0;
        border-radius: 6px;
        background: {p['text']};
        border: 1px solid {p['accent']};
    }}
    QCheckBox {{
        color: {p['secondary']};
        font-size: 12px;
        spacing: 7px;
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1px solid {p['hairline_strong']};
        background-color: {p['inspector']};
    }}
    QCheckBox::indicator:hover {{
        border-color: {p['accent']};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p['accent']};
        border-color: {p['accent']};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 1px;
    }}
    QScrollBar::handle:vertical {{
        background: {p['hover']};
        min-height: 28px;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p['accent_border']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 1px 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p['hover']};
        min-width: 28px;
        border-radius: 4px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p['accent_border']};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        width: 0px;
    }}
    """


def build_stylesheet(theme: str = "muta-blue") -> str:
    p = get_palette(theme)
    return f"""
    QMainWindow, QDialog, QWidget {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif;
        font-size: 13px;
    }}
    QLabel, QCheckBox, QRadioButton {{
        background-color: transparent;
    }}
    QFrame#TitleBar {{
        background-color: {p['deep']};
        border-bottom: 1px solid {p['hairline']};
    }}
    QFrame#NavRail {{
        background-color: {p['deep']};
        border-right: 1px solid {p['hairline']};
    }}
    QFrame#Inspector {{
        background-color: {p['inspector']};
        border-left: 1px solid {p['hairline']};
    }}
    QFrame#Card {{
        background-color: {p['card']};
        border: 1px solid {p['hairline']};
        border-radius: 12px;
    }}
    QFrame#DropZone {{
        background-color: {p['card']};
        border: 1px dashed {p['hairline_strong']};
        border-radius: 12px;
    }}
    QFrame#DropZone[dragActive="true"] {{
        border: 1px dashed {p['accent']};
        background-color: {p['raised']};
    }}
    QFrame#FileRow {{
        background-color: transparent;
        border-bottom: 1px solid {p['hairline']};
        border-radius: 0px;
    }}
    QFrame#FileRow[selected="true"] {{
        background-color: {p['raised']};
    }}
    QLabel#Title {{
        font-size: 19px;
        font-weight: 500;
        color: {p['text']};
    }}
    QLabel#SectionTitle {{
        font-size: 12px;
        font-weight: 500;
        color: {p['muted']};
    }}
    QLabel#Muted {{
        color: {p['muted']};
        font-size: 12px;
    }}
    QLabel#Secondary {{
        color: {p['secondary']};
        font-size: 13px;
    }}
    QLabel#Keycap {{
        background-color: {p['raised']};
        color: {p['secondary']};
        border: 1px solid {p['hairline_strong']};
        border-bottom: 2px solid {p['hairline_strong']};
        border-radius: 5px;
        padding: 2px 7px;
        font-family: 'Cascadia Code', Consolas, monospace;
        font-size: 11px;
    }}
    QLabel#ExtBadge {{
        background-color: {p['raised']};
        color: {p['text']};
        border: 1px solid {p['hairline']};
        border-radius: 7px;
        font-family: 'Cascadia Code', Consolas, monospace;
        font-size: 10px;
        font-weight: 600;
    }}
    QLabel#StatusDot {{
        background-color: {p['positive']};
        border-radius: 4px;
    }}
    QPushButton {{
        background-color: {p['raised']};
        color: {p['text']};
        border: 1px solid {p['hairline']};
        border-radius: 8px;
        padding: 7px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        border-color: {p['hairline_strong']};
        background-color: {p['card']};
    }}
    QPushButton#Primary {{
        background-color: {p['primary_bg']};
        color: {p['primary_text']};
        border: 1px solid {p['primary_bg']};
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{
        background-color: {p['primary_hover']};
    }}
    QPushButton#WinCtrl {{
        background-color: transparent;
        border: none;
        border-radius: 6px;
        padding: 4px;
    }}
    QPushButton#WinCtrl:hover {{
        background-color: {p['raised']};
    }}
    QPushButton#WinClose {{
        background-color: transparent;
        border: none;
        border-radius: 6px;
        padding: 4px;
    }}
    QPushButton#WinClose:hover {{
        background-color: {p['danger']};
    }}
    QPushButton#NavBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 7px 10px;
        text-align: left;
        color: {p['secondary']};
        font-weight: 500;
    }}
    QPushButton#NavBtn:hover {{
        background-color: {p['card']};
        color: {p['text']};
    }}
    QPushButton#NavBtn[active="true"] {{
        background-color: {p['raised']};
        border: 1px solid {p['hairline']};
        color: {p['text']};
    }}
    QPushButton#FmtBtn {{
        background-color: {p['card']};
        color: {p['text']};
        border: 1px solid {p['hairline']};
        border-radius: 8px;
        padding: 6px 8px;
        font-family: 'Cascadia Code', Consolas, monospace;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#FmtBtn:hover {{
        border-color: {p['accent']};
        background-color: {p['raised']};
    }}
    QPushButton#ToolBtn {{
        background-color: {p['card']};
        color: {p['text']};
        border: 1px solid {p['hairline']};
        border-radius: 8px;
        padding: 7px 10px;
        text-align: left;
        font-weight: 400;
    }}
    QPushButton#ToolBtn:hover {{
        background-color: {p['raised']};
        border-color: {p['hairline_strong']};
    }}
    QPushButton#MiniPill {{
        background-color: {p['bg']};
        color: {p['secondary']};
        border: 1px solid {p['hairline']};
        border-radius: 6px;
        padding: 3px 9px;
        font-family: 'Cascadia Code', Consolas, monospace;
        font-size: 11px;
    }}
    QPushButton#MiniPill:hover {{
        border-color: {p['accent']};
        color: {p['text']};
    }}
    QListWidget {{
        background-color: {p['card']};
        border: 1px solid {p['hairline']};
        border-radius: 12px;
        padding: 6px;
        outline: none;
    }}
    QListWidget::item {{
        padding: 8px 10px;
        border-radius: 8px;
    }}
    QListWidget::item:selected {{
        background-color: {p['raised']};
        color: {p['text']};
    }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{
        background-color: {p['bg']};
        color: {p['text']};
        border: 1px solid {p['hairline']};
        border-radius: 8px;
        padding: 7px 10px;
    }}
    QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
        border-color: {p['accent']};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QProgressBar {{
        background-color: {p['raised']};
        border: none;
        border-radius: 4px;
        height: 6px;
    }}
    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 4px;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    """


def make_frameless_titlebar(
    window,
    title: str,
    theme: str = "muta-blue",
    show_minmax: bool = False,
):
    """Creates a clean Muta-branded frameless title bar with drag, optional min/max, and close."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

    pal = get_palette(theme)

    class _Bar(QWidget):
        def __init__(self) -> None:
            super().__init__(window)
            self.setObjectName("TitleBar")
            self.setFixedHeight(40)
            self._drag_offset: QPoint | None = None
            lay = QHBoxLayout(self)
            lay.setContentsMargins(14, 0, 8, 0)
            lay.setSpacing(6)

            dot = QLabel("●")
            dot.setStyleSheet(f"color: {pal['accent']}; font-size: 11px;")
            lay.addWidget(dot)

            lbl = QLabel(title)
            lbl.setStyleSheet(f"font-size: 12.5px; font-weight: 600; color: {pal['text']};")
            lay.addWidget(lbl, 1)

            if show_minmax:
                b_min = QPushButton("—")
                b_min.setFixedSize(28, 28)
                b_min.setObjectName("WinClose")
                b_min.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {pal['muted']}; border: none; border-radius: 6px; font-size: 13px; padding: 0; }}"
                    f"QPushButton:hover {{ background: {pal['raised']}; color: {pal['text']}; }}"
                )
                b_min.clicked.connect(window.showMinimized)
                lay.addWidget(b_min)

                b_max = QPushButton("□")
                b_max.setFixedSize(28, 28)
                b_max.setObjectName("WinClose")
                b_max.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {pal['muted']}; border: none; border-radius: 6px; font-size: 13px; padding: 0; }}"
                    f"QPushButton:hover {{ background: {pal['raised']}; color: {pal['text']}; }}"
                )
                b_max.clicked.connect(
                    lambda: window.showNormal() if window.isMaximized() else window.showMaximized()
                )
                lay.addWidget(b_max)

            b_cls = QPushButton("×")
            b_cls.setFixedSize(28, 28)
            b_cls.setObjectName("WinClose")
            b_cls.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {pal['muted']}; border: none; border-radius: 6px; font-size: 15px; padding: 0; }}"
                f"QPushButton:hover {{ background: rgba(248,113,113,0.22); color: {pal['danger']}; }}"
            )
            b_cls.clicked.connect(window.reject if hasattr(window, "reject") else window.close)
            lay.addWidget(b_cls)

        def mousePressEvent(self, event) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - window.frameGeometry().topLeft()
                event.accept()

        def mouseMoveEvent(self, event) -> None:
            if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                if window.isMaximized():
                    return
                window.move(event.globalPosition().toPoint() - self._drag_offset)
                event.accept()

        def mouseReleaseEvent(self, _event) -> None:
            self._drag_offset = None

        def mouseDoubleClickEvent(self, _event) -> None:
            if show_minmax:
                if window.isMaximized():
                    window.showNormal()
                else:
                    window.showMaximized()

    return _Bar()

