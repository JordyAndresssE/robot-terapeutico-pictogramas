"""Reconocedor de pictogramas con CLIP en ONNX: lo que corre en el robot.

Solo necesita onnxruntime, numpy y Pillow (nada de PyTorch). Decide igual
que reconocer.py:
  1) si la imagen se parece mucho a un pictograma de ARASAAC, responde ese;
  2) si no, compara con las palabras (fotos, objetos, otras tarjetas);
  3) si nada convence, devuelve None ("no estoy seguro").

Archivos (los genera exportar_onnx.py / indexar.py):
  clip_vision_int8.onnx   modelo de vision de CLIP, comprimido
  indice.npz              resumen de cada pictograma de ARASAAC
  indice_textos.npz       resumen de cada palabra
"""
import os
import time

import numpy as np
import onnxruntime as ort
from PIL import Image

# Mismo preprocesado que CLIPProcessor (openai/clip-vit-base-patch32)
LADO = 224
MEDIA = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
DESVIO = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)

SIMILITUD_MINIMA = 0.80   # imagen de ARASAAC (medido con evaluar.py)
SEGURIDAD_MINIMA = 0.20   # palabras: la primera debe tener al menos esto...
MARGEN_MINIMO = 0.10      # ...y sacarle esta ventaja a la segunda. Con 511 palabras
                          # la seguridad se reparte: un gato real dio 21 % contra 9 %.


def preprocesar(imagen: Image.Image) -> np.ndarray:
    """PIL RGB -> tensor 1x3x224x224 normalizado, como CLIPProcessor."""
    imagen = imagen.convert("RGB")
    ancho, alto = imagen.size
    escala = LADO / min(ancho, alto)
    nuevo = (max(LADO, round(ancho * escala)), max(LADO, round(alto * escala)))
    imagen = imagen.resize(nuevo, Image.BICUBIC)
    izq = (nuevo[0] - LADO) // 2
    arriba = (nuevo[1] - LADO) // 2
    imagen = imagen.crop((izq, arriba, izq + LADO, arriba + LADO))
    arr = np.asarray(imagen, dtype=np.float32) / 255.0
    arr = (arr - MEDIA) / DESVIO
    return arr.transpose(2, 0, 1)[np.newaxis].astype(np.float32)


class ReconocedorCLIP:
    def __init__(self, carpeta, modelo="clip_vision_int8.onnx", hilos=2):
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = hilos
        opciones.inter_op_num_threads = 1
        opciones.log_severity_level = 3
        self.sesion = ort.InferenceSession(os.path.join(carpeta, modelo), opciones,
                                           providers=["CPUExecutionProvider"])
        self.entrada = self.sesion.get_inputs()[0].name
        ind = np.load(os.path.join(carpeta, "indice.npz"))
        self.indice = ind["embeddings"].astype(np.float32)
        self.palabras_img = [str(p) for p in ind["palabras"]]
        self.textos = None
        ruta_textos = os.path.join(carpeta, "indice_textos.npz")
        if os.path.exists(ruta_textos):
            tx = np.load(ruta_textos)
            self.textos = tx["embeddings"].astype(np.float32)
            self.palabras_txt = [str(p) for p in tx["palabras"]]

    def resumen(self, imagen: Image.Image) -> np.ndarray:
        emb = self.sesion.run(None, {self.entrada: preprocesar(imagen)})[0][0]
        return emb / np.linalg.norm(emb)

    def clasificar(self, imagen: Image.Image, n=3):
        """Devuelve (palabra o None, [(palabra, puntaje)...], fuente, ms)."""
        t0 = time.perf_counter()
        emb = self.resumen(imagen)
        sims = self.indice @ emb
        mejor = {}
        for valor, palabra in zip(sims.tolist(), self.palabras_img):
            if valor > mejor.get(palabra, -1.0):
                mejor[palabra] = valor
        por_imagen = sorted(mejor.items(), key=lambda x: -x[1])[:n]
        if por_imagen[0][1] >= SIMILITUD_MINIMA or self.textos is None:
            ms = (time.perf_counter() - t0) * 1000
            ok = por_imagen[0][1] >= SIMILITUD_MINIMA
            return (por_imagen[0][0] if ok else None), por_imagen, "ARASAAC", ms
        logits = 100.0 * (self.textos @ emb)
        prob = np.exp(logits - logits.max())
        prob /= prob.sum()
        orden = np.argsort(-prob)[:n]
        por_texto = [(self.palabras_txt[i], float(prob[i])) for i in orden]
        ms = (time.perf_counter() - t0) * 1000
        ok = (por_texto[0][1] >= SEGURIDAD_MINIMA
              and por_texto[0][1] - por_texto[1][1] >= MARGEN_MINIMO)
        return (por_texto[0][0] if ok else None), por_texto, "palabras", ms
