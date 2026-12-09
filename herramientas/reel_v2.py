"""Reels de ritmo rápido (formato 2): texto cinético palabra a palabra, cortes
cada 2 o 3 segundos, cifras animadas y voz. 1080 x 1920, 30 fps.

Uso (desde herramientas):
  python3 reel_v2.py guion.json salida.mp4            montaje completo (necesita red: edge-tts)
  python3 reel_v2.py guion.json carpeta --muestras    fotogramas de revisión, sin voz ni red
  python3 reel_v2.py guion.json salida.mp4 --mudo     video sin voz, con tiempos estimados

Guion:
{
  "formato": 2,
  "etiqueta": "IA Y TU DINERO",
  "voz_id": "es-MX-JorgeNeural", "voz_ritmo": "+15%",
  "escenas": [
    {"fondo": "rojo",                       azul | rojo | oro | negro
     "golpes": [["NO HABLAR *INGLÉS*", "No hablar inglés"], ["TE COSTABA *DINERO*", "te costaba dinero."]],
     "visual": {"tipo": "numero", "valor": 70, "prefijo": "+", "pie": "idiomas"},
     "fuente": "Fuente: Google"}
  ]
}
Cada golpe es [texto en pantalla, texto que dice la voz]. En pantalla, *así* va resaltado.
La voz de la escena es la unión de sus golpes: cifras en letras. Golpes de 1 a 4 palabras.
Visuales: numero, texto, grafica (dir: baja | sube | plana), barras, tachar, pregunta.
Video de fondo (formato documental): "clip": {"archivo": "clips-NN/a.mp4", "url": "https://..."}
en la escena. La ruta es relativa al guion; si el archivo no existe se descarga de "url" y se
guarda. Con clip, el video ocupa toda la pantalla y el texto baja a subtítulo. Opcionales:
"zoom": 1.3 y "espejo": true para reutilizar un clip sin que se note.
Reglas: la primera escena es el gancho (sin saludo, con el dato o el conflicto);
ninguna escena de más de 4 segundos; total de 20 a 30 segundos. Sin flechas ni emojis.
"""
import asyncio
import json
import math
import os
import subprocess
import sys
import unicodedata
import wave

from PIL import Image, ImageChops, ImageDraw, ImageFont

from carrusel import symbol

AQUI = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
AZUL, ORO, BLANCO = (3, 31, 55), (212, 167, 44), (244, 244, 240)
ROJO, VERDE, NEGRO = (226, 62, 62), (60, 200, 120), (6, 10, 16)
FONDOS = {  # base, franja, texto, resalte, borde
    "azul": (AZUL, (8, 44, 78), BLANCO, ORO, (0, 12, 24)),
    "rojo": ((110, 14, 20), (140, 22, 28), BLANCO, (255, 214, 90), (40, 0, 4)),
    "oro": (ORO, (226, 184, 66), AZUL, (150, 18, 24), None),
    "negro": (NEGRO, (18, 26, 38), BLANCO, ORO, (0, 0, 0)),
}
PERIODO = 240
HUECO, COLA = 0.05, 0.7
_f = {}


def F(tam, peso="Black"):
    k = (tam, peso)
    if k not in _f:
        ruta = os.path.join(AQUI, "fuentes", f"Poppins-{peso}.ttf")
        if not os.path.exists(ruta):
            ruta = os.path.join(AQUI, "fuentes", "Poppins-Bold.ttf")
        _f[k] = ImageFont.truetype(ruta, tam)
    return _f[k]


