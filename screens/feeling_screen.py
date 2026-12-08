"""¿Cómo te sientes hoy? Única pregunta al niño; los ojos imitan su emoción."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from screens import routes
from widgets.emotion_button import EmotionButton
from widgets.robot_eyes import RobotEyes

EMOTIONS = [
    ("happy", "Contento"),
    ("angry", "Enojado"),
    ("sad", "Triste"),
    ("bored", "Aburrido"),
    ("relaxed", "Relajado"),
]
BACKGROUND = "#FFF6EC"


class FeelingScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.controller = controller
        self.stacked_widget = stacked_widget
        self._choosing = False

        screen = QGuiApplication.primaryScreen()
        compact = screen is not None and screen.size().height() < 700
        icon = 96 if compact else 150

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 14)
        layout.setSpacing(6)

        self.eyes = RobotEyes(background=BACKGROUND)
        self.eyes.setMinimumHeight(110)

        self.title = QLabel()
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet(
            f"font-size: {30 if compact else 44}px; font-weight: 900; color: #2D3561;")

        buttons = QHBoxLayout()
        buttons.setSpacing(4)
        buttons.addStretch(1)
        for key, text in EMOTIONS:
            btn = EmotionButton(text=text, name=key)
            btn.setIconSize(QSize(icon, icon))
            btn.setMinimumSize(icon + 20, icon + 44)
            btn.clicked.connect(lambda _=False, k=key: self.select_feeling(k))
            buttons.addWidget(btn)
        buttons.addStretch(1)

        layout.addWidget(self.eyes, 1)
        layout.addWidget(self.title)
        layout.addLayout(buttons)

    def showEvent(self, event):
        super().showEvent(event)
        self._choosing = False
        name = self.controller.get_name()
        self.title.setText(f"{name}, ¿cómo te sientes hoy?" if name else "¿Cómo te sientes hoy?")
        self.eyes.set_emotion("neutral")

    def select_feeling(self, emotion):
        if self._choosing:
            return
        self._choosing = True
        # El robot imita la emoción elegida antes de pasar a la cámara.
        self.eyes.set_emotion(emotion)
        self.controller.set_emotion(emotion)
        self.controller.reset_pictogramas()            # empieza una historia nueva
        self.controller.robot.send_emotion(emotion)   # el robot baila esa emoción
        QTimer.singleShot(1400, self._go_to_capture)

    def _go_to_capture(self):
        self.controller.set_yolo(True)
        self.stacked_widget.setCurrentIndex(routes.CAPTURE)
