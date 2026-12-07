# RP2040-Zero: guía paso a paso

La RP2040 son los "músculos" del robot: mueve los dos motores, el servo y lee
el MPU6050. La Raspberry Pi solo le dice qué emoción mostrar (`E happy`) y
ella hace el movimiento.

Se avanza **de a un paso**: no pases al siguiente hasta que el anterior funcione.

| Paso | Qué se conecta | Riesgo |
|---|---|---|
| 1. Instalar MicroPython | Solo la RP2040 al PC por USB | Ninguno |
| 2. Cargar el programa | Solo la RP2040 al PC por USB | Ninguno |
| 3. LED y sensor | Placa completa, solo USB | Ninguno |
| 4. Motores | 5 V del regulador en CN3, **ruedas en el aire** | Bajo |
| 5. Emociones | Robot en el piso | Bajo |
| 6. Conectar a la Raspberry | 3 cables (TX, RX, GND) | Revisar bien los cables |

---

## Paso 1: instalar MicroPython (una sola vez)

1. Descarga el archivo `.uf2` más reciente de **Raspberry Pi Pico** desde
   <https://micropython.org/download/RPI_PICO/>. Sirve para la RP2040-Zero.
2. **Mantén apretado el botón BOOT** de la RP2040-Zero y, sin soltarlo,
   conéctala al PC con el cable USB-C. Después suelta el botón.
3. En el PC aparece una memoria USB llamada **RPI-RP2**.
4. Arrastra el archivo `.uf2` a esa memoria. La placa se reinicia sola y la
   memoria desaparece: eso significa que salió bien.

## Paso 2: cargar el programa con Thonny

1. Instala **Thonny** en el PC: <https://thonny.org>.
2. En Thonny: **Herramientas → Opciones → Intérprete** y elige
   **MicroPython (Raspberry Pi Pico)**. En "Puerto", elige el que aparece
   (por ejemplo `COM5`).
3. Abre el archivo `firmware/rp2040/main.py` de este repositorio.
4. **Archivo → Guardar como… → Raspberry Pi Pico** y guárdalo con el nombre
   exacto `main.py`. Así se ejecuta solo cada vez que la placa recibe corriente.
5. Presiona el botón **Detener/Reiniciar** (o `Ctrl + D`). Abajo, en la consola,
   debe aparecer:

   ```
   RobotUPS listo. MPU6050: OK
   Escribe HELP para ver las ordenes.
   ```

   El LED de la placa se enciende de color blanco suave.

### Alternativa sin Thonny

Con la placa conectada por USB y Thonny cerrado, desde PowerShell en la carpeta del repo:

```powershell
.\firmware\rp2040\subir.ps1 -Port COM4
```

El script sube `main.py`, comprueba que quedó idéntico, reinicia la placa y
termina mostrando `OK RobotUPS`. El número de puerto (`COM4`) aparece en el
Administrador de dispositivos, en "Puertos (COM y LPT)".

> Si una carga se corta a la mitad, desconecta y vuelve a conectar la placa
> antes de reintentar. Un intento cortado puede dejar `main.py` vacío al reiniciar.

## Paso 3: probar sin motores (solo USB)

Escribe estas órdenes en la consola de Thonny y presiona Enter:

| Escribe | Debe pasar |
|---|---|
| `PING` | Responde `OK RobotUPS` |
| `E happy` | El LED se pone amarillo |
| `E sad` | El LED se pone azul |
| `I` | Muestra tres números, por ejemplo `I 0.01 -0.02 0.98 OK`. El último (Z) debe estar cerca de 1 con la placa acostada |
| `V 90` | Si el servo está conectado y tiene sus 5 V, se mueve al centro |

Si dice `MPU6050: NO ENCONTRADO`, revisa las soldaduras del MPU6050. Igual
puedes seguir: el robot funciona sin él, solo pierde la protección contra vuelcos.

Si en `E angry` el LED sale verde en vez de rojo, cambia `LED_SWAP_RG` en `main.py`
(de `False` a `True` o al revés). En la placa del robot ya quedó en `False`.

## Paso 4: probar los motores (ruedas en el aire)

