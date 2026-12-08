"""Prueba de reconocimiento de pictogramas con CLIP (pesos abiertos), en el PC.

CLIP compara la imagen con cada palabra de vocabulario.txt y devuelve las
mas parecidas. No hace falta entrenar: para agregar un pictograma basta con
agregar una linea al vocabulario.

Uso (desde esta carpeta, con su entorno):
    .venv\\Scripts\\python.exe reconocer.py              # webcam
    .venv\\Scripts\\python.exe reconocer.py foto1.jpg    # imagenes sueltas

En la ventana: pon el pictograma dentro del recuadro. Tecla Q o ESC: salir.
Corre en la CPU a proposito, para parecerse a la Raspberry.
"""
import os
import sys
import time

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from transformers import CLIPModel, CLIPProcessor

MODELO = "openai/clip-vit-base-patch32"
CARPETA = os.path.dirname(os.path.abspath(__file__))
PLANTILLAS = ["a pictogram of {}", "a simple drawing of {}", "a photo of {}"]
SEGURIDAD_MINIMA = 0.35      # por debajo de esto, "no estoy seguro"
INTERVALO_S = 0.4            # cada cuanto clasificar en la webcam

torch.set_num_threads(4)


def leer_vocabulario():
    palabras, descripciones = [], []
    with open(os.path.join(CARPETA, "vocabulario.txt"), encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "|" not in linea:
                continue
            es, en = (x.strip() for x in linea.split("|", 1))
            palabras.append(es)
            descripciones.append(en)
    return palabras, descripciones


class Reconocedor:
    def __init__(self):
        t0 = time.perf_counter()
        self.modelo = CLIPModel.from_pretrained(MODELO).eval()
        self.proc = CLIPProcessor.from_pretrained(MODELO)
        self.palabras, descripciones = leer_vocabulario()
        with torch.no_grad():
            textos = [p.format(d) for d in descripciones for p in PLANTILLAS]
            ent = self.proc(text=textos, return_tensors="pt", padding=True)
            emb = self.modelo.text_projection(self.modelo.text_model(**ent).pooler_output)
            emb = emb / emb.norm(dim=-1, keepdim=True)
            # promedio de las plantillas de cada palabra
            emb = emb.reshape(len(descripciones), len(PLANTILLAS), -1).mean(dim=1)
            self.textos = emb / emb.norm(dim=-1, keepdim=True)
        print(f"Modelo listo en {time.perf_counter() - t0:.1f} s, "
              f"{len(self.palabras)} palabras", flush=True)

    def clasificar(self, imagen: Image.Image, n=3):
        t0 = time.perf_counter()
        with torch.no_grad():
            ent = self.proc(images=imagen, return_tensors="pt")
            emb = self.modelo.visual_projection(
                self.modelo.vision_model(pixel_values=ent["pixel_values"]).pooler_output)
            emb = emb / emb.norm(dim=-1, keepdim=True)
            prob = (100 * emb @ self.textos.T).softmax(dim=-1)[0]
        ms = (time.perf_counter() - t0) * 1000
        top = prob.topk(min(n, len(self.palabras)))
        return [(self.palabras[i], float(p)) for p, i in zip(top.values, top.indices)], ms


def texto_resultado(resultados):
    palabra, prob = resultados[0]
    if prob < SEGURIDAD_MINIMA:
        return "No estoy seguro"
    return palabra


def probar_imagenes(rec, rutas):
    for ruta in rutas:
        res, ms = rec.clasificar(Image.open(ruta).convert("RGB"))
        detalle = ", ".join(f"{p} {v:.0%}" for p, v in res)
        print(f"{os.path.basename(ruta)}: {texto_resultado(res)}  ({detalle})  {ms:.0f} ms", flush=True)


def dibujar(frame, caja, resultados, ms, fuente, fuente_chica):
    x0, y0, x1, y1 = caja
    cv2.rectangle(frame, (x0, y0), (x1, y1), (60, 200, 60), 3)
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width, 150), fill=(255, 246, 236))
    if resultados:
        d.text((16, 8), texto_resultado(resultados), font=fuente, fill=(45, 53, 97))
        y = 70
        for palabra, prob in resultados:
            d.text((16, y), f"{palabra}: {prob:.0%}", font=fuente_chica, fill=(80, 80, 80))
            y += 26
        d.text((img.width - 190, 110), f"{ms:.0f} ms", font=fuente_chica, fill=(200, 0, 0))
    d.text((16, img.height - 34), "Pon el pictograma en el recuadro. Q: salir",
           font=fuente_chica, fill=(255, 255, 255))
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def webcam(rec, indice=0):
    cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print("No se pudo abrir la webcam.")
        return
    try:
        fuente = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44)
        fuente_chica = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22)
    except OSError:
        fuente = fuente_chica = ImageFont.load_default()
    resultados, ms, ultimo = None, 0.0, 0.0
    tiempos = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        lado = int(min(h, w) * 0.6)
        x0, y0 = (w - lado) // 2, (h - lado) // 2 + 40
        caja = (x0, y0, x0 + lado, min(h, y0 + lado))
        if time.time() - ultimo >= INTERVALO_S:
            recorte = cv2.cvtColor(frame[caja[1]:caja[3], caja[0]:caja[2]], cv2.COLOR_BGR2RGB)
            resultados, ms = rec.clasificar(Image.fromarray(recorte))
            tiempos.append(ms)
            ultimo = time.time()
        cv2.imshow("RobotUPS - prueba CLIP", dibujar(frame, caja, resultados, ms, fuente, fuente_chica))
        if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
            break
    cap.release()
    cv2.destroyAllWindows()
    if tiempos:
        print(f"Clasificaciones: {len(tiempos)}, tiempo promedio {sum(tiempos)/len(tiempos):.0f} ms")


if __name__ == "__main__":
    reconocedor = Reconocedor()
    if len(sys.argv) > 1:
        probar_imagenes(reconocedor, sys.argv[1:])
    else:
        webcam(reconocedor)
