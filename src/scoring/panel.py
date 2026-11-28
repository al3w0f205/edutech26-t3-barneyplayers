"""EduMatch · Datos del panel de salud financiera del rector, en una sola llamada.

Secciones (README §8.1, idea 3):
  A. ¿Cómo estamos?           tarjetas del mes y benchmark de Ecuador
  B. ¿Cómo cerraremos el año?  caja mensual feb–jun con rango del 90 %
  C. ¿A quién podemos perder?  riesgo de retiro (indicador preventivo, no sanción)
  D. ¿Qué hago?                escenarios precalculados del simulador de políticas
  E. Esta semana               familias a contactar con acción y borrador
  F. Confianza                 métricas del modelo, equidad y límites
El dato de conciliación automática lo agrega el backend (no lo conoce el scoring).
"""

import json
from decimal import Decimal
from functools import lru_cache
from typing import Any

from . import politica_planes, predict, train
from . import proyeccion as proy

# Benchmarks externos (docs/ml/investigacion.md §1)
BENCHMARK_ECUADOR = {
    "mora_cierre_ciclo_pct": 6.1,  # Mattilda 2025, Ecuador
    "padres_que_no_pagan_a_tiempo_pct": 10.0,  # estudio regional 2025 (El Universo)
    "fuente": "Mattilda 2025 / El Universo 31-jul-2025",
}

ESCENARIOS: dict[str, dict[str, Any]] = {
    "whatsapp_amarillo_rojo": {"cobertura": ("AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.0},
    "whatsapp_todos": {"cobertura": ("VERDE", "AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.0},
    "llamada_rojos": {"cobertura": ("ROJO",), "canal": "llamada", "descuento": 0.0},
    "descuento_3pct_amarillo_rojo": {"cobertura": ("AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.03},
}


@lru_cache(maxsize=4)
def _calcular(version: str, simulaciones: int) -> dict[str, Any]:
    scores = predict.scorear()
    mes = predict.proyeccion_recaudo(scores)
    tasa_atraso = round(float(scores["prob_mora"].mean()) * 100, 1)
    anio = proy.proyectar_meses(simulaciones=simulaciones)
    retiro = predict.riesgo_retiro_colegio("MEDIO")
    escenarios = {}
    for nombre, e in ESCENARIOS.items():
        r = proy.simular_politica(e["cobertura"], e["canal"], e["descuento"], simulaciones=simulaciones)
        escenarios[nombre] = {
            "politica": r["politica"],
            "usd_recuperados": r["usd_recuperados"],
            "costo_usd": r["costo_usd"],
            "beneficio_neto_usd": r["beneficio_neto_usd"],
            "conviene": Decimal(r["beneficio_neto_usd"]) > 0,
        }
    planes = politica_planes.simular_planes(0.20, detalle=0)
    escenarios["planes_top20"] = {
        "politica": {
            "cobertura": ["20 % con más riesgo"],
            "canal": "plan_de_pagos",
            "descuento": 0.0,
            "efecto": planes["supuestos"]["efecto_preventivo"],
            "costo_contacto": 0.0,
            "aceptacion": planes["supuestos"]["aceptacion"],
            "familias_ofrecidas": planes["familias_ofrecidas"],
        },
        "usd_recuperados": planes["usd_recuperados"],
        "costo_usd": planes["costo_usd"],
        "beneficio_neto_usd": planes["beneficio_neto_usd"],
        "conviene": planes["conviene"],
    }
    mejor = max(escenarios, key=lambda k: Decimal(escenarios[k]["beneficio_neto_usd"]))
    top = predict.scorear(capacidad=10)
    top = top[top["contactar"]].sort_values("prioridad")
    semana = [
        {
            "prioridad": int(float(str(r.prioridad))),
            "representante_codigo": r.representante_codigo,
            "nivel": r.nivel,
            "accion_sugerida": r.accion_sugerida,
            "por_que": r.explicacion,
            "revision_humana": bool(r.revision_humana),
        }
        for r in top.itertuples()
    ]
    metricas = json.loads((train.MODELS_DIR / "metricas.json").read_text())
    equidad_path = train.MODELS_DIR / "equidad.json"
    equidad = json.loads(equidad_path.read_text()) if equidad_path.exists() else {}
    return {
        "mes_objetivo": mes["mes_objetivo"],
        "a_como_estamos": {
            "facturacion_mes_usd": mes["facturacion_usd"],
            "recaudo_a_tiempo_esperado_usd": mes["recaudo_a_tiempo_esperado_usd"],
            "pct_recaudo_a_tiempo": mes["pct_recaudo_a_tiempo"],
            "pct_cobrado_en_el_mes": mes["pct_cobrado_en_el_mes"],
            "familias_por_semaforo": mes["por_semaforo"],
            "riesgo_atraso_medio_pct": tasa_atraso,
            "benchmark_ecuador": BENCHMARK_ECUADOR,
            "conciliacion_automatica_pct": None,  # lo completa el backend
        },
        "b_cierre_del_anio": {"meses": anio["meses"], "total": anio["total"], "supuestos": anio["supuestos"]},
        "c_riesgo_de_retiro": {
            "familias": retiro["familias"],
            "estudiantes": retiro["estudiantes"],
            "usd_en_juego": retiro["usd_en_juego"],
            "top": retiro["detalle"][:10],
            "nota": retiro["nota"],
        },
        "d_que_hago": {
            "escenarios": escenarios,
            "recomendado": mejor,
            "nota": "Escenarios precalculados; el simulador interactivo está en /simular-politica.",
        },
        "e_esta_semana": {"contactar": semana},
        "f_confianza": {
            "modelo_version": predict.params()["version"],
            "recall_top20": metricas["modelo"]["recall_top20"],
            "auc": metricas["modelo"]["auc"],
            "auc_ic95": metricas["modelo"]["auc_ic95"],
            "calibracion_no_pago": metricas.get("no_pago", {}).get("calibracion"),
            "alertas_equidad": equidad.get("alertas", []),
            "limites": [
                "Las decisiones sobre una familia siempre las toma una persona (LOPDP art. 20).",
                "Nunca se restringen clases, notas ni documentos por deuda (Reglamento LOEI).",
                "El riesgo de retiro es un indicador heurístico sin validar.",
            ],
        },
    }


def panel_rector(simulaciones: int = 60) -> dict[str, Any]:
    """Panel completo; se cachea por versión del modelo (se recalcula al reentrenar)."""
    return _calcular(predict.params()["version"], simulaciones)


def limpiar_cache() -> None:
    _calcular.cache_clear()
