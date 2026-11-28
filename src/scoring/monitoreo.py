"""EduMatch · Monitoreo mensual del scoring (para cuando el modelo opere con datos reales).

Al cerrar cada mes, el backend compara lo que el modelo predijo para ese mes con lo que
realmente pasó. Si el modelo se degrada (ordena peor o se descalibra), hay que reentrenar
o recalibrar (`train.recalibrar`). Si colecturía contactó a parte de las familias, la mora
observada baja por efecto del contacto: comparar solo contra el grupo de control
(`riesgo.en_grupo_control`) da la medida limpia.

Uso: monitorear(predicciones, resultados) con
  predicciones: {"REP-001": 0.12, ...}   (prob_mora guardada en RISK_ASSESSMENT)
  resultados:   {"REP-001": 0, ...}      (1 = pagó tarde o no pagó ese mes)
"""

from collections.abc import Mapping
from typing import Any

import numpy as np
from sklearn.metrics import roc_auc_score

AUC_MINIMO = 0.65  # por debajo, el modelo ya no ordena bien a las familias
DESVIO_CALIBRACION_MAX = 0.05  # 5 puntos entre riesgo medio predicho y tasa real
MIN_FAMILIAS = 30


def monitorear(predicciones: Mapping[str, float], resultados: Mapping[str, int]) -> dict[str, Any]:
    comunes = sorted(set(predicciones) & set(resultados))
    if len(comunes) < MIN_FAMILIAS:
        return {"estado": "INSUFICIENTE", "n": len(comunes), "alertas": [], "acciones": []}
    p = np.array([predicciones[k] for k in comunes], dtype=float)
    y = np.array([resultados[k] for k in comunes], dtype=int)
    alertas, acciones = [], []
    auc = float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else None
    desvio = float(p.mean() - y.mean())
    if auc is not None and auc < AUC_MINIMO:
        alertas.append(f"AUC {auc:.2f} < {AUC_MINIMO}: el modelo ya no ordena bien")
        acciones.append("REENTRENAR")
    if abs(desvio) > DESVIO_CALIBRACION_MAX:
        lado = "sobrestima" if desvio > 0 else "subestima"
        alertas.append(f"{lado} la mora en {abs(desvio) * 100:.1f} puntos")
        acciones.append("RECALIBRAR")
    return {
        "estado": "DEGRADADO" if alertas else "OK",
        "n": len(comunes),
        "auc": None if auc is None else round(auc, 3),
        "riesgo_medio_predicho": round(float(p.mean()), 3),
        "tasa_real": round(float(y.mean()), 3),
        "alertas": alertas,
        "acciones": acciones,
    }
