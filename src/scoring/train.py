"""EduMatch · Scoring de mora — entrenamiento y validación temporal.

Dos modelos, ambos Beta-Binomial + regresión logística sin class_weight (calibrados):
- atraso:  P(la familia paga tarde o no paga el próximo mes)   -> semáforo y priorización
- no_pago: P(la familia deja la pensión vencida el próximo mes) -> proyección de caja

Uso (desde la raíz del repo):  python -m src.scoring.train
"""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import FEATURES, FEATURES_NO_PAGO, K_PRIOR, cargar_csv, dataset_entrenamiento, familia_mes, preparar
from .riesgo import REGLAS_POR_DEFECTO

MODELS_DIR = Path(__file__).resolve().parent / "models"
TOP_PCT = 0.20  # colecturía contacta al 20 % de familias con mayor riesgo
UMBRAL_AMARILLO = 0.20  # semáforo sobre la probabilidad calibrada
UMBRAL_ROJO = 0.40


def nuevo_modelo() -> Any:
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))


def recall_precision_top(y: NDArray[Any], p: NDArray[Any], pct: float = TOP_PCT) -> tuple[float, float]:
    k = max(1, int(round(len(y) * pct)))
    top = np.argsort(-p)[:k]
    return float(y[top].sum() / max(y.sum(), 1)), float(y[top].mean())


def metricas(ys: NDArray[Any], ps: NDArray[Any], grupos: NDArray[Any]) -> dict[str, Any]:
    rng = np.random.RandomState(0)
    boots = [roc_auc_score(ys[i], ps[i]) for i in (rng.randint(0, len(ys), len(ys)) for _ in range(1000))]
    # recall@top-k se calcula mes a mes (así opera colecturía) y se promedia
    rec, prec = zip(*(recall_precision_top(ys[grupos == g], ps[grupos == g]) for g in np.unique(grupos)), strict=True)
    return {
        "auc": round(roc_auc_score(ys, ps), 3),
        "auc_ic95": [round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3)],
        "pr_auc": round(average_precision_score(ys, ps), 3),
        "brier": round(brier_score_loss(ys, ps), 3),
        f"recall_top{int(TOP_PCT * 100)}": round(float(np.mean(rec)), 3),
        f"precision_top{int(TOP_PCT * 100)}": round(float(np.mean(prec)), 3),
    }


def curva_calibracion(y: NDArray[Any], p: NDArray[Any], bins: int = 5) -> list[dict[str, Any]]:
    """Por quintiles de riesgo: probabilidad media predicha vs tasa real (reliability)."""
    orden = np.argsort(p)
    out = []
    for parte in np.array_split(orden, bins):
        if len(parte):
            out.append(
                {
                    "n": int(len(parte)),
                    "predicho": round(float(p[parte].mean()), 3),
                    "real": round(float(y[parte].mean()), 3),
                }
            )
    return out


def validacion_temporal(
    ds: pd.DataFrame,
    meses_test: list[str],
    features: list[str] = FEATURES,
    target: str = "y",
    score_col: str = "score_bayes",
) -> dict[str, Any]:
    """Walk-forward: entrena con meses < t y evalúa en t."""
    ys_l: list[Any] = []
    pm_l: list[Any] = []
    pb_l: list[Any] = []
    gr_l: list[str] = []
    for t in meses_test:
        tr, te = ds[ds.mes_objetivo < t], ds[ds.mes_objetivo == t]
        m = nuevo_modelo().fit(tr[features], tr[target])
        ys_l += list(te[target])
        gr_l += [t] * len(te)
        pm_l += list(m.predict_proba(te[features])[:, 1])
        pb_l += list(te[score_col])
    ys, pm, pb, gr = np.array(ys_l), np.array(pm_l), np.array(pb_l), np.array(gr_l)
    return {
        "modelo": metricas(ys, pm, gr),
        "solo_bayes": metricas(ys, pb, gr),
        "azar": {"pr_auc": round(float(ys.mean()), 3), f"recall_top{int(TOP_PCT * 100)}": TOP_PCT},
        "calibracion": {"prob_media": round(float(pm.mean()), 3), "tasa_real": round(float(ys.mean()), 3)},
        "curva_calibracion": curva_calibracion(ys, pm),
        "n_test": int(len(ys)),
        "meses_test": list(meses_test),
    }


