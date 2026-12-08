from PySide6.QtWidgets import QLabel, QWidget, QVBoxLayout
from PySide6.QtCore import QObject, Qt, QTimer, Signal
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
# Reconocimiento del pictograma:
#   "clip"        -> en la Raspberry, sin internet (reconocimiento/clip_onnx.py) [por defecto]
#   "ultralytics" -> servicio en la nube (necesita ULTRALYTICS_API_KEY y ULTRALYTICS_MODEL_URL)
# Se elige con RECONOCEDOR en el .env. Si faltan los archivos de CLIP, se usa Ultralytics.
CLIP_CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models", "clip")
RECONOCEDOR = os.getenv("RECONOCEDOR", "clip").strip().lower()
clip = None
if RECONOCEDOR == "clip":
    try:
        from reconocimiento.clip_onnx import ReconocedorCLIP
        clip = ReconocedorCLIP(CLIP_CARPETA, hilos=2)
        print("Reconocedor: CLIP local", flush=True)
    except Exception as e:
        print(f"Reconocedor: no se pudo cargar CLIP ({e}); se usa Ultralytics", flush=True)
        RECONOCEDOR = "ultralytics"
if RECONOCEDOR != "clip" and not (ultralytics_api_key and ultralytics_model_url):
    raise ValueError("Faltan ULTRALYTICS_API_KEY / ULTRALYTICS_MODEL_URL en el .env.")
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


ENGLISH_NOTE = (" The word comes from an English detector: explain the Spanish word for it"
                " and do not mention English or translations.")


def build_prompt(data: dict) -> str:
    """Instrucciones para OpenAI según el perfil del niño y su emoción."""
    condition = CONDITION_TEXT.get(data["condition"], CONDITION_TEXT["tea"])
    level = LEVEL_TEXT.get(data["level"], LEVEL_TEXT["simple"])
    gender = GENDER_TEXT.get(data["gender"], "a child")
    return f'''
        Generate an explanatory paragraph in Spanish for a child named {data["name"]} who has {condition},
        about "{data["class"]}".{ENGLISH_NOTE if data.get("recognizer") == "ultralytics" else ""}
        The child is {data["age"]} years old, {gender}, and currently feeling {data["mood"]}.
        Help the child understand what it is and how it relates to their daily life, with examples that make
        sense for their age and emotional state. Be friendly, calm and supportive.
        {level}
        Give a direct explanation, without placeholders or fields in brackets like [name].
        '''


STORY_LEVEL_TEXT = {
    "very_simple": "Use very short sentences of at most 8 words each and only very common words. "
                   "The story must have no more than 50 words.",
    "simple": "Use short, simple and concrete sentences. The story must have no more than 70 words.",
    "normal": "Use simple, clear and concrete language. The story must have no more than 100 words.",
}


