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
        self.total = t + self.COLA
        self.plan()

    COLA = 1.6

    def plan(self):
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
            if ini - 0.05 <= t < fin and fi < len(self.frases) - 1:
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
        dt = t - self.c[-1]
        if dt < 0:
            return
        a1 = rebote(dt / 0.5)
        l1, l2 = self.g.get("cierre", ["FELIZ NAVIDAD", "FINTECH ARMY"])
        cr.save()
        cr.translate(CX, 400)
        cr.scale(a1, a1)
        cr.select_font_face("Poppins Black")
        cr.set_font_size(104)
        t1 = min(104, 104 * 960 / max(1, cr.text_extents(l1)[4]))
        self.texto(cr, l1, 0, 0, t1, ORO, alfa=clamp(dt / 0.2), borde=t1 * 0.15)
        cr.restore()
        if dt > 0.55:
            a2 = fuera((dt - 0.55) / 0.4)
            cr.select_font_face("Poppins Black")
            cr.set_font_size(66)
            t2 = min(66, 66 * 960 / max(1, cr.text_extents(l2)[4]))
            self.texto(cr, l2, CX, 505 + (1 - a2) * 20, t2, BLANCO, alfa=a2, borde=t2 * 0.17)

    def sonidos(self):
        out = [(self.sal, 392, 0.5, 0.10)]
        out += [(self.lleg[i], f, 1.1, 0.16) for i, f in enumerate((659.25, 783.99, 987.77))]
        out += [(self.estrella + j * 0.09, f, 1.4, 0.11) for j, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0))]
        return out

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


class Cam2:
    def __init__(self, xc, yc, th, z):
        self.xc, self.yc, self.th, self.z = xc, yc, th, z
        self.c, self.s = math.cos(th), math.sin(th)

    def p(self, x, y, z=0.0):
        xr = (x - self.xc) * self.c - z * self.s
        zr = (x - self.xc) * self.s + z * self.c
        k = self.z * D / (D - zr)
        return CX + xr * k, CY - (y - self.yc) * k, k


RR = 5.0                                   # radio de la esfera del reloj
ANG = [-60.0, -30.0, -12.0]                # grados (desde las 12) de las tres preguntas
COL_PREG = [HIELO, ORO, ROJO]


