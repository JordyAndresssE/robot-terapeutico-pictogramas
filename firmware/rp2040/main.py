# RobotUPS - firmware de la RP2040-Zero (MicroPython)
#
# La Raspberry Pi decide QUÉ hacer (la emoción); esta placa decide CÓMO
# moverse. Recibe órdenes de texto, una por línea, por dos caminos a la vez:
#   - USB (consola de Thonny en el PC), para probar.
#   - UART0 (GP0 TX / GP1 RX, conector J2), para la Raspberry Pi.
#
# Órdenes (mayúsculas o minúsculas):
#   PING             -> responde "OK RobotUPS"
#   E <emocion>      -> baile de la emoción: happy sad angry bored relaxed surprised neutral
#   M <izq> <der>    -> mover las ruedas, velocidad -100..100 (se detiene solo
#                       si no recibe otra orden en 1 segundo)
#   S                -> detener todo
#   V <grados> [vel] -> mover la cabeza, entre HEAD_MIN y HEAD_MAX, suave (vel en °/s)
#   T A | T B [vel]  -> probar un motor: 1 s adelante, 1 s atrás (vel por defecto 50)
#   I                -> leer el MPU6050 (aceleración en g e inclinación)
#   HELP             -> lista de órdenes
#
# Seguridad (lo usan niños):
#   - Velocidad máxima limitada (MAX_SPEED).
#   - Con "M", si no llega otra orden en WATCHDOG_MS, se detiene.
#   - Si el MPU6050 detecta que el robot está volcado, apaga los motores.

import sys
import time
import select
import neopixel
from machine import Pin, PWM, UART, SoftI2C

# ----------------------------------------------------------------------
# CONFIGURACIÓN (ajustar después de las pruebas con "T A" y "T B")
# ----------------------------------------------------------------------
# Pines según el esquema de la placa (RZ7886: BI = atrás, FI = adelante)
MOTOR_A_BI, MOTOR_A_FI = 10, 9    # PWMA1, PWMA2 -> U2 -> P1
MOTOR_B_BI, MOTOR_B_FI = 12, 11   # PWMB1, PWMB2 -> U5 -> P2
PIN_SERVO = 6
PIN_SDA, PIN_SCL = 8, 7           # buses I2C distintos en hardware: se usa SoftI2C
PIN_TX, PIN_RX = 0, 1
PIN_LED = 16                      # LED RGB integrado de la RP2040-Zero

LEFT_IS_A = True      # False si el motor A resulta ser el derecho
INVERT_A = False      # True si el motor A gira al revés
INVERT_B = False      # True si el motor B gira al revés
LED_SWAP_RG = False   # True si "E angry" se ve verde en vez de rojo

MAX_SPEED = 70        # % máximo permitido
MIN_SPEED = 35        # % mínimo: con menos, el motor solo zumba y no gira (probado)
KICK_SPEED = 70       # impulso al arrancar desde quieto o al cambiar de sentido
KICK_MS = 80
PWM_FREQ = 1000       # Hz: a 20 kHz los motores no se movian con el RZ7886
WATCHDOG_MS = 1000
TILT_LIMIT = 0.5      # si la gravedad en Z baja de 0.5 g, el robot está volcado
UART_BAUD = 115200

# ----------------------------------------------------------------------
# Bailes de cada emoción: lista de (izquierda, derecha, milisegundos)
# ----------------------------------------------------------------------
# Alturas de la cabeza, en grados del servo (número más alto = más ARRIBA)
HEAD_MIN = 40
HEAD_CENTER = 160     # mirando al frente: ahí descansa
HEAD_MAX = 168        # el máximo real es 171; se deja margen para no empujar el tope

# Ruedas: (izquierda, derecha, milisegundos)
DANCES = {
    "happy":     [(45, -45, 180), (-45, 45, 180)] * 3,
    "sad":       [(-35, -35, 1000)],
    "angry":     [(60, 60, 250), (0, 0, 100), (-60, -60, 250), (0, 0, 100)] * 2,
    "bored":     [(35, -35, 350), (0, 0, 500), (-35, 35, 350)],
    "relaxed":   [(35, -35, 1200)],
    "surprised": [(-60, -60, 300), (0, 0, 150), (35, 35, 200)],
    "neutral":   [],
}

