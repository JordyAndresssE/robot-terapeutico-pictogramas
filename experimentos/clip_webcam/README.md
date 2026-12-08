# Reconocer pictogramas con CLIP (pesos abiertos)

Experimento para reemplazar a Ultralytics: reconoce el pictograma **en el
propio equipo**, sin internet, comparando lo que ve la cámara con las
imágenes de ARASAAC.

## Resultados (en el PC, CPU)

Con 499 pictogramas y "fotos simuladas" de cámara (`evaluar.py`):

| | Acierto 1er intento | Entre las 3 primeras | Tiempo |
|---|---|---|---|
| Índice con las imágenes limpias | 86,8 % | 95,6 % | 124 ms |
| **Índice + 3 versiones "de cámara" por pictograma** | **93,2 %** | **98,4 %** | **147 ms** |

La gallina que capturó el robot: **gallina** (Ultralytics había dicho "pájaro").
Fotos que no son pictogramas: similitud ≤ 0,67, por eso el mínimo es 0,80.

## Cómo armarlo

```powershell
.venv\Scripts\python.exe bajar_arasaac.py arasaac   # descarga las 500 imágenes (~5 MB)
.venv\Scripts\python.exe indexar.py                 # ~4 min, crea arasaac\indice.npz
.venv\Scripts\python.exe evaluar.py                 # mide la puntería
.venv\Scripts\python.exe reconocer.py               # prueba con la webcam (Q para salir)
```

`arasaac/seleccion_500.json` tiene los 500 elegidos: vocabulario básico (AAC),
rutinas, verbos de uso diario, sentimientos, animales, comida, ropa, higiene,
juguetes y familia.

## Licencias

- **Pictogramas:** autor Sergio Palao. Origen: ARASAAC (https://arasaac.org).
  Licencia: CC BY-NC-SA. Propiedad: Gobierno de Aragón (España).
  **No comercial:** para vender el robot hay que usar otro set de pictogramas.
  Las imágenes no se suben al repositorio.
- **CLIP** (`openai/clip-vit-base-patch32`): licencia MIT.
