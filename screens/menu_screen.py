import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from widgets.pill_button import PillButton
from widgets.robot_eyes import RobotEyes

IDLE_EMOTIONS = ["happy", "surprised", "relaxed", "happy"]


class MenuScreen(QWidget):
    """Pantalla de inicio: la cara del robot y los botones principales."""

    def __init__(self, stacked_widget):
        super().__init__()
        self.stacked_widget = stacked_widget

        layout = QVBoxLayout(self)
        layout.setContentsMargins(48, 28, 48, 32)
        layout.setSpacing(18)

        title = QLabel("¡Hola! Soy <span style='color:#FF7A59'>Robot</span>"
                       "<span style='color:#4C8DFF'>UPS</span>")
        title.setTextFormat(Qt.RichText)
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 56px; font-weight: 900; color: #2D3561;")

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
        face_layout.setContentsMargins(28, 22, 28, 22)
        self.eyes = RobotEyes(background="#FFFFFF")
        face_layout.addWidget(self.eyes)

        hint = QLabel("Toca mis ojos para saludarme")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("font-size: 20px; color: #8A8FB0; font-weight: 600;")

        start_btn = PillButton("INICIAR", "#2EC4A6", icon="game.svg", height=104, font_size=32)
        start_btn.clicked.connect(self.on_start)
        settings_btn = PillButton("AJUSTES", "#4C8DFF", icon="gear.svg")
        settings_btn.clicked.connect(lambda: self.change_view(0))
        exit_btn = PillButton("SALIR", "#FF6B8B", icon="exit.svg")
        exit_btn.clicked.connect(QApplication.instance().quit)

        buttons = QHBoxLayout()
        buttons.setSpacing(22)
        buttons.addWidget(settings_btn, 2)
        buttons.addWidget(start_btn, 3, Qt.AlignVCenter)
        buttons.addWidget(exit_btn, 2)

        layout.addWidget(title)
        layout.addWidget(face, 1)
        layout.addWidget(hint)
        layout.addSpacing(6)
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
