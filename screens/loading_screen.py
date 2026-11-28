from PySide6.QtWidgets import QLabel, QWidget, QVBoxLayout
from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
import requests
import threading
import time
from screens import routes
from widgets.robot_eyes import RobotEyes
import os
from openai import OpenAI
from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime
load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
ultralytics_api_key = os.getenv("ULTRALYTICS_API_KEY")
ultralytics_model_url = os.getenv("ULTRALYTICS_MODEL_URL")
service_account_info = {
    "type": os.getenv("TYPE"),
    "project_id": os.getenv("PROJECT_ID"),
    "private_key_id": os.getenv("PRIVATE_KEY_ID"),
    "private_key": os.getenv("PRIVATE_KEY").replace("\\n", "\n"),
    "client_email": os.getenv("CLIENT_EMAIL"),
    "client_id": os.getenv("CLIENT_ID"),
    "auth_uri": os.getenv("AUTH_URI"),
    "token_uri": os.getenv("TOKEN_URI"),
    "auth_provider_x509_cert_url": os.getenv("AUTH_PROVIDER_X509_CERT_URL"),
    "client_x509_cert_url": os.getenv("CLIENT_X509_CERT_URL"),
    "universe_domain": os.getenv("UNIVERSE_DOMAIN"),
}
if not api_key:
    raise ValueError("La variable de entorno OPENAI_API_KEY no está definida.")
if not ultralytics_api_key:
    raise ValueError("La variable de entorno ULTRALYTICS_API_KEY no está definida.")
if not ultralytics_model_url:
    raise ValueError("La variable de entorno ULTRALYTICS_MODEL_URL no está definida.")
client = OpenAI(api_key=api_key)
cred = credentials.Certificate(service_account_info)
firebase_admin.initialize_app(cred)

db = firestore.client()

CONDITION_TEXT = {
    "tea": "Autism Spectrum Disorder (ASD)",
    "tdah": "Attention Deficit Hyperactivity Disorder (ADHD)",
    "di": "an intellectual disability",
}
LEVEL_TEXT = {
    "very_simple": "Use very short sentences of at most 8 words each and only very common words. "
                   "Limit the paragraph to no more than 40 words.",
    "simple": "Use short, simple and concrete sentences. Limit the paragraph to no more than 60 words.",
    "normal": "Use simple, clear and concrete language. Limit the paragraph to no more than 80 words.",
}
GENDER_TEXT = {"male": "a boy", "female": "a girl"}


def build_prompt(data: dict) -> str:
    """Instrucciones para OpenAI según el perfil del niño y su emoción."""
    condition = CONDITION_TEXT.get(data["condition"], CONDITION_TEXT["tea"])
    level = LEVEL_TEXT.get(data["level"], LEVEL_TEXT["simple"])
    gender = GENDER_TEXT.get(data["gender"], "a child")
    return f'''
        Generate an explanatory paragraph in Spanish for a child named {data["name"]} who has {condition},
        about the object "{data["class"]}". The object name comes from an English detector: explain the
        Spanish word for it and do not mention English or translations.
        The child is {data["age"]} years old, {gender}, and currently feeling {data["mood"]}.
        Help the child understand what it is and how it relates to their daily life, with examples that make
        sense for their age and emotional state. Be friendly, calm and supportive.
        {level}
        Give a direct explanation, without placeholders or fields in brackets like [name].
        '''


# Objetos que suelen ser el "soporte" del pictograma (la pantalla del celular,
# un libro...) y no lo que el pictograma muestra.
SUPPORT_CLASSES = {"tv", "laptop", "cell phone", "book", "remote"}


def pick_class(result: dict):
    """Elige qué muestra el pictograma entre lo que encontró Ultralytics.

    Descarta el soporte (un aparato que ocupa casi toda la imagen) cuando hay
    algo más adentro. Devuelve None si solo se ve el soporte o nada.
    """
    image = result["images"][0]
    height, width = image["shape"][:2]
    found = []
    for item in image["results"]:
        box = item["box"]
        area = (box["x2"] - box["x1"]) * (box["y2"] - box["y1"]) / max(1, width * height)
        found.append((item["name"], float(item["confidence"]), area))
    if not found:
        return None
    inner = [f for f in found
             if not (f[0] in SUPPORT_CLASSES and f[2] > 0.6) and f[2] <= 0.9]
    if inner:
        return max(inner, key=lambda f: f[1])[0]
    # Algo grande que no es un aparato (p. ej. una foto de un gato que llena la tarjeta)
    big = [f for f in found if f[0] not in SUPPORT_CLASSES]
    if big:
        return max(big, key=lambda f: f[1])[0]
    return None


