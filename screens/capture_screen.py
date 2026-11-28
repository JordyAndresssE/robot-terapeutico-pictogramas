"""Pantalla de captura: muestra la cámara y detecta el pictograma con YOLOv8.

Rendimiento (Raspberry Pi 5):
- La cámara se lee en su propio hilo y siempre se muestra el cuadro más
  reciente, así el video no se atrasa aunque YOLO tarde.
- YOLO corre en otro hilo, unas pocas veces por segundo y sobre el último
  cuadro disponible; la interfaz nunca se bloquea.
- Cámara y detector solo funcionan mientras esta pantalla está visible.
"""
import os
import sys
import threading
import time

import cv2
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from screens import routes
from widgets.pill_button import PillButton
from yolov8 import YOLOv8

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "best.onnx")

CAMERA_INDEX = 0
CAMERA_SIZE = (640, 480)
DETECTION_FPS = 4          # máximo de detecciones por segundo
DETECTION_THREADS = 2      # núcleos para YOLO (la Pi 5 tiene 4)
SCORE_THRESHOLD = 0.8      # confianza para empezar a contar
HOLD_SECONDS = 3           # tiempo que el pictograma debe mantenerse
LOST_GRACE = 0.7           # tolera perder la detección este tiempo
TARGET_IMAGE = "target.jpg"
ROTATIONS = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


