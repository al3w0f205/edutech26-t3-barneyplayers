"""EduMatch · Scoring de mora — entrenamiento y validación temporal.

Modelo: score Beta-Binomial (riesgo histórico suavizado) + regresión logística
sin class_weight (probabilidades calibradas, interpretables como % reales).

Uso (desde la raíz del repo):  python -m src.scoring.train
"""

import json
from pathlib import Path

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import FEATURES, K_PRIOR, cargar_csv, dataset_entrenamiento, familia_mes, preparar
from .riesgo import REGLAS_POR_DEFECTO

MODELS_DIR = Path(__file__).resolve().parent / "models"
TOP_PCT = 0.20  # colecturía contacta al 20 % de familias con mayor riesgo
UMBRAL_AMARILLO = 0.20  # semáforo sobre la probabilidad calibrada
UMBRAL_ROJO = 0.40


def nuevo_modelo():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))


def recall_precision_top(y, p, pct=TOP_PCT):
    k = max(1, int(round(len(y) * pct)))
    top = np.argsort(-p)[:k]
    return y[top].sum() / max(y.sum(), 1), y[top].mean()


def metricas(ys, ps, grupos):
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


def validacion_temporal(ds, meses_test):
    """Walk-forward: entrena con meses < t y evalúa en t."""
    ys, pm, pb, gr = [], [], [], []
    for t in meses_test:
        tr, te = ds[ds.mes_objetivo < t], ds[ds.mes_objetivo == t]
        m = nuevo_modelo().fit(tr[FEATURES], tr.y)
        ys += list(te.y)
        gr += [t] * len(te)
        pm += list(m.predict_proba(te[FEATURES])[:, 1])
        pb += list(te.score_bayes)
    ys, pm, pb, gr = map(np.array, (ys, pm, pb, gr))
    return {
        "modelo": metricas(ys, pm, gr),
        "solo_bayes": metricas(ys, pb, gr),
        "azar": {"pr_auc": round(float(ys.mean()), 3), f"recall_top{int(TOP_PCT * 100)}": TOP_PCT},
        "n_test": int(len(ys)),
        "meses_test": list(meses_test),
    }


def entrenar(pensiones=None, estudiantes=None):
    if pensiones is None:
        pensiones, estudiantes = cargar_csv()
    ds = dataset_entrenamiento(familia_mes(preparar(pensiones, estudiantes)))
    meses = sorted(ds.mes_objetivo.unique())
    reporte = validacion_temporal(ds, meses[1:])
    modelo = nuevo_modelo().fit(ds[FEATURES], ds.y)
    reporte["coeficientes"] = {k: round(float(v), 3) for k, v in zip(FEATURES, modelo[-1].coef_[0], strict=True)}
    MODELS_DIR.mkdir(exist_ok=True)
    params = exportar_params(modelo, ds, reporte)
    (MODELS_DIR / "modelo_mora.json").write_text(json.dumps(params, indent=2, ensure_ascii=False))
    (MODELS_DIR / "metricas.json").write_text(json.dumps(reporte, indent=2, ensure_ascii=False))
    return reporte


def exportar_params(modelo, ds, reporte) -> dict:
    """Parámetros portables (JSON) que consume `riesgo.py`, sin sklearn ni pickle."""
    imp, sc, lr = modelo[0], modelo[1], modelo[-1]
    if any(ds[FEATURES].isna().any()):
        raise ValueError("Hay nulos en las features; el scorer puro no imputa")
    del imp  # sin nulos, el imputer es identidad
    return {
        "version": f"mora-{ds.mes_objetivo.max()}-v1",
        "features": FEATURES,
        "mean": [round(float(v), 6) for v in sc.mean_],
        "scale": [round(float(v), 6) for v in sc.scale_],
        "coef": [round(float(v), 6) for v in lr.coef_[0]],
        "intercept": round(float(lr.intercept_[0]), 6),
        "k_prior": K_PRIOR,
        "tasa_base": round(float(ds.y.mean()), 6),
        "umbrales": {"amarillo": UMBRAL_AMARILLO, "rojo": UMBRAL_ROJO},
        "reglas": dict(REGLAS_POR_DEFECTO),
        "entrenado_hasta": ds.mes_objetivo.max(),
        "metricas": reporte["modelo"],
    }


if __name__ == "__main__":
    print(json.dumps(entrenar(), indent=2, ensure_ascii=False))
