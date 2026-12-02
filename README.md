# capitanfintech-media

Imágenes de las publicaciones de Capitán Fintech (@capitanfintech en Instagram y X).

- Una carpeta por semana, con la fecha del lunes (por ejemplo `2026-11-30`).
- Dentro, una carpeta por carrusel con las láminas numeradas y el archivo `.json` con su texto.
- `herramientas/carrusel.py` genera las láminas (1080 x 1350) a partir de un `.json`:

```
python3 herramientas/carrusel.py 2026-11-30/01-inflacion.json 2026-11-30/01-inflacion
```

Tipos de lámina: `portada`, `texto`, `lista` (con `"marca": "x"` para listas de advertencias) y `cierre`.
Requiere Pillow y la fuente Poppins.
