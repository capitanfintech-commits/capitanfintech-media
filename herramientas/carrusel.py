"""Generador de carruseles de Capitán Fintech (1080 x 1350).

Uso: python3 carrusel.py <archivo.json> <carpeta_salida>
El JSON es una lista de láminas: {"tipo": "portada"|"texto"|"lista"|"cierre", ...}
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
M = 90
BG = (3, 31, 55)
PANEL = (10, 44, 76)
GOLD = (212, 167, 44)
WHITE = (244, 244, 240)
MUTED = (160, 178, 200)
FD = "/usr/share/fonts/truetype/google-fonts/"
HERE = os.path.dirname(os.path.abspath(__file__))


def font(weight, size):
    local = os.path.join(HERE, "fuentes", f"Poppins-{weight}.ttf")
    return ImageFont.truetype(local if os.path.exists(local) else f"{FD}Poppins-{weight}.ttf", size)


def symbol(height):
    s = Image.open(os.path.join(HERE, "capitanfintech-perfil-simbolo.png")).convert("RGB")
    px = s.load()
    xs = [x for x in range(s.width) if any(px[x, y] != BG for y in range(0, s.height, 3))]
    ys = [y for y in range(s.height) if any(px[x, y] != BG for x in range(0, s.width, 3))]
    c = s.crop((xs[0], ys[0], xs[-1] + 1, ys[-1] + 1))
    return c.resize((round(c.width * height / c.height), height), Image.LANCZOS)


def wrap(d, text, f, maxw):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            t = (cur + " " + word).strip()
            if d.textlength(t, font=f) <= maxw:
                cur = t
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def block(d, x, y, text, f, fill, maxw, lh=1.22):
    step = round(f.size * lh)
    for line in wrap(d, text, f, maxw):
        d.text((x, y), line, font=f, fill=fill)
        y += step
    return y


def base(i, n):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 14), fill=GOLD)
    s = symbol(56)
    im.paste(s, (M, H - 118))
    d.text((M + s.width + 18, H - 106), "@capitanfintech", font=font("Medium", 28), fill=MUTED)
    t = f"{i}/{n}"
    f = font("Bold", 28)
    d.text((W - M - d.textlength(t, font=f), H - 106), t, font=f, fill=GOLD)
    return im, d


def render_one(s, i, n):
    if True:
        end = 0
        im, d = base(i, n)
        tipo = s["tipo"]
        mw = W - 2 * M
        if tipo in ("texto", "lista") and "y0" not in s:
            start = 190 if tipo == "texto" else 170
            scratch = render_one(dict(s, y0=start), i, n)[1]
            return render_one(dict(s, y0=max(150, start + (H - 190 - scratch) // 2)), i, n)
        if tipo == "portada":
            big = symbol(300)
            im.paste(big, (M, 150))
            y = 540
            if s.get("antetitulo"):
                d.text((M, y), s["antetitulo"].upper(), font=font("Bold", 30), fill=GOLD)
                y += 62
            y = block(d, M, y, s["titulo"], font("Bold", s.get("tam", 104)), WHITE, mw, 1.08)
            if s.get("sub"):
                y = block(d, M, y + 26, s["sub"], font("Regular", 42), MUTED, mw, 1.3)
            f = font("Bold", 30)
            d.text((M, H - 220), "DESLIZA", font=f, fill=GOLD)
            ax = M + d.textlength("DESLIZA", font=f) + 22
            ay = H - 220 + 22
            d.line((ax, ay, ax + 54, ay), fill=GOLD, width=6)
            d.polygon([(ax + 46, ay - 14), (ax + 68, ay), (ax + 46, ay + 14)], fill=GOLD)
        elif tipo == "texto":
            y = s["y0"]
            d.rectangle((M, y, M + 90, y + 8), fill=GOLD)
            y = block(d, M, y + 44, s["titulo"], font("Bold", 68), WHITE, mw, 1.14)
            y = block(d, M, y + 40, s["cuerpo"], font("Regular", 44), WHITE, mw, 1.38)
            if s.get("nota"):
                y = block(d, M, y + 36, s["nota"], font("Medium", 36), GOLD, mw, 1.35)
            end = y
        elif tipo == "lista":
            y = s["y0"]
            d.rectangle((M, y, M + 90, y + 8), fill=GOLD)
            y = block(d, M, y + 44, s["titulo"], font("Bold", 64), WHITE, mw, 1.14) + 36
            fn, ft = font("Bold", 40), font("Medium", 40)
            for k, item in enumerate(s["items"], 1):
                lines = wrap(d, item, ft, mw - 150)
                h = 44 + len(lines) * 52
                d.rounded_rectangle((M, y, W - M, y + h), radius=18, fill=PANEL)
                if s.get("marca") == "x":
                    cx, cy = M + 52, y + 50
                    d.line((cx - 15, cy - 15, cx + 15, cy + 15), fill=GOLD, width=7)
                    d.line((cx - 15, cy + 15, cx + 15, cy - 15), fill=GOLD, width=7)
                else:
                    d.text((M + 30, y + 22), str(k), font=fn, fill=GOLD)
                yy = y + 22
                for line in lines:
                    d.text((M + 110, yy), line, font=ft, fill=WHITE)
                    yy += 52
                y += h + 22
            end = y
        elif tipo == "cierre":
            big = symbol(220)
            im.paste(big, ((W - big.width) // 2, 220))
            y = 520
            f = font("Bold", 76)
            for line in wrap(d, s["titulo"], f, mw):
                d.text(((W - d.textlength(line, font=f)) / 2, y), line, font=f, fill=WHITE)
                y += 88
            y += 24
            f = font("Regular", 42)
            for line in wrap(d, s["cuerpo"], f, mw - 60):
                d.text(((W - d.textlength(line, font=f)) / 2, y), line, font=f, fill=MUTED)
                y += 58
            if s.get("accion"):
                f = font("Bold", 38)
                tw = d.textlength(s["accion"], font=f)
                x0 = (W - tw) / 2 - 44
                d.rounded_rectangle((x0, y + 40, x0 + tw + 88, y + 130), radius=45, fill=GOLD)
                d.text((x0 + 44, y + 58), s["accion"], font=f, fill=BG)
    return im, end


def render(slides, out):
    os.makedirs(out, exist_ok=True)
    n = len(slides)
    paths = []
    for i, s in enumerate(slides, 1):
        im, _ = render_one(s, i, n)
        p = os.path.join(out, f"{i:02d}.png")
        im.save(p)
        paths.append(p)
    return paths


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        print("\n".join(render(json.load(fh), sys.argv[2])))
