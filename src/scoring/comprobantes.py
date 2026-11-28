"""EduMatch · Detector de comprobantes sospechosos: score 0–100 con códigos de razón.

PURO (solo biblioteca estándar), para que el backend lo copie a `app/domain`. Las señales de
imagen (hash perceptual, ELA, software de edición) las calcula `forense.py` y llegan aquí
como datos.

Principio (README §8.1, idea 2): un comprobante NUNCA se aprueba por verse bien. La fuente de
verdad es el extracto del banco. El score sirve para priorizar la revisión humana y para no
enviar un "pago recibido" antes de verificar. Nunca acusa: el estado es "requiere verificación".

Capas:
  A. Contra el extracto (decisiva cuando el extracto ya cubre la fecha)
  B. Duplicados: hash exacto, hash perceptual, referencia ya usada
  C. Consistencia: formato de referencia, fecha imposible/futura/antigua, monto, confianza OCR
  D. Forense de imagen: software de edición en metadatos, ELA alto
  E. Comportamiento: ráfaga de subidas, comprobante posterior a la subida, rechazos previos
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

# Formato de referencia por banco. En los extractos sintéticos del hackathon todos usan
# "TRX-AAAAMMNN"; en producción se configura por banco (bank_parsers del backend).
# Referencias reales: solo dígitos (Pichincha 8, Produbanco 6, Guayaquil 10 con ceros a la
# izquierda; ver data/comprobantes_demo_real). `TRX-########` es el formato de los sintéticos.
_REFERENCIA_REAL_O_SINTETICA = r"^(TRX-\d{8}|\d{6,12})$"
FORMATOS_REFERENCIA: dict[str, str] = {
    "Banco Pichincha": _REFERENCIA_REAL_O_SINTETICA,
    "Produbanco": _REFERENCIA_REAL_O_SINTETICA,
    "Banco Guayaquil": _REFERENCIA_REAL_O_SINTETICA,
    "Banco del Pacifico": _REFERENCIA_REAL_O_SINTETICA,
}
FORMATO_POR_DEFECTO = r"^[A-Z]{2,5}-?\d{6,12}$"
EDITORES = ("photoshop", "gimp", "canva", "picsart", "snapseed", "pixlr", "paint", "lightroom", "affinity")

PESOS: dict[str, int] = {
    "NO_EN_EXTRACTO": 60,
    "EN_EXTRACTO_MONTO_DISTINTO": 50,
    "DUPLICADO_EXACTO": 70,
    "DUPLICADO_PERCEPTUAL": 50,
    "REFERENCIA_YA_USADA": 60,
    "REFERENCIA_FORMATO_INVALIDO": 30,
    "FECHA_IMPOSIBLE": 40,
    "FECHA_FUTURA": 40,
    "FECHA_ANTIGUA": 15,
    "MONTO_NO_CUADRA": 15,
    "OCR_BAJA_CONFIANZA": 15,
    "EDITADO_SOFTWARE": 35,
    "ELA_ALTO": 25,
    "COMPROBANTE_POSTERIOR_A_SUBIDA": 30,
    "RAFAGA_DE_SUBIDAS": 15,
    "RECHAZOS_PREVIOS": 10,
}
TEXTOS: dict[str, str] = {
    "NO_EN_EXTRACTO": "la referencia no aparece en el extracto que ya cubre esa fecha",
    "EN_EXTRACTO_MONTO_DISTINTO": "la referencia existe en el extracto pero con otro monto o fecha",
    "DUPLICADO_EXACTO": "el mismo archivo ya se subió antes",
    "DUPLICADO_PERCEPTUAL": "la imagen es casi idéntica a otro comprobante (recortada o recomprimida)",
    "REFERENCIA_YA_USADA": "la referencia ya se usó en otro comprobante",
    "REFERENCIA_FORMATO_INVALIDO": "el formato de la referencia no corresponde al banco",
    "FECHA_IMPOSIBLE": "la fecha del comprobante no es una fecha válida",
    "FECHA_FUTURA": "la fecha del comprobante es más de 3 días posterior a hoy",
    "FECHA_ANTIGUA": "el comprobante tiene más de 60 días",
    "MONTO_NO_CUADRA": "el monto no coincide con ninguna combinación de pensiones pendientes",
    "OCR_BAJA_CONFIANZA": "el OCR leyó los datos con baja confianza",
    "EDITADO_SOFTWARE": "los metadatos indican que la imagen pasó por un editor de fotos",
    "ELA_ALTO": "hay zonas de la imagen con compresión distinta (posible edición)",
    "COMPROBANTE_POSTERIOR_A_SUBIDA": "la hora de la transferencia es posterior a la subida del comprobante",
    "RAFAGA_DE_SUBIDAS": "varios comprobantes subidos en pocos minutos",
    "RECHAZOS_PREVIOS": "la familia tiene comprobantes rechazados antes",
}
UMBRAL_HAMMING = 6  # de 64 bits del dHash
# Hash perceptual desactivado en el score: en comprobantes con la misma plantilla, dos comprobantes
# DISTINTOS del mismo banco/monto/fecha quedan a distancia 0–4 y un reenvío recomprimido de la misma
# captura a 5–30 (medido en 8/16/24 px). No separa. Los duplicados se detectan por SHA-256 exacto y
# por referencia ya usada (campos del OCR). Se calcula y reporta como dato.
PERCEPTUAL_HABILITADO = False
# ELA desactivado en el score: en el set sintético no separa legítimos (máx 3.8) de editados (3.4–3.7).
# Se reporta como dato; activar solo tras calibrar con comprobantes reales.
ELA_HABILITADO = False
UMBRAL_ELA = 5.0
UMBRAL_OCR = 0.70
# Un comprobante puede mostrar una fecha posterior a hoy: una transferencia hecha en fin de semana
# o feriado lleva la fecha en que se acredita (sábado → lunes). Hasta 3 días no es sospechoso.
DIAS_FECHA_VALOR = 3
NIVEL_CONFIABLE, NIVEL_DUDOSO, NIVEL_SOSPECHOSO = "CONFIABLE", "DUDOSO", "SOSPECHOSO"


@dataclass(frozen=True)
class Comprobante:
    banco: str
    referencia: str
    fecha: str  # tal como la leyó el OCR (AAAA-MM-DD esperado)
    monto: str  # texto del OCR, se valida a Decimal
    subido_en: str  # ISO datetime de la subida
    hora_transferencia: str | None = None  # ISO datetime si el comprobante la muestra
    confianza_ocr: float = 1.0
    sha256: str = ""
    dhash: str = ""  # 16 hex (64 bits), de forense.dhash
    software: str | None = None  # metadatos de la imagen, de forense.metadatos
    ela_ratio: float | None = None  # de forense.ela_ratio


@dataclass(frozen=True)
class Movimiento:
    banco: str
    referencia: str
    fecha: str
    monto: Decimal


@dataclass(frozen=True)
class Contexto:
    """Lo que el backend sabe al momento de evaluar."""

    hoy: str
    extracto: Sequence[Movimiento] = ()
    extracto_hasta: str | None = None  # última fecha cubierta por los extractos cargados
    sha_previos: frozenset[str] = frozenset()
    # (dhash, banco, monto, fecha) de comprobantes previos: el hash perceptual de toda la imagen
    # no distingue comprobantes distintos del mismo banco (mismo diseño), así que solo cuenta
    # como duplicado si además coinciden banco, monto y fecha.
    dhash_previos: Sequence[tuple[str, str, str, str]] = ()
    referencias_usadas: frozenset[str] = frozenset()
    pensiones_pendientes: Sequence[Decimal] = ()
    subidas_ultimos_10_min: int = 0
    rechazos_previos: int = 0


@dataclass(frozen=True)
class Resultado:
    score: int
    nivel: str
    razones: tuple[tuple[str, str], ...]
    coincide_extracto: bool
    puede_conciliarse: bool  # solo si el extracto lo confirma Y no hay señales fuertes
    accion: str
    detalle: Mapping[str, object] = field(default_factory=dict)


def _hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _sumas_posibles(pendientes: Sequence[Decimal]) -> set[Decimal]:
    sumas = {Decimal(0)}
    for p in pendientes:
        sumas |= {s + p for s in sumas}
    return sumas - {Decimal(0)}


def evaluar(c: Comprobante, ctx: Contexto) -> Resultado:
    r: list[str] = []
    detalle: dict[str, object] = {}
    hoy = date.fromisoformat(ctx.hoy)

    # C. Consistencia de datos
    try:
        fecha = date.fromisoformat(c.fecha)
    except ValueError:
        fecha = None
        r.append("FECHA_IMPOSIBLE")
    if fecha is not None:
        if fecha > hoy + timedelta(days=DIAS_FECHA_VALOR):
            r.append("FECHA_FUTURA")
        elif hoy - fecha > timedelta(days=60):
            r.append("FECHA_ANTIGUA")
    try:
        monto: Decimal | None = Decimal(c.monto).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        monto = None
        r.append("OCR_BAJA_CONFIANZA")
    patron = FORMATOS_REFERENCIA.get(c.banco, FORMATO_POR_DEFECTO)
    if not re.match(patron, c.referencia.strip().upper()):
        r.append("REFERENCIA_FORMATO_INVALIDO")
    if c.confianza_ocr < UMBRAL_OCR and "OCR_BAJA_CONFIANZA" not in r:
        r.append("OCR_BAJA_CONFIANZA")
    if monto is not None and ctx.pensiones_pendientes and monto not in _sumas_posibles(ctx.pensiones_pendientes):
        r.append("MONTO_NO_CUADRA")

    # A. Contra el extracto
    coincide = False
    mov = next((m for m in ctx.extracto if m.referencia == c.referencia.strip().upper() and m.banco == c.banco), None)
    if mov is not None:
        if monto is not None and mov.monto == monto and fecha is not None and mov.fecha == fecha.isoformat():
            coincide = True
        else:
            r.append("EN_EXTRACTO_MONTO_DISTINTO")
            detalle["extracto"] = {"monto": str(mov.monto), "fecha": mov.fecha}
    elif fecha is not None and ctx.extracto_hasta and fecha.isoformat() <= ctx.extracto_hasta:
        r.append("NO_EN_EXTRACTO")
    else:
        detalle["extracto"] = "pendiente: el extracto aún no cubre esa fecha"

    # B. Duplicados
    if c.sha256 and c.sha256 in ctx.sha_previos:
        r.append("DUPLICADO_EXACTO")
    elif c.dhash and ctx.dhash_previos and monto is not None:
        mismos = [h for h, b, m, f in ctx.dhash_previos if b == c.banco and m == str(monto) and f == c.fecha]
        if mismos:
            dist = min(_hamming(c.dhash, h) for h in mismos)
            detalle["distancia_perceptual_min"] = dist
            if PERCEPTUAL_HABILITADO and dist <= UMBRAL_HAMMING:
                r.append("DUPLICADO_PERCEPTUAL")
    if c.referencia.strip().upper() in ctx.referencias_usadas:
        r.append("REFERENCIA_YA_USADA")

    # D. Forense de imagen
    if c.software and any(e in c.software.lower() for e in EDITORES):
        r.append("EDITADO_SOFTWARE")
    if c.ela_ratio is not None:
        detalle["ela_ratio"] = round(c.ela_ratio, 2)
        if ELA_HABILITADO and c.ela_ratio > UMBRAL_ELA:
            r.append("ELA_ALTO")

    # E. Comportamiento
    if c.hora_transferencia:
        try:
            if datetime.fromisoformat(c.hora_transferencia) > datetime.fromisoformat(c.subido_en):
                r.append("COMPROBANTE_POSTERIOR_A_SUBIDA")
        except ValueError:
            pass
    if ctx.subidas_ultimos_10_min >= 3:
        r.append("RAFAGA_DE_SUBIDAS")
    if ctx.rechazos_previos >= 2:
        r.append("RECHAZOS_PREVIOS")

    score = min(100, sum(PESOS[x] for x in r))
    nivel = NIVEL_SOSPECHOSO if score > 70 else NIVEL_DUDOSO if score > 30 else NIVEL_CONFIABLE
    puede = coincide and nivel == NIVEL_CONFIABLE
    if puede:
        accion = "CONCILIAR"
    elif nivel == NIVEL_SOSPECHOSO:
        accion = "REVISION_PRIORITARIA"
    elif nivel == NIVEL_DUDOSO:
        accion = "REVISION_HUMANA"
    else:
        accion = "ESPERAR_EXTRACTO"
    return Resultado(
        score=score,
        nivel=nivel,
        razones=tuple((x, TEXTOS[x]) for x in r),
        coincide_extracto=coincide,
        puede_conciliarse=puede,
        accion=accion,
        detalle=detalle,
    )
