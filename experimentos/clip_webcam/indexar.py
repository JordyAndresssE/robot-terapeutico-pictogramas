"""Calcula el "resumen" (embedding CLIP) de cada pictograma de ARASAAC.

Lee arasaac/seleccion_500.json y arasaac/imagenes/<id>.png, y guarda
arasaac/indice.npz. Se corre una sola vez, o cuando cambia la seleccion.

Por cada pictograma guarda varias versiones: la imagen tal cual, la imagen
mas chica con margen blanco, y VERSIONES_CAMARA "fotos simuladas" (torcidas,
borrosas, con otra luz), para parecerse a lo que ve la camara.

Uso:  .venv\\Scripts\\python.exe indexar.py
"""
import json
import os
import time

import numpy as np
import torch
from PIL import Image

from reconocer import MODELO, CARPETA, PLANTILLAS, leer_vocabulario
from transformers import CLIPModel, CLIPProcessor

ARASAAC = os.path.join(CARPETA, "arasaac")
VERSIONES_CAMARA = 3   # versiones "como las ve la camara" de cada pictograma
torch.set_num_threads(4)


def sobre_blanco(ruta, escala=1.0):
    """PNG con transparencia -> RGB sobre fondo blanco, opcionalmente con margen."""
    img = Image.open(ruta).convert("RGBA")
    fondo = Image.new("RGBA", img.size, (255, 255, 255, 255))
    img = Image.alpha_composite(fondo, img).convert("RGB")
    if escala < 1.0:
        lado = img.size[0]
        chica = img.resize((int(lado * escala), int(lado * escala)), Image.LANCZOS)
        lienzo = Image.new("RGB", (lado, lado), (255, 255, 255))
        lienzo.paste(chica, ((lado - chica.size[0]) // 2, (lado - chica.size[1]) // 2))
        img = lienzo
    return img


def sin_tildes(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", texto.lower().strip())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def textos(modelo=None, proc=None):
    """Resumen de cada PALABRA (para fotos, objetos u otras tarjetas).

    Junta el nombre en ingles de los pictogramas de ARASAAC con las
    descripciones de vocabulario.txt (estas tienen prioridad: estan
    escritas a mano y describen mejor las acciones).
    """
    modelo = modelo or CLIPModel.from_pretrained(MODELO).eval()
    proc = proc or CLIPProcessor.from_pretrained(MODELO)
    descripcion = {}
    for s in json.load(open(os.path.join(ARASAAC, "seleccion_500.json"), encoding="utf-8")):
        if s.get("ingles"):
            descripcion.setdefault(s["palabra"], s["ingles"])
    # Misma palabra con o sin tilde ("lapiz" = "lápiz"): se usa la de ARASAAC
    # con la descripcion de vocabulario.txt.
    por_clave = {sin_tildes(w): w for w in descripcion}
    for es, en in zip(*leer_vocabulario()):
        descripcion[por_clave.get(sin_tildes(es), es)] = en
    palabras = list(descripcion)
    frases = [p.format(descripcion[w]) for w in palabras for p in PLANTILLAS]
    with torch.no_grad():
        ent = proc(text=frases, return_tensors="pt", padding=True)
        e = modelo.text_projection(modelo.text_model(**ent).pooler_output)
        e = e / e.norm(dim=-1, keepdim=True)
        e = e.reshape(len(palabras), len(PLANTILLAS), -1).mean(dim=1)
        e = e / e.norm(dim=-1, keepdim=True)
    np.savez_compressed(os.path.join(ARASAAC, "indice_textos.npz"),
                        embeddings=e.numpy().astype(np.float32), palabras=np.array(palabras))
    print(f"{len(palabras)} palabras con su resumen de texto")


def main():
    from evaluar import foto_simulada, random   # import diferido: evaluar importa este modulo
    random.seed(12345)                           # distinta a la de evaluar.py (7)
    np.random.seed(12345)
    modelo = CLIPModel.from_pretrained(MODELO).eval()
    proc = CLIPProcessor.from_pretrained(MODELO)
    seleccion = json.load(open(os.path.join(ARASAAC, "seleccion_500.json"), encoding="utf-8"))
    ids, palabras, embs = [], [], []
    t0 = time.perf_counter()
    for s in seleccion:
        ruta = os.path.join(ARASAAC, "imagenes", f"{int(s['id'])}.png")
        if not os.path.exists(ruta):
            continue
        imagenes = [sobre_blanco(ruta), sobre_blanco(ruta, 0.7)]
        imagenes += [foto_simulada(ruta) for _ in range(VERSIONES_CAMARA)]
        with torch.no_grad():
            ent = proc(images=imagenes, return_tensors="pt")
            e = modelo.visual_projection(
                modelo.vision_model(pixel_values=ent["pixel_values"]).pooler_output)
            e = e / e.norm(dim=-1, keepdim=True)
        for fila in e:
            ids.append(int(s["id"]))
            palabras.append(s["palabra"])
            embs.append(fila.numpy().astype(np.float32))
    np.savez_compressed(os.path.join(ARASAAC, "indice.npz"),
                        embeddings=np.stack(embs), ids=np.array(ids),
                        palabras=np.array(palabras))
    print(f"{len(set(ids))} pictogramas, {len(embs)} resumenes en {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    import sys
    if "--solo-textos" not in sys.argv:
        main()
    textos()
