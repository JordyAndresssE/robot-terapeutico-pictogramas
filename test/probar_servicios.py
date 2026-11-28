"""Prueba paso a paso de todo lo que usa RobotUPS, sin abrir la interfaz.

Uso (desde la carpeta del proyecto, con el entorno activado):
    python test/probar_servicios.py                 # usa la cámara
    python test/probar_servicios.py foto.jpg        # usa una imagen
    python test/probar_servicios.py --audio         # además genera el audio

Revisa, en orden:
  1. Que las variables del .env estén puestas (sin mostrarlas).
  2. Cámara + YOLO local: busca un pictograma durante 20 s.
  3. Ultralytics: qué pictograma es.
  4. OpenAI: la explicación (y el audio con --audio).
  5. Firebase: que la cuenta de servicio conecta (solo lee, no escribe).
Cada paso imprime OK o FALLA con el motivo.
"""
import json
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, ".env"), override=True)

OK = "\033[92mOK   \033[0m"
FAIL = "\033[91mFALLA\033[0m"
INFO = "\033[94m...  \033[0m"
IMAGE_OUT = os.path.join(ROOT, "test", "prueba_pictograma.jpg")
results = {}


def mask(value):
    if not value:
        return "(vacía)"
    return f"configurada, {len(value)} caracteres, termina en ...{value[-4:]}"


def step_env():
    print("\n1) Variables del .env")
    needed = ["OPENAI_API_KEY", "ULTRALYTICS_API_KEY", "ULTRALYTICS_MODEL_URL",
              "TYPE", "PROJECT_ID", "PRIVATE_KEY", "CLIENT_EMAIL", "TOKEN_URI"]
    good = True
    for name in needed:
        value = os.getenv(name, "").strip()
        if name == "ULTRALYTICS_MODEL_URL":
            shown = value or "(vacía)"
        else:
            shown = mask(value)
        print(f"   {OK if value else FAIL} {name}: {shown}")
        good &= bool(value)
    key = os.getenv("OPENAI_API_KEY", "")
    if key and not key.startswith("sk-"):
        print(f"   {FAIL} OPENAI_API_KEY no empieza con 'sk-': revisa que se copió completa")
    if key != key.strip() or key.startswith(('"', "'")):
        print(f"   {FAIL} OPENAI_API_KEY tiene espacios o comillas de más")
    return good


