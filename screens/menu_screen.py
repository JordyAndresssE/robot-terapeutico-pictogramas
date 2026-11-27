import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from widgets.pill_button import PillButton
from widgets.robot_eyes import RobotEyes

IDLE_EMOTIONS = ["happy", "surprised", "relaxed", "happy"]


class MenuScreen(QWidget):
    """Pantalla de inicio: la cara del robot y los botones principales."""

    def __init__(self, stacked_widget):
        super().__init__()
        self.stacked_widget = stacked_widget

        # Pantallas pequeñas (p. ej. la táctil de 800x480 de la Raspberry)
        # usan medidas más compactas para que la cara no se corte.
        screen = QGuiApplication.primaryScreen()
        compact = screen is not None and screen.size().height() < 700
        title_px, hint_px = (40, 16) if compact else (56, 20)
        start_h, start_font = (78, 26) if compact else (104, 32)
        btn_h, btn_font = (66, 21) if compact else (88, 26)
        card_m = 12 if compact else 24

        layout = QVBoxLayout(self)
        if compact:
            layout.setContentsMargins(24, 8, 24, 14)
            layout.setSpacing(8)
        else:
            layout.setContentsMargins(48, 28, 48, 32)
            layout.setSpacing(18)

        title = QLabel("¡Hola! Soy <span style='color:#FF7A59'>Robot</span>"
                       "<span style='color:#4C8DFF'>UPS</span>")
        title.setTextFormat(Qt.RichText)
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size: {title_px}px; font-weight: 900; color: #2D3561;")

        # Tarjeta blanca que hace de "pantalla" de la cara del robot
        face = QFrame()
        face.setObjectName("faceCard")
        face.setStyleSheet("""
            #faceCard {
                background-color: #FFFFFF;
                border: 4px solid #FFE0C7;
                border-radius: 40px;
            }
        """)
        face_layout = QVBoxLayout(face)
        face_layout.setContentsMargins(card_m + 6, card_m, card_m + 6, card_m)
        self.eyes = RobotEyes(background="#FFFFFF")
        face_layout.addWidget(self.eyes)

        hint = QLabel("Toca mis ojos para saludarme")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(f"font-size: {hint_px}px; color: #8A8FB0; font-weight: 600;")

        start_btn = PillButton("INICIAR", "#2EC4A6", icon="game.svg", height=start_h, font_size=start_font)
        start_btn.clicked.connect(self.on_start)
        settings_btn = PillButton("AJUSTES", "#4C8DFF", icon="gear.svg", height=btn_h, font_size=btn_font)
        settings_btn.clicked.connect(lambda: self.change_view(0))
        exit_btn = PillButton("SALIR", "#FF6B8B", icon="exit.svg", height=btn_h, font_size=btn_font)
        exit_btn.clicked.connect(QApplication.instance().quit)

        buttons = QHBoxLayout()
        buttons.setSpacing(22)
        buttons.addWidget(settings_btn, 2)
        buttons.addWidget(start_btn, 3, Qt.AlignVCenter)
        buttons.addWidget(exit_btn, 2)

        layout.addWidget(title)
        layout.addWidget(face, 1)
        layout.addWidget(hint)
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
        QTimer.singleShot(450, lambda: self.change_view(2))

    def change_view(self, index):
        self.stacked_widget.setCurrentIndex(index)