class SharedFrame:
    """Último cuadro de la cámara y últimas cajas detectadas (thread-safe)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._frame = None
        self._frame_id = 0
        self._boxes = []

    def put_frame(self, frame):
        with self._lock:
            self._frame = frame
            self._frame_id += 1

    def latest_frame(self):
        with self._lock:
            return self._frame, self._frame_id

    def set_boxes(self, boxes):
        with self._lock:
            self._boxes = boxes

    def boxes(self):
        with self._lock:
            return list(self._boxes)


class CameraThread(QThread):
    frameReady = Signal(QImage)
    failed = Signal(str)

    def __init__(self, shared: SharedFrame, rotation: int = 0):
        super().__init__()
        self.shared = shared
        # Se puede cambiar en vivo desde la pantalla (botón de girar).
        self.rotation = rotation

    def run(self):
        if sys.platform.startswith("linux"):
            cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_V4L2)
        else:
            cap = cv2.VideoCapture(CAMERA_INDEX)
        if not cap.isOpened():
            self.failed.emit("No se pudo acceder a la cámara.")
            return

        # MJPG a 640x480: la cámara USB entrega cuadros ya comprimidos y
        # livianos; un búfer de 1 evita mostrar cuadros viejos.
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_SIZE[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_SIZE[1])
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        errors = 0
        try:
            while not self.isInterruptionRequested():
                ok, frame = cap.read()
                if not ok:
                    errors += 1
                    if errors > 50:
                        self.failed.emit("La cámara dejó de responder.")
                        return
                    self.msleep(20)
                    continue
                errors = 0
                # Se gira antes de todo, así YOLO y Ultralytics ven la
                # imagen derecha aunque la cámara esté montada de cabeza.
                rotate = ROTATIONS.get(self.rotation)
                if rotate is not None:
                    frame = cv2.rotate(frame, rotate)
                self.shared.put_frame(frame)

                view = frame
                boxes = self.shared.boxes()
                if boxes:
                    view = frame.copy()
                    for box in boxes:
                        draw_box(view, *box)

                rgb = cv2.cvtColor(view, cv2.COLOR_BGR2RGB)
                h, w = rgb.shape[:2]
                image = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
                self.frameReady.emit(image)
        finally:
            cap.release()


class DetectorThread(QThread):
    pictogramFound = Signal()

    def __init__(self, detector: YOLOv8, shared: SharedFrame):
        super().__init__()
        self.detector = detector
        self.shared = shared

    def run(self):
        period = 1.0 / DETECTION_FPS
        last_id = -1
        started = {}    # class_id -> momento en que empezó a verse
        last_seen = {}  # class_id -> última vez que se vio

        while not self.isInterruptionRequested():
            frame, frame_id = self.shared.latest_frame()
            if frame is None or frame_id == last_id:
                self.msleep(15)
                continue
            last_id = frame_id
            t0 = time.monotonic()

            boxes, scores, class_ids = self.detector(frame)
            now = time.monotonic()
            h, w = frame.shape[:2]
            overlay = []

            for box, score, class_id in zip(boxes, scores, class_ids):
                x1, y1, x2, y2 = map(int, box)
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                progress = 0.0
                if score >= SCORE_THRESHOLD:
                    start = started.setdefault(class_id, now)
                    last_seen[class_id] = now
                    progress = min(1.0, (now - start) / HOLD_SECONDS)
                    if progress >= 1.0:
                        crop = frame[y1:y2, x1:x2]
                        if crop.size > 0:
                            cv2.imwrite(TARGET_IMAGE, crop)
                            self.shared.set_boxes([])
                            self.pictogramFound.emit()
                            return
                        print("Región de objeto vacía, no se guardó imagen.")
                        started.pop(class_id, None)
                overlay.append((x1, y1, x2, y2, float(score), progress))

            for class_id in list(started):
                if now - last_seen.get(class_id, 0) > LOST_GRACE:
                    started.pop(class_id, None)
                    last_seen.pop(class_id, None)

            self.shared.set_boxes(overlay)

            wait = period - (time.monotonic() - t0)
            if wait > 0:
                self.msleep(int(wait * 1000))


def draw_box(image, x1, y1, x2, y2, score, progress):
    color = (89, 196, 46) if progress > 0 else (255, 141, 76)   # BGR
    cv2.rectangle(image, (x1, y1), (x2, y2), color, 3)
    if progress > 0:
        # barra que se llena mientras el niño mantiene el pictograma
        bar_w = int((x2 - x1) * progress)
        top = max(0, y1 - 14)
        cv2.rectangle(image, (x1, top), (x2, top + 10), (235, 235, 235), -1)
        cv2.rectangle(image, (x1, top), (x1 + bar_w, top + 10), color, -1)


class CaptureScreen(QWidget):
    def __init__(self, stacked_widget, controller):
        super().__init__()
        self.controller = controller
        self.stacked_widget = stacked_widget
        self.yolov8_detector = YOLOv8(MODEL_PATH, conf_thres=0.5, iou_thres=0.5,
                                      threads=DETECTION_THREADS)
        self.camera = None
        self.detector = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(6)

        hint = QLabel("Muéstrame un pictograma y mantenlo quieto")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("font-size: 24px; font-weight: 800; color: #2D3561;")

        self.image_label = QLabel("Iniciando cámara...")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.image_label.setStyleSheet("font-size: 20px; color: #8A8FB0;")

        # Botón para girar la cámara 90° (queda guardado en device.json)
        rotate_btn = PillButton("", "#9AA3C7", icon="rotate.svg", height=48)
        rotate_btn.setFixedWidth(48)
        rotate_btn.clicked.connect(self.rotate_camera)
        top = QHBoxLayout()
        top.addSpacing(48)
        top.addWidget(hint, 1)
        top.addWidget(rotate_btn)

        layout.addLayout(top)
        layout.addWidget(self.image_label, 1)

    # La cámara y YOLO solo trabajan mientras esta pantalla se ve.
    def showEvent(self, event):
        super().showEvent(event)
        self.start_capture()

    def hideEvent(self, event):
        self.stop_capture()
        super().hideEvent(event)

    def start_capture(self):
        if self.camera is not None:
            return
        self.image_label.setText("Iniciando cámara...")
        shared = SharedFrame()
        self.shared = shared
        self.camera = CameraThread(shared, self.controller.get_camera_rotation())
        self.camera.frameReady.connect(self.show_frame)
        self.camera.failed.connect(self.on_camera_failed)
        self.detector = DetectorThread(self.yolov8_detector, shared)
        self.detector.pictogramFound.connect(self.on_object_identified)
        self.camera.start()
        self.detector.start()

    def stop_capture(self):
        for thread in (self.detector, self.camera):
            if thread is not None:
                thread.requestInterruption()
        for thread in (self.detector, self.camera):
            if thread is not None:
                thread.wait(3000)
        self.camera = None
        self.detector = None

    def rotate_camera(self):
        degrees = (self.controller.get_camera_rotation() + 90) % 360
        self.controller.set_camera_rotation(degrees)
        if self.camera is not None:
            self.camera.rotation = degrees
            self.shared.set_boxes([])

    def show_frame(self, image: QImage):
        if self.camera is None:
            return
        pixmap = QPixmap.fromImage(image).scaled(
            self.image_label.size(), Qt.KeepAspectRatio, Qt.FastTransformation)
        self.image_label.setPixmap(pixmap)

    def on_camera_failed(self, message):
        self.image_label.setText(message)
        QTimer.singleShot(2500, lambda: self.stacked_widget.setCurrentIndex(routes.MENU))

    def on_object_identified(self):
        self.controller.set_yolo(False)
        self.stacked_widget.setCurrentIndex(routes.LOADING)
