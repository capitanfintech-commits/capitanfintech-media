"""Reels de texto animado de Capitán Fintech (1080 x 1920, 30 fps, sin voz).

Uso (desde la carpeta herramientas):
  python3 reel.py <guion.json> <salida.mp4>            genera el video
  python3 reel.py <guion.json> <carpeta> --muestras    solo dibuja el último cuadro de cada escena

guion.json es una lista de escenas. Cada escena:
  {"tipo": "gancho", "lineas": ["Solo habrá", "21 millones", "de bitcoins."], "resalta": [1], "segundos": 3.5}
  {"tipo": "texto",  "titulo": "opcional", "lineas": ["...", "..."], "resalta": [], "segundos": 4}
  {"tipo": "cierre", "lineas": ["¿Lo sabías?"], "accion": "Comenta SÍ o NO", "segundos": 3.5}
"resalta" son los índices de las líneas que van en dorado. Escribe poco: cada línea debe caber en el ancho.
La fuente no tiene flechas ni emojis. Duración total recomendada: 12 a 25 segundos.
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw

from carrusel import BG, GOLD, MUTED, WHITE, font, symbol, wrap

W, H, FPS = 1080, 1920, 30
M = 90
TAM = {"gancho": 112, "texto": 76, "cierre": 96}


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def mezcla(c, a):
    return tuple(round(BG[i] + (c[i] - BG[i]) * a) for i in range(3))


def componer(escena):
    """Devuelve la lista de renglones (texto, fuente, color, y) ya centrados en vertical."""
    d = ImageDraw.Draw(Image.new("RGB", (W, H)))
    tipo = escena["tipo"]
    f = font("Bold", escena.get("tam", TAM[tipo]))
    paso = round(f.size * 1.16)
    filas = []
    if escena.get("titulo"):
        ft = font("Bold", 40)
        filas.append((escena["titulo"].upper(), ft, GOLD, 74))
    for i, linea in enumerate(escena["lineas"]):
        color = GOLD if i in escena.get("resalta", []) else WHITE
        for parte in wrap(d, linea, f, W - 2 * M):
            filas.append((parte, f, color, paso))
        if tipo == "texto":
            filas.append(("", f, color, 34))
    if tipo == "texto" and filas and filas[-1][0] == "":
        filas.pop()
    alto = sum(x[3] for x in filas)
    y = 300 + max(0, (1500 - 300 - alto) // 2)
    out = []
    for texto, fu, color, h in filas:
        if texto:
            out.append((texto, fu, color, y))
        y += h
    return out, y


def cuadro(escena, t, progreso, logo_p, logo_g):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    filas, fin = componer(escena)
    centrado = escena["tipo"] == "cierre"
    dur = escena["segundos"]
    entrada = min(0.28, (dur * 0.55) / max(1, len(filas)))
    if centrado:
        im.paste(logo_g, ((W - logo_g.width) // 2, max(260, filas[0][3] - logo_g.height - 70)))
    for k, (texto, f, color, y) in enumerate(filas):
        a = ease((t - 0.12 - k * entrada) / 0.38)
        if a <= 0:
            continue
        x = (W - d.textlength(texto, font=f)) / 2 if centrado else M
        d.text((x, y + round((1 - a) * 46)), texto, font=f, fill=mezcla(color, a))
    if escena.get("accion"):
        a = ease((t - 0.12 - len(filas) * entrada - 0.15) / 0.4)
        if a > 0:
            f = font("Bold", 46)
            tw = d.textlength(escena["accion"], font=f)
            x0 = (W - tw) / 2 - 54
            y0 = fin + 60 + round((1 - a) * 46)
            d.rounded_rectangle((x0, y0, x0 + tw + 108, y0 + 110), radius=55, fill=mezcla(GOLD, a))
            d.text((x0 + 54, y0 + 22), escena["accion"], font=f, fill=BG)
    # barra de progreso y pie
    d.rectangle((0, 0, W, 12), fill=(10, 44, 76))
    d.rectangle((0, 0, round(W * progreso), 12), fill=GOLD)
    im.paste(logo_p, (M, H - 400))
    d.text((M + logo_p.width + 20, H - 388), "@capitanfintech", font=font("Medium", 32), fill=MUTED)
    return im


def render(guion, salida, muestras=False):
    logo_p, logo_g = symbol(60), symbol(240)
    total = sum(e["segundos"] for e in guion)
    if muestras:
        os.makedirs(salida, exist_ok=True)
        acum = 0
        for i, e in enumerate(guion, 1):
            acum += e["segundos"]
            cuadro(e, e["segundos"], acum / total, logo_p, logo_g).save(os.path.join(salida, f"escena-{i:02d}.png"))
        return salida
    tmp = salida + ".partes"
    os.makedirs(tmp, exist_ok=True)
    partes, hecho = [], 0.0
    for i, e in enumerate(guion, 1):
        n = round(e["segundos"] * FPS)
        parcial = os.path.join(tmp, f"tmp-{i:02d}.mp4")
        final = os.path.join(tmp, f"e{i:02d}.mp4")
        p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-r", str(FPS), parcial],
            stdin=subprocess.PIPE)
        for k in range(n):
            t = k / FPS
            p.stdin.write(cuadro(e, t, (hecho + t) / total, logo_p, logo_g).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise SystemExit(f"ffmpeg falló en la escena {i}")
        os.replace(parcial, final)
        partes.append(final)
        hecho += e["segundos"]
    lista = os.path.join(tmp, "lista.txt")
    with open(lista, "w") as fh:
        fh.write("".join(f"file '{os.path.abspath(x)}'\n" for x in partes))
    mudo = os.path.join(tmp, "mudo.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", mudo], check=True)
    parcial = salida + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mudo, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-shortest",
                    "-movflags", "+faststart", parcial], check=True)
    os.replace(parcial, salida)
    for x in os.listdir(tmp):
        os.remove(os.path.join(tmp, x))
    os.rmdir(tmp)
    return salida


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        g = json.load(fh)
    print(render(g, sys.argv[2], muestras="--muestras" in sys.argv))
