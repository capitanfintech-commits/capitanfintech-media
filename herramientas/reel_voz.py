"""Reels con voz de Capitán Fintech (1080 x 1920, 30 fps): narración + subtítulos sincronizados.

Uso (desde la carpeta herramientas):
  python3 reel_voz.py <guion.json> <salida.mp4>            descarga los audios y genera el video con voz
  python3 reel_voz.py <guion.json> <salida.mp4> --mudo     sin descargar audio (prueba local de la imagen)
  python3 reel_voz.py <guion.json> <carpeta> --muestras    dibuja un cuadro por escena

guion.json:
{
  "etiqueta": "WARREN BUFFETT 1930–2026",
  "escenas": [
    {"texto": "lo que se lee en pantalla", "audio": "https://...mp3", "segundos": 6.7,
     "dato": "160.000 M$", "resalta": ["160 mil millones"]}
  ]
}
"texto" es el subtítulo (con cifras en números); la voz se genera aparte con las cifras en letras.
"segundos" es la duración del audio; con voz se mide el archivo real. "dato" y "resalta" son opcionales.
"""
import json
import os
import subprocess
import sys
import urllib.request

from PIL import Image, ImageDraw

from carrusel import BG, GOLD, MUTED, WHITE, font, symbol, wrap

W, H, FPS = 1080, 1920, 30
M = 90
PAUSA = 0.28


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def mezcla(c, a):
    return tuple(round(BG[i] + (c[i] - BG[i]) * a) for i in range(3))


def trozos(texto, maximo=24):
    """Parte el subtítulo en grupos cortos de palabras."""
    out, cur = [], ""
    for p in texto.split():
        t = (cur + " " + p).strip()
        if len(t) <= maximo or not cur:
            cur = t
        else:
            out.append(cur)
            cur = p
        if cur and cur[-1] in ".,:;?!" and len(cur) >= 10:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def tiempos(escena):
    """Reparte la duración del audio entre los trozos según su longitud."""
    ts = trozos(escena["texto"])
    total = sum(len(t) + 2 for t in ts)
    out, acum = [], 0.0
    for t in ts:
        d = escena["segundos"] * (len(t) + 2) / total
        out.append((t, acum, acum + d))
        acum += d
    return out


def cuadro(guion, escena, t, progreso, logos, marca):
    im = Image.new("RGB", (W, H), BG)
    im.paste(marca, (W - marca.width + 220 - round(progreso * 120), 980 - round(progreso * 60)))
    d = ImageDraw.Draw(im)
    logo_p = logos
    # etiqueta fija
    d.rectangle((M, 300, M + 90, 308), fill=GOLD)
    d.text((M, 330), guion.get("etiqueta", ""), font=font("Bold", 38), fill=GOLD)
    # dato grande de la escena
    y = 470
    if escena.get("dato"):
        a = ease(t / 0.45)
        f = font("Bold", escena.get("tam_dato", 150))
        d.text((M, y + round((1 - a) * 50)), escena["dato"], font=f, fill=mezcla(GOLD, a))
        y += round(f.size * 1.25)
    y = max(y + 40, 760)
    # subtítulo activo
    actual = None
    for texto, ini, fin in tiempos(escena):
        if ini <= t < fin or (t >= escena["segundos"] and fin >= escena["segundos"] - 1e-6):
            actual = (texto, ini)
    if actual is None:
        actual = tiempos(escena)[-1][:2]
    texto, ini = actual
    a = ease((t - ini) / 0.16)
    f = font("Bold", 98)
    resaltes = [r.lower() for r in escena.get("resalta", [])]
    for linea in wrap(d, texto, f, W - 2 * M):
        color = GOLD if any(r in linea.lower() or linea.lower().strip(".,:;") in r for r in resaltes) else WHITE
        d.text((M, y + round((1 - a) * 26)), linea, font=f, fill=mezcla(color, 0.35 + 0.65 * a))
        y += 118
    # barra de progreso y pie
    d.rectangle((0, 0, W, 12), fill=(10, 44, 76))
    d.rectangle((0, 0, round(W * progreso), 12), fill=GOLD)
    im.paste(logo_p, (M, H - 400))
    d.text((M + logo_p.width + 20, H - 388), "@capitanfintech", font=font("Medium", 32), fill=MUTED)
    return im