def build_story_prompt(data: dict) -> str:
    """Historia corta con varios pictogramas, en el orden en que se mostraron."""
    condition = CONDITION_TEXT.get(data["condition"], CONDITION_TEXT["tea"])
    level = STORY_LEVEL_TEXT.get(data["level"], STORY_LEVEL_TEXT["simple"])
    gender = GENDER_TEXT.get(data["gender"], "a child")
    lista = ", ".join(f'"{p}"' for p in data["pictograms"])
    return f'''
        Write a very short story in Spanish for a child named {data["name"]} who has {condition}.
        The child showed these pictograms, in this order: {lista}.
        The story must use every pictogram, in that same order, and connect them in a simple, logical way,
        like a sentence strip in augmentative communication (PECS).
        The child is {data["age"]} years old, {gender}, and currently feeling {data["mood"]}.
        Make the story friendly, calm, concrete and related to the child's daily life.
        {level}
        Give the story directly, without a title, placeholders or fields in brackets like [name].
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


def reconocer_ultralytics(t0):
    """Reconocimiento en la nube (el de la tesis original)."""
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
    return name_class


class ProcessorEvents(QObject):
    """Avisos del procesamiento hacia la pantalla.

    Vive siempre en el hilo principal. El trabajo corre en un hilo simple de
    Python que solo emite estas señales: así ningún objeto de Qt se crea ni se
    destruye en otro hilo (eso causaba que la app se congelara al pasar al
    resultado).
    """
    progress = Signal(int, str)
    finished = Signal(int, str, str)   # id, texto, nombre del archivo de audio
    not_recognized = Signal(int)
    error = Signal(int, str)


class DataProcessor:
    def __init__(self, profile: dict, events: ProcessorEvents, run_id: int):
        self.profile = profile
        self.events = events
        self.run_id = run_id

    def run(self):
        run_id, events, profile = self.run_id, self.events, self.profile
        try:
            t0 = time.monotonic()
            pictogramas = profile.get("pictogramas") or []
            if pictogramas:
                # Ya reconocidos en la cámara (recuadro + CLIP)
                name_class = ", ".join(pictogramas)
                print(f"Pictogramas de la camara: {pictogramas}", flush=True)
            elif clip is not None:
                events.progress.emit(run_id, "Mirando tu pictograma...")
                from PIL import Image
                name_class, top, fuente, ms = clip.clasificar(Image.open("target.jpg").convert("RGB"))
                found = [(w, round(v, 2)) for w, v in top]
                print(f"CLIP ({ms:.0f} ms, {fuente}): {found} -> {name_class}", flush=True)
            else:
                name_class = reconocer_ultralytics(t0)
            if name_class is None:
                events.not_recognized.emit(run_id)
                return

            events.progress.emit(run_id, "Pensando una historia..." if len(pictogramas) > 1
                                 else "Pensando qué contarte...")
            t0 = time.monotonic()
            file_name = f"salida_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp3"
            data_promt = {
                "age": profile["age"],
                "mood": profile["mood"],
                "gender": profile["gender"],
                "class": name_class,
                "pictograms": pictogramas or [name_class],
                "recognizer": "clip" if clip is not None else "ultralytics",
                "name": profile["name"],
                "condition": profile["condition"],
                "level": profile["level"],
                "prediction": "",
                "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "created_at": firestore.SERVER_TIMESTAMP,
                "file_name": file_name,
            }
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": (build_story_prompt(data_promt)
                                                        if len(pictogramas) > 1
                                                        else build_prompt(data_promt))}],
                temperature=0.7,
            )
            text = response.choices[0].message.content
            data_promt["prediction"] = text
            print(f"OpenAI texto ({time.monotonic() - t0:.1f}s)", flush=True)

            # Guardar no debe hacer esperar al niño: va en segundo plano.
            threading.Thread(target=save_to_firebase, args=(data_promt,), daemon=True).start()
            # La voz se genera en la pantalla de resultado, mientras ya suena.
            events.finished.emit(run_id, text, file_name)

        except Exception as e:
            events.error.emit(run_id, str(e))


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

        # Se conectan una sola vez; cada procesamiento lleva su número (run_id)
        # para ignorar respuestas viejas que lleguen tarde.
        self.run_id = 0
        self.events = ProcessorEvents()
        self.events.progress.connect(self.on_progress)
        self.events.finished.connect(self.on_processing_finished)
        self.events.not_recognized.connect(self.on_not_recognized)
        self.events.error.connect(self.on_processing_error)

    def process_data(self):
        self.run_id += 1
        self.eyes.set_emotion("neutral")
        self.status.setText("Mirando tu pictograma...")
        c = self.controller
        profile = {
            "age": c.get_age(), "mood": c.get_emotion(), "gender": c.get_gender(),
            "name": c.get_name(), "condition": c.get_condition(), "level": c.get_level(),
            "pictogramas": c.get_pictogramas(),
        }
        worker = DataProcessor(profile, self.events, self.run_id)
        threading.Thread(target=worker.run, daemon=True).start()

    def on_progress(self, run_id, text):
        if run_id == self.run_id:
            self.status.setText(text)

    def on_processing_finished(self, run_id, text, file_name):
        if run_id != self.run_id:
            return
        self.controller.set_gpt_prediction(text)
        self.controller.set_file_name(file_name)
        self.stacked_widget.setCurrentIndex(routes.RESULT)

    def on_not_recognized(self, run_id):
        if run_id != self.run_id:
            return
        self.eyes.set_emotion("surprised")
        self.controller.robot.send_emotion("surprised")
        self.status.setText("No reconocí el pictograma.\n¿Lo intentamos otra vez?")
        QTimer.singleShot(3000, self._back_to_camera)

    def _back_to_camera(self):
        self.controller.set_yolo(True)
        self.stacked_widget.setCurrentIndex(routes.CAPTURE)

    def on_processing_error(self, run_id, error_message):
        if run_id != self.run_id:
            return
        print(f"Error al procesar los datos: {error_message}", flush=True)
        self.eyes.set_emotion("sad")
        self.status.setText("Algo salió mal. Revisa la conexión a internet.")
        QTimer.singleShot(3500, lambda: self.stacked_widget.setCurrentIndex(routes.MENU))
