"""Nitidez de la foto de un comprobante, medida sobre los píxeles (sin IA).

El OCR suele informar confianza alta aunque la foto esté movida, así que la nitidez se mide
aparte: energía de bordes (varianza del laplaciano) dividida por el contraste de la imagen
(varianza de los grises). Una foto nítida tiene bordes fuertes para su contraste; una borrosa,
no. Al dividir por el contraste, una captura gris pero nítida sigue saliendo nítida.

Calibración: los comprobantes nítidos de `data/comprobantes` dan 0.25 a 0.80 y el borroso
(08) 0.01. Con los de la versión anterior: nítidos 0.78 a 2.06, 0.25 ampliados al triple y
0.80 en JPEG calidad 60; con desenfoque gaussiano de 1.0 px, 0.24; de 1.4 px, 0.07.
"""

import io

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

_LAPLACE = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
_MAX_SIDE = 1200
# Por debajo de este contraste no hay texto que medir (imagen casi lisa).
_MIN_CONTRAST = 4.0


def sharpness(data: bytes) -> float | None:
    """Energía de bordes / contraste. None si no es una imagen o no tiene contenido."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None
    gray = img.convert("L")
    if min(gray.size) < 16:
        return None
    if max(gray.size) > _MAX_SIDE:
        gray.thumbnail((_MAX_SIDE, _MAX_SIDE))
    # PIL deja sin filtrar el borde de 1 px: se recorta para no medir el marco.
    width, height = gray.size
    box = (2, 2, width - 2, height - 2)
    contrast = float(ImageStat.Stat(gray.crop(box)).var[0])
    if contrast < _MIN_CONTRAST:
        return None
    edges = float(ImageStat.Stat(gray.filter(_LAPLACE).crop(box)).var[0])
    return edges / contrast
