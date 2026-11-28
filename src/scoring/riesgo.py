"""EduMatch · Riesgo de mora — scorer PURO (solo biblioteca estándar).

Pensado para copiarse tal cual a `src/backend/app/domain/` (AGENTS.md, regla 1):
no importa FastAPI, SQLAlchemy, pandas, scikit-learn ni hace I/O. Recibe el
historial mensual de una familia y los parámetros del modelo (el JSON que genera
`train.py`) y devuelve una decisión con códigos de razón estables.

Los montos entran como `Decimal` (regla 2). La probabilidad es un número real
(no es dinero) y se redondea a 3 decimales.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

DIA_LIMITE = 10
DIA_AL_LIMITE = 8  # pagar del día 8 al 10 cuenta como "al límite"

CONFIANZA_BAJA = "BAJA"  # 1-2 meses de historial
CONFIANZA_MEDIA = "MEDIA"  # 3-4 meses
CONFIANZA_ALTA = "ALTA"  # 5 o más meses

NIVEL_VERDE = "VERDE"
NIVEL_AMARILLO = "AMARILLO"
NIVEL_ROJO = "ROJO"
_ORDEN = {NIVEL_VERDE: 0, NIVEL_AMARILLO: 1, NIVEL_ROJO: 2}

# Acción adicional cuando la mora acumulada supera 3 meses (Memorando MINEDUC-VGE-2022-00081-M):
# primero convenio de pago; cualquier gestión posterior (cobro legal, solicitud al Distrito)
# la decide una persona. Nunca se restringen clases, exámenes ni documentos (Reglamento LOEI).
MESES_MORA_REVISION = 3
ACCION_MORA_ACUMULADA = "CONVENIO_PAGO_Y_REVISION_HUMANA"

# Política de contacto que el backend debe respetar (LODC art. 49, reforma 2022).
POLITICA_CONTACTO = {
    "max_contactos_por_dia_por_canal": 1,
    "dias": "lunes a viernes, sin feriados nacionales",
    "horario": "07:00-20:00 America/Guayaquil",
    "destinatario": "solo el representante legal (nunca el estudiante ni terceros)",
    "remitente": "identificado, con nombre de una persona del colegio",
    "prohibido": "amenazas, exposición pública de la deuda, mensajes a grupos o docentes",
}

# Feriados nacionales de descanso obligatorio (con traslados). Fuentes: El Comercio 13-ene-2026
# (calendario 2026) y Primicias 06-nov-2026 (2027, Viceministerio de Turismo). Los feriados locales
# (p. ej. Quito 6-dic, Guayaquil 25-jul) los agrega el backend según la ciudad del colegio.
FERIADOS_NACIONALES = tuple(
    date.fromisoformat(d)
    for d in (
        "2026-01-01", "2026-01-02", "2026-02-16", "2026-02-17", "2026-04-03", "2026-05-01",
        "2026-05-25", "2026-08-10", "2026-10-09", "2026-11-02", "2026-11-03", "2026-12-25",
        "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-26", "2027-04-30", "2027-05-24",
    )
)  # fmt: skip

ACCION_POR_NIVEL = {
    NIVEL_VERDE: "RECORDATORIO_ESTANDAR",
    NIVEL_AMARILLO: "RECORDATORIO_PREVIO_VENCIMIENTO",
    NIVEL_ROJO: "CONTACTO_COLECTURIA_Y_OFERTA_PLAN",
}


@dataclass(frozen=True)
class MesFamilia:
    """Situación de una familia en un mes ya cerrado (todas sus pensiones agregadas)."""

    mes: str  # AAAA-MM
    vencido: bool  # alguna pensión del mes quedó sin pagar
    tardio: bool  # alguna pensión se pagó después del día límite
    valor_total: Decimal  # suma de pensiones del mes (con beca aplicada)
    hijos: int
    # Opcionales: los llena el backend cuando tiene el dato (no entran al modelo entrenado)
    dia_pago_max: int | None = None  # día del mes del último pago de la familia
    promesa_incumplida: bool = False  # prometió pagar y no lo hizo (tracking de promesas)
    abono_parcial: bool = False  # pagó solo una parte de lo que debía

    @property
    def malo(self) -> bool:
        return self.vencido or self.tardio


@dataclass(frozen=True)
class Factor:
    code: str
    texto: str


@dataclass(frozen=True)
class Evaluacion:
    prob_mora: float  # P(paga tarde o no paga el próximo mes)
    score: int  # 0..100
    nivel: str  # VERDE | AMARILLO | ROJO
    accion_sugerida: str
    factores: tuple[Factor, ...] = field(default_factory=tuple)
    modelo_version: str = ""
    ajuste_regla: str | None = None  # código de la regla de negocio que subió el nivel, si aplica
    prob_no_pago: float | None = None  # P(deja la pensión vencida el próximo mes); None si el JSON no trae el modelo
    confianza: str = CONFIANZA_ALTA
    meses_historial: int = 0
    revision_humana: bool = False  # mora acumulada ≥ 3 meses: gestión la decide una persona
    features: Mapping[str, float] = field(default_factory=dict)  # valores usados (auditoría / LOPDP)


def features(
    historial: Sequence[MesFamilia], tasa_base: float, k_prior: float, tasa_base_v: float = 0.0
) -> dict[str, float]:
    """Features con los meses recibidos (el llamador pasa solo meses anteriores al objetivo)."""
    if not historial:
        raise ValueError("HISTORIAL_VACIO")
    meses = sorted(historial, key=lambda m: m.mes)
    malos = sum(m.malo for m in meses)
    vencidos = sum(m.vencido for m in meses)
    ultimo = meses[-1]
    return {
        "score_bayes": (malos + k_prior * tasa_base) / (len(meses) + k_prior),
        "score_bayes_v": (vencidos + k_prior * tasa_base_v) / (len(meses) + k_prior),
        "hijos": float(ultimo.hijos),
        "valor_total": float(ultimo.valor_total),
        "malo_ult": 1.0 if ultimo.malo else 0.0,
    }


def probabilidad(x: Mapping[str, float], params: Mapping[str, Any]) -> float:
    """Regresión logística estandarizada: sigmoid(b + Σ w·(x−μ)/σ)."""
    z = float(params["intercept"])
    for nombre, w, mu, sd in zip(params["features"], params["coef"], params["mean"], params["scale"], strict=True):
        z += float(w) * (x[nombre] - float(mu)) / float(sd)
    return 1.0 / (1.0 + math.exp(-z))


def confianza(meses_historial: int) -> str:
    """Cuánto fiarse del score: con poco historial pesa más el promedio del colegio."""
    if meses_historial <= 2:
        return CONFIANZA_BAJA
    if meses_historial <= 4:
        return CONFIANZA_MEDIA
    return CONFIANZA_ALTA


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
    elif _pago_al_limite(meses):
        out.append(Factor("PAGO_AL_LIMITE", f"antes pagaba temprano y el último mes pagó el día {ultimo.dia_pago_max}"))
    if any(m.promesa_incumplida for m in meses):
        out.append(Factor("PROMESA_INCUMPLIDA", "no cumplió una promesa de pago"))
    if any(m.abono_parcial for m in meses[-2:]):
        out.append(Factor("ABONO_PARCIAL", "hizo abonos parciales recientemente"))
    if vencidos >= MESES_MORA_REVISION:
        out.append(Factor("MORA_ACUMULADA", f"acumula {vencidos} pensiones vencidas: ofrecer convenio de pago"))
    if n <= 2:
        out.append(Factor("HISTORIAL_CORTO", f"solo {n} mes(es) de historial: el score es orientativo"))
    if ultimo.hijos > 1:
        valor = ultimo.valor_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        out.append(Factor("VARIOS_HERMANOS", f"{ultimo.hijos} hermanos (USD {valor}/mes)"))
    if not any(f.code != "HISTORIAL_CORTO" for f in out):
        out.insert(0, Factor("HISTORIAL_PUNTUAL", "historial de pago puntual"))
    return tuple(out)


def _pago_al_limite(meses: Sequence[MesFamilia]) -> bool:
    """Deterioro temprano: pagaba al inicio del mes y ahora paga justo antes del límite."""
    ultimo = meses[-1]
    previos = [m.dia_pago_max for m in meses[:-1] if m.dia_pago_max is not None and not m.malo]
    if ultimo.dia_pago_max is None or len(previos) < 2:
        return False
    return DIA_AL_LIMITE <= ultimo.dia_pago_max <= DIA_LIMITE and sum(previos) / len(previos) <= 5


REGLAS_POR_DEFECTO = {
    "promesa_incumplida_sube_nivel": True,
    "abono_parcial_sube_nivel": True,
    # Validado con el dataset: con días de pago aleatorios solo genera falsas alarmas
    # (34 familias subidas, 0 morosas). Activar solo tras validar con datos reales.
    "pago_al_limite_sube_nivel": False,
}


def _ajustar_por_reglas(nv: str, historial: Sequence[MesFamilia], reglas: Mapping[str, bool]) -> tuple[str, str | None]:
    """Reglas de negocio sobre señales que el dataset aún no tiene para entrenar.

    Solo suben a AMARILLO una familia que el modelo dejó en VERDE; nunca bajan el nivel.
    """
    if nv != NIVEL_VERDE:
        return nv, None
    meses = sorted(historial, key=lambda m: m.mes)
    if reglas.get("promesa_incumplida_sube_nivel") and any(m.promesa_incumplida for m in meses):
        return NIVEL_AMARILLO, "PROMESA_INCUMPLIDA"
    if reglas.get("abono_parcial_sube_nivel") and any(m.abono_parcial for m in meses[-2:]):
        return NIVEL_AMARILLO, "ABONO_PARCIAL"
    if reglas.get("pago_al_limite_sube_nivel") and _pago_al_limite(meses):
        return NIVEL_AMARILLO, "PAGO_AL_LIMITE"
    return nv, None


def evaluar(
    historial: Sequence[MesFamilia],
    params: Mapping[str, Any],
    tasa_base: float | None = None,
    tasa_base_v: float | None = None,
) -> Evaluacion:
    """Evalúa una familia con su historial de meses cerrados.

    `tasa_base` / `tasa_base_v` son las tasas del colegio al corte (meses malos / meses
    vencidos); si no se pasan, se usan las del entrenamiento guardadas en `params`.
    """
    base = float(params["tasa_base"]) if tasa_base is None else tasa_base
    np_params = params.get("no_pago")
    if tasa_base_v is None:
        tasa_base_v = float(np_params["tasa_base"]) if np_params else 0.0
    x = features(historial, base, float(params["k_prior"]), tasa_base_v)
    p = probabilidad(x, params)
    # P(no paga) ≤ P(atraso): no pagar es un caso particular de no pagar a tiempo
    p_np = min(probabilidad(x, np_params), p) if np_params else None
    reglas = {**REGLAS_POR_DEFECTO, **params.get("reglas", {})}
    nv, regla = _ajustar_por_reglas(nivel(p, params["umbrales"]), historial, reglas)
    mora_acumulada = sum(m.vencido for m in historial) >= MESES_MORA_REVISION
    return Evaluacion(
        prob_mora=round(p, 3),
        score=int(Decimal(p * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
        nivel=nv,
        accion_sugerida=ACCION_MORA_ACUMULADA if mora_acumulada else ACCION_POR_NIVEL[nv],
        factores=factores(historial),
        modelo_version=str(params.get("version", "")),
        ajuste_regla=regla,
        prob_no_pago=None if p_np is None else round(p_np, 3),
        confianza=confianza(len(historial)),
        meses_historial=len(historial),
        revision_humana=mora_acumulada,
        features={k: round(v, 6) for k, v in x.items()},
    )


def priorizar(evaluaciones: Mapping[str, Evaluacion], capacidad: int) -> list[str]:
    """Las `capacidad` familias a contactar primero según la capacidad real de colecturía.

    Orden: nivel (ROJO > AMARILLO > VERDE), luego probabilidad, luego código (determinista).
    Solo se priorizan familias AMARILLO o ROJO.
    """
    if capacidad < 0:
        raise ValueError("CAPACIDAD_INVALIDA")
    candidatas = [(k, ev) for k, ev in evaluaciones.items() if ev.nivel != NIVEL_VERDE]
    candidatas.sort(key=lambda kv: (-_ORDEN[kv[1].nivel], -kv[1].prob_mora, kv[0]))
    return [k for k, _ in candidatas[:capacidad]]


@dataclass(frozen=True)
class Escenario:
    meses_a_tiempo: int
    score: int
    nivel: str
    prob_mora: float


def contrafactual(
    historial: Sequence[MesFamilia],
    params: Mapping[str, Any],
    tasa_base: float | None = None,
    tasa_base_v: float | None = None,
    max_meses: int = 3,
) -> tuple[Escenario, ...]:
    """¿Cómo cambia el riesgo si la familia paga a tiempo los próximos 1..max_meses meses?

    Es una meta concreta para colecturía y el chatbot ("si paga este mes, baja a AMARILLO").
    Simula meses puntuales con la misma pensión y hermanos del último mes.
    """
    meses = sorted(historial, key=lambda m: m.mes)
    if not meses:
        raise ValueError("HISTORIAL_VACIO")
    ultimo = meses[-1]
    out: list[Escenario] = []
    h = list(meses)
    for i in range(1, max_meses + 1):
        anio, mes = map(int, h[-1].mes.split("-"))
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
        h.append(MesFamilia(f"{anio:04d}-{mes:02d}", False, False, ultimo.valor_total, ultimo.hijos))
        ev = evaluar(h, params, tasa_base, tasa_base_v)
        out.append(Escenario(i, ev.score, ev.nivel, ev.prob_mora))
    return tuple(out)


def meta_para_bajar(actual: Evaluacion, escenarios: Sequence[Escenario]) -> str | None:
    """Frase para colecturía/chatbot: avance inmediato y cuántos meses puntuales bajan el nivel."""
    if not escenarios:
        return None
    primero = escenarios[0]
    texto = f"Si paga a tiempo este mes, su score baja de {actual.score} a {primero.score}"
    for e in escenarios:
        if _ORDEN[e.nivel] < _ORDEN[actual.nivel]:
            if e.meses_a_tiempo == 1:
                return f"{texto} y pasa de {actual.nivel} a {e.nivel}."
            return f"{texto}; con {e.meses_a_tiempo} meses puntuales pasa de {actual.nivel} a {e.nivel} ({e.score})."
    return f"{texto}."


def en_grupo_control(representante: str, pct: float = 0.20, semilla: str = "edumatch-piloto-1") -> bool:
    """Asignación aleatoria y estable al grupo de control (no se contacta preventivamente).

    Sirve para medir el efecto REAL de los contactos en el piloto (A/B): se compara la mora de
    familias en riesgo contactadas vs. no contactadas. Determinista (hash), sin estado ni I/O.
    El backend debe excluir del control a quien pida ayuda o un plan: nunca se niega atención.
    """
    if not 0 <= pct <= 1:
        raise ValueError("PCT_INVALIDO")
    h = hashlib.sha256(f"{semilla}:{representante}".encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64 < pct


def fecha_contacto(
    mes_objetivo: str, nivel_familia: str, feriados: Sequence[date] = FERIADOS_NACIONALES, dias_antes: int = 2
) -> date | None:
    """Fecha para el recordatorio preventivo del mes (vencimiento: día `DIA_LIMITE`).

    La evidencia de recordatorios de pago favorece enviarlos 1–3 días antes del vencimiento
    (investigacion.md §2). Respeta POLITICA_CONTACTO: solo lunes a viernes y fuera de feriados
    (por defecto, `FERIADOS_NACIONALES`; el backend agrega los locales). VERDE no recibe preventivo.
    """
    if nivel_familia == NIVEL_VERDE:
        return None
    anio, mes = map(int, mes_objetivo.split("-"))
    d = date(anio, mes, DIA_LIMITE) - timedelta(days=dias_antes)
    feriados_set = set(feriados)
    while d.weekday() >= 5 or d in feriados_set:  # retrocede hasta un día hábil
        d -= timedelta(days=1)
    return d


def plantilla_mensaje(
    ev: Evaluacion, valor_mensual: Decimal, nombre_contacto: str, colegio: str, fecha_limite: str, meta: str | None
) -> str:
    """Borrador del recordatorio con lo que la evidencia muestra que funciona.

    Lleva el nombre de una persona, la fecha y el monto concretos, y una salida (convenio).
    No incluye amenazas, recargos no verificados ni menciones al estudiante (LODC art. 49,
    Reglamento LOEI). El LLM del backend puede reformularlo, pero sin cambiar montos ni fechas.
    """
    monto = valor_mensual.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    base = (
        f"Hola, le saluda {nombre_contacto}, de colecturía de {colegio}. Le recordamos que la pensión "
        f"de USD {monto} vence el {fecha_limite}."
    )
    if ev.revision_humana or ev.nivel == NIVEL_ROJO:
        return (
            f"{base} Sabemos que a veces el mes se complica: si lo necesita, podemos acordar un plan "
            f"de pago. Respóndanos este mensaje y lo coordinamos con usted."
        )
    if ev.nivel == NIVEL_AMARILLO:
        extra = f" {meta}" if meta else ""
        return f"{base} Pagar a tiempo mantiene su cuenta al día.{extra} Gracias por su puntualidad."
    return f"{base} Gracias por mantenerse al día."


def como_risk_assessment(ev: Evaluacion) -> dict[str, Any]:
    """Evaluación con la forma de la tabla `risk_assessment` del backend (rama feat/backend).

    Campos: score, traffic_light, model_version, features (JSONB), reasons (JSONB). Guardar
    `features` y `reasons` permite explicar a la familia qué datos se usaron (LOPDP art. 20).
    """
    return {
        "score": ev.score,
        "traffic_light": ev.nivel,
        "model_version": ev.modelo_version,
        "features": {
            **dict(ev.features),
            "prob_mora": ev.prob_mora,
            "prob_no_pago": ev.prob_no_pago,
            "meses_historial": ev.meses_historial,
        },
        "reasons": [{"code": f.code, "texto": f.texto} for f in ev.factores]
        + ([{"code": "AJUSTE_REGLA", "texto": ev.ajuste_regla}] if ev.ajuste_regla else []),
    }


def debe_alertar(nivel_anterior: str | None, nivel_nuevo: str) -> bool:
    """`risk.alert` solo cuando el riesgo SUBE de nivel (README §4.2)."""
    if nivel_anterior is None:
        return nivel_nuevo != NIVEL_VERDE
    return _ORDEN[nivel_nuevo] > _ORDEN[nivel_anterior]
