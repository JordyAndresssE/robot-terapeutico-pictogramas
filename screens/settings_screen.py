"""Ajustes: el terapeuta carga aquí el perfil del niño una sola vez."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from controllers.main_controller import CONDITIONS, GENDERS, LEVELS
from screens import routes
from widgets.choice_group import ChoiceGroup
from widgets.custom_line_edit import CustomLineEdit
from widgets.pill_button import PillButton

MIN_AGE, MAX_AGE = 3, 18
LABEL_STYLE = "font-size: 18px; font-weight: 800; color: #2D3561;"


class SettingScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.stacked_widget = stacked_widget
        self.controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 14, 24, 14)
        layout.setSpacing(10)

        # --- encabezado: título + guardar
        header = QHBoxLayout()
        title = QLabel("Perfil del niño")
        title.setStyleSheet("font-size: 28px; font-weight: 900; color: #2D3561;")
        back_btn = PillButton("Cancelar", "#9AA3C7", height=52, font_size=18)
        back_btn.setFixedWidth(150)
        back_btn.clicked.connect(self.cancel)
        save_btn = PillButton("Guardar", "#2EC4A6", height=52, font_size=20)
        save_btn.setFixedWidth(170)
        save_btn.clicked.connect(self.save)
        header.addWidget(title, 1)
        header.addWidget(back_btn)
        header.addSpacing(10)
        header.addWidget(save_btn)

        # --- formulario
        form = QGridLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        form.setColumnStretch(1, 1)

        self.name = CustomLineEdit(placeholder_text="Nombre del niño")
        self.name.setMinimumHeight(48)
        self.name.setStyleSheet(self.name.styleSheet() + "QLineEdit { font-size: 20px; }")

        self.age = 8
        self.age_label = QLabel()
        self.age_label.setAlignment(Qt.AlignCenter)
        self.age_label.setMinimumWidth(110)
        self.age_label.setStyleSheet("font-size: 22px; font-weight: 900; color: #2D3561;")
        minus = self._round_button("−")
        minus.clicked.connect(lambda: self.set_age(self.age - 1))
        plus = self._round_button("+")
        plus.clicked.connect(lambda: self.set_age(self.age + 1))
        age_row = QHBoxLayout()
        age_row.setSpacing(8)
        age_row.addWidget(minus)
        age_row.addWidget(self.age_label)
        age_row.addWidget(plus)
        age_row.addStretch(1)

        self.gender = ChoiceGroup(GENDERS, color="#FF7A59")
        self.condition = ChoiceGroup(CONDITIONS, color="#4C8DFF")
        self.level = ChoiceGroup(LEVELS, color="#2EC4A6")

        rows = [
            ("Nombre", self.name),
            ("Edad", age_row),
            ("Es", self.gender),
            ("Condición", self.condition),
            ("Lenguaje", self.level),
        ]
        for row, (text, widget) in enumerate(rows):
            label = QLabel(text)
            label.setStyleSheet(LABEL_STYLE)
            form.addWidget(label, row, 0, Qt.AlignVCenter)
            if isinstance(widget, QHBoxLayout):
                form.addLayout(widget, row, 1)
            else:
                form.addWidget(widget, row, 1)

        self.error = QLabel("")
        self.error.setStyleSheet("font-size: 16px; font-weight: 700; color: #E5484D;")

        layout.addLayout(header)
        layout.addSpacing(4)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addStretch(1)

    def _round_button(self, text):
        btn = QPushButton(text)
        btn.setFixedSize(52, 52)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF; color: #2D3561;
                border: 3px solid #C9CEE3; border-radius: 26px;
                font-size: 26px; font-weight: 900;
            }
            QPushButton:pressed { background-color: #E8EBF5; }
        """)
        return btn

    def set_age(self, age):
        self.age = max(MIN_AGE, min(MAX_AGE, age))
        self.age_label.setText(f"{self.age} años")

    # Cada vez que se abre, muestra el perfil guardado.
    def showEvent(self, event):
        super().showEvent(event)
        profile = self.controller.get_profile()
        self.name.setText(profile["name"])
        self.name.set_error(False)
        self.error.setText("")
        self.set_age(int(profile["age"]))
        self.gender.set_value(profile["gender"])
        self.condition.set_value(profile["condition"])
        self.level.set_value(profile["level"])

    def save(self):
        name = self.name.text().strip()
        if not name:
            self.name.set_error(True)
            self.error.setText("Escribe el nombre del niño para continuar.")
            return
        self.controller.save_profile({
            "name": name,
            "age": self.age,
            "gender": self.gender.value(),
            "condition": self.condition.value(),
            "level": self.level.value(),
        })
        self.stacked_widget.setCurrentIndex(routes.MENU)

    def cancel(self):
        self.stacked_widget.setCurrentIndex(routes.MENU)
