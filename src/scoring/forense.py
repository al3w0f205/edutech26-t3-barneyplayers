"""EduMatch · Señales forenses de la imagen de un comprobante (requiere Pillow).

- `sha256(bytes)`: duplicado exacto del archivo.
- `dhash(img)`: hash perceptual de 64 bits; detecta la misma captura recortada, redimensionada
  o recomprimida (distancia de Hamming pequeña).
- `metadatos(img)`: software que guardó la imagen (EXIF 0x0131 "Software" o info PNG).
- `ela_ratio(img)`: Error Level Analysis. Se recomprime la imagen y se mide el error por bloques;
  una zona editada y guardada en otra pasada de compresión deja un error distinto al resto.
  Devuelve max/mediana del error por bloque (sin edición ≈ 1–2; con edición localizada, mayor).

Limitación honesta: detecta ediciones burdas (cambiar un número y volver a guardar), no
falsificaciones profesionales. Por eso la capa decisiva es el cruce con el extracto.
"""

import hashlib
import io
import statistics
from typing import Any

from PIL import Image, ImageChops

BLOQUE = 16


def sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def dhash(img: Image.Image, lado: int = 8) -> str:
    g = img.convert("L").resize((lado + 1, lado), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for y in range(lado):
        for x in range(lado):
            bits = (bits << 1) | (px[y * (lado + 1) + x] > px[y * (lado + 1) + x + 1])
    return f"{bits:0{lado * lado // 4}x}"


def metadatos(img: Image.Image) -> str | None:
    exif = img.getexif()
    sw = exif.get(0x0131) if exif else None
    if not sw:
        sw = img.info.get("Software") or img.info.get("software")
    return str(sw) if sw else None


def ela_ratio(img: Image.Image, calidad: int = 90) -> float:
    rgb = img.convert("RGB")
    buf = io.BytesIO()
    rgb.save(buf, "JPEG", quality=calidad)
    re = Image.open(io.BytesIO(buf.getvalue()))
    dif = ImageChops.difference(rgb, re).convert("L")
    w, h = dif.size
    px = dif.load()
    if px is None:
        return 0.0
    medias: list[float] = []
    for by in range(0, h - BLOQUE + 1, BLOQUE):
        for bx in range(0, w - BLOQUE + 1, BLOQUE):
            s = 0.0
            for y in range(by, by + BLOQUE):
                for x in range(bx, bx + BLOQUE):
                    v = px[x, y]
                    s += float(v if isinstance(v, (int, float)) else v[0])
            medias.append(s / (BLOQUE * BLOQUE))
    if not medias:
        return 0.0
    activos = [m for m in medias if m > 0.05] or medias  # ignora fondo plano sin texto
    med = statistics.median(activos)
    return max(activos) / med if med > 0 else 0.0


def analizar(datos: bytes) -> dict[str, Any]:
    """Todas las señales de imagen para `comprobantes.Comprobante`."""
    img = Image.open(io.BytesIO(datos))
    img.load()
    return {"sha256": sha256(datos), "dhash": dhash(img), "software": metadatos(img), "ela_ratio": ela_ratio(img)}
