from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget


class ChoiceGroup(QWidget):
    """Fila de botones tipo 'chip' donde se elige una sola opción."""

    changed = Signal(str)

    def __init__(self, options: dict, color: str = "#4C8DFF", height: int = 48, font_size: int = 18):
        super().__init__()
        self._buttons = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        for key, label in options.items():
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(height)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: #FFFFFF;
                    color: {color};
                    border: 3px solid {color};
                    border-radius: {height // 2}px;
                    padding: 0 18px;
                    font-size: {font_size}px;
                    font-weight: 800;
                }}
                QPushButton:checked {{
                    background-color: {color};
                    color: white;
                }}
            """)
            btn.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            layout.addWidget(btn)
        layout.addStretch(1)

    def value(self) -> str:
        for key, btn in self._buttons.items():
            if btn.isChecked():
                return key
        return ""

    def set_value(self, key: str):
        if key in self._buttons:
            self._buttons[key].setChecked(True)