def step_camera_yolo(image_arg):
    import cv2
    from yolov8 import YOLOv8

    print("\n2) Cámara + YOLO local (detección del pictograma)")
    detector = YOLOv8(os.path.join(ROOT, "models", "best.onnx"), conf_thres=0.5, threads=2)

    if image_arg:
        frame = cv2.imread(image_arg)
        if frame is None:
            print(f"   {FAIL} No se pudo abrir la imagen {image_arg}")
            return None
        frames = [frame]
        print(f"   {INFO} Usando la imagen {image_arg}")
    else:
        cap = cv2.VideoCapture(0, cv2.CAP_V4L2) if sys.platform.startswith("linux") else cv2.VideoCapture(0)
        if not cap.isOpened():
            print(f"   {FAIL} No se pudo abrir la cámara (¿la app RobotUPS la está usando?)")
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        print(f"   {INFO} Muestra un pictograma a la cámara (20 s)...")
        frames = None

    best = None
    deadline = time.time() + 20
    index = 0
    while True:
        if frames is not None:
            if index >= len(frames):
                break
            frame = frames[index]
            index += 1
        else:
            if time.time() > deadline:
                break
            ok, frame = cap.read()
            if not ok:
                continue
        t0 = time.perf_counter()
        boxes, scores, _ = detector(frame)
        ms = (time.perf_counter() - t0) * 1000
        for box, score in zip(boxes, scores):
            if best is None or score > best[1]:
                best = (box, float(score), frame.copy(), ms)
        if best and best[1] >= 0.8:
            break
    if frames is None:
        cap.release()

    if best is None:
        print(f"   {FAIL} YOLO no encontró ningún pictograma")
        if frames is None:
            cv2.imwrite(IMAGE_OUT, frame)
            print(f"   {INFO} Guardé lo que veía la cámara en {IMAGE_OUT}; se usará igual para probar Ultralytics")
            return IMAGE_OUT
        return image_arg

    box, score, frame, ms = best
    if image_arg:
        # Una foto dada a mano ya suele ser el pictograma: se envía tal cual.
        print(f"   {OK} Pictograma detectado con confianza {score:.2f} ({ms:.0f} ms por detección)")
        return image_arg
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = map(int, box)
    crop = frame[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
    cv2.imwrite(IMAGE_OUT, crop if crop.size else frame)
    print(f"   {OK} Pictograma detectado con confianza {score:.2f} ({ms:.0f} ms por detección)")
    if score < 0.8:
        print(f"   {INFO} La app necesita 0.80 sostenido 3 s; acércalo o mejora la luz")
    print(f"   {INFO} Recorte guardado en {IMAGE_OUT}")
    return IMAGE_OUT


def step_ultralytics(image_path):
    import requests

    print("\n3) Ultralytics (¿qué pictograma es?)")
    if not image_path:
        print(f"   {FAIL} No hay imagen para enviar")
        return None
    url = os.getenv("ULTRALYTICS_MODEL_URL", "").strip()
    key = os.getenv("ULTRALYTICS_API_KEY", "").strip()
    try:
        with open(image_path, "rb") as f:
            response = requests.post(url, headers={"x-api-key": key},
                                     data={"imgsz": 640, "conf": 0.25, "iou": 0.45},
                                     files={"file": f}, timeout=60)
    except Exception as e:
        print(f"   {FAIL} No se pudo conectar: {e}")
        return None
    if response.status_code != 200:
        print(f"   {FAIL} HTTP {response.status_code}: {response.text[:300]}")
        if response.status_code in (401, 403):
            print(f"   {INFO} La clave de Ultralytics no es válida para esa URL")
        return None
    try:
        data = response.json()
        found = data["images"][0]["results"]
    except Exception:
        print(f"   {FAIL} Respondió, pero en un formato distinto al que espera la app:")
        print("   " + json.dumps(response.json() if response.content else {}, ensure_ascii=False)[:500])
        return None
    if not found:
        print(f"   {FAIL} Ultralytics respondió pero no reconoció nada en la imagen")
        return None
    top = found[0]
    print(f"   {OK} Ultralytics dice: '{top.get('name')}' (confianza {top.get('confidence', 0):.2f})")
    return top.get("name")


def step_openai(word, with_audio):
    from openai import OpenAI

    print("\n4) OpenAI (explicación para el niño)")
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY", "").strip())
    word = word or "manzana"
    prompt = (f'Explica en español, en máximo 40 palabras y con lenguaje simple para un niño '
              f'de 8 años, qué es "{word}".')
    try:
        response = client.chat.completions.create(
            model="gpt-4o", messages=[{"role": "user", "content": prompt}], temperature=0.7)
    except Exception as e:
        print(f"   {FAIL} {type(e).__name__}: {str(e)[:300]}")
        text = str(e)
        if "401" in text or "invalid_api_key" in text:
            print(f"   {INFO} La clave de OpenAI es incorrecta o fue revocada")
        elif "429" in text or "quota" in text:
            print(f"   {INFO} La clave funciona, pero la cuenta no tiene saldo o llegó a su límite")
        return False
    text = response.choices[0].message.content
    print(f"   {OK} Respuesta para '{word}':\n      {text}")

    if with_audio:
        path = os.path.join(ROOT, "test", "prueba_audio.mp3")
        try:
            with client.audio.speech.with_streaming_response.create(
                    model="gpt-4o-mini-tts", voice="alloy", input=text) as r:
                r.stream_to_file(path)
            print(f"   {OK} Audio generado en {path}")
        except Exception as e:
            print(f"   {FAIL} Audio: {str(e)[:300]}")
    return True


def step_firebase():
    print("\n5) Firebase (solo comprueba la conexión, no guarda nada)")
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
        info = {
            "type": os.getenv("TYPE"),
            "project_id": os.getenv("PROJECT_ID"),
            "private_key_id": os.getenv("PRIVATE_KEY_ID"),
            "private_key": (os.getenv("PRIVATE_KEY") or "").replace("\\n", "\n"),
            "client_email": os.getenv("CLIENT_EMAIL"),
            "client_id": os.getenv("CLIENT_ID"),
            "auth_uri": os.getenv("AUTH_URI"),
            "token_uri": os.getenv("TOKEN_URI"),
            "auth_provider_x509_cert_url": os.getenv("AUTH_PROVIDER_X509_CERT_URL"),
            "client_x509_cert_url": os.getenv("CLIENT_X509_CERT_URL"),
            "universe_domain": os.getenv("UNIVERSE_DOMAIN"),
        }
        app = firebase_admin.initialize_app(credentials.Certificate(info), name="prueba")
        db = firestore.client(app)
        docs = list(db.collection("inferences").limit(1).stream())
        print(f"   {OK} Conectado al proyecto '{info['project_id']}' "
              f"({'ya hay registros guardados' if docs else 'la colección está vacía'})")
        return True
    except Exception as e:
        print(f"   {FAIL} {type(e).__name__}: {str(e)[:300]}")
        return False


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    with_audio = "--audio" in sys.argv
    results["env"] = step_env()
    image = step_camera_yolo(args[0] if args else None)
    word = step_ultralytics(image)
    results["ultralytics"] = word is not None
    results["openai"] = step_openai(word, with_audio)
    results["firebase"] = step_firebase()

    print("\nResumen:")
    for name, good in results.items():
        print(f"   {OK if good else FAIL} {name}")
