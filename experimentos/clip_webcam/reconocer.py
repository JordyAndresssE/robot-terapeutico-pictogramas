"""Prueba de reconocimiento de pictogramas con CLIP (pesos abiertos), en el PC.

CLIP compara la imagen con cada palabra de vocabulario.txt y devuelve las
mas parecidas. No hace falta entrenar: para agregar un pictograma basta con
agregar una linea al vocabulario.

Uso (desde esta carpeta, con su entorno):
    .venv\\Scripts\\python.exe reconocer.py              # webcam
    .venv\\Scripts\\python.exe reconocer.py foto1.jpg    # imagenes sueltas

Si existe arasaac/indice.npz (ver indexar.py) compara con las imagenes de
ARASAAC; si no, o con --vocabulario, con las palabras de vocabulario.txt.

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
SEGURIDAD_MINIMA = 0.35      # modo vocabulario: por debajo, "no estoy seguro"
SIMILITUD_MINIMA = 0.80      # modo ARASAAC: medido con evaluar.py (aciertos >= 0.87,
                             # fotos que no son pictogramas <= 0.67)
INDICE = os.path.join(CARPETA, "arasaac", "indice.npz")
INDICE_TEXTOS = os.path.join(CARPETA, "arasaac", "indice_textos.npz")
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
        self.fuente = ""
        self.modelo = CLIPModel.from_pretrained(MODELO).eval()
        self.proc = CLIPProcessor.from_pretrained(MODELO)
        self.modo = "arasaac" if os.path.exists(INDICE) and "--vocabulario" not in sys.argv else "vocabulario"
        self.minimo = SIMILITUD_MINIMA if self.modo == "arasaac" else SEGURIDAD_MINIMA
        if self.modo == "arasaac":
            # Compara con las imagenes de ARASAAC (ver indexar.py)
            ind = np.load(INDICE)
            self.indice = torch.from_numpy(ind["embeddings"])
            self.palabras = [str(p) for p in ind["palabras"]]
            # Y con palabras, para fotos, objetos u otras tarjetas (ver indexar.py)
            self.textos = None
            if os.path.exists(INDICE_TEXTOS):
                tx = np.load(INDICE_TEXTOS)
                self.textos = torch.from_numpy(tx["embeddings"])
                self.palabras_texto = [str(p) for p in tx["palabras"]]
            print(f"Modelo listo en {time.perf_counter() - t0:.1f} s, "
                  f"{len(set(self.palabras))} pictogramas de ARASAAC"
                  + (f" + {len(self.palabras_texto)} palabras" if self.textos is not None else ""),
                  flush=True)
            return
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
            if self.modo == "arasaac":
                sims = (emb @ self.indice.T)[0]
                if self.textos is not None:
                    prob_texto = (100 * emb @ self.textos.T).softmax(dim=-1)[0]
            else:
                prob = (100 * emb @ self.textos.T).softmax(dim=-1)[0]
        ms = (time.perf_counter() - t0) * 1000
        if self.modo == "arasaac":
            mejor = {}                       # la mejor version de cada pictograma
            for valor, palabra in zip(sims.tolist(), self.palabras):
                if valor > mejor.get(palabra, -1.0):
                    mejor[palabra] = valor
            por_imagen = sorted(mejor.items(), key=lambda x: -x[1])[:n]
            # 1) Se parece mucho a un pictograma de ARASAAC: se usa ese.
            # 2) Si no, puede ser una foto, un objeto u otra tarjeta: palabras.
            if por_imagen[0][1] >= SIMILITUD_MINIMA or self.textos is None:
                self.fuente, self.minimo = "ARASAAC", SIMILITUD_MINIMA
                return por_imagen, ms
            top = prob_texto.topk(min(n, len(self.palabras_texto)))
            self.fuente, self.minimo = "palabras", SEGURIDAD_MINIMA
            return [(self.palabras_texto[i], float(p)) for p, i in zip(top.values, top.indices)], ms
        self.fuente = "palabras"
        top = prob.topk(min(n, len(self.palabras)))
        return [(self.palabras[i], float(p)) for p, i in zip(top.values, top.indices)], ms


def texto_resultado(resultados, minimo=SEGURIDAD_MINIMA):
    palabra, prob = resultados[0]
    if prob < minimo:
        return "No estoy seguro"
    return palabra


def probar_imagenes(rec, rutas):
    for ruta in rutas:
        res, ms = rec.clasificar(Image.open(ruta).convert("RGB"))
        detalle = ", ".join(f"{p} {v:.0%}" for p, v in res)
        print(f"{os.path.basename(ruta)}: {texto_resultado(res, rec.minimo)}  ({detalle})  {ms:.0f} ms  [{rec.fuente}]", flush=True)


def dibujar(frame, caja, resultados, ms, fuente, fuente_chica, minimo, origen=""):
    x0, y0, x1, y1 = caja
    cv2.rectangle(frame, (x0, y0), (x1, y1), (60, 200, 60), 3)
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width, 150), fill=(255, 246, 236))
    if resultados:
        d.text((16, 8), texto_resultado(resultados, minimo), font=fuente, fill=(45, 53, 97))
        y = 70
        for palabra, prob in resultados:
            d.text((16, y), f"{palabra}: {prob:.0%}", font=fuente_chica, fill=(80, 80, 80))
            y += 26
        d.text((img.width - 330, 110), f"{ms:.0f} ms {origen}", font=fuente_chica, fill=(200, 0, 0))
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
        cv2.imshow("RobotUPS - prueba CLIP", dibujar(frame, caja, resultados, ms, fuente, fuente_chica, rec.minimo, rec.fuente))
        if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
            break
    cap.release()
    cv2.destroyAllWindows()
    if tiempos:
        print(f"Clasificaciones: {len(tiempos)}, tiempo promedio {sum(tiempos)/len(tiempos):.0f} ms")


if __name__ == "__main__":
    reconocedor = Reconocedor()
    fotos = [a for a in sys.argv[1:] if not a.startswith("--")]
    if fotos:
        probar_imagenes(reconocedor, fotos)
    else:
        webcam(reconocedor)
