"""Teclado táctil simple para escribir nombres en la pantalla de la Raspberry."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

ROWS = [
    "QWERTYUIOP",
    "ASDFGHJKLÑ",
    "ZXCVBNM",
    "ÁÉÍÓÚ",
]

KEY_STYLE = """
    QPushButton {{
        background-color: {bg};
        color: {fg};
        border: none;
        border-bottom: 4px solid {shadow};
        border-radius: 10px;
        font-size: {size}px;
        font-weight: 800;
    }}
    QPushButton:pressed {{
        background-color: {shadow};
        border-bottom: 1px solid {shadow};
    }}
"""


class OnScreenKeyboard(QWidget):
    """Escribe en el QLineEdit indicado. Pone mayúscula al inicio de cada palabra."""

    done = Signal()

    def __init__(self, key_height: int = 50):
        super().__init__()
        self.target: QLineEdit | None = None
        self.key_height = key_height

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        for i, letters in enumerate(ROWS):
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addStretch(1)
            for letter in letters:
                row.addWidget(self._key(letter, lambda _=False, c=letter: self._type(c)))
            if i == 2:
                row.addWidget(self._key("⌫", lambda: self._backspace(), width=110,
                                        bg="#FFD9DF", fg="#C0354F", shadow="#F3B6C3"))
            if i == 3:
                row.addWidget(self._key("espacio", lambda: self._type(" "), width=220, size=18))
                row.addWidget(self._key("Listo", lambda: self.done.emit(), width=140, size=20,
                                        bg="#2EC4A6", fg="#FFFFFF", shadow="#23A088"))
            row.addStretch(1)
            layout.addLayout(row)

    def _key(self, text, slot, width=None, size=22, bg="#FFFFFF", fg="#2D3561", shadow="#C9CEE3"):
        btn = QPushButton(text)
        btn.setFocusPolicy(Qt.NoFocus)  # no le quita el foco al campo de texto
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(self.key_height)
        btn.setFixedWidth(width or int(self.key_height * 1.25))
        btn.setStyleSheet(KEY_STYLE.format(bg=bg, fg=fg, shadow=shadow, size=size))
        btn.clicked.connect(slot)
        return btn

    def _type(self, char):
        if self.target is None:
            return
        text = self.target.text()
        pos = self.target.cursorPosition()
        if char == " ":
            if pos == 0 or text[pos - 1:pos] == " ":
                return  # sin espacios al inicio ni dobles
        else:
            starts_word = pos == 0 or text[pos - 1:pos] == " "
            char = char.upper() if starts_word else char.lower()
        self.target.insert(char)

    def _backspace(self):
        if self.target is not None:
            self.target.backspace()