def save_to_firebase(data: dict):
    try:
        db.collection("inferences").add(data)
    except Exception as e:
        print(f"No se pudo guardar en Firebase: {e}", flush=True)


class DataProcessor(QObject):
    progress = Signal(str)
    finished = Signal(str, str)   # texto, nombre del archivo de audio
    not_recognized = Signal()
    error = Signal(str)

    def __init__(self, controller):
        super().__init__()
        self.controller = controller

    def run(self):
        try:
            self.progress.emit("Mirando tu pictograma...")
            t0 = time.monotonic()
            with open("target.jpg", "rb") as f:
                response = requests.post(
                    ultralytics_model_url,
                    headers={"x-api-key": ultralytics_api_key},
                    data={"imgsz": 640, "conf": 0.25, "iou": 0.45},
                    files={"file": f}, timeout=40)
            response.raise_for_status()
            result = response.json()
            name_class = pick_class(result)
            found = [(r["name"], round(r["confidence"], 2)) for r in result["images"][0]["results"]]
            print(f"Ultralytics ({time.monotonic() - t0:.1f}s): {found} -> {name_class}", flush=True)
            if name_class is None:
                self.not_recognized.emit()
                return

            self.progress.emit("Pensando qué contarte...")
            t0 = time.monotonic()
            file_name = f"salida_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"
            data_promt = {
                "age": self.controller.get_age(),
                "mood": self.controller.get_emotion(),
                "gender": self.controller.get_gender(),
                "class": name_class,
                "name": self.controller.get_name(),
                "condition": self.controller.get_condition(),
                "level": self.controller.get_level(),
                "prediction": "",
                "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "created_at": firestore.SERVER_TIMESTAMP,
                "file_name": file_name,
            }
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": build_prompt(data_promt)}],
                temperature=0.7,
            )
            text = response.choices[0].message.content
            data_promt["prediction"] = text
            print(f"OpenAI texto ({time.monotonic() - t0:.1f}s)", flush=True)

            # Guardar no debe hacer esperar al niño: va en segundo plano.
            threading.Thread(target=save_to_firebase, args=(data_promt,), daemon=True).start()
            # La voz se genera en la pantalla de resultado, mientras ya suena.
            self.finished.emit(text, file_name)

        except Exception as e:
            self.error.emit(str(e))


class LoadingScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.controller = controller
        self.stacked_widget = stacked_widget

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 30)
        self.eyes = RobotEyes(background="#FFF6EC")
        self.status = QLabel("")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size: 30px; font-weight: 900; color: #2D3561;")
        layout.addWidget(self.eyes, 1)
        layout.addWidget(self.status)

    def process_data(self):
        self.eyes.set_emotion("neutral")
        self.status.setText("Mirando tu pictograma...")
        self.thread = QThread()
        self.worker = DataProcessor(self.controller)
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.status.setText)
        self.worker.finished.connect(self.on_processing_finished)
        self.worker.not_recognized.connect(self.on_not_recognized)
        self.worker.error.connect(self.on_processing_error)
        for signal in (self.worker.finished, self.worker.not_recognized, self.worker.error):
            signal.connect(self.thread.quit)
            signal.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)

        self.thread.start()

    def on_processing_finished(self, text, file_name):
        self.controller.set_gpt_prediction(text)
        self.controller.set_file_name(file_name)
        self.stacked_widget.setCurrentIndex(routes.RESULT)

    def on_not_recognized(self):
        self.eyes.set_emotion("surprised")
        self.status.setText("No reconocí el pictograma.\n¿Lo intentamos otra vez?")
        QTimer.singleShot(3000, self._back_to_camera)

    def _back_to_camera(self):
        self.controller.set_yolo(True)
        self.stacked_widget.setCurrentIndex(routes.CAPTURE)

    def on_processing_error(self, error_message):
        print(f"Error al procesar los datos: {error_message}", flush=True)
        self.eyes.set_emotion("sad")
        self.status.setText("Algo salió mal. Revisa la conexión a internet.")
        QTimer.singleShot(3500, lambda: self.stacked_widget.setCurrentIndex(routes.MENU))
