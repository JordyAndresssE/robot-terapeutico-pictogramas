"""Mide la punteria del indice de ARASAAC con "fotos simuladas" de camara.

A cada pictograma lo pone en una tarjeta con borde, sobre un fondo, lo
tuerce, lo desenfoca, cambia la luz y lo comprime como JPEG; luego busca
cual pictograma del indice se parece mas. Tambien prueba fotos que NO son
pictogramas, para elegir el minimo de seguridad.

Uso:  .venv\\Scripts\\python.exe evaluar.py [fotos_que_no_son_pictogramas...]
"""
import io
import json
import os
import random
import sys
import time

import numpy as np
import torch
from PIL import Image, ImageEnhance, ImageFilter

from indexar import ARASAAC, sobre_blanco
from reconocer import MODELO
from transformers import CLIPModel, CLIPProcessor

torch.set_num_threads(4)


def foto_simulada(ruta):
    pic = sobre_blanco(ruta).resize((240, 240), Image.LANCZOS)
    tarjeta = Image.new("RGB", (280, 280), (20, 20, 20))           # borde negro
    tarjeta.paste(Image.new("RGB", (264, 264), (255, 255, 255)), (8, 8))
    tarjeta.paste(pic, (20, 20))
    fondo = Image.new("RGB", (400, 400), tuple(random.randint(60, 200) for _ in range(3)))
    t = tarjeta.rotate(random.uniform(-12, 12), expand=True, fillcolor=fondo.getpixel((0, 0)))
    escala = random.uniform(0.75, 1.15)
    t = t.resize((int(t.width * escala), int(t.height * escala)))
    fondo.paste(t, ((400 - t.width) // 2 + random.randint(-20, 20),
                    (400 - t.height) // 2 + random.randint(-20, 20)))
    img = fondo.filter(ImageFilter.GaussianBlur(random.uniform(0, 1.6)))
    img = ImageEnhance.Brightness(img).enhance(random.uniform(0.6, 1.3))
    img = ImageEnhance.Contrast(img).enhance(random.uniform(0.7, 1.2))
    arr = np.asarray(img).astype(np.int16) + np.random.randint(-12, 13, (400, 400, 3))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=random.randint(45, 80))
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def main():
    random.seed(7)          # semilla distinta a la usada al construir el indice
    np.random.seed(7)
    modelo = CLIPModel.from_pretrained(MODELO).eval()
    proc = CLIPProcessor.from_pretrained(MODELO)
    ind = np.load(os.path.join(ARASAAC, "indice.npz"))
    E, ids, palabras = torch.from_numpy(ind["embeddings"]), ind["ids"], ind["palabras"]

    def buscar(img):
        with torch.no_grad():
            ent = proc(images=img, return_tensors="pt")
            e = modelo.visual_projection(modelo.vision_model(pixel_values=ent["pixel_values"]).pooler_output)
            e = e / e.norm(dim=-1, keepdim=True)
        sims = (e @ E.T)[0].numpy()
        mejor = {}
        for s, i in zip(sims, ids):
            mejor[i] = max(mejor.get(i, -1), s)
        return sorted(mejor.items(), key=lambda x: -x[1])[:3]

    nombre = {int(i): str(p) for i, p in zip(ids, palabras)}
    unicos = sorted(set(int(i) for i in ids))
    top1 = top3 = 0; sim_ok, sim_mal, fallos, t = [], [], [], []
    for pid in unicos:
        img = foto_simulada(os.path.join(ARASAAC, "imagenes", f"{pid}.png"))
        t0 = time.perf_counter(); res = buscar(img); t.append(time.perf_counter() - t0)
        if res[0][0] == pid:
            top1 += 1; sim_ok.append(res[0][1])
        else:
            sim_mal.append(res[0][1]); fallos.append((nombre[pid], nombre[int(res[0][0])]))
        top3 += any(r[0] == pid for r in res)
    n = len(unicos)
    print(f"Pictogramas: {n}")
    print(f"Acierto al 1er intento: {top1/n:.1%} | entre los 3 primeros: {top3/n:.1%}")
    print(f"Tiempo promedio: {np.mean(t)*1000:.0f} ms")
    print(f"Similitud cuando acierta: mediana {np.median(sim_ok):.3f}, minimo {np.min(sim_ok):.3f}")
    if sim_mal:
        print(f"Similitud cuando falla:   mediana {np.median(sim_mal):.3f}, maximo {np.max(sim_mal):.3f}")
    print("Ejemplos de fallos (era -> dijo):", fallos[:12])
    for ruta in sys.argv[1:]:
        res = buscar(Image.open(ruta).convert("RGB"))
        print(f"{os.path.basename(ruta)}: " + ", ".join(f"{nombre[int(i)]} {s:.3f}" for i, s in res))


if __name__ == "__main__":
    main()