1. **Pon el robot encima de algo para que las ruedas no toquen la mesa.**
2. Alimenta **CN3 con 5 V** desde la salida del regulador XY-3606.
   **Nunca conectes los 12 V de la batería directo a CN3:** en el esquema esa
   línea es "5v" y también llega al servo (J1).
3. Con el USB conectado, escribe:
   - `T A` → un motor gira 1 s hacia adelante y 1 s hacia atrás. Si no alcanza a arrancar, prueba con más fuerza: `T A 65`.
   - `T B` → el otro motor hace lo mismo.
4. Anota qué rueda se movió y hacia dónde fue primero. Luego ajusta al inicio
   de `main.py` y vuelve a guardar en la placa:
   - Si `T A` movió la rueda **derecha**: `LEFT_IS_A = False`.
   - Si una rueda fue **primero hacia atrás**: `INVERT_A = True` o `INVERT_B = True`.
5. Comprueba con `M 40 40` (ambas ruedas adelante por 1 segundo) y
   `M 40 -40` (gira).

> La placa recibe 3,3 V del MP2315 cuando la batería está puesta, y la
> RP2040-Zero también se alimenta desde el USB. Pregúntale a Cristhian si la
> placa está pensada para tener **USB y batería a la vez**. Si no, haz las
> pruebas de motores desconectando el USB después de cargar el programa.

### Pruebas de motores sin USB

Estos programas se cargan **temporalmente** en lugar de `main.py`, para
probar los motores solo con la batería (USB desconectado). Después hay que
volver a cargar `main.py`:

```powershell
.\firmware\rp2040\subir.ps1 -Port COM4 -Source .\firmware\rp2040\prueba_pines.py
```

| Archivo | Qué hace |
|---|---|
| `prueba_pines.py` | Prende un pin a la vez, fijo, 8 s cada uno. LED rojo, amarillo, azul y verde |
| `prueba_motores.py` | Arranca cada motor de a poco con PWM y anota cada paso en `diag.txt` |

> No dejes estas pruebas corriendo **solo con el USB**: sin la batería, el
> motor intenta alimentarse desde los pines de la RP2040 y la reinicia.

**Resultado en el robot:** el motor A (P1) es la rueda izquierda, GP9 y GP11
mueven hacia adelante, y el PWM funciona a 1 000 Hz (a 20 kHz no se movían).

## Paso 5: emociones (robot en el piso, lejos del borde de la mesa)

| Orden | Movimiento | Color del LED |
|---|---|---|
| `E happy` | Se menea a los lados | Amarillo |
| `E sad` | Retrocede despacio | Azul |
| `E angry` | Sacude adelante y atrás | Rojo |
| `E bored` | Gira poquito a un lado y al otro | Gris |
| `E relaxed` | Gira lento | Verde |
| `E surprised` | Salta hacia atrás | Morado |
| `E neutral` | Quieto | Blanco suave |

Los bailes están en `DANCES` dentro de `main.py`: cada paso es
`(rueda izquierda, rueda derecha, milisegundos)`, con velocidades de -100 a 100.

**Seguridad incluida:**
- Velocidad máxima del 70 % (`MAX_SPEED`).
- Con `M`, si no llega otra orden en 1 segundo, se detiene.
- Si el MPU6050 detecta que el robot está volcado, apaga los motores y el LED
  se pone rojo.

## Paso 6: conectar a la Raspberry Pi (al final)

Solo **3 cables**, desde el conector **J2** de la placa:

| J2 (RP2040) | Raspberry Pi 5 |
|---|---|
| Pin 1: TX (GP0) | **Pin 10**: GPIO15 (RX) |
| Pin 2: RX (GP1) | **Pin 8**: GPIO14 (TX) |
| Pin 3: 3,3 V | **No conectar** |
| Pin 4: GND | **Pin 6**: GND |

**No conectes el 3,3 V de J2 a la Raspberry:** cada placa tiene su propia
fuente, y unir dos fuentes puede dañarlas.

Antes de conectar, en la Raspberry hay que liberar el puerto serie, que hoy
usa la consola de Linux, e instalar `pyserial`. Ese paso lo hacemos juntos.
