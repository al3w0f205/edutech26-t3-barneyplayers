"""EduMatch · Riesgo de mora — scorer PURO (solo biblioteca estándar).

Pensado para copiarse tal cual a `src/backend/app/domain/` (AGENTS.md, regla 1):
no importa FastAPI, SQLAlchemy, pandas, scikit-learn ni hace I/O. Recibe el
historial mensual de una familia y los parámetros del modelo (el JSON que genera
`train.py`) y devuelve una decisión con códigos de razón estables.

Los montos entran como `Decimal` (regla 2). La probabilidad es un número real
(no es dinero) y se redondea a 3 decimales.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Mapping, Sequence

DIA_LIMITE = 10

NIVEL_VERDE = "VERDE"
NIVEL_AMARILLO = "AMARILLO"
NIVEL_ROJO = "ROJO"
_ORDEN = {NIVEL_VERDE: 0, NIVEL_AMARILLO: 1, NIVEL_ROJO: 2}

ACCION_POR_NIVEL = {
    NIVEL_VERDE: "RECORDATORIO_ESTANDAR",
    NIVEL_AMARILLO: "RECORDATORIO_PREVIO_VENCIMIENTO",
    NIVEL_ROJO: "CONTACTO_COLECTURIA_Y_OFERTA_PLAN",
}


@dataclass(frozen=True)
class MesFamilia:
    """Situación de una familia en un mes ya cerrado (todas sus pensiones agregadas)."""

    mes: str                 # AAAA-MM
    vencido: bool            # alguna pensión del mes quedó sin pagar
    tardio: bool             # alguna pensión se pagó después del día límite
    valor_total: Decimal     # suma de pensiones del mes (con beca aplicada)
    hijos: int

    @property
    def malo(self) -> bool:
        return self.vencido or self.tardio


@dataclass(frozen=True)
class Factor:
    code: str
    texto: str


@dataclass(frozen=True)
class Evaluacion:
    prob_mora: float
    score: int               # 0..100
    nivel: str               # VERDE | AMARILLO | ROJO
    accion_sugerida: str
    factores: tuple[Factor, ...] = field(default_factory=tuple)
    modelo_version: str = ""


def features(historial: Sequence[MesFamilia], tasa_base: float, k_prior: float) -> dict[str, float]:
    """Features con los meses recibidos (el llamador pasa solo meses anteriores al objetivo)."""
    if not historial:
        raise ValueError("HISTORIAL_VACIO")
    meses = sorted(historial, key=lambda m: m.mes)
    malos = sum(m.malo for m in meses)
    ultimo = meses[-1]
    return {
        "score_bayes": (malos + k_prior * tasa_base) / (len(meses) + k_prior),
        "hijos": float(ultimo.hijos),
        "valor_total": float(ultimo.valor_total),
        "malo_ult": 1.0 if ultimo.malo else 0.0,
    }


def probabilidad(x: Mapping[str, float], params: Mapping[str, Any]) -> float:
    """Regresión logística estandarizada: sigmoid(b + Σ w·(x−μ)/σ)."""
    z = float(params["intercept"])
    for nombre, w, mu, sd in zip(params["features"], params["coef"], params["mean"], params["scale"]):
        z += float(w) * (x[nombre] - float(mu)) / float(sd)
    return 1.0 / (1.0 + math.exp(-z))


def nivel(prob: float, umbrales: Mapping[str, float]) -> str:
    if prob >= umbrales["rojo"]:
        return NIVEL_ROJO
    if prob >= umbrales["amarillo"]:
        return NIVEL_AMARILLO
    return NIVEL_VERDE


def factores(historial: Sequence[MesFamilia]) -> tuple[Factor, ...]:
    meses = sorted(historial, key=lambda m: m.mes)
    n = len(meses)
    tardios = sum(m.tardio for m in meses)
    vencidos = sum(m.vencido for m in meses)
    ultimo = meses[-1]
    out: list[Factor] = []
    if tardios:
        out.append(Factor("PAGOS_TARDIOS", f"pagó después del día {DIA_LIMITE} en {tardios} de los últimos {n} meses"))
    if vencidos:
        out.append(Factor("MESES_VENCIDOS", f"tiene {vencidos} mes(es) con pensión vencida"))
    if n >= 4 and sum(m.malo for m in meses[-2:]) > sum(m.malo for m in meses[:2]):
        out.append(Factor("TENDENCIA_CRECIENTE", "sus atrasos aumentaron en los meses recientes"))
    if ultimo.malo:
        out.append(Factor("ULTIMO_MES_ATRASADO", "el último mes no pagó a tiempo"))
    if ultimo.hijos > 1:
        valor = ultimo.valor_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        out.append(Factor("VARIOS_HERMANOS", f"{ultimo.hijos} hermanos (USD {valor}/mes)"))
    return tuple(out) or (Factor("HISTORIAL_PUNTUAL", "historial de pago puntual"),)


def evaluar(
    historial: Sequence[MesFamilia], params: Mapping[str, Any], tasa_base: float | None = None
) -> Evaluacion:
    """Evalúa una familia con su historial de meses cerrados.

    `tasa_base` es la tasa de meses malos del colegio al corte; si no se pasa, se usa la
    del entrenamiento guardada en `params`.
    """
    base = float(params["tasa_base"]) if tasa_base is None else tasa_base
    x = features(historial, base, float(params["k_prior"]))
    p = probabilidad(x, params)
    nv = nivel(p, params["umbrales"])
    return Evaluacion(
        prob_mora=round(p, 3),
        score=int(Decimal(p * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        nivel=nv,
        accion_sugerida=ACCION_POR_NIVEL[nv],
        factores=factores(historial),
        modelo_version=str(params.get("version", "")),
    )


def debe_alertar(nivel_anterior: str | None, nivel_nuevo: str) -> bool:
    """`risk.alert` solo cuando el riesgo SUBE de nivel (README §4.2)."""
    if nivel_anterior is None:
        return nivel_nuevo != NIVEL_VERDE
    return _ORDEN[nivel_nuevo] > _ORDEN[nivel_anterior]
