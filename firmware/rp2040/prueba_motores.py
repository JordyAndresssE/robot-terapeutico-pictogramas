# Diagnostico de motores SIN USB. Se carga temporalmente como main.py.
# Espera 10 s, arranca cada motor de a poco y anota cada paso en diag.txt.
# Si un paso con motor quedo a medias (reinicio), NO vuelve a mover: LED rojo.
# LED: blanco = espera, azul = motor A (P1), verde = motor B (P2),
#      morado = termino, rojo = se corto moviendo, amarillo = se corta en la espera.
import time
import machine
import neopixel
from machine import Pin, PWM

MAXIMO = 60          # %
LOG = "diag.txt"
LED = neopixel.NeoPixel(Pin(16), 1)


def canal(pin):
    p = PWM(Pin(pin))
    p.freq(1000)
    p.duty_u16(0)
    return p


# Mismos pines que main.py: (BI, FI). Lo primero es dejarlos apagados.
A = (canal(10), canal(9))
B = (canal(12), canal(11))


def parar():
    for p in A + B:
        p.duty_u16(0)


def color(r, g, b):
    LED[0] = (r, g, b)
    LED.write()


def leer():
    try:
        with open(LOG) as f:
            return f.read().split("\n")[:-1]
    except OSError:
        return []


def anotar(texto):           # siempre con los motores apagados
    with open(LOG, "a") as f:
        f.write(texto + "\n")


def mover(motor, nombre):
    bi, fi = motor
    for pin, sentido in ((fi, "FI"), (bi, "BI")):
        anotar("MOTOR " + nombre + " " + sentido)
        for pct in range(10, MAXIMO + 1, 2):
            pin.duty_u16(pct * 65535 // 100)
            time.sleep_ms(60)
        time.sleep_ms(700)
        parar()
        time.sleep_ms(800)


def main():
    previo = leer()
    while "FIN" in previo:       # solo importa lo anotado tras la ultima prueba completa
        previo = previo[previo.index("FIN") + 1:]
    if len(previo) < 60:
        anotar("ARRANQUE causa=%d" % machine.reset_cause())
    if any(x.startswith("MOTOR") for x in previo):
        color(80, 0, 0)
        return
    if len([x for x in previo if x.startswith("ARRANQUE")]) >= 4:
        color(80, 50, 0)
        return
    for _ in range(10):
        color(40, 40, 40)
        time.sleep_ms(500)
        color(0, 0, 0)
        time.sleep_ms(500)
    color(0, 0, 80)
    mover(A, "A")
    time.sleep_ms(1500)
    color(0, 80, 0)
    mover(B, "B")
    anotar("FIN")
    color(60, 0, 80)


try:
    main()
finally:
    parar()
