"""El parte del Capitán: historias diarias de precios (1080 x 1920).

Uso: python3 herramientas/parte.py <datos.json> <carpeta_salida>

datos.json:
{
  "fecha": "1 de diciembre de 2026",
  "cripto":     [{"nombre": "Bitcoin", "simbolo": "BTC", "precio": 59691, "cambio": -0.81}, ...],
  "magnificas": [{"nombre": "Apple", "simbolo": "AAPL", "precio": 351.19, "cambio": -0.79}, ...],
  "indices":    [{"nombre": "S&P 500", "simbolo": "", "precio": 7404.20, "cambio": 0.81, "sin_dolar": true}, ...]
}
Las secciones que falten o vengan vacías no se generan (por ejemplo, fines de semana sin bolsa).
"cambio" es el porcentaje frente al cierre anterior (bolsa) o frente a 24 horas antes (cripto).
"""
import json
import os
import sys

from PIL import Image, ImageDraw

from carrusel import BG, GOLD, MUTED, PANEL, WHITE, font, symbol

W, H = 1080, 1920
M = 80
VERDE = (61, 204, 132)
ROJO = (240, 96, 96)

SECCIONES = [
    ("cripto", "1-cripto.png", "Cripto", "Las 5 mayores, sin stablecoins. Cambio en 24 horas.", "Fuente: CoinGecko"),
    ("magnificas", "2-magnificas.png", "Las 7 magníficas", "Precio de cierre y cambio del día.", "Fuente: Yahoo Finance"),
    ("indices", "3-indices.png", "Índices de EE. UU.", "Cierre y cambio del día.", "Fuente: Yahoo Finance"),
]


def precio_txt(v, sin_dolar=False):
    if v >= 1000:
        s = f"{v:,.0f}" if v >= 10000 else f"{v:,.2f}"
    elif v >= 1:
        s = f"{v:,.2f}"
    else:
        s = f"{v:,.4f}"
    s = s.replace(",", "@").replace(".", ",").replace("@", ".")
    return s if sin_dolar else "$" + s


def cambio_txt(c):
    return f"{abs(c):.2f}".replace(".", ",") + "%"


def historia(titulo, sub, fuente, fecha, filas, n, total):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    y = 260
    s = symbol(64)
    im.paste(s, (M, y))
    d.text((M + s.width + 20, y + 10), "EL PARTE DEL CAPITÁN", font=font("Bold", 34), fill=GOLD)
    t = f"{n}/{total}"
    f = font("Bold", 30)
    d.text((W - M - d.textlength(t, font=f), y + 14), t, font=f, fill=MUTED)
    y += 120
    d.text((M, y), titulo, font=font("Bold", 84), fill=WHITE)
    y += 112
    d.text((M, y), fecha, font=font("Medium", 36), fill=MUTED)
    y += 54
    d.text((M, y), sub, font=font("Regular", 30), fill=MUTED)
    y += 76

    libre = (H - 330) - y
    alto = min(150, (libre - 18 * (len(filas) - 1)) // len(filas))
    fn, fs, fp, fc = font("Bold", 44), font("Medium", 28), font("Bold", 46), font("Bold", 34)
    for fila in filas:
        d.rounded_rectangle((M, y, W - M, y + alto), radius=22, fill=PANEL)
        cy = y + alto // 2
        if fila.get("simbolo"):
            d.text((M + 32, cy - 46), fila["nombre"], font=fn, fill=WHITE)
            d.text((M + 32, cy + 12), fila["simbolo"], font=fs, fill=MUTED)
        else:
            d.text((M + 32, cy - 30), fila["nombre"], font=fn, fill=WHITE)
        c = fila["cambio"]
        color = VERDE if c > 0 else ROJO if c < 0 else MUTED
        ct = cambio_txt(c)
        pw = d.textlength(ct, font=fc) + 86
        x1 = W - M - 28
        x0 = x1 - pw
        d.rounded_rectangle((x0, cy - 34, x1, cy + 34), radius=34, fill=color)
        tx, ty = x0 + 24, cy
        if c > 0:
            d.polygon([(tx, ty + 12), (tx + 14, ty - 12), (tx + 28, ty + 12)], fill=BG)
        elif c < 0:
            d.polygon([(tx, ty - 12), (tx + 14, ty + 12), (tx + 28, ty - 12)], fill=BG)
        else:
            d.rectangle((tx, ty - 3, tx + 28, ty + 3), fill=BG)
        d.text((x0 + 62, cy - 25), ct, font=fc, fill=BG)
        pt = precio_txt(fila["precio"], fila.get("sin_dolar", False))
        d.text((x0 - 28 - d.textlength(pt, font=fp), cy - 33), pt, font=fp, fill=WHITE)
        y += alto + 18

    f = font("Regular", 26)
    d.text((M, H - 300), fuente + ". Datos informativos, no es asesoría financiera.", font=f, fill=MUTED)
    return im


def render(datos, out):
    os.makedirs(out, exist_ok=True)
    activas = [s for s in SECCIONES if datos.get(s[0])]
    rutas = []
    for i, (clave, archivo, titulo, sub, fuente) in enumerate(activas, 1):
        im = historia(titulo, sub, fuente, datos["fecha"], datos[clave], i, len(activas))
        p = os.path.join(out, archivo)
        im.save(p)
        rutas.append(p)
    return rutas


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        print("\n".join(render(json.load(fh), sys.argv[2])))
