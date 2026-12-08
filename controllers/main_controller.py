import json
import os

from PySide6.QtCore import QObject, Signal

from controllers.robot_link import RobotLink

PROFILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "profile.json")
# Ajustes del equipo (no del niño), p. ej. cómo está montada la cámara
DEVICE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "device.json")
DEFAULT_DEVICE = {"camera_rotation": 0}

# Opciones del perfil: clave interna -> texto que se muestra
GENDERS = {"male": "Niño", "female": "Niña"}
CONDITIONS = {"tea": "TEA", "tdah": "TDAH", "di": "Discapacidad intelectual"}
LEVELS = {"very_simple": "Muy simple", "simple": "Simple", "normal": "Normal"}
# Cuántos pictogramas muestra el niño antes de que el robot hable:
# 1 = explica ese pictograma; 2 o 3 = cuenta una historia con todos, en orden.
STORY_SIZES = {"1": "1 (explicar)", "2": "2", "3": "3"}

DEFAULT_PROFILE = {
    "name": "",
    "age": 8,
    "gender": "male",
    "condition": "tea",
    "level": "simple",
    "story_size": "1",
}


class MainController(QObject):
    ageChanged = Signal(int)
    genderChanged = Signal(str)
    emotionChanged = Signal(str)
    classObjectChanged = Signal(str)
    yoloChanged = Signal(bool)
    dataChanged = Signal(dict)
    gptPredictionChanged = Signal(str)
    fileNameChanged = Signal(str)
    nameChanged = Signal(str)
    profileChanged = Signal(dict)

    def __init__(self):
        super().__init__()
        self._emotion = "relaxed"
        self._class_yolo = ""
        self._pictogramas = []   # pictogramas reconocidos en esta historia, en orden
        self._yolo = False
        self._gpt_prediction = ""
        self._file_name = ""
        self._profile = dict(DEFAULT_PROFILE)
        self.load_profile()
        self._device = dict(DEFAULT_DEVICE)
        self.load_device()
        # Motores del robot (RP2040). Si no está conectada, no hace nada.
        self.robot = RobotLink()

    # ---------------------------------------------------------- perfil
    # El terapeuta lo llena una vez en Ajustes; se guarda en profile.json
    # para que no se pierda al reiniciar la Raspberry.
    def load_profile(self):
        try:
            with open(PROFILE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            for key in DEFAULT_PROFILE:
                if key in data:
                    self._profile[key] = data[key]
        except (OSError, ValueError):
            pass

    def save_profile(self, profile: dict):
        for key in DEFAULT_PROFILE:
            if key in profile:
                self._profile[key] = profile[key]
        try:
            with open(PROFILE_PATH, "w", encoding="utf-8") as f:
                json.dump(self._profile, f, ensure_ascii=False, indent=2)
        except OSError as e:
            print(f"No se pudo guardar el perfil: {e}")
        self.profileChanged.emit(self.get_profile())
        self.nameChanged.emit(self.get_name())

    def load_device(self):
        try:
            with open(DEVICE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            for key in DEFAULT_DEVICE:
                if key in data:
                    self._device[key] = data[key]
        except (OSError, ValueError):
            pass

    def get_camera_rotation(self) -> int:
        return int(self._device["camera_rotation"]) % 360

    def set_camera_rotation(self, degrees: int):
        self._device["camera_rotation"] = int(degrees) % 360
        try:
            with open(DEVICE_PATH, "w", encoding="utf-8") as f:
                json.dump(self._device, f, indent=2)
        except OSError as e:
            print(f"No se pudo guardar la rotación de la cámara: {e}")

    def get_profile(self) -> dict:
        return dict(self._profile)

    def has_profile(self) -> bool:
        return bool(self._profile["name"].strip())

    # ---------------------------------------------------------- sesión
    def set_name(self, name: str):
        self.save_profile({"name": name})

    def set_yolo(self, yolo: bool):
        self._yolo = yolo
        self.yoloChanged.emit(yolo)

    def set_emotion(self, emotion: str):
        self._emotion = emotion
        self.emotionChanged.emit(emotion)
        self.dataChanged.emit(self.get_user_data())

    def set_class_object(self, class_yolo: str):
        self._class_yolo = class_yolo
        self.classObjectChanged.emit(class_yolo)
        self.dataChanged.emit(self.get_user_data())

    def set_gpt_prediction(self, prediction: str):
        self._gpt_prediction = prediction
        self.gptPredictionChanged.emit(prediction)

    def set_file_name(self, file_name: str):
        self._file_name = file_name
        self.fileNameChanged.emit(file_name)

    def get_age(self) -> int:
        return int(self._profile["age"])

    def get_gender(self) -> str:
        return self._profile["gender"]

    def get_condition(self) -> str:
        return self._profile["condition"]

    def get_level(self) -> str:
        return self._profile["level"]

    def get_story_size(self) -> int:
        try:
            return max(1, min(3, int(self._profile.get("story_size", 1))))
        except (TypeError, ValueError):
            return 1

    # --- pictogramas de la historia en curso
    def reset_pictogramas(self):
        self._pictogramas = []

    def add_pictograma(self, palabra: str):
        if palabra:
            self._pictogramas.append(palabra)

    def get_pictogramas(self) -> list:
        return list(self._pictogramas)

    def get_emotion(self) -> str:
        return self._emotion

    def get_name(self) -> str:
        return self._profile["name"]

    def get_user_data(self) -> dict:
        return {
            "age": self.get_age(),
            "gender": self.get_gender(),
            "emotion": self._emotion,
            "class_yolo": self._class_yolo,
        }

    def get_yolo(self) -> bool:
        return self._yolo

    def get_gpt_prediction(self) -> str:
        return self._gpt_prediction

    def get_file_name(self) -> str:
        return self._file_name
