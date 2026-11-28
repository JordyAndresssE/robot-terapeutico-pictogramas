import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

from screens import routes
from widgets.pill_button import PillButton
from widgets.robot_eyes import RobotEyes

IDLE_EMOTIONS = ["happy", "surprised", "relaxed", "happy"]
BACKGROUND = "#FFF6EC"  # mismo color de fondo que el resto de la app


class MenuScreen(QWidget):
    """Pantalla de inicio: la cara del robot y los botones principales."""

    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.stacked_widget = stacked_widget
        self.controller = controller

        # Pantallas pequeñas (p. ej. la táctil de 800x480 de la Raspberry)
        # usan medidas más compactas.
        screen = QGuiApplication.primaryScreen()
        compact = screen is not None and screen.size().height() < 700
        start_h, start_font = (76, 26) if compact else (100, 32)
        round_h = 60 if compact else 76

        layout = QVBoxLayout(self)
        margin = 16 if compact else 32
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(0)

        # La cara del robot: solo los ojos, ocupando casi toda la pantalla.
        self.eyes = RobotEyes(background=BACKGROUND)

        start_btn = PillButton("INICIAR", "#2EC4A6", height=start_h, font_size=start_font)
        start_btn.setMaximumWidth(420 if compact else 520)
        start_btn.clicked.connect(self.on_start)

        # Ajustes y salir: botones redondos discretos, solo con ícono.
        settings_btn = PillButton("", "#9AA3C7", icon="gear.svg", height=round_h)
        settings_btn.setFixedWidth(round_h)
        settings_btn.clicked.connect(lambda: self.change_view(routes.SETTINGS))
        exit_btn = PillButton("", "#FF8FA3", icon="exit.svg", height=round_h)
        exit_btn.setFixedWidth(round_h)
        exit_btn.clicked.connect(QApplication.instance().quit)

        buttons = QHBoxLayout()
        buttons.addWidget(settings_btn, 0, Qt.AlignBottom)
        buttons.addStretch(1)
        buttons.addWidget(start_btn, 3)
        buttons.addStretch(1)
        buttons.addWidget(exit_btn, 0, Qt.AlignBottom)

        layout.addWidget(self.eyes, 1)
        layout.addLayout(buttons)

        # De vez en cuando el robot hace una expresión para verse vivo
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self._idle_expression)

    def showEvent(self, event):
        super().showEvent(event)
        self.eyes.set_emotion("neutral")
        self.eyes.flash_emotion("happy", 1.8)
        self.idle_timer.start(7000)

    def hideEvent(self, event):
        self.idle_timer.stop()
        super().hideEvent(event)

    def _idle_expression(self):
        self.eyes.flash_emotion(random.choice(IDLE_EMOTIONS), 1.8)

    def on_start(self):
        self.eyes.flash_emotion("happy", 1.0)
        # Sin perfil cargado, primero se pide en Ajustes.
        target = routes.FEELING if self.controller.has_profile() else routes.SETTINGS
        QTimer.singleShot(450, lambda: self.change_view(target))

    def change_view(self, index):
        self.stacked_widget.setCurrentIndex(index)
