"""Resultado: el robot "habla" la explicación con subtítulos y voz.

El texto se muestra por frases cortas, en letra grande, al ritmo del audio:
se mide la duración real del MP3 y se reparte entre las frases según su
cantidad de palabras. Sin parlantes, los subtítulos igual avanzan solos.
"""
import pathlib
import re
import subprocess

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from screens import routes
from widgets.pill_button import PillButton
from widgets.robot_eyes import RobotEyes

BACKGROUND = "#FFF6EC"
WORDS_PER_SECOND = 2.3   # ritmo de la voz de OpenAI si no se puede medir el audio
MAX_CHUNK_WORDS = 9      # palabras por subtítulo
END_PAUSE_MS = 600       # pausa al final de cada frase


def split_subtitles(text: str, max_words: int = MAX_CHUNK_WORDS) -> list[str]:
    """Divide el texto en frases cortas para mostrarlas una por una."""
    text = " ".join(text.replace("\n", " ").split())
    sentences = re.split(r"(?<=[.!?¡¿;:])\s+", text)
    chunks = []
    for sentence in sentences:
        words = sentence.split()
        if not words:
            continue
        # reparte en partes parejas en vez de dejar una palabra suelta al final
        parts = max(1, -(-len(words) // max_words))
        size = -(-len(words) // parts)
        for i in range(0, len(words), size):
            chunks.append(" ".join(words[i:i + size]))
    return chunks


def audio_duration(path: pathlib.Path) -> float | None:
    """Duración del MP3 en segundos, o None si no se puede medir."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=5)
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class ResultScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.controller = controller
        self.stacked_widget = stacked_widget
        self.text = ""
        self.audio_file = ""
        self.player = None
        self.timers = []

        screen = QGuiApplication.primaryScreen()
        compact = screen is not None and screen.size().height() < 700

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 10, 20, 14)
        layout.setSpacing(8)

        self.eyes = RobotEyes(background=BACKGROUND)
        self.eyes.setMinimumHeight(100)

        self.subtitle = QLabel("")
        self.subtitle.setAlignment(Qt.AlignCenter)
        self.subtitle.setWordWrap(True)
        self.subtitle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.subtitle.setFixedHeight(130 if compact else 180)
        self.subtitle.setStyleSheet(f"""
            QLabel {{
                background-color: #FFFFFF;
                border: 3px solid #FFE0C7;
                border-radius: 24px;
                padding: 8px 20px;
                font-size: {30 if compact else 40}px;
                font-weight: 800;
                color: #2D3561;
            }}
        """)

        btn_h, btn_font = (60, 20) if compact else (80, 24)
        replay_btn = PillButton("Repetir", "#4C8DFF", height=btn_h, font_size=btn_font)
        replay_btn.clicked.connect(self.play)
        retry_btn = PillButton("Otro pictograma", "#2EC4A6", height=btn_h, font_size=btn_font)
        retry_btn.clicked.connect(self.retry_event)
        menu_btn = PillButton("Menú", "#9AA3C7", height=btn_h, font_size=btn_font)
        menu_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(routes.MENU))

        buttons = QHBoxLayout()
        buttons.setSpacing(14)
        buttons.addWidget(replay_btn, 2)
        buttons.addWidget(retry_btn, 3)
        buttons.addWidget(menu_btn, 2)

        layout.addWidget(self.eyes, 1)
        layout.addWidget(self.subtitle)
        layout.addLayout(buttons)

        self.controller.gptPredictionChanged.connect(self.set_text)
        self.controller.fileNameChanged.connect(self.set_audio)

    # ------------------------------------------------------------ datos
    def set_text(self, text):
        self.text = text or ""

    def set_audio(self, file_name):
        self.audio_file = file_name or ""

    # ------------------------------------------------------- ciclo de vida
    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(250, self.play)

    def hideEvent(self, event):
        self.stop()
        super().hideEvent(event)

    # ------------------------------------------------- voz + subtítulos
    def play(self):
        self.stop()
        chunks = split_subtitles(self.text)
        if not chunks:
            self.subtitle.setText("")
            return

        path = pathlib.Path("audio") / self.audio_file if self.audio_file else None
        duration = audio_duration(path) if path and path.exists() else None
        total_words = sum(len(c.split()) for c in chunks)
        if not duration:
            duration = total_words / WORDS_PER_SECOND + END_PAUSE_MS / 1000 * len(chunks)

        if path and path.exists():
            self._start_audio(path)

        self.eyes.set_emotion("happy")
        elapsed_ms = 0
        for chunk in chunks:
            self._at(elapsed_ms, lambda c=chunk: self.subtitle.setText(c))
            elapsed_ms += int(duration * 1000 * len(chunk.split()) / total_words)
        # al terminar queda la última frase; "Repetir" vuelve a empezar
        self._at(elapsed_ms + 400, lambda: self.eyes.set_emotion("relaxed"))

    def _at(self, ms, func):
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(func)
        timer.start(ms)
        self.timers.append(timer)

    def stop(self):
        for timer in self.timers:
            timer.stop()
            timer.deleteLater()
        self.timers = []
        if self.player is not None and self.player.poll() is None:
            self.player.terminate()
        self.player = None

    def _start_audio(self, path: pathlib.Path):
        try:
            self.player = subprocess.Popen(
                ["mpg123", "-q", str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            print(f"No se pudo reproducir el audio: {e}")
            self.player = None

    def retry_event(self):
        self.controller.set_yolo(True)
        self.stacked_widget.setCurrentIndex(routes.CAPTURE)