def marca_de_agua():
    s = symbol(900).convert("RGB")
    fondo = Image.new("RGB", s.size, BG)
    return Image.blend(fondo, s, 0.07)


def duracion(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def render(guion, salida, mudo=False, muestras=False):
    escenas = guion["escenas"]
    logo_p, marca = symbol(60), marca_de_agua()
    tmp = salida + ".partes"
    os.makedirs(tmp, exist_ok=True)
    if not mudo and not muestras:
        for i, e in enumerate(escenas, 1):
            mp3 = os.path.join(tmp, f"a{i:02d}.mp3")
            if e.get("audio"):
                req = urllib.request.Request(e["audio"], headers={"User-Agent": "capitanfintech-reels"})
                with urllib.request.urlopen(req, timeout=60) as r, open(mp3, "wb") as fh:
                    fh.write(r.read())
            else:
                # Sin "audio": la voz se genera aquí con edge-tts a partir de "voz" (o de "texto").
                subprocess.run(["edge-tts", "--voice", guion.get("voz_id", "es-MX-JorgeNeural"),
                                "--rate=" + guion.get("voz_ritmo", "+10%"),
                                "--text", e.get("voz") or e["texto"], "--write-media", mp3], check=True)
            e["segundos"] = duracion(mp3)
    total = sum(e["segundos"] + PAUSA for e in escenas)
    if muestras:
        os.rmdir(tmp)
        os.makedirs(salida, exist_ok=True)
        acum = 0.0
        for i, e in enumerate(escenas, 1):
            cuadro(guion, e, e["segundos"] * 0.5, (acum + e["segundos"] * 0.5) / total, logo_p, marca).save(
                os.path.join(salida, f"escena-{i:02d}.png"))
            acum += e["segundos"] + PAUSA
        return salida
    partes, hecho = [], 0.0
    for i, e in enumerate(escenas, 1):
        dur = e["segundos"] + PAUSA
        n = round(dur * FPS)
        parcial, final = os.path.join(tmp, f"tmp-{i:02d}.mp4"), os.path.join(tmp, f"e{i:02d}.mp4")
        p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-r", str(FPS), parcial], stdin=subprocess.PIPE)
        for k in range(n):
            t = k / FPS
            p.stdin.write(cuadro(guion, e, t, (hecho + t) / total, logo_p, marca).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise SystemExit(f"ffmpeg falló en la escena {i}")
        os.replace(parcial, final)
        partes.append(final)
        if not mudo:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(tmp, f"a{i:02d}.mp3"),
                            "-af", f"apad=whole_dur={n / FPS:.4f}", "-ar", "44100", "-ac", "2",
                            os.path.join(tmp, f"s{i:02d}.wav")], check=True)
        hecho += dur
    lista = os.path.join(tmp, "lista.txt")
    with open(lista, "w") as fh:
        fh.write("".join(f"file '{os.path.abspath(x)}'\n" for x in partes))
    video = os.path.join(tmp, "video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", video], check=True)
    parcial = salida + ".tmp.mp4"
    if mudo:
        audio = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    else:
        la = os.path.join(tmp, "audios.txt")
        with open(la, "w") as fh:
            fh.write("".join(f"file '{os.path.abspath(os.path.join(tmp, f's{i:02d}.wav'))}'\n" for i in range(1, len(escenas) + 1)))
        voz = os.path.join(tmp, "voz.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", la, "-c", "copy", voz], check=True)
        audio = ["-i", voz]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, *audio, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", parcial], check=True)
    os.replace(parcial, salida)
    for x in os.listdir(tmp):
        os.remove(os.path.join(tmp, x))
    os.rmdir(tmp)
    return salida


def _despacho():
    """Los guiones con "formato": 2 se montan con reel_v2.py (ritmo rápido)."""
    try:
        formato = json.load(open(sys.argv[1], encoding="utf-8")).get("formato")
        if formato == 2:
            import reel_v2
            reel_v2.main()
            return True
        if formato == 3:
            import reel_mundo
            reel_mundo.main()
            return True
    except (IndexError, OSError, ValueError):
        pass
    return False


if __name__ == "__main__" and _despacho():
    sys.exit(0)

if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        g = json.load(fh)
    print(render(g, sys.argv[2], mudo="--mudo" in sys.argv, muestras="--muestras" in sys.argv))
