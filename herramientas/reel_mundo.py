"""Reels "un mundo, una toma" de Capitán Fintech (1080 x 1920, 30 fps).

Formato 3: una sola escena en 3D sencillo, sin cortes. La cámara viaja sin parar y cada
idea del guion es un objeto del mundo. Texto mínimo arriba, palabra por palabra con la voz.

Uso (desde la carpeta herramientas):
  python3 reel_mundo.py <guion.json> <salida.mp4>             con voz (edge-tts)
  python3 reel_mundo.py <guion.json> <salida.mp4> --mudo      sin voz, tiempos estimados
  python3 reel_mundo.py <guion.json> <carpeta> --muestras     cuadros sueltos para revisar

guion.json:
{"formato": 3, "mundo": "arbol", "voz_id": "es-MX-JorgeNeural", "voz_ritmo": "+8%",
 "regalo": "AGUINALDO", "adornos": ["DISFRUTAR", "GUARDAR", "APRENDER"],
 "cierre": ["FELIZ NAVIDAD", "FINTECH ARMY"],
 "frases": [{"texto": "lo que se lee", "voz": "lo que dice la voz (opcional)"}, ... 8 frases]}

Las 8 frases del mundo "arbol" son, en orden: gancho (regalo), dividir (salen tres luces),
adorno 1, adorno 2, adorno 3, énfasis en el adorno 3, pregunta (árbol entero), cierre (estrella).
"""
import asyncio
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave

import cairocffi as cairo

W, H, FPS = 1080, 1920, 30
CX, CY = 540, 1000
D = 14.0
AZUL = (3 / 255, 31 / 255, 55 / 255)
ORO = (212 / 255, 167 / 255, 44 / 255)
BLANCO = (244 / 255, 244 / 255, 240 / 255)
ROJO = (214 / 255, 48 / 255, 49 / 255)
HIELO = (120 / 255, 200 / 255, 255 / 255)
COL_ADORNO = [ROJO, ORO, HIELO]
TIERS = [(1.4, 3.25, 4.7), (3.0, 2.75, 6.0), (4.5, 2.25, 7.2), (5.9, 1.75, 8.3), (7.1, 1.25, 9.3)]  # (y borde, radio, y punta)
FI = [0.6, 1.5, 2.4]          # ángulo de los tres adornos grandes
Y_AD = [TIERS[0][0] - 0.62, TIERS[1][0] - 0.62, TIERS[2][0] - 0.62]
R_AD = [TIERS[0][1] * 0.97, TIERS[1][1] * 0.97, TIERS[2][1] * 0.97]
Y_ESTRELLA = 9.75
PAUSA = 0.14


def fuentes():
    dst = os.path.expanduser("~/.local/share/fonts")
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fuentes")
    if not os.path.exists(os.path.join(dst, "Poppins-Black.ttf")):
        os.makedirs(dst, exist_ok=True)
        for f in os.listdir(src):
            if f.endswith(".ttf"):
                shutil.copy(os.path.join(src, f), dst)
        subprocess.run(["fc-cache", "-f"], check=False)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def sm(x):
    x = clamp(x)
    return x * x * x * (x * (x * 6 - 15) + 10)


