"""Conexión con la RP2040 (motores del robot) por el puerto serie.

La app solo dice QUÉ emoción mostrar; la RP2040 hace el movimiento
(ver firmware/rp2040/main.py). Todo ocurre en un hilo aparte: si la placa
no está conectada, o el puerto no existe (por ejemplo en Windows), la app
sigue funcionando igual y las órdenes simplemente se descartan.

Puerto configurable con la variable ROBOT_SERIAL (por defecto /dev/serial0).
Con ROBOT_SERIAL=off se desactiva.
"""
import os
import queue
import threading
import time

try:
    import serial
except ImportError:  # sin pyserial: el robot queda desactivado
    serial = None

EMOTIONS = {"happy", "sad", "angry", "bored", "relaxed", "surprised", "neutral"}
RETRY_SECONDS = 5


class RobotLink:
    def __init__(self, port=None, baud=115200):
        self.port = port or os.getenv("ROBOT_SERIAL", "/dev/serial0")
        self.baud = baud
        self._queue = queue.Queue(maxsize=1)   # solo importa la orden más reciente
        self._serial = None
        self.enabled = serial is not None and self.port.lower() != "off"
        if self.enabled:
            threading.Thread(target=self._run, name="RobotLink", daemon=True).start()
        else:
            print("Robot: sin conexión a la RP2040 (pyserial o puerto desactivado)", flush=True)

    # ------------------------------------------------------------------ API
    def send_emotion(self, name: str):
        """Pide a la RP2040 el baile de esa emoción. Nunca bloquea."""
        if name in EMOTIONS:
            self._send("E " + name)

    def stop(self):
        self._send("S")

    # ------------------------------------------------------------ internos
    def _send(self, line: str):
        if not self.enabled:
            return
        try:
            self._queue.get_nowait()            # descarta la orden anterior sin enviar
        except queue.Empty:
            pass
        try:
            self._queue.put_nowait(line)
        except queue.Full:
            pass

    def _open(self):
        if not os.path.exists(self.port):
            return False
        try:
            self._serial = serial.Serial(self.port, self.baud, timeout=0.5, write_timeout=1)
            self._serial.reset_input_buffer()
            self._serial.write(b"PING\n")
            reply = self._serial.readline().decode(errors="replace").strip()
            print(f"Robot: conectado en {self.port} ({reply or 'sin respuesta'})", flush=True)
            return True
        except (serial.SerialException, OSError) as e:
            print(f"Robot: no se pudo abrir {self.port}: {e}", flush=True)
            self._close()
            return False

    def _close(self):
        try:
            if self._serial is not None:
                self._serial.close()
        except (serial.SerialException, OSError):
            pass
        self._serial = None

    def _run(self):
        while True:
            if self._serial is None and not self._open():
                time.sleep(RETRY_SECONDS)
                continue
            try:
                line = self._queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self._serial.reset_input_buffer()
                self._serial.write((line + "\n").encode())
                reply = self._serial.readline().decode(errors="replace").strip()
                print(f"Robot: {line} -> {reply or 'sin respuesta'}", flush=True)
            except (serial.SerialException, OSError) as e:
                print(f"Robot: se perdió la conexión: {e}", flush=True)
                self._close()
