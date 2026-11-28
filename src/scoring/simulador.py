"""EduMatch · Simulador de colegios sintéticos calibrado con cifras de Ecuador.

Genera `pensiones` y `estudiantes` con el MISMO formato que el dataset oficial del hackathon,
para estudiar lo que 204 familias y 5 meses no permiten:
- curva de aprendizaje (¿cuánto mejora el modelo con más familias o más meses?);
- robustez de la elección de modelo;
- simulación del A/B del piloto (¿se puede medir el efecto de los contactos?).

IMPORTANTE: es un generador con supuestos explícitos (abajo). Sus resultados dicen qué pasaría
SI el mundo se comporta así; no son evidencia empírica. Calibración agregada (investigacion.md §1):
~10 % de familias pagan tarde o no pagan cada mes (Ecuador, estudio regional 2025), ~45 % de esos
casos quedan vencidos (como en el dataset oficial), la mora sube con pensiones más bajas.

Supuestos del proceso por familia y mes:
- Tipo latente: puntual / ocasional / crónico, con probabilidad base de mes malo distinta.
- Persistencia: tras un mes malo, el riesgo del mes siguiente se multiplica (`PERSISTENCIA`).
- Shocks económicos (desempleo, enfermedad): cada mes una familia puede entrar en shock
  (`P_SHOCK`) durante 2–4 meses con riesgo alto. Generan "morosos primerizos".
- Señal temprana opcional: el mes previo a un shock la familia paga cerca del límite (día 8–10)
  si `senal_previa=True` (para evaluar la regla PAGO_AL_LIMITE bajo ese supuesto).
- Pensión: USD 185 con becas 0/10/25/50 % como el dataset; más hermanos = más cuota.
- Efecto del contacto (A/B): si una familia contactada iba a tener un mes malo, lo evita con
  probabilidad `efecto_contacto`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

PENSION_BASE = 185.0
BECAS = (0, 10, 25, 50)
P_BECAS = (0.62, 0.16, 0.13, 0.09)
P_HIJOS = (0.82, 0.14, 0.04)  # 1, 2, 3 hijos (dataset oficial: 36 de 204 familias con hermanos)
TIPOS = ("puntual", "ocasional", "cronico")
P_TIPOS = (0.70, 0.24, 0.06)
P_BASE_TIPO = {"puntual": 0.015, "ocasional": 0.11, "cronico": 0.55}
PERSISTENCIA = 1.6
P_SHOCK = 0.012
RIESGO_SHOCK = 0.65
P_VENCIDO_DADO_MALO = 0.45


@dataclass
class Colegio:
    pensiones: pd.DataFrame
    estudiantes: pd.DataFrame
    prob_real: pd.DataFrame  # representante, mes, prob verdadera de mes malo (techo del modelo)


def _meses(inicio: str, n: int) -> list[str]:
    p = pd.Period(inicio, "M")
    return [(p + i).strftime("%Y-%m") for i in range(n)]


def simular(
    n_familias: int = 204,
    n_meses: int = 5,
    semilla: int = 0,
    escala_riesgo: float = 1.0,
    senal_previa: bool = False,
    inicio: str = "2025-09",
    contactar: Callable[[str, list[str], list[dict[str, Any]]], set[str]] | None = None,
    efecto_contacto: float = 0.0,
) -> Colegio:
    """Simula un colegio. `contactar(mes, reps, filas_hasta_mes_anterior)` devuelve las
    familias contactadas ese mes (para simular el A/B); por defecto nadie es contactado."""
    rng = np.random.default_rng(semilla)
    reps = [f"REP-{i:05d}" for i in range(1, n_familias + 1)]
    tipo = dict(zip(reps, rng.choice(TIPOS, size=n_familias, p=P_TIPOS), strict=True))
    estudiantes: list[dict[str, Any]] = []
    est_por_rep: dict[str, list[str]] = {}
    k = 0
    for r in reps:
        hijos = int(rng.choice([1, 2, 3], p=P_HIJOS))
        beca = int(rng.choice(BECAS, p=P_BECAS))
        est_por_rep[r] = []
        for _ in range(hijos):
            k += 1
            cod = f"EST-{k:05d}"
            est_por_rep[r].append(cod)
            estudiantes.append({"codigo": cod, "representante_codigo": r, "beca_porcentaje": beca})
    est = pd.DataFrame(estudiantes)
    valor_est = {
        str(e["codigo"]): round(PENSION_BASE * (1 - float(e["beca_porcentaje"]) / 100), 2)
        for e in est.to_dict("records")
    }
    meses = _meses(inicio, n_meses)
    shock_restante = dict.fromkeys(reps, 0)
    shock_proximo = {r: rng.random() < P_SHOCK for r in reps}
    malo_prev = dict.fromkeys(reps, False)
    filas: list[dict[str, Any]] = []
    probs: list[dict[str, Any]] = []
    for mes in meses:
        contactadas = contactar(mes, reps, filas) if contactar else set()
        for r in reps:
            if shock_proximo[r]:
                shock_restante[r] = int(rng.integers(2, 5))
            shock_proximo[r] = rng.random() < P_SHOCK
            hijos = len(est_por_rep[r])
            cuota = sum(valor_est[e] for e in est_por_rep[r])
            p = P_BASE_TIPO[tipo[r]] * (1 + 0.15 * (hijos - 1)) * (1 + 0.25 * (PENSION_BASE - cuota / hijos) / 100)
            if malo_prev[r]:
                p *= PERSISTENCIA
            if shock_restante[r] > 0:
                p = max(p, RIESGO_SHOCK)
                shock_restante[r] -= 1
            p = min(0.97, p * escala_riesgo)
            probs.append({"representante_codigo": r, "mes": mes, "prob_real": p})
            malo = rng.random() < p
            if malo and r in contactadas and rng.random() < efecto_contacto:
                malo = False
            vencido = malo and rng.random() < P_VENCIDO_DADO_MALO
            senal = senal_previa and shock_proximo[r]  # paga al límite justo antes del shock
            anio, m = mes.split("-")
            for e in est_por_rep[r]:
                if vencido:
                    estado, dia = "vencido", None
                elif malo:
                    estado, dia = "pagado", int(rng.integers(11, 29))
                else:
                    estado = "pagado"
                    if senal:
                        dia = int(rng.integers(8, 11))
                    elif tipo[r] == "puntual":
                        dia = int(rng.integers(1, 7))
                    else:
                        dia = int(rng.integers(1, 11))
                filas.append(
                    {
                        "codigo_estudiante": e,
                        "mes": mes,
                        "valor": valor_est[e],
                        "estado": estado,
                        "fecha_pago": None if dia is None else f"{anio}-{m}-{dia:02d}",
                    }
                )
            malo_prev[r] = malo
    return Colegio(pd.DataFrame(filas), est, pd.DataFrame(probs))


def calibrar_escala(tasa_objetivo: float = 0.10, n_familias: int = 3000, semilla: int = 99) -> float:
    """Escala de riesgo para que la tasa mensual de familias con mes malo ≈ `tasa_objetivo`."""
    lo, hi = 0.2, 3.0
    for _ in range(14):
        mid = (lo + hi) / 2
        c = simular(n_familias, 5, semilla, escala_riesgo=mid)
        tasa = c.prob_real["prob_real"].mean()
        lo, hi = (mid, hi) if tasa < tasa_objetivo else (lo, mid)
    return round((lo + hi) / 2, 3)