class Reloj(Mundo):
    """Mundo "reloj": una torre de reloj acercándose a las doce. 8 frases:
    gancho, pregunta 1, pregunta 2, anuncio de la 3, pregunta 3, remate, despedida, cierre."""
    COLA = 2.8

    def __init__(self, g):
        self.g = g
        self.frases = g["frases"]
        rnd = random.Random(11)
        self.copos = [(rnd.random() * W, rnd.random() * H, 1.5 + rnd.random() * 3.5, 25 + rnd.random() * 60,
                       rnd.random() * 6.28, rnd.choice((0.35, 0.6, 1.0))) for _ in range(90)]
        self.estrellas = [(rnd.random() * W * 2, rnd.random() * 1900, 0.8 + rnd.random() * 2.2, rnd.random() * 6.28)
                          for _ in range(170)]
        self.edif = []
        x = -46.0
        while x < 46:
            w = 1.6 + rnd.random() * 2.6
            self.edif.append((x, w, 3 + rnd.random() * 9, rnd.random()))
            x += w + 0.25
        self.fuegos = [(0.0, -4.6, 5.2, ORO), (0.3, 4.8, 5.8, ROJO), (0.6, -5.0, -2.5, HIELO), (0.9, 5.0, -1.5, BLANCO),
                       (1.2, 0.0, 6.6, ORO), (1.5, -5.2, 1.5, ROJO), (1.8, 5.2, 2.2, ORO), (2.1, -3.5, -6.0, HIELO),
                       (2.4, 3.8, -5.5, ROJO), (2.7, 0.0, -7.0, ORO)]
        self.chispas = [(rnd.random() * 6.283, 0.55 + rnd.random() * 0.45, rnd.random()) for _ in range(46)]
        self.confeti = [(rnd.random() * W, rnd.random() * H, 8 + rnd.random() * 10, 260 + rnd.random() * 260,
                         rnd.random() * 6.28, rnd.choice((ORO, BLANCO, ROJO, HIELO))) for _ in range(70)]

    def plan(self):
        c = self.c
        self.sal = c[0]
        self.lleg = [c[1] + 0.35, c[2] + 0.35, c[4] + 0.2]
        self.estrella = c[7] + 0.1          # medianoche
        self.manecilla = [(0.0, -90.0), (c[0] + 0.6, -84.0), (self.lleg[0], ANG[0]), (self.lleg[1] - 1.1, ANG[0] + 5),
                          (self.lleg[1], ANG[1]), (c[3], ANG[1] + 4), (self.lleg[2], ANG[2]), (c[6], ANG[2] + 3),
                          (self.estrella - 0.5, -3.0), (self.estrella, 0.0), (self.total + 1, 0.0)]

        def pos(a, r):
            a = math.radians(a)
            return r * math.sin(a), r * math.cos(a)
        m = [pos(a, RR + 0.2) for a in ANG]
        self.claves = [
            (0.0, -3.1, 0.5, -0.34, 150), (c[0] + 0.8, -3.3, 0.9, -0.30, 165),
            (self.lleg[0] + 0.1, m[0][0] + 0.9, m[0][1] - 0.7, -0.22, 178), (self.lleg[1] - 1.1, m[0][0] + 1.0, m[0][1] - 0.5, -0.17, 186),
            (self.lleg[1] + 0.1, m[1][0] + 0.6, m[1][1] - 1.0, -0.08, 184), (c[3], m[1][0] + 0.7, m[1][1] - 0.9, -0.03, 192),
            (self.lleg[2] + 0.1, m[2][0] + 0.25, m[2][1] - 1.15, 0.07, 196), (c[5] + 0.3, m[2][0] + 0.3, m[2][1] - 1.1, 0.12, 226),
            (c[6] + 0.9, 0.0, 0.2, 0.20, 96), (self.estrella, 0.0, 0.55, 0.06, 92),
            (self.estrella + 1.3, 0.0, 0.8, -0.06, 88), (self.total + 0.5, 0.0, 0.9, -0.14, 85),
        ]

    def interp(self, tabla, t, suave=True):
        for i in range(len(tabla) - 1):
            if t <= tabla[i + 1][0]:
                u = (t - tabla[i][0]) / max(1e-6, tabla[i + 1][0] - tabla[i][0])
                u = sm(u) if suave else clamp(u)
                return [tabla[i][j] + (tabla[i + 1][j] - tabla[i][j]) * u for j in range(1, len(tabla[i]))]
        return list(tabla[-1][1:])

    def camara(self, t):
        v = self.interp(self.claves, t)
        v[0] += 0.04 * math.sin(t * 1.1)
        v[1] += 0.03 * math.sin(t * 1.4 + 1)
        v[2] += 0.015 * math.sin(t * 0.8)
        return Cam2(*v)

    def angulo(self, t):
        a = self.interp(self.manecilla, t)[0]
        if t < self.estrella:      # pequeño tic de segundero
            a += 0.5 * math.sin(t * 6.2832) ** 8
        return a

    def sonidos(self):
        out = [(self.lleg[i], f, 1.1, 0.15) for i, f in enumerate((659.25, 783.99, 987.77))]
        tt = 0.5
        while tt < self.estrella - 0.3:
            out.append((tt, 1800, 0.05, 0.035))
            tt += 0.5
        out += [(self.estrella, 196.0, 2.4, 0.30), (self.estrella, 392.0, 2.2, 0.16)]
        out += [(self.estrella + 0.25 + j * 0.1, f, 1.3, 0.09) for j, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0))]
        return out

    # ---------- dibujo ----------
    def circulo(self, cr, cam, r, z, cx=0.0, cy=0.0, n=72):
        for j in range(n):
            a = 6.2832 * j / n
            x, y, _ = cam.p(cx + r * math.sin(a), cy + r * math.cos(a), z)
            (cr.move_to if j == 0 else cr.line_to)(x, y)
        cr.close_path()

    def fondo(self, cr, cam, t):
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, 0.004, 0.04, 0.09)
        g.add_color_stop_rgb(0.65, 0.02, 0.13, 0.25)
        g.add_color_stop_rgb(1, 0.07, 0.22, 0.38)
        cr.set_source(g)
        cr.paint()
        for (x, y, r, f) in self.estrellas:
            sx = (x - cam.th * 300 - cam.xc * 14) % (W * 2) - W / 2
            sy = (y + cam.yc * 16) % 1900
            if -5 < sx < W + 5:
                cr.set_source_rgba(1, 1, 0.95, 0.4 + 0.4 * math.sin(t * 2.2 + f))
                cr.arc(sx, sy, r, 0, 6.2832)
                cr.fill()
        # fuegos artificiales (detrás de la torre)
        for (dt0, fx, fy, col) in self.fuegos:
            dt = t - self.estrella - dt0
            if dt < 0:
                continue
            dt = dt % 3.3
            if dt > 1.9:
                continue
            x, y, k = cam.p(fx, fy, -3.0)
            av = 1 - math.exp(-3.0 * dt)
            al = clamp(1.25 - dt / 1.5)
            self.brillo(cr, x, y, 4.2 * k * av, col, 0.42 * al)
            n = 34
            for j in range(n):
                a = 6.2832 * j / n + fx
                rad = (3.0 + 1.1 * math.sin(j * 7.3)) * av * k
                px, py = x + math.cos(a) * rad, y + math.sin(a) * rad + 0.9 * k * dt * dt
                cr.set_source_rgba(*mix(col, (1, 1, 1), 0.35), al)
                cr.arc(px, py, max(2.5, 0.085 * k * (1.2 - av * 0.5)), 0, 6.2832)
                cr.fill()
                cr.set_source_rgba(col[0], col[1], col[2], al * 0.35)
                cr.set_line_width(max(2, 0.04 * k))
                cr.move_to(x + math.cos(a) * rad * 0.72, y + math.sin(a) * rad * 0.72 + 0.9 * k * dt * dt * 0.6)
                cr.line_to(px, py)
                cr.stroke()
        # ciudad al fondo
        for (x, w, h, f) in self.edif:
            x0, y0, k = cam.p(x, -8.5, -16.0)
            x1, y1, _ = cam.p(x + w, -8.5 + h, -16.0)
            cr.set_source_rgb(0.015, 0.075 + 0.03 * f, 0.15 + 0.04 * f)
            cr.rectangle(x0, y1, x1 - x0, H - y1)
            cr.fill()
            cr.set_source_rgba(1, 0.85, 0.45, 0.55)
            nv = int(h / 1.1)
            for j in range(nv):
                for i in range(2):
                    if math.sin(j * 5.1 + i * 3.7 + f * 40) > 0.1:
                        wx, wy, _ = cam.p(x + w * (0.25 + 0.4 * i), -8.5 + h - 0.8 - j * 1.1, -16.0)
                        cr.rectangle(wx, wy, 0.22 * k, 0.3 * k)
                        cr.fill()

    def torre(self, cr, cam):
        for z, col in ((-1.6, (0.02, 0.07, 0.13)), (0.0, (0.04, 0.12, 0.21))):
            x0, y0, _ = cam.p(-3.6, -4.2, z)
            x1, y1, _ = cam.p(3.6, -4.2, z)
            cr.set_source_rgb(*col)
            cr.move_to(x0, y0)
            cr.line_to(x1, y1)
            cr.line_to(x1 + (x1 - x0) * 0.06, H + 50)
            cr.line_to(x0 - (x1 - x0) * 0.06, H + 50)
            cr.close_path()
            cr.fill()
        x0, y0, k = cam.p(-3.9, -5.6, 0.1)
        x1, y1, _ = cam.p(3.9, -5.6, 0.1)
        cr.set_source_rgb(*mix(ORO, (0, 0, 0), 0.35))
        cr.rectangle(x0, y0, x1 - x0, 0.28 * k)
        cr.fill()

    def esfera(self, cr, cam, t, a_min):
        # canto y aro dorado
        self.circulo(cr, cam, RR + 0.75, -0.7)
        cr.set_source_rgb(*mix(ORO, (0, 0, 0), 0.6))
        cr.fill()
        self.circulo(cr, cam, RR + 0.75, 0.0)
        x0, _, _ = cam.p(-RR - 0.75, 0)
        x1, _, _ = cam.p(RR + 0.75, 0)
        g = cairo.LinearGradient(x0, 0, x1, H)
        g.add_color_stop_rgb(0, *mix(ORO, (1, 1, 1), 0.45))
        g.add_color_stop_rgb(0.5, *ORO)
        g.add_color_stop_rgb(1, *mix(ORO, (0, 0, 0), 0.45))
        cr.set_source(g)
        cr.fill()
        self.circulo(cr, cam, RR, 0.03)
        cx, cy, k = cam.p(0, 0, 0.03)
        g = cairo.RadialGradient(cx, cy - RR * k * 0.3, RR * k * 0.1, cx, cy, RR * k * 1.05)
        g.add_color_stop_rgb(0, 0.07, 0.24, 0.40)
        g.add_color_stop_rgb(1, 0.01, 0.09, 0.17)
        cr.set_source(g)
        cr.fill()
        # tramo recorrido
        cr.move_to(cx, cy)
        n = 40
        for j in range(n + 1):
            a = math.radians(-90 + (a_min + 90) * j / n)
            x, y, _ = cam.p(RR * 0.985 * math.sin(a), RR * 0.985 * math.cos(a), 0.04)
            cr.line_to(x, y)
        cr.close_path()
        cr.set_source_rgba(ORO[0], ORO[1], ORO[2], 0.13)
        cr.fill()
        # marcas y números
        for j in range(60):
            a = math.radians(j * 6)
            hora = j % 5 == 0
            xa, ya, _ = cam.p((RR * (0.86 if hora else 0.93)) * math.sin(a), (RR * (0.86 if hora else 0.93)) * math.cos(a), 0.05)
            xb, yb, _ = cam.p(RR * 0.975 * math.sin(a), RR * 0.975 * math.cos(a), 0.05)
            cr.set_source_rgba(BLANCO[0], BLANCO[1], BLANCO[2], 0.95 if hora else 0.45)
            cr.set_line_width(max(1.5, (0.085 if hora else 0.03) * k))
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.move_to(xa, ya)
            cr.line_to(xb, yb)
            cr.stroke()
        for hnum in range(1, 13):
            a = math.radians(hnum * 30)
            x, y, kk = cam.p(RR * 0.70 * math.sin(a), RR * 0.70 * math.cos(a), 0.05)
            col = ORO if hnum == 12 else BLANCO
            self.texto(cr, str(hnum), x, y + 0.27 * kk, 0.78 * kk, col, fam="Poppins", alfa=0.95 if hnum == 12 else 0.75)

    def placa(self, cr, cam, t):
        x, y, k = cam.p(0, -2.35, 0.12)
        u = clamp((t - self.estrella) / 0.5)
        nuevo = u > 0.5
        sy = abs(math.cos(math.pi * u)) if 0 < u < 1 else 1.0
        w, h = 3.3 * k, 1.35 * k
        cr.save()
        cr.translate(x, y)
        cr.scale(1 + 0.18 * math.sin(math.pi * clamp((t - self.estrella - 0.25) / 0.5)) * nuevo, max(0.04, sy))
        if nuevo:
            self.brillo(cr, 0, 0, 3.4 * k, ORO, 0.6)
        self.redondo(cr, -w / 2, -h / 2, w, h, h * 0.22)
        cr.set_source_rgb(*(ORO if nuevo else (0.02, 0.08, 0.15)))
        cr.fill_preserve()
        cr.set_source_rgb(*(BLANCO if nuevo else ORO))
        cr.set_line_width(0.07 * k)
        cr.stroke()
        a1, a2 = self.g.get("anos", ["2026", "2027"])
        self.texto(cr, a2 if nuevo else a1, 0, h * 0.27, 0.98 * k, AZUL if nuevo else BLANCO)
        cr.restore()

    def manecillas(self, cr, cam, t, a_min):
        def mano(ang, largo, ancho, col):
            a = math.radians(ang)
            dx, dy = math.sin(a), math.cos(a)
            px, py = dy, -dx
            pts = [(-0.5 * dx + px * ancho, -0.5 * dy + py * ancho), (largo * dx + px * ancho * 0.25, largo * dy + py * ancho * 0.25),
                   ((largo + 0.25) * dx, (largo + 0.25) * dy), (largo * dx - px * ancho * 0.25, largo * dy - py * ancho * 0.25),
                   (-0.5 * dx - px * ancho, -0.5 * dy - py * ancho)]
            for z, c2, al in ((0.12, (0, 0, 0), 0.35), (0.35, col, 1.0)):
                for j, (x, y) in enumerate(pts):
                    sx, sy, _ = cam.p(x + (0.12 if z < 0.2 else 0), y - (0.12 if z < 0.2 else 0), z)
                    (cr.move_to if j == 0 else cr.line_to)(sx, sy)
                cr.close_path()
                cr.set_source_rgba(c2[0], c2[1], c2[2], al)
                cr.fill()
        mano(a_min / 12.0, RR * 0.47, 0.2, mix(ORO, (0, 0, 0), 0.15))
        mano(a_min, RR * 0.83, 0.15, BLANCO)
        x, y, k = cam.p(0, 0, 0.45)
        self.bola(cr, x, y, 0.34 * k, ORO)
        # luz guía en la punta
        a = math.radians(a_min)
        for j in range(7, 0, -1):
            aa = math.radians(self.angulo(t - j * 0.04))
            x2, y2, k2 = cam.p(RR * 0.9 * math.sin(aa), RR * 0.9 * math.cos(aa), 0.5)
            self.brillo(cr, x2, y2, 0.2 * k2, ORO, 0.18 * (1 - j / 8))
        x, y, k = cam.p(RR * 0.9 * math.sin(a), RR * 0.9 * math.cos(a), 0.5)
        self.brillo(cr, x, y, (0.75 + 0.1 * math.sin(t * 9)) * k, (1, 0.9, 0.55), 0.95)
        cr.set_source_rgb(1, 1, 0.95)
        cr.arc(x, y, 0.09 * k, 0, 6.2832)
        cr.fill()

    def preguntas(self, cr, cam, t):
        for i in (0, 1, 2):
            a = math.radians(ANG[i])
            x, y, k = cam.p((RR + 0.2) * math.sin(a), (RR + 0.2) * math.cos(a), 0.55)
            luz = clamp((t - self.lleg[i]) / 0.25)
            col = COL_PREG[i]
            golpe = 1.0
            dt = t - self.lleg[i]
            if 0 <= dt < 0.6:
                golpe = 1 + 0.3 * math.sin(math.pi * dt / 0.6) * (1 - dt / 0.6)
            enf = 0.0
            if i == 2 and self.c[5] <= t < self.c[6] + 0.3:
                enf = 0.5 + 0.5 * math.sin((t - self.c[5]) * 7)
            r = 0.62 * k * golpe * (1 + 0.07 * enf)
            if luz > 0:
                self.brillo(cr, x, y, r * (2.5 + 0.4 * math.sin(t * 3 + i) + 1.2 * enf), col, 0.55 * luz)
            cr.set_source_rgb(*mix(ORO, (0, 0, 0), 0.25))
            cr.arc(x, y, r * 1.13, 0, 6.2832)
            cr.fill()
            self.bola(cr, x, y, r, col, luz)
            self.texto(cr, str(i + 1), x, y + r * 0.37, r * 1.05, BLANCO if luz > 0.5 else (0.6, 0.66, 0.72), alfa=0.98)
            if luz > 0.5 and cam.z > 135:
                ap = rebote((t - self.lleg[i] - 0.1) / 0.45) if t < self.lleg[i] + 0.6 else 1.0
                al = clamp((cam.z - 135) / 25) * clamp(1 - (abs(x - CX) - 380) / 160)
                if i < 2:
                    al *= 1 - clamp((t - self.lleg[i + 1] + 0.5) / 0.4)
                tam = clamp(0.36 * k, 30, 66) * ap
                if tam > 6 and al > 0.02:
                    nombre = self.g["adornos"][i]
                    cr.select_font_face("Poppins Black")
                    cr.set_font_size(tam)
                    e = cr.text_extents(nombre)
                    bw, bh = e[2] + tam * 0.8, tam * 1.5
                    bx = clamp(x - bw / 2 + 0.9 * k, 40, W - 40 - bw)
                    by = y + r + tam * 0.5
                    cr.set_source_rgba(AZUL[0], AZUL[1], AZUL[2], 0.92 * al)
                    self.redondo(cr, bx, by, bw, bh, bh / 2)
                    cr.fill_preserve()
                    cr.set_source_rgba(col[0], col[1], col[2], al)
                    cr.set_line_width(max(2, tam * 0.07))
                    cr.stroke()
                    self.texto(cr, nombre, bx + bw / 2, by + bh * 0.72, tam, BLANCO, alfa=al)

    def polvo(self, cr, cam, t, capa):
        for (x, y, r, v, f, c) in self.copos:
            if c != capa:
                continue
            sx = (x + 22 * math.sin(t * 0.7 + f) - cam.th * 420 * c - cam.xc * 60 * c) % W
            sy = (y - v * c * t * 0.6 + cam.yc * 70 * c) % H
            cr.set_source_rgba(1, 0.92, 0.6, (0.18 + 0.4 * c) * (0.6 + 0.4 * math.sin(t * 3 + f)))
            cr.arc(sx, sy, r * c, 0, 6.2832)
            cr.fill()

    def lluvia(self, cr, t):
        dt = t - self.estrella - 0.2
        if dt < 0:
            return
        for (x, y, s, v, f, col) in self.confeti:
            yy = (y - H + v * dt) if (y - H + v * dt) < H else ((y + v * dt) % H)
            if yy < -20:
                continue
            xx = x + 40 * math.sin(dt * 2 + f)
            cr.save()
            cr.translate(xx, yy)
            cr.rotate(dt * 3 + f)
            cr.scale(1, abs(math.cos(dt * 4 + f)) * 0.9 + 0.1)
            cr.set_source_rgba(col[0], col[1], col[2], 0.9)
            cr.rectangle(-s / 2, -s / 3, s, s * 0.66)
            cr.fill()
            cr.restore()

    def cuadro(self, t):
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        cr = cairo.Context(surf)
        cam = self.camara(t)
        a_min = self.angulo(t)
        self.fondo(cr, cam, t)
        self.polvo(cr, cam, t, 0.35)
        self.torre(cr, cam)
        self.esfera(cr, cam, t, a_min)
        self.placa(cr, cam, t)
        self.manecillas(cr, cam, t, a_min)
        self.preguntas(cr, cam, t)
        self.polvo(cr, cam, t, 0.6)
        self.polvo(cr, cam, t, 1.0)
        dm = t - self.estrella
        if 0 <= dm < 0.5:
            cr.set_source_rgba(1, 0.95, 0.75, 0.55 * (1 - dm / 0.5))
            cr.paint()
        self.lluvia(cr, t)
        g = cairo.LinearGradient(0, 0, 0, 620)
        g.add_color_stop_rgba(0, 0, 0.03, 0.07, 0.6)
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


