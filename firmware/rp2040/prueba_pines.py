# Prueba lenta SIN PWM: prende UN pin de motor a la vez, fijo, 8 segundos.
# Se carga temporalmente como main.py. Corre una sola vez al encender.
# LED: blanco parpadeando = espera 10 s.
#      1 parpadeo de color + color fijo = pin encendido:
#        ROJO = GP9   AMARILLO = GP10   AZUL = GP11   VERDE = GP12
#      morado = termino.
import time
import neopixel
from machine import Pin

LED = neopixel.NeoPixel(Pin(16), 1)
PINES = [(9, (80, 0, 0)), (10, (80, 60, 0)), (11, (0, 0, 80)), (12, (0, 80, 0))]
SALIDAS = {n: Pin(n, Pin.OUT, value=0) for n, _ in PINES}


def color(c):
    LED[0] = c
    LED.write()


def apagar_todo():
    for p in SALIDAS.values():
        p.value(0)


try:
    apagar_todo()
    for _ in range(10):
        color((40, 40, 40))
        time.sleep_ms(500)
        color((0, 0, 0))
        time.sleep_ms(500)
    for n, c in PINES:
        print("GP%d encendido 8 s" % n)
        color(c)
        SALIDAS[n].value(1)
        time.sleep_ms(8000)
        SALIDAS[n].value(0)
        color((0, 0, 0))
        time.sleep_ms(2000)
    color((60, 0, 80))
    print("FIN")
finally:
    apagar_todo()