# Cabeza, al mismo tiempo que las ruedas pero a su propio ritmo:
# (altura, velocidad en °/s, milisegundos que se queda ahí)
HEAD_MOVES = {
    "happy":     [(40, 160, 150), (168, 160, 150)] * 3 + [(160, 40, 0)],   # dice que sí
    "sad":       [(40, 40, 1500), (160, 50, 0)],                           # baja lento y vuelve
    "angry":     [(100, 250, 80), (160, 250, 80)] * 4,                     # cabezazos
    "bored":     [(130, 40, 500), (100, 40, 500), (70, 40, 1000), (160, 100, 0)],  # se duerme
    "relaxed":   [(110, 36, 300), (160, 36, 300)] * 2,                     # respira tranquilo
    "surprised": [(110, 125, 150), (168, 330, 1300), (160, 50, 0)],        # sube de golpe
    "neutral":   [(160, 60, 0)],
}

HEAD_RELEASE_MS = 500 # quieta este tiempo, el servo deja de hacer fuerza (0 = sostener siempre)
HEAD_SPEED = 200      # °/s por defecto: se mueve suave, nunca de golpe
HEAD_SLOW = 60        # °/s para volver al centro al terminar

COLORS = {
    "happy": (255, 180, 0),
    "sad": (0, 60, 255),
    "angry": (255, 0, 0),
    "bored": (90, 90, 90),
    "relaxed": (0, 200, 80),
    "surprised": (170, 0, 255),
    "neutral": (40, 40, 40),
}


# ----------------------------------------------------------------------
# Hardware
# ----------------------------------------------------------------------
class Motor:
    """Un canal del RZ7886: PWM en FI = adelante, PWM en BI = atrás."""

    def __init__(self, pin_bi, pin_fi, inverted=False):
        self.bi = PWM(Pin(pin_bi))
        self.fi = PWM(Pin(pin_fi))
        self.bi.freq(PWM_FREQ)
        self.fi.freq(PWM_FREQ)
        self.inverted = inverted
        self.current = 0
        self.set(0)

    def set(self, speed):
        speed = max(-MAX_SPEED, min(MAX_SPEED, int(speed)))
        if 0 < abs(speed) < MIN_SPEED:
            speed = MIN_SPEED if speed > 0 else -MIN_SPEED
        self.current = speed
        if self.inverted:
            speed = -speed
        duty = int(abs(speed) * 65535 / 100)
        if speed > 0:
            self.bi.duty_u16(0)
            self.fi.duty_u16(duty)
        elif speed < 0:
            self.fi.duty_u16(0)
            self.bi.duty_u16(duty)
        else:
            self.fi.duty_u16(0)   # ambos en 0: rueda libre
            self.bi.duty_u16(0)