VERDE = (0.25, 0.80, 0.48)
COLS = {"oro": ORO, "rojo": ROJO, "hielo": HIELO, "blanco": BLANCO, "verde": VERDE}
HOR, FOC, YCAM = 1040, 900.0, 1.75


class Camino(Mundo):
    """Mundo "camino": una carretera de noche. La cámara avanza sin cortes detrás de una moneda
    y cada frase con "parada" es un pórtico que se enciende al llegar. La última frase es el cierre."""
    COLA = 2.2

    def __init__(self, g):
        self.g = g
        self.frases = g["frases"]
        rnd = random.Random(g.get("semilla", 5))
        self.estrellas = [(rnd.random() * W, rnd.random() * (HOR - 60), 0.8 + rnd.random() * 2.2, rnd.random() * 6.28)
                          for _ in range(150)]
        self.palmas = [(rnd.choice((-1, 1)) * (6.5 + rnd.random() * 9), 6 + i * 7.5 + rnd.random() * 4,
                        4.5 + rnd.random() * 3.5, rnd.random() * 6.28) for i in range(60)]
        self.montes = [(i * 90 + rnd.random() * 40, 60 + rnd.random() * 120, 220 + rnd.random() * 260) for i in range(16)]

    def plan(self):
        c = self.c
        z, self.paradas, claves = 0.0, [], [(0.0, 8.0)]
        for i, f in enumerate(self.frases[:-1]):
            p = f.get("parada")
            if p:
                z += 30.0
                lleg = c[i] + (0.05 if i == 0 else 0.3)
                self.paradas.append((z, lleg, p))
                claves.append((lleg, z - 7.3))
                fin = c[i + 1] - 0.75
                if fin > lleg + 0.3:
                    claves.append((fin, z - 7.3 + min(1.0, 0.35 * (fin - lleg))))
            else:
                z += 14.0
        claves.append((self.c[-1] + 0.4, z + 14.0))
        claves.append((self.total + 0.5, z + 14.0 + 7.0 * (self.total - self.c[-1])))
        self.zc = claves
        self.sal = None
        self.lleg = [p[1] for p in self.paradas]
        self.estrella = c[-1] + 0.1

    def sonidos(self):
        notas = (523.25, 587.33, 659.25, 783.99, 880.0, 987.77, 1046.5, 1174.7)
        out = [(t0, notas[i % 8], 1.0, 0.13) for i, t0 in enumerate(self.lleg)]
        out += [(self.estrella + j * 0.09, f, 1.3, 0.10) for j, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0))]
        return out

    def zcam(self, t):
        k = self.zc
        for i in range(len(k) - 1):
            if t <= k[i + 1][0]:
                u = (t - k[i][0]) / max(1e-6, k[i + 1][0] - k[i][0])
                lento = (k[i + 1][1] - k[i][1]) < 4
                u = clamp(u) if lento else sm(u)
                return k[i][1] + (k[i + 1][1] - k[i][1]) * u
        return k[-1][1]

    def p(self, x, y, z):
        dz = z - self.zc_
        if dz < 0.35:
            return None
        k = FOC / dz
        return CX + (x - self.xc_) * k, HOR - (y - YCAM) * k, k

    def fondo(self, cr, t):
        g = cairo.LinearGradient(0, 0, 0, HOR)
        g.add_color_stop_rgb(0, 0.004, 0.04, 0.09)
        g.add_color_stop_rgb(0.7, 0.03, 0.15, 0.28)
        g.add_color_stop_rgb(1, 0.16, 0.30, 0.42)
        cr.set_source(g)
        cr.rectangle(0, 0, W, HOR + 2)
        cr.fill()
        for (x, y, r, f) in self.estrellas:
            cr.set_source_rgba(1, 1, 0.95, 0.4 + 0.4 * math.sin(t * 2.2 + f))
            cr.arc((x - self.xc_ * 6) % W, y, r, 0, 6.2832)
            cr.fill()
        self.brillo(cr, CX - self.xc_ * 30, HOR, 620, (0.95, 0.75, 0.35), 0.30)
        cr.set_source_rgb(0.02, 0.09, 0.16)
        des = (self.zc_ * 0.6 + self.xc_ * 20) % 1440
        for (x, alto, ancho) in self.montes:
            xx = (x * 1.0 - des) % 1440 - 180
            cr.move_to(xx - ancho / 2, HOR + 2)
            cr.curve_to(xx - ancho / 4, HOR - alto, xx + ancho / 4, HOR - alto, xx + ancho / 2, HOR + 2)
            cr.fill()
        # suelo
        g = cairo.LinearGradient(0, HOR, 0, H)
        g.add_color_stop_rgb(0, 0.03, 0.12, 0.14)
        g.add_color_stop_rgb(1, 0.02, 0.07, 0.09)
        cr.set_source(g)
        cr.rectangle(0, HOR, W, H - HOR)
        cr.fill()

    def carretera(self, cr, t):
        zc = self.zc_
        a, b = self.p(-3.6, 0, zc + 0.45), self.p(3.6, 0, zc + 0.45)
        c2, d = self.p(3.6, 0, zc + 600), self.p(-3.6, 0, zc + 600)
        cr.move_to(a[0], a[1])
        cr.line_to(b[0], b[1])
        cr.line_to(c2[0], c2[1])
        cr.line_to(d[0], d[1])
        cr.close_path()
        g = cairo.LinearGradient(0, HOR, 0, H)
        g.add_color_stop_rgb(0, 0.10, 0.14, 0.20)
        g.add_color_stop_rgb(1, 0.05, 0.07, 0.11)
        cr.set_source(g)
        cr.fill()
        for lado in (-3.3, 3.3):
            q0, q1 = self.p(lado, 0, zc + 0.45), self.p(lado, 0, zc + 600)
            q2, q3 = self.p(lado + 0.16, 0, zc + 600), self.p(lado + 0.16, 0, zc + 0.45)
            cr.move_to(q0[0], q0[1])
            cr.line_to(q1[0], q1[1])
            cr.line_to(q2[0], q2[1])
            cr.line_to(q3[0], q3[1])
            cr.close_path()
            cr.set_source_rgba(BLANCO[0], BLANCO[1], BLANCO[2], 0.75)
            cr.fill()
        z0 = math.floor(zc / 6.0) * 6.0
        for j in range(40):
            za = z0 + j * 6.0
            pa, pb = self.p(-0.11, 0, max(za, zc + 0.45)), self.p(0.11, 0, za + 2.6)
            if za + 2.6 < zc + 0.5 or pa is None or pb is None:
                continue
            pc, pd = self.p(0.11, 0, max(za, zc + 0.45)), self.p(-0.11, 0, za + 2.6)
            cr.move_to(pa[0], pa[1])
            cr.line_to(pc[0], pc[1])
            cr.line_to(pb[0], pb[1])
            cr.line_to(pd[0], pd[1])
            cr.close_path()
            cr.set_source_rgba(ORO[0], ORO[1], ORO[2], 0.95)
            cr.fill()

    def objetos(self, cr, t):
        """Palmas, faroles y pórticos, de lejos a cerca."""
        zc = self.zc_
        lista = []
        for (x, z, h, f) in self.palmas:
            zz = z + math.floor((zc - z + 440) / 450) * 450 if z < zc + 0.5 else z
            if zc + 0.6 < zz < zc + 260:
                lista.append((zz, "palma", (x, h, f)))
        z0 = math.floor(zc / 15.0) * 15.0
        for j in range(18):
            zz = z0 + j * 15.0 + 7.5
            if zz > zc + 0.6:
                lista.append((zz, "farol", (-5.0,)))
                lista.append((zz, "farol", (5.0,)))
        for idx, (z, lleg, pd) in enumerate(self.paradas):
            if zc + 1.0 < z < zc + 230:
                lista.append((z, "portico", (idx, lleg, pd)))
        for zz, tipo, d in sorted(lista, key=lambda q: -q[0]):
            nie = clamp((zz - zc - 40) / 180)
            if tipo == "palma":
                x, h, f = d
                b, tp = self.p(x, 0, zz), self.p(x + 0.5 * math.sin(f), h, zz)
                k = b[2]
                cr.set_source_rgb(*mix((0.02, 0.10, 0.11), (0.05, 0.16, 0.24), nie))
                cr.set_line_width(max(1.5, 0.22 * k))
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                cr.move_to(b[0], b[1])
                cr.curve_to(b[0], (b[1] + tp[1]) / 2, tp[0], (b[1] + tp[1]) / 2, tp[0], tp[1])
                cr.stroke()
                cr.set_line_width(max(1.5, 0.16 * k))
                for j in range(7):
                    an = -2.7 + j * 0.38 + 0.08 * math.sin(t * 1.3 + f + j)
                    L = 2.3 * k
                    cr.move_to(tp[0], tp[1])
                    cr.curve_to(tp[0] + math.cos(an) * L * 0.5, tp[1] + math.sin(an) * L * 0.6 - 0.2 * k,
                                tp[0] + math.cos(an) * L * 0.9, tp[1] + math.sin(an) * L * 0.5,
                                tp[0] + math.cos(an) * L, tp[1] + math.sin(an) * L * 0.2 + 0.9 * k)
                    cr.stroke()
            elif tipo == "farol":
                x = d[0]
                b, tp = self.p(x, 0, zz), self.p(x, 5.2, zz)
                k = b[2]
                cr.set_source_rgb(*mix((0.10, 0.13, 0.17), (0.07, 0.16, 0.24), nie))
                cr.set_line_width(max(1.2, 0.12 * k))
                cr.move_to(b[0], b[1])
                cr.line_to(tp[0], tp[1])
                br = self.p(x - math.copysign(1.2, x), 5.2, zz)
                cr.line_to(br[0], br[1])
                cr.stroke()
                self.brillo(cr, br[0], br[1], 1.5 * k, (1, 0.85, 0.5), 0.8 * (1 - 0.6 * nie))
                cr.set_source_rgba(1, 0.97, 0.85, 1 - 0.5 * nie)
                cr.arc(br[0], br[1], max(1.2, 0.13 * k), 0, 6.2832)
                cr.fill()
            else:
                self.portico(cr, t, zz, *d, nie)

    def portico(self, cr, t, z, idx, lleg, pd, nie):
        col = COLS.get(pd.get("c", "oro"), ORO)
        luz = clamp((t - lleg + 0.05) / 0.25)
        c0 = self.p(0, 4.45, z)
        k = c0[2]
        golpe = 1.0
        dt = t - lleg
        if 0 <= dt < 0.5:
            golpe = 1 + 0.10 * math.sin(math.pi * dt / 0.5) * (1 - dt / 0.5)
        # postes y viga
        cr.set_source_rgb(*mix((0.16, 0.19, 0.24), (0.07, 0.16, 0.24), nie))
        for x in (-3.9, 3.9):
            b, tp = self.p(x, 0, z), self.p(x, 6.2, z)
            cr.rectangle(b[0] - 0.14 * k, tp[1], 0.28 * k, b[1] - tp[1])
            cr.fill()
        va, vb = self.p(-3.9, 6.2, z), self.p(3.9, 6.2, z)
        cr.rectangle(va[0], va[1], vb[0] - va[0], 0.22 * k)
        cr.fill()
        w, h = 7.0 * k * golpe, 2.9 * k * golpe
        x0, y0 = c0[0] - w / 2, c0[1] - h / 2
        if luz > 0:
            self.brillo(cr, c0[0], c0[1], w * 0.85, col, 0.38 * luz * (1 - nie))
        self.redondo(cr, x0, y0, w, h, h * 0.13)
        base = mix((0.03, 0.10, 0.17), (0.02, 0.13, 0.24), luz)
        cr.set_source_rgb(*mix(base, (0.05, 0.14, 0.22), nie))
        cr.fill_preserve()
        cr.set_source_rgba(*mix((0.35, 0.40, 0.46), col, luz), 1)
        cr.set_line_width(max(1.5, 0.13 * k))
        cr.stroke()
        if k < 9:
            return
        al = (0.35 + 0.65 * luz) * (1 - 0.8 * nie)
        tx, sub = pd["t"], pd.get("s")
        cr.select_font_face("Poppins Black")
        tam = h * (0.36 if sub else 0.44)
        cr.set_font_size(tam)
        ancho = cr.text_extents(tx)[4]
        if ancho > w * 0.88:
            tam *= w * 0.88 / ancho
        cy = c0[1] + tam * 0.36 - (h * 0.14 if sub else 0)
        self.texto(cr, tx, c0[0], cy, tam, mix(BLANCO, col, 0.0) if luz < 0.5 else BLANCO, alfa=al)
        if pd.get("tachar") and luz > 0.5:
            u = fuera((t - lleg - 0.25) / 0.3)
            cr.set_source_rgba(ROJO[0], ROJO[1], ROJO[2], 1)
            cr.set_line_width(tam * 0.14)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.move_to(c0[0] - w * 0.40, cy - tam * 0.05)
            cr.line_to(c0[0] - w * 0.40 + w * 0.80 * u, cy - tam * 0.62)
            cr.stroke()
        if sub:
            ts = h * 0.17
            cr.select_font_face("Poppins Medium")
            cr.set_font_size(ts)
            an2 = cr.text_extents(sub)[4]
            if an2 > w * 0.9:
                ts *= w * 0.9 / an2
            self.texto(cr, sub, c0[0], c0[1] + h * 0.33, ts, col, fam="Poppins Medium", alfa=al)

    def moneda(self, cr, t):
        zc = self.zc_
        # se adelanta al viajar y espera bajo el pórtico al llegar
        dz = 6.3
        sig = [p for p in self.paradas if p[0] > zc + 3]
        if sig:
            dz = min(6.3, max(4.4, sig[0][0] - zc - 2.9))
        x = 0.55 * math.sin(t * 1.15)
        y = 1.05 + 0.16 * math.sin(t * 3.4)
        q = self.p(x, y, zc + dz)
        k = q[2]
        r = 0.78 * k
        s0 = self.p(x, 0.02, zc + dz)
        cr.save()
        cr.translate(s0[0], s0[1])
        cr.scale(1, 0.22)
        self.brillo(cr, 0, 0, r * 1.5, (0, 0, 0), 0.7)
        cr.restore()
        self.brillo(cr, q[0], q[1], r * 2.4, ORO, 0.45)
        giro = math.cos(t * 2.4)
        cr.save()
        cr.translate(q[0], q[1])
        cr.scale(max(0.08, abs(giro)), 1)
        cr.set_source_rgb(*mix(ORO, (0, 0, 0), 0.35))
        cr.arc(r * 0.10, 0, r, 0, 6.2832)
        cr.fill()
        g = cairo.RadialGradient(-r * 0.3, -r * 0.35, r * 0.1, 0, 0, r)
        g.add_color_stop_rgb(0, *mix(ORO, (1, 1, 1), 0.65))
        g.add_color_stop_rgb(0.6, *ORO)
        g.add_color_stop_rgb(1, *mix(ORO, (0, 0, 0), 0.3))
        cr.set_source(g)
        cr.arc(0, 0, r, 0, 6.2832)
        cr.fill()
        cr.set_source_rgba(AZUL[0], AZUL[1], AZUL[2], 0.55)
        cr.set_line_width(r * 0.06)
        cr.arc(0, 0, r * 0.82, 0, 6.2832)
        cr.stroke()
        if abs(giro) > 0.25:
            nom = self.g.get("moneda", "USDT")
            tam = r * (0.52 if len(nom) > 3 else 0.66)
            self.texto(cr, nom, 0, tam * 0.36, tam, AZUL)
        cr.restore()

    def cuadro(self, t):
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        cr = cairo.Context(surf)
        self.zc_ = self.zcam(t)
        self.xc_ = 0.35 * math.sin(t * 0.55)
        self.fondo(cr, t)
        self.carretera(cr, t)
        self.objetos(cr, t)
        self.moneda(cr, t)
        g = cairo.LinearGradient(0, 0, 0, 640)
        g.add_color_stop_rgba(0, 0, 0.03, 0.07, 0.65)
        g.add_color_stop_rgba(1, 0, 0.03, 0.07, 0)
        cr.set_source(g)
        cr.rectangle(0, 0, W, 640)
        cr.fill()
        serie = self.g.get("serie")
        if serie:
            self.texto(cr, serie, CX, 312, 34, ORO, fam="Poppins Medium", alfa=0.92 * clamp(t / 0.5), borde=6)
        self.subtitulo(cr, t)
        self.cierre(cr, t)
        ent = clamp(t / 0.2)
        if ent < 1:
            cr.set_source_rgba(AZUL[0], AZUL[1], AZUL[2], 1 - ent)
            cr.paint()
        return surf


