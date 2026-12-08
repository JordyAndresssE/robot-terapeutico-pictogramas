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

## Cómo decide

1. Compara la imagen con los **499 pictogramas de ARASAAC**. Si alguno se
   parece mucho (similitud ≥ 0,80), responde ese. Pantalla: `[ARASAAC]`.
2. Si no, puede ser una **foto, un objeto real u otra tarjeta**: la compara
   con **511 palabras** (los nombres de los 499 en inglés + `vocabulario.txt`).
   Si una palabra llega al 35 %, responde esa. Pantalla: `[palabras]`.
3. Si ninguna llega, dice **"No estoy seguro"**.

## Cómo armarlo

```powershell
.venv\Scripts\python.exe bajar_arasaac.py arasaac   # descarga las 500 imágenes (~5 MB)
.venv\Scripts\python.exe indexar.py                 # ~4 min, crea los índices de imágenes y palabras
.venv\Scripts\python.exe indexar.py --solo-textos   # si solo cambiaste vocabulario.txt (segundos)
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
