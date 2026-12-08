"""Compara la punteria del modelo ONNX exacto y del comprimido (int8).

Opciones probadas con las mismas "fotos simuladas" que evaluar.py:
  A) exacto (float32) con el indice de siempre
  B) comprimido (int8) con el indice de siempre
  C) comprimido (int8) con un indice rehecho con el mismo modelo comprimido
     (se guarda en modelos/indice_int8.npz)

Uso:  .venv\\Scripts\\python.exe evaluar_onnx.py
"""
import json
import os
import random
import shutil
import time

import numpy as np
from PIL import Image

from clip_onnx import ReconocedorCLIP
from evaluar import foto_simulada
from indexar import ARASAAC, VERSIONES_CAMARA, sobre_blanco

MODELOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos")


def preparar_carpeta(modelo, indice):
    """Junta modelo + indices en una carpeta como la que usara el robot."""
    carpeta = os.path.join(MODELOS, "prueba_" + modelo.replace(".onnx", "") + "_" + indice)
    os.makedirs(carpeta, exist_ok=True)
    origen_modelo = os.path.join(MODELOS, modelo)
    destino_modelo = os.path.join(carpeta, modelo)
    if not os.path.exists(destino_modelo):
        os.link(origen_modelo, destino_modelo) if hasattr(os, "link") else shutil.copy(origen_modelo, destino_modelo)
    fuente = os.path.join(MODELOS, "indice_int8.npz") if indice == "int8" else os.path.join(ARASAAC, "indice.npz")
    shutil.copy(fuente, os.path.join(carpeta, "indice.npz"))
    shutil.copy(os.path.join(ARASAAC, "indice_textos.npz"), os.path.join(carpeta, "indice_textos.npz"))
    return carpeta, modelo


def rehacer_indice(rec):
    random.seed(12345); np.random.seed(12345)          # misma semilla que indexar.py
    seleccion = json.load(open(os.path.join(ARASAAC, "seleccion_500.json"), encoding="utf-8"))
    ids, palabras, embs = [], [], []
    for s in seleccion:
        ruta = os.path.join(ARASAAC, "imagenes", f"{int(s['id'])}.png")
        if not os.path.exists(ruta):
            continue
        imgs = [sobre_blanco(ruta), sobre_blanco(ruta, 0.7)]
        imgs += [foto_simulada(ruta) for _ in range(VERSIONES_CAMARA)]
        for img in imgs:
            ids.append(int(s["id"])); palabras.append(s["palabra"]); embs.append(rec.resumen(img))
    np.savez_compressed(os.path.join(MODELOS, "indice_int8.npz"), embeddings=np.stack(embs).astype(np.float32),
                        ids=np.array(ids), palabras=np.array(palabras))


def medir(carpeta, modelo):
    rec = ReconocedorCLIP(carpeta, modelo, hilos=4)
    random.seed(7); np.random.seed(7)                  # misma semilla que evaluar.py
    seleccion = json.load(open(os.path.join(ARASAAC, "seleccion_500.json"), encoding="utf-8"))
    aciertos = dudas = total = 0; tiempos = []
    for s in seleccion:
        ruta = os.path.join(ARASAAC, "imagenes", f"{int(s['id'])}.png")
        if not os.path.exists(ruta):
            continue
        img = foto_simulada(ruta)
        t0 = time.perf_counter(); palabra, _, _, _ = rec.clasificar(img); tiempos.append(time.perf_counter() - t0)
        total += 1; aciertos += palabra == s["palabra"]; dudas += palabra is None
    return aciertos / total, dudas / total, np.mean(tiempos[5:]) * 1000


def main():
    rec_int8 = ReconocedorCLIP(*preparar_carpeta("clip_vision_int8.onnx", "normal"), hilos=4)
    rehacer_indice(rec_int8)
    for nombre, modelo, indice in [("A) exacto + indice normal", "clip_vision.onnx", "normal"),
                                   ("B) comprimido + indice normal", "clip_vision_int8.onnx", "normal"),
                                   ("C) comprimido + indice comprimido", "clip_vision_int8.onnx", "int8")]:
        acierto, duda, ms = medir(*preparar_carpeta(modelo, indice))
        print(f"{nombre}: acierto {acierto:.1%} | 'no estoy seguro' {duda:.1%} | {ms:.0f} ms", flush=True)


if __name__ == "__main__":
    main()