MUNDOS = {"arbol": Mundo, "reloj": Reloj, "camino": Camino}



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
    for (t0, f, dur, vol) in m.sonidos():
        pon(t0, campana(f, dur, vol))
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
    m = MUNDOS[g.get("mundo", "arbol")](g)
    salida = sys.argv[2]
    if "--muestras" in sys.argv:
        m.tiempos([len(f["texto"]) / 15.5 + 0.1 for f in m.frases], [[] for _ in m.frases])
        os.makedirs(salida, exist_ok=True)
        ts = [float(x) for x in sys.argv[sys.argv.index("--muestras") + 1:]] or \
            [0.3, m.c[0] + 1.2, m.c[1] + 0.2, m.lleg[0] + 0.7, m.lleg[1] - 0.5, m.lleg[1] + 0.7, m.c[3] + 0.8,
             m.lleg[2] + 0.7, m.c[5] + 1.2, m.c[6] + 0.5, m.c[6] + 1.4, m.estrella - 0.2, m.estrella + 0.2, m.estrella + 0.9,
             m.estrella + 1.8, m.total - 0.3]
        if g.get("mundo") == "camino" and "--muestras" == sys.argv[-1]:
            ts = [0.25] + [x + 0.6 for x in m.lleg] + [m.c[-1] + 0.9, m.total - 0.2]
            ts += [(m.lleg[1] + m.lleg[2]) / 2 + 0.6]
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