def entrenar(pensiones: pd.DataFrame | None = None, estudiantes: pd.DataFrame | None = None) -> dict[str, Any]:
    if pensiones is None or estudiantes is None:
        pensiones, estudiantes = cargar_csv()
    ds = dataset_entrenamiento(familia_mes(preparar(pensiones, estudiantes)))
    meses = [str(m) for m in sorted(ds.mes_objetivo.unique())]
    reporte = validacion_temporal(ds, meses[1:])
    reporte["no_pago"] = validacion_temporal(ds, meses[1:], FEATURES_NO_PAGO, "y_v", "score_bayes_v")
    modelo = nuevo_modelo().fit(ds[FEATURES], ds.y)
    modelo_v = nuevo_modelo().fit(ds[FEATURES_NO_PAGO], ds.y_v)
    reporte["coeficientes"] = {k: round(float(v), 3) for k, v in zip(FEATURES, modelo[-1].coef_[0], strict=True)}
    MODELS_DIR.mkdir(exist_ok=True)
    params = exportar_params(modelo, ds, reporte)
    params["no_pago"] = {
        **_logit(modelo_v, ds, FEATURES_NO_PAGO),
        "tasa_base": round(float(ds.y_v.mean()), 6),
        "metricas": reporte["no_pago"]["modelo"],
    }
    (MODELS_DIR / "modelo_mora.json").write_text(json.dumps(params, indent=2, ensure_ascii=False))
    (MODELS_DIR / "metricas.json").write_text(json.dumps(reporte, indent=2, ensure_ascii=False))
    return reporte


def _logit(modelo: Any, ds: pd.DataFrame, features: list[str]) -> dict[str, Any]:
    """Coeficientes de una regresión logística estandarizada, listos para `riesgo.probabilidad`."""
    if ds[features].isna().any().any():
        raise ValueError("Hay nulos en las features; el scorer puro no imputa")
    sc, lr = modelo[1], modelo[-1]  # sin nulos, el imputer (paso 0) es identidad
    return {
        "features": list(features),
        "mean": [round(float(v), 6) for v in sc.mean_],
        "scale": [round(float(v), 6) for v in sc.scale_],
        "coef": [round(float(v), 6) for v in lr.coef_[0]],
        "intercept": round(float(lr.intercept_[0]), 6),
    }


def exportar_params(modelo: Any, ds: pd.DataFrame, reporte: dict[str, Any]) -> dict[str, Any]:
    """Parámetros portables (JSON) que consume `riesgo.py`, sin sklearn ni pickle."""
    return {
        "version": f"mora-{ds.mes_objetivo.max()}-v2",
        **_logit(modelo, ds, FEATURES),
        "k_prior": K_PRIOR,
        "tasa_base": round(float(ds.y.mean()), 6),
        "umbrales": {"amarillo": UMBRAL_AMARILLO, "rojo": UMBRAL_ROJO},
        "reglas": dict(REGLAS_POR_DEFECTO),
        "entrenado_hasta": ds.mes_objetivo.max(),
        "metricas": reporte["modelo"],
    }


def recalibrar(
    params: dict[str, Any], filas: list[dict[str, Any]], tasa_objetivo: float, clave: str | None = None
) -> dict[str, Any]:
    """Ajusta el intercepto para que el riesgo medio de `filas` sea `tasa_objetivo`.

    Para llevar el modelo a un colegio real cuya tasa de atraso conocida difiere de la del
    entrenamiento (p.ej. ~10 % de familias pagan tarde en Ecuador según el estudio regional de 2025,
    vs 16 % en el dataset). Conserva el orden de las familias (AUC) y corrige la calibración.
    `clave=None` recalibra el modelo de atraso; `clave="no_pago"` el de no pago.
    """
    from .riesgo import probabilidad

    if not 0 < tasa_objetivo < 1 or not filas:
        raise ValueError("TASA_O_FILAS_INVALIDAS")
    sub = params if clave is None else params[clave]
    lo, hi = -10.0, 10.0
    for _ in range(60):  # bisección sobre el desplazamiento del intercepto
        mid = (lo + hi) / 2
        prueba = {**sub, "intercept": sub["intercept"] + mid}
        media = sum(probabilidad(x, prueba) for x in filas) / len(filas)
        lo, hi = (mid, hi) if media < tasa_objetivo else (lo, mid)
    nuevo = {**sub, "intercept": round(sub["intercept"] + (lo + hi) / 2, 6), "calibrado_a": tasa_objetivo}
    return nuevo if clave is None else {**params, clave: nuevo}


if __name__ == "__main__":
    print(json.dumps(entrenar(), indent=2, ensure_ascii=False))
