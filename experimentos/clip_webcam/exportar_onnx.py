"""Convierte la parte de vision de CLIP a ONNX (y una version comprimida int8).

Genera en modelos/:
  clip_vision.onnx        exacto (float32)
  clip_vision_int8.onnx   comprimido, mas rapido y liviano (el que usa el robot)
y comprueba que dan el mismo resultado que PyTorch.

Uso:  .venv\\Scripts\\python.exe exportar_onnx.py
"""
import os

import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

from clip_onnx import preprocesar
from reconocer import CARPETA, MODELO

SALIDA = os.path.join(CARPETA, "modelos")


class Vision(torch.nn.Module):
    """pixel_values -> resumen (embedding) normalizado de la imagen."""

    def __init__(self, clip):
        super().__init__()
        self.vision = clip.vision_model
        self.proyeccion = clip.visual_projection

    def forward(self, pixel_values):
        e = self.proyeccion(self.vision(pixel_values=pixel_values).pooler_output)
        return e / e.norm(dim=-1, keepdim=True)


def main():
    os.makedirs(SALIDA, exist_ok=True)
    clip = CLIPModel.from_pretrained(MODELO).eval()
    proc = CLIPProcessor.from_pretrained(MODELO)
    modelo = Vision(clip).eval()
    ruta = os.path.join(SALIDA, "clip_vision.onnx")
    ejemplo = torch.randn(1, 3, 224, 224)
    torch.onnx.export(modelo, (ejemplo,), ruta, input_names=["pixel_values"],
                      output_names=["embedding"], opset_version=17, dynamo=False,
                      dynamic_axes={"pixel_values": {0: "lote"}, "embedding": {0: "lote"}})

    from onnxruntime.quantization import QuantType, quantize_dynamic
    ruta_int8 = os.path.join(SALIDA, "clip_vision_int8.onnx")
    quantize_dynamic(ruta, ruta_int8, weight_type=QuantType.QInt8)

    import onnxruntime as ort
    pruebas = [Image.new("RGB", (320, 240), (240, 200, 60))]
    arasaac = os.path.join(CARPETA, "arasaac", "imagenes")
    if os.path.isdir(arasaac):
        for nombre in sorted(os.listdir(arasaac))[:5]:
            pruebas.append(Image.open(os.path.join(arasaac, nombre)).convert("RGB"))
    for archivo in ("clip_vision.onnx", "clip_vision_int8.onnx"):
        sesion = ort.InferenceSession(os.path.join(SALIDA, archivo), providers=["CPUExecutionProvider"])
        diferencias = []
        for img in pruebas:
            with torch.no_grad():
                ref = modelo(proc(images=img, return_tensors="pt")["pixel_values"])[0].numpy()
            onnx = sesion.run(None, {"pixel_values": preprocesar(img)})[0][0]
            diferencias.append(float(ref @ onnx))
        mb = os.path.getsize(os.path.join(SALIDA, archivo)) / 1e6
        print(f"{archivo}: {mb:.0f} MB | parecido con PyTorch: min {min(diferencias):.4f} "
              f"(1.0000 = identico)")


if __name__ == "__main__":
    main()
