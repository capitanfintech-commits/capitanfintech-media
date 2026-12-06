"""Historias de noticia (1080 x 1920) para Instagram.

Uso (desde herramientas): python3 noticia.py <noticia.json> <carpeta_salida>

noticia.json: lista de historias. Cada una:
{
  "archivo": "1-que-paso.png",
  "etiqueta": "NOTICIA DEL DÍA",
  "titulo": "Por qué cayó bitcoin",
  "dato": "-10 %", "pie_dato": "en un solo día",      (opcionales)
  "puntos": [["Título corto", "Explicación en una o dos líneas."], ...],
  "fuente": "Fuentes: ..."
}
No uses flechas ni emojis: la fuente no los tiene.
"""
import json
import os
import sys

from PIL import Image, ImageDraw

from carrusel import BG, GOLD, MUTED, PANEL, WHITE, font, symbol, wrap

W, H = 1080, 1920
M = 80
ROJO = (240, 96, 96)


def lineas(d, texto, f, ancho):
    out, cur = [], ""
    for p in texto.split():
        t = (cur + " " + p).strip()
        if d.textlength(t, font=f) <= ancho:
            cur = t
        else:
            out.append(cur)
            cur = p
    if cur:
        out.append(cur)
    return out


def historia(h, n, total):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    arriba, abajo, sep = 380, H - 300, 24
    ft = font("Bold", 84)
    tl = lineas(d, h["titulo"], ft, W - 2 * M)
    for esc in (1.0, 0.97, 0.94, 0.91, 0.88, 0.85, 0.82, 0.79, 0.76):
        bloques = [("titulo", tl, len(tl) * 98 + 30)]
        if h.get("dato"):
            pl = lineas(d, h.get("pie_dato", ""), font("Medium", 32), W - 2 * M - 88)
            bloques.append(("dato", (h["dato"], pl), 190 + len(pl) * 44 + 24))
        fp, fx = font("Bold", int(40 * esc)), font("Regular", int(34 * esc))
        a1, a2, pad = int(52 * esc), int(46 * esc), int(34 * esc)
        for tit, txt in h.get("puntos", []):
            l1 = lineas(d, tit, fp, W - 2 * M - 84)
            l2 = lineas(d, txt, fx, W - 2 * M - 84)
            bloques.append(("punto", (l1, l2), pad + len(l1) * a1 + 8 + len(l2) * a2 + pad))
        total_alto = sum(b[2] for b in bloques) + sep * (len(bloques) - 1)
        if total_alto <= abajo - arriba:
            break
    y = arriba + max(0, (abajo - arriba - total_alto) // 2)

    s = symbol(64)
    im.paste(s, (M, 260))
    d.text((M + s.width + 20, 270), h.get("etiqueta", "NOTICIA DEL DÍA"), font=font("Bold", 34), fill=GOLD)
    if total > 1:
        t = f"{n}/{total}"
        f = font("Bold", 30)
        d.text((W - M - d.textlength(t, font=f), 274), t, font=f, fill=MUTED)

    for tipo, datos, alto in bloques:
        if tipo == "titulo":
            yy = y
            for l in datos:
                d.text((M, yy), l, font=ft, fill=WHITE)
                yy += 98
        elif tipo == "dato":
            d.rounded_rectangle((M, y, W - M, y + alto), radius=26, fill=PANEL)
            fd = font("Bold", 130)
            color = ROJO if datos[0].strip().startswith(("-", "−")) else GOLD
            d.text((M + 40, y + 16), datos[0], font=fd, fill=color)
            yy = y + 182
            for l in datos[1]:
                d.text((M + 44, yy), l, font=font("Medium", 32), fill=MUTED)
                yy += 44
        else:
            l1, l2 = datos
            d.rounded_rectangle((M, y, W - M, y + alto), radius=22, fill=PANEL)
            d.rounded_rectangle((M, y, M + 12, y + alto), radius=6, fill=GOLD)
            yy = y + pad
            for l in l1:
                d.text((M + 48, yy), l, font=fp, fill=WHITE)
                yy += a1
            yy += 8
            for l in l2:
                d.text((M + 48, yy), l, font=fx, fill=MUTED)
                yy += a2
        y += alto + sep

    ff = font("Regular", 26)
    yf = H - 280
    for l in lineas(d, h.get("fuente", ""), ff, W - 2 * M):
        d.text((M, yf), l, font=ff, fill=MUTED)
        yf += 36
    d.text((M, yf + 6), h.get("pie", "Educación, no asesoría financiera.  @capitanfintech"), font=font("Medium", 26), fill=GOLD)
    return im


def main():
    datos = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for i, h in enumerate(datos, 1):
        historia(h, i, len(datos)).save(os.path.join(out, h["archivo"]))
        print(h["archivo"])


if __name__ == "__main__":
    main()