def fondo(nombre):
    base, franja = FONDOS[nombre][:2]
    im = Image.new("RGB", (W, H + PERIODO), base)
    d = ImageDraw.Draw(im)
    for k in range(-2, (H + PERIODO + W) // PERIODO + 3):
        c = k * PERIODO
        d.polygon([(0, c), (W, c - W), (W, c - W + 84), (0, c + 84)], fill=franja)
    return im


def palabras(texto):
    out, hl, cur = [], False, ""
    for ch in texto + " ":
        if ch == "*":
            if cur:
                out.append((cur, hl))
                cur = ""
            hl = not hl
        elif ch == " ":
            if cur:
                out.append((cur, hl))
                cur = ""
        else:
            cur += ch
    return out


def bloque(texto, maxw, maxh, tam, col, col_hl, borde):
    """Texto en mayúsculas, centrado, ajustado a la caja. Devuelve RGBA."""
    ps = [(p.upper(), h) for p, h in palabras(texto)]
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while True:
        f = F(tam)
        esp = d0.textlength(" ", font=f) * 0.9
        lineas, cur, ancho = [], [], 0
        for p, h in ps:
            w = d0.textlength(p, font=f)
            if cur and ancho + esp + w > maxw:
                lineas.append((cur, ancho))
                cur, ancho = [], 0
            ancho = ancho + (esp if cur else 0) + w
            cur.append((p, h, w))
        lineas.append((cur, ancho))
        alto = int(tam * 1.08)
        if (max(a for _, a in lineas) <= maxw and len(lineas) * alto <= maxh) or tam <= 60:
            break
        tam -= 6
    sw = max(4, tam // 18) if borde else 0
    pad = sw + 6
    im = Image.new("RGBA", (int(max(a for _, a in lineas)) + 2 * pad, len(lineas) * alto + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, (linea, a) in enumerate(lineas):
        x = (im.width - a) / 2
        for p, h, w in linea:
            d.text((x, pad + i * alto - tam * 0.08), p, font=f, fill=col_hl if h else col,
                   stroke_width=sw, stroke_fill=borde)
            x += w + esp
    return im


def pegar(lienzo, im, cx, cy, escala=1.0):
    if abs(escala - 1) > 0.004:
        im = im.resize((max(1, int(im.width * escala)), max(1, int(im.height * escala))), Image.BILINEAR)
    lienzo.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def golpe_escala(t):
    if t < 0.09:
        return 0.72 + 0.40 * (t / 0.09)
    if t < 0.17:
        return 1.12 - 0.12 * ((t - 0.09) / 0.08)
    return 1.0


def suave(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if c.isalnum())


# ---------- visuales (zona superior, centro en y = 640) ----------

def v_numero(lz, v, t, pal):
    col = {"rojo": ROJO, "verde": VERDE, "oro": pal[3], "blanco": pal[2]}[v.get("color", "oro")]
    val = v["valor"] * suave(t / 0.55)
    txt = f'{v.get("prefijo", "")}{int(round(val))}{v.get("sufijo", "")}'
    final = f'{v.get("prefijo", "")}{v["valor"]}{v.get("sufijo", "")}'
    tam = 360
    d = ImageDraw.Draw(lz)
    while d.textlength(final, font=F(tam)) > 940:
        tam -= 10
    im = bloque(txt.replace("*", ""), 1000, 460, tam, col, col, pal[4])
    pegar(lz, im, W / 2, 600, golpe_escala(t))
    if v.get("pie"):
        pegar(lz, bloque(v["pie"], 900, 120, 84, pal[2], pal[2], pal[4]), W / 2, 850)


def v_texto(lz, v, t, pal):
    col = {"rojo": ROJO, "verde": VERDE, "oro": pal[3], "blanco": pal[2]}[v.get("color", "oro")]
    pegar(lz, bloque(v["t"], 960, 520, v.get("tam", 300), col, col, pal[4]), W / 2, 640, golpe_escala(t))


def v_grafica(lz, v, t, pal):
    x0, y0, x1, y1 = 110, 370, 970, 900
    d = ImageDraw.Draw(lz, "RGBA")
    d.rounded_rectangle((x0 - 30, y0 - 30, x1 + 30, y1 + 30), radius=36, fill=(0, 0, 0, 90))
    for k in range(1, 4):
        y = y0 + (y1 - y0) * k / 4
        d.line((x0, y, x1, y), fill=(255, 255, 255, 40), width=3)
    forma = {"baja": [.10, .16, .12, .26, .22, .40, .36, .58, .70, .88],
             "sube": [.90, .84, .88, .70, .74, .56, .50, .34, .26, .10],
             "plana": [.80, .62, .44, .30, .22, .20, .21, .19, .21, .20]}[v.get("dir", "baja")]
    col = {"baja": ROJO, "sube": VERDE, "plana": pal[3]}[v.get("dir", "baja")]
    pts = [(x0 + (x1 - x0) * i / (len(forma) - 1), y0 + (y1 - y0) * f) for i, f in enumerate(forma)]
    avance = suave(t / 1.0) * (len(pts) - 1)
    vis = pts[: int(avance) + 1]
    if int(avance) < len(pts) - 1:
        a, b = pts[int(avance)], pts[int(avance) + 1]
        fr = avance - int(avance)
        vis.append((a[0] + (b[0] - a[0]) * fr, a[1] + (b[1] - a[1]) * fr))
    if len(vis) > 1:
        d.line(vis, fill=col + (255,), width=16, joint="curve")
    px, py = vis[-1]
    d.ellipse((px - 22, py - 22, px + 22, py + 22), fill=col + (255,), outline=(255, 255, 255, 255), width=5)


def v_barras(lz, v, t, pal):
    d = ImageDraw.Draw(lz, "RGBA")
    items = v["items"]
    alto, sep = 130, 70
    y = 640 - (len(items) * (alto + sep) - sep) / 2
    mx = max(i[1] for i in items)
    for k, (nombre, val) in enumerate(items):
        col = pal[3] if k == len(items) - 1 else (255, 255, 255)
        d.text((110, y - 58), nombre.upper(), font=F(46, "ExtraBold"), fill=pal[2] + (255,))
        ancho = 860 * val / mx * suave((t - 0.12 * k) / 0.6)
        d.rounded_rectangle((110, y, 970, y + alto), radius=26, fill=(0, 0, 0, 90))
        if ancho > 30:
            d.rounded_rectangle((110, y, 110 + ancho, y + alto), radius=26, fill=col + (255,))
        y += alto + sep


def v_tachar(lz, v, t, pal):
    im = bloque(v["t"], 940, 420, v.get("tam", 190), pal[2], pal[2], pal[4])
    pegar(lz, im, W / 2, 640, golpe_escala(t))
    p = suave((t - 0.35) / 0.3)
    if p > 0:
        d = ImageDraw.Draw(lz)
        xa, ya, yb = W / 2 - im.width / 2 - 20, 640 + im.height * 0.30, 640 - im.height * 0.30
        d.line((xa, ya, xa + (im.width + 40) * p, ya + (yb - ya) * p), fill=ROJO, width=34)


def v_pregunta(lz, v, t, pal):
    s = 1 + 0.06 * math.sin(t * 7)
    pegar(lz, bloque("?", 700, 620, 600, pal[3], pal[3], pal[4]), W / 2, 620, s * golpe_escala(t))


VISUALES = {"numero": v_numero, "texto": v_texto, "grafica": v_grafica, "barras": v_barras,
            "tachar": v_tachar, "pregunta": v_pregunta}


# ---------- montaje ----------

class Clips:
    """Fondos de video. Cada clip se pasa a cuadros JPEG de 1080 x 1920 y se reproduce
    en vaivén (ida y vuelta), así un clip de 3 segundos cubre una escena más larga."""

    def __init__(self, base, tmp):
        self.base, self.tmp, self.n, self.mem = base, tmp, {}, {}

    def preparar(self, e, i):
        c = e.get("clip")
        if not c:
            return
        ruta = os.path.join(self.base, c["archivo"])
        if not os.path.exists(ruta) and c.get("url"):
            import urllib.request
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            req = urllib.request.Request(c["url"], headers={"User-Agent": "capitanfintech-reels"})
            with urllib.request.urlopen(req, timeout=120) as r, open(ruta, "wb") as fh:
                fh.write(r.read())
        if not os.path.exists(ruta):
            return
        z = c.get("zoom", 1.0)
        vf = f"fps={FPS},scale={int(W * z)}:{int(H * z)}:force_original_aspect_ratio=increase,crop={W}:{H}"
        if c.get("espejo"):
            vf += ",hflip"
        carpeta = os.path.join(self.tmp, f"clip{i:02d}")
        os.makedirs(carpeta, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-vf", vf, "-q:v", "3",
                        os.path.join(carpeta, "%04d.jpg")], check=True)
        self.n[i] = (carpeta, len(os.listdir(carpeta)))

    def cuadro(self, i, ts):
        carpeta, n = self.n[i]
        k = int(ts * FPS) % (2 * n - 2) if n > 1 else 0
        if k >= n:
            k = 2 * n - 2 - k
        key = (i, k)
        if key not in self.mem:
            if len(self.mem) > 8:
                self.mem.clear()
            self.mem[key] = Image.open(os.path.join(carpeta, f"{k + 1:04d}.jpg")).convert("RGB")
        return self.mem[key].copy()

    def limpiar(self):
        for carpeta, _ in self.n.values():
            for f in os.listdir(carpeta):
                os.remove(os.path.join(carpeta, f))
            os.rmdir(carpeta)


def _velo():
    """Oscurece un poco todo el cuadro y más la franja de subtítulos y la cabecera."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    px = im.load()
    for y in range(H):
        a = 70
        if y < 420:
            a += int(90 * (1 - y / 420))
        if y > 1000:
            a += int(120 * min(1, (y - 1000) / 380))
        for x in range(W):
            px[x, y] = (0, 0, 0, min(230, a))
    return im


class Reel:
    def __init__(self, guion, base=".", tmp=None):
        self.clips = Clips(base, tmp) if tmp else None
        self.velo = None
        self.g = guion
        self.esc = guion["escenas"]
        self.fondos = {n: fondo(n) for n in {e.get("fondo", "azul") for e in self.esc}}
        logo = symbol(54)
        self.cab = Image.new("RGBA", (W, 120), (0, 0, 0, 0))
        d = ImageDraw.Draw(self.cab)
        et = guion.get("etiqueta", "CAPITÁN FINTECH").upper()
        f = F(34, "ExtraBold")
        ancho = logo.width + 22 + d.textlength(et, font=f) + 64
        x = (W - ancho) / 2
        d.rounded_rectangle((x, 20, x + ancho, 108), radius=44, fill=AZUL + (255,), outline=ORO + (255,), width=3)
        self.cab.paste(logo, (int(x + 30), 37))
        d.text((x + 30 + logo.width + 22, 40), et, font=f, fill=ORO)
        self.cache = {}

    def tiempos(self, dur, marcas):
        """dur[i] = segundos de voz de la escena i; marcas[i] = [(segundo, palabra)] o []."""
        t = 0.0
        for i, e in enumerate(self.esc):
            voces = [g[1] for g in e["golpes"]]
            lens = [max(1, len(norm(v))) for v in voces]
            total = sum(lens)
            ini, acum = [0.0], 0
            ms = marcas[i]
            mt = sum(len(norm(p)) for _, p in ms) or 1
            pos, mrel = 0, []
            for seg, p in ms:
                mrel.append((pos / mt, seg))
                pos += len(norm(p))
            for k in range(1, len(voces)):
                acum += lens[k - 1]
                rel = acum / total
                if len(ms) > 2:
                    seg = next((s for r, s in mrel if r >= rel - 0.015), dur[i] * rel)
                else:
                    seg = 0.08 + (dur[i] - 0.16) * rel
                ini.append(max(ini[-1] + 0.12, seg - 0.03))
            e["_t0"], e["_ini"] = t, ini
            e["_dur"] = dur[i] + HUECO + (COLA if i == len(self.esc) - 1 else 0)
            t += e["_dur"]
        self.total = t

    def bloque_golpe(self, i, k, con_visual, sub=False):
        key = (i, k)
        if key not in self.cache:
            e = self.esc[i]
            pal = FONDOS["negro" if sub else e.get("fondo", "azul")]
            if sub:
                self.cache[key] = bloque(e["golpes"][k][0], 980, 400, 124, pal[2], pal[3], pal[4])
            elif con_visual:
                self.cache[key] = bloque(e["golpes"][k][0], 980, 440, 150, pal[2], pal[3], pal[4])
            else:
                self.cache[key] = bloque(e["golpes"][k][0], 980, 900, 210, pal[2], pal[3], pal[4])
        return self.cache[key]

    def cuadro(self, t):
        i = next((n for n, e in enumerate(self.esc) if t < e["_t0"] + e["_dur"]), len(self.esc) - 1)
        e = self.esc[i]
        ts = t - e["_t0"]
        k = max(n for n, s in enumerate(e["_ini"]) if ts >= s)
        tb = ts - e["_ini"][k]
        nombre = e.get("fondo", "azul")
        pal = FONDOS[nombre]
        v = e.get("visual")
        con_clip = bool(self.clips and i in self.clips.n) or (e.get("clip") and not self.clips)
        if con_clip:
            pal = FONDOS["negro"]
            nombre = "negro"
            if self.clips and i in self.clips.n:
                lz = self.clips.cuadro(i, ts)
            else:  # muestra sin el archivo del clip
                lz = Image.new("RGB", (W, H), (40, 46, 58))
            if self.velo is None:
                self.velo = _velo()
            lz.paste(self.velo, (0, 0), self.velo)
            if v:
                VISUALES[v["tipo"]](lz, v, ts, pal)
            pegar(lz, self.bloque_golpe(i, k, bool(v), sub=True), W / 2, 1330, golpe_escala(tb))
        else:
            off = int((t * 130) % PERIODO)
            lz = self.fondos[nombre].crop((0, off, W, off + H))
            if v:
                VISUALES[v["tipo"]](lz, v, ts, pal)
            pegar(lz, self.bloque_golpe(i, k, bool(v)), W / 2, 1210 if v else 880, golpe_escala(tb))
        if e.get("fuente"):
            d = ImageDraw.Draw(lz)
            f = F(30, "Medium")
            d.text(((W - d.textlength(e["fuente"], font=f)) / 2, 1548 if con_clip else 1478), e["fuente"], font=f,
                   fill=pal[2] if nombre != "oro" else AZUL)
        if i > 0 and ts < 0.16:  # sacudida y destello en cada corte
            a = 1 - ts / 0.16
            lz = ImageChops.offset(lz, int(18 * a * math.sin(ts * 90)), int(12 * a * math.cos(ts * 70)))
            if ts < 0.07:
                lz = Image.blend(lz, Image.new("RGB", (W, H), BLANCO), 0.55 * (1 - ts / 0.07))
        lz.paste(self.cab, (0, 150), self.cab)
        d = ImageDraw.Draw(lz)
        d.rectangle((0, 286, W, 296), fill=(0, 0, 0))
        d.rectangle((0, 286, int(W * min(1, t / (self.total - COLA))), 296), fill=ORO if nombre != "oro" else AZUL)
        return lz


async def _tts(texto, voz, ritmo, mp3):
    import edge_tts
    try:
        com = edge_tts.Communicate(texto, voz, rate=ritmo, boundary="WordBoundary")
    except TypeError:
        com = edge_tts.Communicate(texto, voz, rate=ritmo)
    ms = []
    with open(mp3, "wb") as fh:
        async for ch in com.stream():
            if ch["type"] == "audio":
                fh.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                ms.append((ch["offset"] / 1e7, ch["text"]))
    return ms


def voz(reel, tmp):
    g = reel.g
    dur, marcas, wavs = [], [], []
    for i, e in enumerate(reel.esc):
        texto = " ".join(x[1] for x in e["golpes"])
        mp3, wav = os.path.join(tmp, f"v{i:02d}.mp3"), os.path.join(tmp, f"v{i:02d}.wav")
        ms = []
        for intento in range(3):
            try:
                ms = asyncio.run(_tts(texto, g.get("voz_id", "es-MX-JorgeNeural"), g.get("voz_ritmo", "+15%"), mp3))
                break
            except Exception as ex:  # red inestable: reintenta
                print("reintento voz", i, ex)
                if intento == 2:
                    raise
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af",
                        "areverse,silenceremove=start_periods=1:start_silence=0.03:start_threshold=-42dB,areverse",
                        "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", wav], check=True)
        with wave.open(wav) as w:
            dur.append(w.getnframes() / w.getframerate())
        marcas.append(ms)
        wavs.append(wav)
        print(f"escena {i + 1}: {dur[-1]:.2f}s, {len(ms)} marcas")
    reel.tiempos(dur, marcas)
    pista = os.path.join(tmp, "voz.wav")
    with wave.open(pista, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(44100)
        for i, wv in enumerate(wavs):
            with wave.open(wv) as w:
                datos = w.readframes(w.getnframes())
            falta = int(round(reel.esc[i]["_dur"] * 44100)) - len(datos) // 2
            out.writeframes(datos + b"\x00\x00" * max(0, falta))
    return pista


def estimar(reel):
    dur = [len(" ".join(x[1] for x in e["golpes"])) / 17.5 + 0.15 for e in reel.esc]
    reel.tiempos(dur, [[] for _ in reel.esc])


def main():
    guion = json.load(open(sys.argv[1], encoding="utf-8"))
    salida = sys.argv[2]
    base = os.path.dirname(os.path.abspath(sys.argv[1]))
    if "--muestras" in sys.argv:
        os.makedirs(salida, exist_ok=True)
        reel = Reel(guion, base, os.path.join(salida, "_clips"))
        for i, e in enumerate(reel.esc):
            c = e.get("clip")
            if c and os.path.exists(os.path.join(base, c["archivo"])):
                reel.clips.preparar(e, i)
        estimar(reel)
        reel.cuadro(0).save(os.path.join(salida, "00-portada.png"))
        for i, e in enumerate(reel.esc):
            for k, s in enumerate(e["_ini"]):
                fin = e["_ini"][k + 1] if k + 1 < len(e["_ini"]) else e["_dur"]
                reel.cuadro(e["_t0"] + s + (fin - s) * 0.8).save(os.path.join(salida, f"e{i + 1:02d}-g{k + 1}.png"))
        print(f"duración estimada: {reel.total:.1f}s, {len(reel.esc)} escenas")
        return
    tmp = salida + ".partes"
    os.makedirs(tmp, exist_ok=True)
    reel = Reel(guion, base, tmp)
    for i, e in enumerate(reel.esc):
        reel.clips.preparar(e, i)
    pista = None
    if "--mudo" in sys.argv:
        estimar(reel)
    else:
        pista = voz(reel, tmp)
    print(f"duración: {reel.total:.1f}s")
    video = os.path.join(tmp, "video.mp4")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    for n in range(int(reel.total * FPS)):
        p.stdin.write(reel.cuadro(n / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("falló la codificación del video")
    parcial = salida + ".tmp.mp4"
    if pista:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", pista, "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-af", "loudnorm=I=-15:TP=-1.5:LRA=9", "-c:a", "aac", "-b:a", "160k",
                        "-ar", "44100", "-shortest", "-movflags", "+faststart", parcial], check=True)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-c", "copy", "-movflags", "+faststart", parcial],
                       check=True)
    os.replace(parcial, salida)
    reel.clips.limpiar()
    for f in os.listdir(tmp):
        os.remove(os.path.join(tmp, f))
    os.rmdir(tmp)
    print("listo:", salida)


if __name__ == "__main__":
    main()
