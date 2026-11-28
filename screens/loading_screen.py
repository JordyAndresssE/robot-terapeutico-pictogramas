from PySide6.QtWidgets import QWidget, QVBoxLayout
from PySide6.QtCore import QObject, QThread, Signal
import requests
from screens import routes
from widgets.loading import LoadingWidget
import os
from openai import OpenAI
from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime
import pathlib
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


class DataProcessor(QObject):
    finished = Signal(dict, str)  # resultado, clase detectada
    error = Signal(str)

    def __init__(self, controller):
        super().__init__()
        self.controller = controller

    def run(self):
        try:
            headers = {"x-api-key": ultralytics_api_key}
            data = {
                "imgsz": 640,
                "conf": 0.25,
                "iou": 0.45
            }
            with open("target.jpg", "rb") as f:
                response = requests.post(ultralytics_model_url, headers=headers, data=data, files={"file": f})
            response.raise_for_status()
            result = response.json()

            name_class = result['images'][0]['results'][0]['name']
            data_promt = {
                "age": self.controller.get_age(),
                "mood": self.controller.get_emotion(),
                "gender": self.controller.get_gender(),
                "class": name_class,
                "name": self.controller.get_name(),
                "condition": self.controller.get_condition(),
                "level": self.controller.get_level(),
                "prediction":"",
                "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "created_at": firestore.SERVER_TIMESTAMP,
                "file_name":""
            }
            prompt = build_prompt(data_promt)

            response = client.chat.completions.create(
                model="gpt-4o",  
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
            )
            chat_gtp_response = response.choices[0].message.content
            data_promt["prediction"] = chat_gtp_response
            db.collection("inferences").add(data_promt)
            carpeta_audio = pathlib.Path("audio")
            carpeta_audio.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            ruta_salida = carpeta_audio / f"salida_{timestamp}.mp3"
            with client.audio.speech.with_streaming_response.create(
                model="gpt-4o-mini-tts",
                voice="alloy",
                input=chat_gtp_response,
            ) as respuesta:
                respuesta.stream_to_file(ruta_salida)
            data_promt["file_name"] = f"salida_{timestamp}.mp3"
            self.finished.emit(data_promt, chat_gtp_response)

        except Exception as e:
            self.error.emit(str(e))


class LoadingScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.controller = controller
        self.stacked_widget = stacked_widget

        layout = QVBoxLayout()
        loading = LoadingWidget()
        layout.addWidget(loading)
        self.setLayout(layout)

    def process_data(self):
        self.thread = QThread()
        self.worker = DataProcessor(self.controller)
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.on_processing_finished)
        self.worker.error.connect(self.on_processing_error)
        self.worker.finished.connect(self.thread.quit)
        self.worker.error.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.error.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)

        self.thread.start()

    def on_processing_finished(self, data_promt, chat_gtp_response):
        print(data_promt)
        self.controller.set_gpt_prediction(chat_gtp_response)
        self.controller.set_file_name(data_promt['file_name'])
        self.stacked_widget.setCurrentIndex(routes.RESULT)


    def on_processing_error(self, error_message):
        print(f"Error al procesar los datos: {error_message}")
        self.stacked_widget.setCurrentIndex(routes.MENU)