class Servo:
    def __init__(self, pin):
        self.pwm = PWM(Pin(pin))
        self.pwm.freq(50)
        self.angle = None

    def set(self, angle):
        angle = max(0, min(180, int(angle)))
        # 0.5 ms .. 2.5 ms dentro de un periodo de 20 ms
        pulse_us = 500 + angle * 2000 // 180
        self.pwm.duty_u16(pulse_us * 65535 // 20000)
        self.angle = angle

    def release(self):
        """Sin pulsos: el servo deja de hacer fuerza y se enfría."""
        self.pwm.duty_u16(0)
        self.angle = None


class IMU:
    """MPU6050 mínimo: solo acelerómetro, para saber si el robot se volcó."""
    ADDR = 0x68

    def __init__(self, i2c):
        self.i2c = i2c
        self.ok = False
        try:
            self.i2c.writeto_mem(self.ADDR, 0x6B, b"\x00")  # despertar
            self.ok = True
        except OSError:
            pass

    def accel(self):
        data = self.i2c.readfrom_mem(self.ADDR, 0x3B, 6)
        values = []
        for i in (0, 2, 4):
            v = (data[i] << 8) | data[i + 1]
            if v > 32767:
                v -= 65536
            values.append(v / 16384)  # rango por defecto: +-2 g
        return values


class Led:
    def __init__(self, pin):
        self.np = neopixel.NeoPixel(Pin(pin), 1)

    def set(self, rgb):
        r, g, b = rgb
        self.np[0] = (g, r, b) if LED_SWAP_RG else (r, g, b)
        self.np.write()


# ----------------------------------------------------------------------
# Robot
# ----------------------------------------------------------------------
class Robot:
    def __init__(self):
        motor_a = Motor(MOTOR_A_BI, MOTOR_A_FI, INVERT_A)
        motor_b = Motor(MOTOR_B_BI, MOTOR_B_FI, INVERT_B)
        self.left, self.right = (motor_a, motor_b) if LEFT_IS_A else (motor_b, motor_a)
        self.motor_a, self.motor_b = motor_a, motor_b
        self.servo = Servo(PIN_SERVO)
        self.imu = IMU(SoftI2C(sda=Pin(PIN_SDA), scl=Pin(PIN_SCL), freq=400000))
        self.led = Led(PIN_LED)
        self.steps = []          # pasos pendientes del baile
        # Cabeza: posición actual y objetivo; update() la acerca de a poco
        self.head = float(HEAD_CENTER)
        self.head_target = float(HEAD_CENTER)
        self.head_speed = HEAD_SLOW
        self.head_last = time.ticks_ms()
        self.head_moved = self.head_last   # último momento en que se movió
        self.head_moves = []     # movimientos de cabeza pendientes
        self.head_wait = 0       # pausa al llegar a la altura actual
        self.servo.set(HEAD_CENTER)
        self.step_end = 0
        self.manual_until = 0    # vigilancia de la orden "M"
        self.tipped = False
        self.next_imu = 0

    # --- movimiento
    def drive(self, left, right):
        if self.tipped:
            left = right = 0
        # Impulso: una rueda que arranca desde quieta o cambia de sentido
        # recibe KICK_SPEED un instante; las dos a la vez, para ir parejas.
        kick = False
        for motor, target in ((self.left, left), (self.right, right)):
            if target and (motor.current == 0 or (motor.current > 0) != (target > 0)):
                motor.set(KICK_SPEED if target > 0 else -KICK_SPEED)
                kick = True
        if kick:
            fin = time.ticks_add(time.ticks_ms(), KICK_MS)
            while time.ticks_diff(fin, time.ticks_ms()) > 0:
                self._mover_cabeza(time.ticks_ms())   # la cabeza no se frena
                time.sleep_ms(5)
        self.left.set(left)
        self.right.set(right)

    def stop(self):
        self.steps = []
        self.manual_until = 0
        self.head_moves = []
        self.head_wait = 0
        self.look(self.head)     # se queda donde está
        self.drive(0, 0)

    def look(self, angle, speed=HEAD_SPEED):
        """Pide a la cabeza ir a 'angle' a 'speed' °/s, dentro de los límites."""
        self.head_target = float(max(HEAD_MIN, min(HEAD_MAX, int(angle))))
        self.head_speed = max(10, int(speed))
        return int(self.head_target)

    def _mover_cabeza(self, now):
        dt = time.ticks_diff(now, self.head_last)
        self.head_last = now
        falta = self.head_target - self.head
        if falta == 0 and self.head_moves:
            if time.ticks_diff(now, self.head_moved) >= self.head_wait:
                altura, vel, self.head_wait = self.head_moves.pop(0)
                self.look(altura, vel)
            return
        if falta == 0:
            if (HEAD_RELEASE_MS and self.servo.angle is not None
                    and time.ticks_diff(now, self.head_moved) >= max(HEAD_RELEASE_MS, self.head_wait)):
                self.servo.release()
            return
        self.head_moved = now
        if dt <= 0:
            return
        paso = self.head_speed * dt / 1000
        self.head = self.head_target if abs(falta) <= paso else self.head + (paso if falta > 0 else -paso)
        angulo = int(round(self.head))
        if angulo != self.servo.angle:
            self.servo.set(angulo)

    def emotion(self, name):
        if name not in DANCES:
            return False
        self.stop()
        self.led.set(COLORS[name])
        self.steps = list(DANCES[name])
        self.head_moves = list(HEAD_MOVES[name])
        self.step_end = 0
        return True

    def manual(self, left, right):
        self.steps = []
        self.manual_until = time.ticks_add(time.ticks_ms(), WATCHDOG_MS)
        self.drive(left, right)

    def test_motor(self, which, speed=50):
        motor = self.motor_a if which == "A" else self.motor_b
        self.stop()
        motor.set(speed)
        time.sleep_ms(1000)
        motor.set(0)
        time.sleep_ms(300)
        motor.set(-speed)
        time.sleep_ms(1000)
        motor.set(0)

    # --- se llama muchas veces por segundo
    def update(self):
        now = time.ticks_ms()

        if self.manual_until and time.ticks_diff(now, self.manual_until) > 0:
            self.manual_until = 0
            self.drive(0, 0)           # no llegaron más órdenes: frenar

        if self.steps and time.ticks_diff(now, self.step_end) >= 0:
            left, right, ms = self.steps.pop(0)
            self.drive(left, right)
            self.step_end = time.ticks_add(time.ticks_ms(), ms)
        elif not self.steps and self.step_end and time.ticks_diff(now, self.step_end) >= 0:
            self.step_end = 0
            self.drive(0, 0)           # terminó el baile

        self._mover_cabeza(time.ticks_ms())

        if self.imu.ok and time.ticks_diff(now, self.next_imu) >= 0:
            self.next_imu = time.ticks_add(now, 100)
            try:
                _, _, az = self.imu.accel()
                tipped = az < TILT_LIMIT
                if tipped and not self.tipped:
                    self.stop()
                    self.led.set((255, 0, 0))
                self.tipped = tipped
            except OSError:
                pass

    # --- órdenes de texto
    def handle(self, line):
        parts = line.strip().split()
        if not parts:
            return None
        cmd = parts[0].upper()
        try:
            if cmd == "PING":
                return "OK RobotUPS"
            if cmd == "S":
                self.stop()
                self.look(HEAD_CENTER, HEAD_SLOW)
                return "OK S"
            if cmd == "E" and len(parts) == 2:
                name = parts[1].lower()
                return "OK E " + name if self.emotion(name) else "ERR emocion desconocida"
            if cmd == "M" and len(parts) == 3:
                self.manual(int(parts[1]), int(parts[2]))
                return "OK M"
            if cmd == "V" and len(parts) in (2, 3):
                vel = int(parts[2]) if len(parts) == 3 else HEAD_SPEED
                self.head_moves = []
                self.head_wait = 0
                return "OK V %d" % self.look(int(parts[1]), vel)
            if cmd == "T" and len(parts) in (2, 3) and parts[1].upper() in ("A", "B"):
                speed = int(parts[2]) if len(parts) == 3 else 50
                self.test_motor(parts[1].upper(), speed)
                return "OK T %s %d" % (parts[1].upper(), min(abs(speed), MAX_SPEED))
            if cmd == "I":
                if not self.imu.ok:
                    return "ERR MPU6050 no encontrado"
                ax, ay, az = self.imu.accel()
                return "I %.2f %.2f %.2f %s" % (ax, ay, az, "VOLCADO" if self.tipped else "OK")
            if cmd in ("HELP", "?"):
                return "Ordenes: PING, E <emocion>, M <izq> <der>, S, V <grados>, T A|B [vel], I"
        except ValueError:
            return "ERR numero invalido"
        return "ERR orden desconocida: " + line.strip()


# ----------------------------------------------------------------------
# Programa principal
# ----------------------------------------------------------------------
def main():
    robot = Robot()
    uart = UART(0, baudrate=UART_BAUD, tx=Pin(PIN_TX), rx=Pin(PIN_RX))
    usb = select.poll()
    usb.register(sys.stdin, select.POLLIN)
    usb_buf = ""
    uart_buf = b""

    robot.led.set(COLORS["neutral"])
    print("RobotUPS listo. MPU6050:", "OK" if robot.imu.ok else "NO ENCONTRADO")
    print("Escribe HELP para ver las ordenes.")

    while True:
        # Órdenes desde el USB (consola de Thonny)
        while usb.poll(0):
            ch = sys.stdin.read(1)
            if ch in ("\n", "\r"):
                reply = robot.handle(usb_buf)
                usb_buf = ""
                if reply:
                    print(reply)
            else:
                usb_buf += ch

        # Órdenes desde la Raspberry Pi (UART)
        if uart.any():
            uart_buf += uart.read()
            while b"\n" in uart_buf:
                line, uart_buf = uart_buf.split(b"\n", 1)
                reply = robot.handle(line.decode("utf-8", "ignore"))
                if reply:
                    uart.write(reply + "\n")
            if len(uart_buf) > 200:   # basura sin fin de línea
                uart_buf = b""

        robot.update()
        time.sleep_ms(5)


main()