def fuera(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def rebote(x):
    x = clamp(x)
    c = 1.70158 * 1.4
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def mix(a, b, k):
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


class Camara:
    def __init__(self, yc, th, z):
        self.yc, self.th, self.z = yc, th, z
        self.c, self.s = math.cos(th), math.sin(th)

    def p(self, x, y, z):
        xr = x * self.c - z * self.s
        zr = x * self.s + z * self.c
        k = self.z * D / (D - zr)
        return CX + xr * k, CY - (y - self.yc) * k, k, zr

    def polar(self, r, fi, y):
        return self.p(r * math.sin(fi), y, r * math.cos(fi))


class Mundo:
    def __init__(self, g):
        self.g = g
        self.frases = g["frases"]
        rnd = random.Random(7)
        self.copos = [(rnd.random() * W, rnd.random() * H, 2 + rnd.random() * 5, 60 + rnd.random() * 130,
                       rnd.random() * 6.28, rnd.choice((0.35, 0.6, 1.0))) for _ in range(150)]
        self.estrellas = [(rnd.random() * W * 2, rnd.random() * 1500, 0.8 + rnd.random() * 2.2, rnd.random() * 6.28)
                          for _ in range(140)]
        self.pinos = [(rnd.random() * 6.283, 24 + rnd.random() * 14, 3.5 + rnd.random() * 3) for _ in range(46)]
        self.mini = []
        for i, (yb, r, _) in enumerate(TIERS):
            n = 11 - i
            for j in range(n):
                fi = 6.283 * j / n + i * 0.7
                if i < 3 and abs(math.remainder(fi - FI[i], 6.283)) < 0.42:
                    continue
                self.mini.append((i, fi, rnd.choice((ROJO, ORO, BLANCO, HIELO)), rnd.random() * 6.28))

    # ---------- tiempos ----------
    def tiempos(self, dur, marcas):
        t, self.c, self.pal = 0.35, [], []
        for i, f in enumerate(self.frases):
            self.c.append(t)
            ws = f["texto"].split()
            ms = [m[0] for m in marcas[i]] if marcas[i] else []
            if len(ms) != len(ws):
                ms = [dur[i] * (k / len(ws)) * 0.96 for k in range(len(ws))]
            grupos, cur = [], []
            for k, w in enumerate(ws):
                cur.append((w, t + ms[k]))
                if len(cur) == 3 or w[-1] in ".,:;?!" or len(" ".join(x[0] for x in cur)) > 15:
                    grupos.append(cur)
                    cur = []
            if cur:
                grupos.append(cur)
            for gi, gr in enumerate(grupos):
                fin = grupos[gi + 1][0][1] if gi + 1 < len(grupos) else t + dur[i] + PAUSA
                self.pal.append((gr, gr[0][1], fin, i))
            f["_ini"], f["_dur"] = t, dur[i] + PAUSA
            t += dur[i] + PAUSA
        self.total = t + 1.6
        c = self.c
        self.sal = c[1] + 0.15                       # se abre el regalo
        self.lleg = [c[2] + 0.25, c[3] + 0.25, c[4] + 0.25]   # cada luz enciende su adorno
        self.estrella = c[7] + 0.15
        # claves de cámara: (t, yc, th, zoom)
        self.claves = [
            (0.0, 1.75, -0.12, 160), (c[1] + 0.1, 1.85, 0.0, 180), (self.sal + 0.8, 2.1, 0.12, 165),
            (self.lleg[0] + 0.1, Y_AD[0] + 0.25, FI[0], 205), (self.lleg[1] - 1.3, Y_AD[0] + 0.32, FI[0] + 0.14, 215),
            (self.lleg[1] + 0.1, Y_AD[1] + 0.25, FI[1], 215), (self.lleg[2] - 1.3, Y_AD[1] + 0.32, FI[1] + 0.14, 225),
            (self.lleg[2] + 0.1, Y_AD[2] + 0.25, FI[2], 225), (c[5], Y_AD[2] + 0.28, FI[2] + 0.09, 240),
            (c[6] - 0.1, Y_AD[2] + 0.2, FI[2] + 0.02, 300), (c[6] + 1.1, 6.0, 1.62, 122),
            (c[7], 6.3, 1.45, 120), (c[7] + 1.2, 6.75, 1.3, 120), (self.total + 0.5, 6.8, 1.05, 116),
        ]

    def camara(self, t):
        k = self.claves
        for i in range(len(k) - 1):
            if t <= k[i + 1][0]:
                u = sm((t - k[i][0]) / max(1e-6, k[i + 1][0] - k[i][0]))
                v = [k[i][j] + (k[i + 1][j] - k[i][j]) * u for j in (1, 2, 3)]
                break
        else:
            v = list(k[-1][1:])
        v[0] += 0.03 * math.sin(t * 1.3)
        v[1] += 0.012 * math.sin(t * 0.9 + 1)
        return Camara(v[0], v[1], v[2])

    def guia(self, t):
        """Posición (r, fi, y) de la luz guía que sube por el árbol."""
        pts = [(self.sal, 3.7, 0.0, 0.95), (self.sal + 0.75, 3.75, 0.05, 1.75)]
        for i in range(3):
            pts.append((self.lleg[i], R_AD[i] + 0.12, FI[i], Y_AD[i]))
        if t <= pts[0][0]:
            return pts[0][1:]
        for i in range(len(pts) - 1):
            if t <= pts[i + 1][0]:
                a, b = pts[i], pts[i + 1]
                if i >= 2 and t < a[0] + 0.55 * (b[0] - a[0]):
                    u = 0.0
                elif i >= 2:
                    u = sm((t - a[0] - 0.55 * (b[0] - a[0])) / (0.45 * (b[0] - a[0])))
                else:
                    u = sm((t - a[0]) / (b[0] - a[0]))
                r = a[1] + (b[1] - a[1]) * u + 0.5 * math.sin(math.pi * u) * (i >= 1)
                return r, a[2] + (b[2] - a[2]) * u, a[3] + (b[3] - a[3]) * u
        return pts[-1][1:]

    # ---------- dibujo ----------
    def texto(self, cr, s, x, y, tam, col, fam="Poppins Black", alfa=1.0, borde=0.0, ancla="c"):
        cr.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(tam)
        e = cr.text_extents(s)
        x0 = x - e[2] / 2 - e[0] if ancla == "c" else x
        if borde:
            cr.move_to(x0, y)
            cr.text_path(s)
            cr.set_source_rgba(AZUL[0] * 0.5, AZUL[1] * 0.5, AZUL[2] * 0.5, 0.85 * alfa)
            cr.set_line_width(borde)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            cr.stroke()
        cr.move_to(x0, y)
        cr.set_source_rgba(col[0], col[1], col[2], alfa)
        cr.show_text(s)
        return e[4]

    def brillo(self, cr, x, y, r, col, alfa):
        if r < 1 or alfa <= 0.01:
            return
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        g.add_color_stop_rgba(0, col[0], col[1], col[2], alfa)
        g.add_color_stop_rgba(0.35, col[0], col[1], col[2], alfa * 0.35)
        g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
        cr.set_source(g)
        cr.arc(x, y, r, 0, 6.2832)
        cr.fill()

    def bola(self, cr, x, y, r, col, luz=1.0):
        base = mix(mix(col, (0.05, 0.10, 0.16), 0.62), col, luz)
        g = cairo.RadialGradient(x - r * 0.35, y - r * 0.4, r * 0.08, x, y, r)
        g.add_color_stop_rgb(0, *mix(base, (1, 1, 1), 0.6))
        g.add_color_stop_rgb(0.45, *base)
        g.add_color_stop_rgb(1, *mix(base, (0, 0, 0), 0.5))
        cr.set_source(g)
        cr.arc(x, y, r, 0, 6.2832)
        cr.fill()

    def fondo(self, cr, cam, t):
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, 0.004, 0.05, 0.10)
        g.add_color_stop_rgb(0.6, 0.02, 0.15, 0.27)
        g.add_color_stop_rgb(1, 0.06, 0.26, 0.42)
        cr.set_source(g)
        cr.paint()
        hor = CY + cam.yc * cam.z * D / (D + 38)
        for (x, y, r, f) in self.estrellas:
            sx = (x - cam.th * 260) % (W * 2) - W / 2
            sy = y * 0.9 + cam.yc * 22 - 260
            if sy < hor - 10 and -5 < sx < W + 5:
                a = 0.45 + 0.4 * math.sin(t * 2.2 + f)
                cr.set_source_rgba(1, 1, 0.95, a)
                cr.arc(sx, sy, r, 0, 6.2832)
                cr.fill()
        # suelo nevado
        g = cairo.LinearGradient(0, hor, 0, H)
        g.add_color_stop_rgb(0, 0.36, 0.50, 0.66)
        g.add_color_stop_rgb(0.25, 0.62, 0.74, 0.86)
        g.add_color_stop_rgb(1, 0.90, 0.95, 1.0)
        cr.set_source(g)
        cr.rectangle(0, hor, W, H - hor)
        cr.fill()
        self.brillo(cr, CX, hor, 900, (0.55, 0.75, 1.0), 0.22)
        # pinos lejanos
        orden = []
        for (fi, r, h) in self.pinos:
            x, y, k, zr = cam.polar(r, fi, 0)
            if zr < -6:
                orden.append((zr, x, y, k, h))
        for zr, x, y, k, h in sorted(orden):
            nie = clamp((-zr - 6) / 34)
            cr.set_source_rgb(*mix((0.03, 0.22, 0.24), (0.20, 0.36, 0.50), nie))
            for j in range(3):
                b = y - h * k * 0.28 * j
                a = h * k * (0.34 - 0.07 * j)
                cr.move_to(x - a, b)
                cr.line_to(x + a, b)
                cr.line_to(x, b - h * k * 0.5)
                cr.close_path()
                cr.fill()

    def arbol(self, cr, cam, t, luz, guia_xy):
        # sombra y tronco
        cr.save()
        x, y, k, _ = cam.p(0, 0, 0)
        cr.translate(x, y)
        cr.scale(1, clamp(cam.yc / D * 1.1 + 0.05, 0.05, 0.6))
        self.brillo(cr, 0, 0, 5.2 * k, (0.02, 0.10, 0.22), 0.75)
        cr.restore()
        x0, y0, k0, _ = cam.p(0, 0, 0)
        x1, y1, _, _ = cam.p(0, 2.1, 0)
        cr.set_source_rgb(0.30, 0.19, 0.11)
        cr.rectangle(x0 - 0.42 * k0, y1, 0.84 * k0, y0 - y1)
        cr.fill()
        for i, (yb, r, ya) in enumerate(TIERS):
            ax, ay, _, _ = cam.p(0, ya, 0)
            arco = []
            n = 46
            for j in range(n + 1):
                d = -1.72 + 3.44 * j / n
                fi = cam.th + d
                rr = r * (1 + 0.055 * math.cos(11 * fi + i * 1.3)) * (1 - 0.02 * abs(d))
                arco.append(cam.polar(rr, fi, yb + 0.05 * math.cos(11 * fi + i * 1.3)))
            izq, der = arco[0][0], arco[-1][0]
            cr.move_to(ax, ay)
            for q in arco:
                cr.line_to(q[0], q[1])
            cr.close_path()
            g = cairo.LinearGradient(izq, 0, der, 0)
            g.add_color_stop_rgb(0, 0.02, 0.24, 0.16)
            g.add_color_stop_rgb(0.34, 0.10, 0.52, 0.30)
            g.add_color_stop_rgb(0.62, 0.05, 0.38, 0.23)
            g.add_color_stop_rgb(1, 0.01, 0.17, 0.13)
            cr.set_source(g)
            cr.fill_preserve()
            bajo = max(q[1] for q in arco)
            g = cairo.LinearGradient(0, ay, 0, bajo)
            g.add_color_stop_rgba(0, 0, 0.05, 0.05, 0.62 if i < len(TIERS) - 1 else 0.1)
            g.add_color_stop_rgba(0.55, 0, 0.05, 0.05, 0.12)
            g.add_color_stop_rgba(1, 0, 0, 0, 0)
            cr.set_source(g)
            cr.fill()
            # nieve en el borde
            kk = arco[n // 2][2]
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            cr.move_to(arco[2][0], arco[2][1])
            for q in arco[3:-2]:
                cr.line_to(q[0], q[1])
            cr.set_source_rgba(0.95, 0.98, 1, 0.92)
            cr.set_line_width(0.13 * kk)
            cr.stroke()
            # luces y adornos pequeños de este piso
            nl = 11
            for j in range(nl):
                fi = 6.283 * j / nl - (i * 1.3) / 11
                d = math.cos(fi - cam.th)
                if d > 0.08:
                    x, y, k, _ = cam.polar(r * 1.03, fi, yb - 0.04)
                    col = (ORO, BLANCO, ROJO)[(j + i) % 3]
                    tw = 0.55 + 0.45 * math.sin(t * 4.3 + j * 2.1 + i)
                    self.brillo(cr, x, y, 0.34 * k, col, 0.75 * tw * min(1, d * 3))
                    cr.set_source_rgba(1, 1, 0.9, min(1, d * 3))
                    cr.arc(x, y, 0.045 * k, 0, 6.2832)
                    cr.fill()
            for (ti, fi, col, f) in self.mini:
                if ti != i:
                    continue
                d = math.cos(fi - cam.th)
                if d > 0.12:
                    bal = 0.03 * math.sin(t * 1.7 + f)
                    x, y, k, _ = cam.polar(r * 0.98, fi + bal, yb - 0.36)
                    cr.set_source_rgba(0.85, 0.75, 0.4, 0.9)
                    cr.set_line_width(max(1.2, 0.012 * k))
                    xx, yy, _, _ = cam.polar(r * 0.98, fi, yb - 0.08)
                    cr.move_to(xx, yy)
                    cr.line_to(x, y)
                    cr.stroke()
                    self.bola(cr, x, y, 0.155 * k, col)
            if i < 3:
                self.adorno(cr, cam, t, i, luz[i], guia_xy)

    def icono(self, cr, i, r):
        cr.set_source_rgba(1, 1, 1, 0.96)
        cr.set_line_width(r * 0.09)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if i == 0:      # regalo: disfrutar
            cr.rectangle(-r * 0.42, -r * 0.12, r * 0.84, r * 0.56)
            cr.stroke()
            cr.rectangle(-r * 0.50, -r * 0.30, r * 1.0, r * 0.2)
            cr.stroke()
            cr.move_to(0, -r * 0.30)
            cr.line_to(0, r * 0.44)
            cr.stroke()
            cr.arc(-r * 0.15, -r * 0.42, r * 0.14, 0, 6.2832)
            cr.stroke()
            cr.arc(r * 0.15, -r * 0.42, r * 0.14, 0, 6.2832)
            cr.stroke()
        elif i == 1:    # candado: guardar
            cr.rectangle(-r * 0.36, -r * 0.08, r * 0.72, r * 0.54)
            cr.fill()
            cr.arc(0, -r * 0.10, r * 0.24, math.pi, 0)
            cr.stroke()
            cr.set_source_rgba(ORO[0] * 0.6, ORO[1] * 0.6, ORO[2] * 0.3, 1)
            cr.arc(0, r * 0.16, r * 0.08, 0, 6.2832)
            cr.fill()
        else:           # bombilla: aprender
            cr.arc(0, -r * 0.12, r * 0.30, 0, 6.2832)
            cr.stroke()
            cr.move_to(-r * 0.13, r * 0.28)
            cr.line_to(r * 0.13, r * 0.28)
            cr.stroke()
            cr.move_to(-r * 0.09, r * 0.42)
            cr.line_to(r * 0.09, r * 0.42)
            cr.stroke()
            for a in (-2.6, -1.57, -0.55):
                cr.move_to(math.cos(a) * r * 0.42, -r * 0.12 + math.sin(a) * r * 0.42)
                cr.line_to(math.cos(a) * r * 0.54, -r * 0.12 + math.sin(a) * r * 0.54)
                cr.stroke()

    def adorno(self, cr, cam, t, i, luz, guia_xy):
        d = math.cos(FI[i] - cam.th)
        if d < 0.05:
            return
        bal = 0.035 * math.sin(t * 1.5 + i * 2)
        x, y, k, _ = cam.polar(R_AD[i], FI[i] + bal, Y_AD[i])
        xx, yy, _, _ = cam.polar(R_AD[i], FI[i], TIERS[i][0] - 0.06)
        col = COL_ADORNO[i]
        golpe = 1.0
        dt = t - self.lleg[i]
        if 0 <= dt < 0.6:
            golpe = 1 + 0.28 * math.sin(math.pi * dt / 0.6) * (1 - dt / 0.6)
        enf = 0.0
        if i == 2 and self.c[5] <= t < self.c[6] + 0.4:
            enf = 0.5 + 0.5 * math.sin((t - self.c[5]) * 7)
        if t >= self.c[6] + 0.9:
            q = (t - self.c[6] - 0.9 - i * 0.35)
            if 0 <= q < 0.6:
                golpe = 1 + 0.25 * math.sin(math.pi * q / 0.6)
        r = 0.43 * k * golpe * (1 + 0.06 * enf)
        cr.set_source_rgba(0.85, 0.75, 0.4, 1)
        cr.set_line_width(max(2, 0.02 * k))
        cr.move_to(xx, yy)
        cr.line_to(x, y - r)
        cr.stroke()
        if luz > 0:
            self.brillo(cr, x, y, r * (2.6 + 0.5 * math.sin(t * 3 + i) + 1.2 * enf), col, 0.55 * luz * min(1, d * 2.5))
        self.bola(cr, x, y, r, col, luz)
        cr.set_source_rgb(0.86, 0.72, 0.30)
        cr.rectangle(x - r * 0.16, y - r * 1.12, r * 0.32, r * 0.18)
        cr.fill()
        if luz > 0.5:
            cr.save()
            cr.translate(x, y)
            self.icono(cr, i, r)
            cr.restore()
            # etiqueta
            ap = rebote((t - self.lleg[i] - 0.1) / 0.45) if t < self.lleg[i] + 0.6 else 1.0
            tam = clamp(0.30 * k, 34, 76) * ap
            if tam > 6:
                a = min(1, d * 2.2) * (clamp(1 - (abs(x - CX) - 330) / 150) if cam.z > 160 else 1.0)
                nombre = self.g["adornos"][i]
                cr.select_font_face("Poppins Black")
                cr.set_font_size(tam)
                e = cr.text_extents(nombre)
                bw, bh = e[2] + tam * 0.7, tam * 1.45
                by = y + r + tam * 0.45
                cr.set_source_rgba(AZUL[0], AZUL[1], AZUL[2], 0.88 * a)
                self.redondo(cr, x - bw / 2, by, bw, bh, bh / 2)
                cr.fill_preserve()
                cr.set_source_rgba(col[0], col[1], col[2], a)
                cr.set_line_width(max(2, tam * 0.07))
                cr.stroke()
                self.texto(cr, nombre, x, by + bh * 0.72, tam, BLANCO, alfa=a)

    def redondo(self, cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -1.5708, 0)
        cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
        cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
        cr.arc(x + r, y + r, r, 3.1416, 4.7124)
        cr.close_path()

    def regalo(self, cr, cam, t):
        x, y, k, zr = cam.polar(3.7, 0.0, 0)
        if zr < 0.5:
            return
        w, h = 1.25 * k, 1.0 * k
        tiembla = 0.0
        if t < self.sal:
            f = clamp((t - 0.2) / 0.5)
            tiembla = 0.05 * math.sin(t * 17) * f * (0.5 + 0.5 * math.sin(t * 2.6))
        abre = clamp((t - self.sal) / 0.5)
        cr.save()
        cr.translate(x, y)
        cr.rotate(tiembla)
        salto = -0.10 * k * abs(math.sin(t * 8.5)) * (t < self.sal) * clamp((t - 0.2) / 0.5)
        cr.translate(0, salto)
        if abre > 0:
            self.brillo(cr, 0, -h, 2.2 * k * fuera(abre), (1, 0.95, 0.7), 0.85 * (1 - 0.5 * clamp((t - self.sal - 0.6) / 1.2)))
        g = cairo.LinearGradient(-w / 2, 0, w / 2, 0)
        g.add_color_stop_rgb(0, 0.78, 0.13, 0.15)
        g.add_color_stop_rgb(0.55, 0.90, 0.22, 0.22)
        g.add_color_stop_rgb(1, 0.55, 0.07, 0.10)
        cr.set_source(g)
        cr.rectangle(-w / 2, -h, w, h)
        cr.fill()
        cr.set_source_rgb(*ORO)
        cr.rectangle(-w * 0.07, -h, w * 0.14, h)
        cr.fill()
        # etiqueta del regalo
        tam = 0.155 * k
        cr.set_source_rgba(BLANCO[0], BLANCO[1], BLANCO[2], 0.97)
        self.redondo(cr, -w * 0.44, -h * 0.66, w * 0.88, tam * 1.7, tam * 0.3)
        cr.fill()
        self.texto(cr, self.g.get("regalo", "AGUINALDO"), 0, -h * 0.66 + tam * 1.22, tam, AZUL)
        # tapa
        cr.save()
        cr.translate(0, -h - fuera(abre) * 1.5 * k)
        cr.rotate(-0.9 * fuera(abre))
        cr.translate(fuera(abre) * 0.9 * k, 0)
        a = 1 - clamp((abre - 0.55) / 0.45)
        cr.set_source_rgba(0.93, 0.25, 0.25, a)
        cr.rectangle(-w * 0.56, -h * 0.22, w * 1.12, h * 0.24)
        cr.fill()
        cr.set_source_rgba(ORO[0], ORO[1], ORO[2], a)
        cr.rectangle(-w * 0.08, -h * 0.22, w * 0.16, h * 0.24)
        cr.fill()
        for sx in (-1, 1):
            cr.save()
            cr.translate(sx * w * 0.13, -h * 0.34)
            cr.scale(1.3, 1)
            cr.arc(0, 0, h * 0.13, 0, 6.2832)
            cr.restore()
            cr.set_line_width(h * 0.07)
            cr.stroke()
        cr.restore()
        cr.restore()

    def luces(self, cr, cam, t, delante):
        if t < self.sal + 0.05:
            return
        for i in range(3):
            if t >= self.lleg[i] + 0.05:
                continue
            tt = t - 0.09 * i
            r, fi, y = self.guia(tt)
            sub = clamp((t - self.sal) / 0.75)
            fi += (i - 1) * 0.11 * sub * (1 if t < self.lleg[0] - 0.4 else 0.5)
            y += 0.16 * math.sin(t * 5 + i * 2.1) * sub + (i - 1) * 0.10
            x, yy, k, zr = cam.polar(r, fi, y)
            if (zr > 0) != delante:
                continue
            col = mix(COL_ADORNO[i], (1, 1, 1), 0.25)
            for j in range(6, 0, -1):
                r2, f2, y2 = self.guia(tt - j * 0.035)
                f2 += (i - 1) * 0.11 * sub * (1 if t < self.lleg[0] - 0.4 else 0.5)
                x2, yy2, k2, _ = cam.polar(r2, f2, y2 + (i - 1) * 0.10)
                self.brillo(cr, x2, yy2, 0.16 * k2, col, 0.22 * (1 - j / 7))
            self.brillo(cr, x, yy, 0.62 * k, col, 0.95)
            cr.set_source_rgb(1, 1, 0.96)
            cr.arc(x, yy, 0.085 * k, 0, 6.2832)
            cr.fill()

    def estrella_(self, cr, cam, t):
        x, y, k, _ = cam.p(0, Y_ESTRELLA, 0)
        on = clamp((t - self.estrella) / 0.5)
        col = mix((0.55, 0.50, 0.35), (1.0, 0.86, 0.30), on)
        if on > 0:
            rr = (3.4 + 0.5 * math.sin(t * 4)) * k * fuera(on)
            self.brillo(cr, x, y, rr, (1, 0.9, 0.5), 0.75)
            cr.save()
            cr.translate(x, y)
            cr.rotate(t * 0.35)
            for j in range(8):
                cr.rotate(6.2832 / 8)
                g = cairo.LinearGradient(0, 0, rr * 1.1, 0)
                g.add_color_stop_rgba(0, 1, 0.95, 0.7, 0.5 * on)
                g.add_color_stop_rgba(1, 1, 0.95, 0.7, 0)
                cr.set_source(g)
                cr.move_to(0, -0.05 * k)
                cr.line_to(rr * 1.1, 0)
                cr.line_to(0, 0.05 * k)
                cr.fill()
            cr.restore()
        R = 0.58 * k * (1 + 0.22 * math.sin(math.pi * clamp((t - self.estrella) / 0.5)) * (on < 1))
        cr.save()
        cr.translate(x, y)
        cr.rotate(0.06 * math.sin(t * 2))
        for j in range(10):
            a = -1.5708 + j * 0.62832
            rad = R if j % 2 == 0 else R * 0.45
            (cr.move_to if j == 0 else cr.line_to)(math.cos(a) * rad, math.sin(a) * rad)
        cr.close_path()
        g = cairo.RadialGradient(-R * 0.2, -R * 0.3, 0, 0, 0, R)
        g.add_color_stop_rgb(0, *mix(col, (1, 1, 1), 0.6))
        g.add_color_stop_rgb(1, *col)
        cr.set_source(g)
        cr.fill()
        cr.restore()

    def nieve(self, cr, cam, t, capa):
        for (x, y, r, v, f, c) in self.copos:
            if c != capa:
                continue
            sx = (x + 28 * math.sin(t * 0.8 + f) - cam.th * 380 * c) % W
            sy = (y + v * c * t + cam.yc * 95 * c) % H
            cr.set_source_rgba(1, 1, 1, 0.30 + 0.5 * c)
            cr.arc(sx, sy, r * c, 0, 6.2832)
            cr.fill()

    def subtitulo(self, cr, t):
        for gr, ini, fin, fi in self.pal:
            if ini - 0.05 <= t < fin and fi < 7:
                cr.select_font_face("Poppins Black")
                tam = 86 if fi == 0 else 70
                cr.set_font_size(tam)
                total = sum(cr.text_extents(w + " ")[4] for w, _ in gr) - cr.text_extents(" ")[4]
                if total > 920:
                    tam = tam * 920 / total
                    cr.set_font_size(tam)
                    total = sum(cr.text_extents(w + " ")[4] for w, _ in gr) - cr.text_extents(" ")[4]
                ent = fuera((t - ini + 0.05) / 0.14)
                x = CX - total / 2
                y = 410 + (1 - ent) * 18
                for w, tw in gr:
                    dicho = t >= tw - 0.03
                    activa = dicho and not any(t >= o - 0.03 for _, o in gr if o > tw)
                    col = ORO if activa else BLANCO
                    a = ent * (1.0 if dicho else 0.45)
                    x += self.texto(cr, w, x, y, tam, col, alfa=a, borde=tam * 0.16, ancla="i") + cr.text_extents(" ")[4]
                return

    def cierre(self, cr, t):
        dt = t - self.c[7]
        if dt < 0:
            return
        a1 = rebote(dt / 0.5)
        l1, l2 = self.g.get("cierre", ["FELIZ NAVIDAD", "FINTECH ARMY"])
        cr.save()
        cr.translate(CX, 400)
        cr.scale(a1, a1)
        self.texto(cr, l1, 0, 0, 104, ORO, alfa=clamp(dt / 0.2), borde=16)
        cr.restore()
        if dt > 0.55:
            a2 = fuera((dt - 0.55) / 0.4)
            self.texto(cr, l2, CX, 505 + (1 - a2) * 20, 66, BLANCO, alfa=a2, borde=11)

    def cuadro(self, t):
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        cr = cairo.Context(surf)
        cam = self.camara(t)
        luz = [clamp((t - self.lleg[i]) / 0.25) for i in range(3)]
        self.fondo(cr, cam, t)
        self.nieve(cr, cam, t, 0.35)
        self.luces(cr, cam, t, False)
        self.arbol(cr, cam, t, luz, None)
        self.estrella_(cr, cam, t)
        self.nieve(cr, cam, t, 0.6)
        self.regalo(cr, cam, t)
        self.luces(cr, cam, t, True)
        self.nieve(cr, cam, t, 1.0)
        # viñeta suave arriba para el texto
        g = cairo.LinearGradient(0, 0, 0, 620)
        g.add_color_stop_rgba(0, 0, 0.03, 0.07, 0.55)
        g.add_color_stop_rgba(1, 0, 0.03, 0.07, 0)
        cr.set_source(g)
        cr.rectangle(0, 0, W, 620)
        cr.fill()
        self.subtitulo(cr, t)
        self.cierre(cr, t)
        ent = clamp(t / 0.25)
        if ent < 1:
            cr.set_source_rgba(AZUL[0], AZUL[1], AZUL[2], 1 - ent)
            cr.paint()
        return surf


# ---------- sonido ----------
def campana(f, dur, vol, sr=44100):
    import array
    n = int(dur * sr)
    out = array.array("h", [0] * n)
    for i in range(n):
        tt = i / sr
        v = (math.sin(6.2832 * f * tt) + 0.5 * math.sin(6.2832 * f * 2.01 * tt) + 0.25 * math.sin(6.2832 * f * 3.02 * tt))
        out[i] = int(32767 * vol * v / 1.75 * math.exp(-tt * 4.2) * min(1, tt * 400))
    return out


def efectos(m, ruta):
    import array
    sr = 44100
    pista = array.array("h", [0] * int(m.total * sr))

    def pon(t0, s):
        o = int(t0 * sr)
        for i, v in enumerate(s):
            if o + i < len(pista):
                pista[o + i] = max(-32767, min(32767, pista[o + i] + v))
    pon(m.sal, campana(392, 0.5, 0.10))
    for i, f in enumerate((659.25, 783.99, 987.77)):
        pon(m.lleg[i], campana(f, 1.1, 0.16))
    for j, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0)):
        pon(m.estrella + j * 0.09, campana(f, 1.4, 0.11))
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pista.tobytes())


