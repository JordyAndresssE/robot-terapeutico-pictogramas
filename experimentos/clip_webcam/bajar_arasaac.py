"""Descarga las imagenes de los pictogramas de arasaac/seleccion_500.json.

Uso:  .venv\Scripts\python.exe bajar_arasaac.py arasaac
Las imagenes quedan en arasaac/imagenes/ (no se suben a git).
"""
import json, os, sys, time, urllib.request
carpeta = sys.argv[1]
sel = json.load(open(os.path.join(carpeta, "seleccion_500.json"), encoding="utf-8"))
dest = os.path.join(carpeta, "imagenes"); os.makedirs(dest, exist_ok=True)
ok = fallos = total = 0
for s in sel:
    ruta = os.path.join(dest, f"{int(s['id'])}.png")
    if os.path.exists(ruta) and os.path.getsize(ruta) > 0:
        ok += 1; continue
    url = f"https://static.arasaac.org/pictograms/{int(s['id'])}/{int(s['id'])}_300.png"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "robotups-tesis/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read()
        if not data.startswith(b"\x89PNG"):
            raise ValueError("no es PNG")
        open(ruta, "wb").write(data); ok += 1; total += len(data)
    except Exception as e:
        fallos += 1; print("fallo", s["id"], s["palabra"], e)
    time.sleep(0.05)
print(f"descargadas {ok}/{len(sel)}, fallos {fallos}, {total/1e6:.1f} MB")
