"""Resultado: el robot "habla" la explicación con subtítulos y voz.

El texto se muestra por frases cortas, en letra grande, al ritmo de la voz.
La primera vez, la voz se descarga de OpenAI y suena mientras llega (no hay
que esperar el archivo completo); "Repetir" usa el archivo ya guardado y
sincroniza con su duración real. Sin parlantes, los subtítulos igual avanzan.
"""
import os
import pathlib
import re
import subprocess
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from screens import routes
from widgets.pill_button import PillButton
from widgets.robot_eyes import RobotEyes

BACKGROUND = "#FFF6EC"
WORDS_PER_SECOND = 2.25  # ritmo medido de la voz de OpenAI (33 palabras en 14,7 s)
TTS_MODEL = "gpt-4o-mini-tts"
TTS_VOICE = "alloy"
AUDIO_DIR = pathlib.Path("audio")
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


class SpeechEvents(QObject):
    """Avisos del hilo que descarga la voz hacia la interfaz."""
    started = Signal(int)          # llegó el primer audio (id de reproducción)
    finished = Signal(int, bool)   # terminó la descarga (id, archivo completo)


class ResultScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.controller = controller
        self.stacked_widget = stacked_widget
        self.text = ""
        self.audio_file = ""
        self.player = None
        self.timers = []
        self.play_id = 0
        self.events = SpeechEvents()
        self.events.started.connect(self._on_speech_started)
        self.events.finished.connect(self._on_speech_finished)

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
    def audio_path(self):
        return AUDIO_DIR / self.audio_file if self.audio_file else None

    def play(self):
        self.stop()
        self.chunks = split_subtitles(self.text)
        if not self.chunks:
            self.subtitle.setText("")
            return
        self.eyes.set_emotion("happy")
        self.controller.robot.send_emotion("happy")
        path = self.audio_path()

        if path is not None and path.exists():
            # Repetir: el audio ya está guardado y se conoce su duración.
            self._start_audio_file(path)
            self._run_subtitles(audio_duration(path))
        elif path is not None:
            # Primera vez: descargar la voz y reproducirla mientras llega.
            self.subtitle.setText("...")
            play_id = self.play_id
            threading.Thread(target=self._stream_speech, args=(play_id, self.text, path),
                             daemon=True).start()
            # Si la voz no llega pronto (sin internet), los subtítulos igual empiezan.
            self._at(4000, lambda: self._on_speech_started(play_id))
        else:
            self._run_subtitles(None)

    def _on_speech_started(self, play_id):
        if play_id != self.play_id or getattr(self, "_subtitles_running", False):
            return
        self._run_subtitles(None)

    def _on_speech_finished(self, play_id, ok):
        if not ok and play_id == self.play_id:
            print("No se pudo generar la voz; se muestran solo los subtítulos.", flush=True)

    def _run_subtitles(self, duration):
        self._subtitles_running = True
        total_words = sum(len(c.split()) for c in self.chunks)
        if not duration:
            duration = total_words / WORDS_PER_SECOND
        elapsed_ms = 0
        for chunk in self.chunks:
            self._at(elapsed_ms, lambda c=chunk: self.subtitle.setText(c))
            elapsed_ms += int(duration * 1000 * len(chunk.split()) / total_words)
        # al terminar queda la última frase; "Repetir" vuelve a empezar
        self._at(elapsed_ms + 400, lambda: self.eyes.set_emotion("relaxed"))

    def _stream_speech(self, play_id, text, path):
        """Hilo: descarga la voz, la reproduce mientras llega y la guarda."""
        from screens.loading_screen import client  # misma conexión a OpenAI

        player = None
        tmp = path.with_suffix(".part")
        ok = False
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                player = subprocess.Popen(["mpg123", "-q", "-"], stdin=subprocess.PIPE,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.player = player
            except OSError:
                player = None  # sin mpg123 (p. ej. en Windows): solo se guarda
            with client.audio.speech.with_streaming_response.create(
                    model=TTS_MODEL, voice=TTS_VOICE, input=text,
                    response_format="mp3") as response, open(tmp, "wb") as f:
                first = True
                for chunk in response.iter_bytes(4096):
                    if play_id != self.play_id:
                        break  # el usuario salió o tocó Repetir
                    if first:
                        self.events.started.emit(play_id)
                        first = False
                    f.write(chunk)
                    if player is not None:
                        try:
                            player.stdin.write(chunk)
                        except (BrokenPipeError, OSError):
                            player = None
                else:
                    ok = True
            if ok:
                os.replace(tmp, path)
        except Exception as e:
            print(f"Error al generar la voz: {e}", flush=True)
        finally:
            if player is not None and player.stdin:
                try:
                    player.stdin.close()  # deja que termine de sonar
                except OSError:
                    pass
            if not ok and tmp.exists():
                tmp.unlink(missing_ok=True)
            self.events.finished.emit(play_id, ok)

    def _at(self, ms, func):
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(func)
        timer.start(ms)
        self.timers.append(timer)

    def stop(self):
        self.play_id += 1          # cancela la descarga en curso
        self._subtitles_running = False
        for timer in self.timers:
            timer.stop()
            timer.deleteLater()
        self.timers = []
        if self.player is not None and self.player.poll() is None:
            self.player.terminate()
        self.player = None

    def _start_audio_file(self, path: pathlib.Path):
        try:
            self.player = subprocess.Popen(
                ["mpg123", "-q", str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            print(f"No se pudo reproducir el audio: {e}")
            self.player = None

    def retry_event(self):
        self.controller.reset_pictogramas()
        self.controller.set_yolo(True)
        self.stacked_widget.setCurrentIndex(routes.CAPTURE)