def voz(m, tmp):
    from reel_v2 import _tts
    g = m.g
    dur, marcas, wavs = [], [], []
    for i, f in enumerate(m.frases):
        mp3, wav = os.path.join(tmp, f"v{i}.mp3"), os.path.join(tmp, f"v{i}.wav")
        ms = []
        for intento in range(3):
            try:
                ms = asyncio.run(_tts(f.get("voz", f["texto"]), g.get("voz_id", "es-MX-JorgeNeural"), g.get("voz_ritmo", "+8%"), mp3))
                break
            except Exception as ex:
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
        print(f"frase {i + 1}: {dur[-1]:.2f}s, {len(ms)} marcas")
    m.tiempos(dur, marcas)
    pista = os.path.join(tmp, "voz.wav")
    with wave.open(pista, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(44100)
        out.writeframes(b"\x00\x00" * int(m.c[0] * 44100))
        for i, wv in enumerate(wavs):
            with wave.open(wv) as w:
                datos = w.readframes(w.getnframes())
            falta = int(round(m.frases[i]["_dur"] * 44100)) - len(datos) // 2
            out.writeframes(datos + b"\x00\x00" * max(0, falta))
        out.writeframes(b"\x00\x00" * int(2.0 * 44100))
    return pista


def main():
    fuentes()
    with open(sys.argv[1], encoding="utf-8") as fh:
        g = json.load(fh)
    m = Mundo(g)
    salida = sys.argv[2]
    if "--muestras" in sys.argv:
        m.tiempos([len(f["texto"]) / 15.5 + 0.1 for f in m.frases], [[] for _ in m.frases])
        os.makedirs(salida, exist_ok=True)
        ts = [float(x) for x in sys.argv[sys.argv.index("--muestras") + 1:]] or \
            [0.3, m.c[0] + 1.0, m.sal + 0.3, m.sal + 1.1, m.lleg[0] - 0.4, m.lleg[0] + 0.7, m.lleg[1] - 0.5, m.lleg[1] + 0.7,
             m.lleg[2] + 0.7, m.c[5] + 1.0, m.c[6] + 0.6, m.c[6] + 1.6, m.c[7] + 0.4, m.c[7] + 1.9]
        for i, t in enumerate(ts):
            m.cuadro(t).write_to_png(os.path.join(salida, f"m{i:02d}.png"))
        print("total", round(m.total, 2), "cues", [round(x, 2) for x in m.c])
        return
    tmp = tempfile.mkdtemp()
    mudo = "--mudo" in sys.argv
    if mudo:
        m.tiempos([len(f["texto"]) / 15.5 + 0.1 for f in m.frases], [[] for _ in m.frases])
        pista = None
    else:
        pista = voz(m, tmp)
    fx = os.path.join(tmp, "fx.wav")
    efectos(m, fx)
    video = os.path.join(tmp, "v.mp4")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                          "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    n = int(m.total * FPS)
    for i in range(n):
        surf = m.cuadro(i / FPS)
        surf.flush()
        p.stdin.write(bytes(surf.get_data()))
        surf.finish()
    p.stdin.close()
    p.wait()
    parcial = salida + ".parcial.mp4"
    if pista:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", pista, "-i", fx, "-filter_complex",
                        "[1:a]volume=1.0[a];[2:a]volume=0.9[b];[a][b]amix=inputs=2:duration=longest:normalize=0[m]",
                        "-map", "0:v", "-map", "[m]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                        "-movflags", "+faststart", parcial], check=True)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", fx, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-shortest", "-movflags", "+faststart", parcial], check=True)
    os.replace(parcial, salida)
    shutil.rmtree(tmp, ignore_errors=True)
    print(salida, round(m.total, 2), "s")


if __name__ == "__main__":
    main()
