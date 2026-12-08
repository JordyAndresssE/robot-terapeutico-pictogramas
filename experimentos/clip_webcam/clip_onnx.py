"""El reconocedor vive en la app: reconocimiento/clip_onnx.py (este archivo solo lo reexporta)."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
from reconocimiento.clip_onnx import *  # noqa: E402,F401,F403
from reconocimiento.clip_onnx import preprocesar, ReconocedorCLIP  # noqa: E402,F401
