import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton, QSizePolicy

ICONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "icons")


def tinted_svg(name: str, color: str, size: int = 44) -> QPixmap:
    """Renderiza un SVG de icons/ pintado de un solo color."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(os.path.join(ICONS_DIR, name)).render(painter)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), QColor(color))
    painter.end()
    return pixmap


def _shade(hex_color: str, factor: float) -> str:
    c = QColor(hex_color)
    return QColor(int(c.red() * factor), int(c.green() * factor), int(c.blue() * factor)).name()


class PillButton(QPushButton):
    """Botón grande y redondeado, pensado para pantalla táctil."""

    def __init__(self, text: str, color: str, icon: str | None = None,
                 height: int = 88, font_size: int = 26):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if icon:
            self.setIcon(QIcon(tinted_svg(icon, "#FFFFFF")))
            self.setIconSize(QSize(int(height * 0.42), int(height * 0.42)))
        dark = _shade(color, 0.78)
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: {color};
                color: white;
                border: none;
                border-bottom: 6px solid {dark};
                border-radius: {height // 2}px;
                padding: 0 {"28px" if text else "0"};
                font-size: {font_size}px;
                font-weight: 800;
                letter-spacing: 1px;
            }}
            QPushButton:pressed {{
                background-color: {dark};
                border-bottom: 2px solid {dark};
                padding-top: 4px;
            }}
        """)
