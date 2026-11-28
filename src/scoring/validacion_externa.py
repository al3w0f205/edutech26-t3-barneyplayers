"""EduMatch · Validación externa del scoring con un dataset sintético grande.

Pregunta que responde: un modelo entrenado SOLO con un dataset sintético externo (100k
estudiantes, foto al 31-ene-2026, columnas tipo "behavioral scoring") ¿predice bien los
meses reales del dataset oficial del colegio, que nunca vio? Si sí, el enfoque generaliza y
no está sobreajustado a 204 familias.

Solo usa features que un colegio puede calcular con su propio historial de pagos. Se excluyen:
- liquidez bancaria (saldo/transacciones de la cuenta del representante): el colegio no la tiene;
- variables sociodemográficas (estado civil, educación, ingresos): no se usan para decidir.

Uso (desde la raíz del repo; el CSV no se versiona por tamaño):
  python -m src.scoring.validacion_externa ../datos_mora_v6.csv
"""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import train
from .features import DIA_LIMITE, FEATURES, cargar_csv, dataset_entrenamiento, familia_mes, preparar

F_EXT = [
    "porcentaje_pagos_tarde",
    "ultimo_pago_tarde",
    "max_dias_atraso",
    "promedio_dias_atraso",
    "dias_atraso_actual",
    "numero_cuotas_atrasadas",
    "monto_credito",
]
MESES_TEST = ["2025-12", "2026-01"]


def features_estudiante(p: pd.DataFrame, e: pd.DataFrame, mes_objetivo: str) -> pd.DataFrame:
    """Calcula en el dataset oficial las mismas columnas del CSV externo, al cierre del mes anterior."""
    corte = pd.Period(mes_objetivo, "M").start_time - pd.Timedelta(days=1)
    h = p[(p["mes"] < mes_objetivo) & (p["estado"] != "por_vencer")].copy()
    fp = pd.to_datetime(h["fecha_pago"])
    vence = pd.to_datetime(h["mes"] + f"-{DIA_LIMITE:02d}")
    pagado = fp.notna() & (fp <= corte)
    h["tarde"] = ((fp.dt.day > DIA_LIMITE) & pagado) | ~pagado
    h["dias"] = np.where(pagado, (fp - vence).dt.days.clip(lower=0), (corte - vence).dt.days)
    h["abierta"] = ~pagado
    g = h.sort_values("mes").groupby("codigo_estudiante")
    f = pd.DataFrame(
        {
            "porcentaje_pagos_tarde": g["tarde"].mean(),
            "ultimo_pago_tarde": g["tarde"].last().astype(int),
            "max_dias_atraso": g["dias"].max(),
            "promedio_dias_atraso": g["dias"].mean(),
            "numero_cuotas_atrasadas": g["abierta"].sum(),
            "monto_credito": g["valor"].last() * 10,
        }
    )
    f["dias_atraso_actual"] = h[h["abierta"]].groupby("codigo_estudiante")["dias"].max().reindex(f.index).fillna(0)
    f["representante_codigo"] = e.set_index("codigo")["representante_codigo"].reindex(f.index)
    return f


def _metricas(y: np.ndarray, p: np.ndarray) -> dict[str, Any]:
    rng = np.random.RandomState(0)
    boots = [roc_auc_score(y[i], p[i]) for i in (rng.randint(0, len(y), len(y)) for _ in range(1000))]
    return {
        "auc": round(float(roc_auc_score(y, p)), 3),
        "auc_ic95": [round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3)],
        "pr_auc": round(float(average_precision_score(y, p)), 3),
        "brier": round(float(brier_score_loss(y, p)), 3),
        "prob_media": round(float(p.mean()), 3),
        "tasa_real": round(float(y.mean()), 3),
    }


def validar(ruta_csv: Path) -> dict[str, Any]:
    ext = pd.read_csv(ruta_csv)
    faltan = set(F_EXT + ["mora_futura", "split"]) - set(ext.columns)
    if faltan:
        raise ValueError(f"Faltan columnas en el CSV externo: {sorted(faltan)}")
    modelo = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000))
    tr, te = ext[ext["split"] == "train"], ext[ext["split"] == "test"]
    modelo.fit(tr[F_EXT], tr["mora_futura"])
    interno = _metricas(te["mora_futura"].to_numpy(), modelo.predict_proba(te[F_EXT])[:, 1])

    p, e = cargar_csv()
    p = p.merge(e[["codigo", "representante_codigo"]], left_on="codigo_estudiante", right_on="codigo")
    ds = dataset_entrenamiento(familia_mes(preparar(*cargar_csv())))
    ys, p_ext, p_act = [], [], []
    for t in MESES_TEST:
        fe = features_estudiante(p, e, t)
        fe["p"] = modelo.predict_proba(fe[F_EXT])[:, 1]
        # riesgo familiar = P(al menos un hijo con atraso), asumiendo independencia entre hermanos
        fam = fe.groupby("representante_codigo")["p"].apply(lambda s: 1 - np.prod(1 - s))
        tr_o, te_o = ds[ds.mes_objetivo < t], ds[ds.mes_objetivo == t]
        actual = train.nuevo_modelo().fit(tr_o[FEATURES], tr_o.y).predict_proba(te_o[FEATURES])[:, 1]
        ys += list(te_o.y)
        p_act += list(actual)
        p_ext += list(fam.reindex(te_o.representante_codigo).to_numpy())
    y, pa, pe = map(np.asarray, (ys, p_act, p_ext))
    return {
        "csv": {"filas": int(len(ext)), "train": int(len(tr)), "test": int(len(te))},
        "auc_en_su_propio_test": interno,
        "transferencia_al_colegio": {
            "modelo_actual_entrenado_en_colegio": _metricas(y, pa),
            "modelo_entrenado_solo_con_csv": _metricas(y, pe),
            "mezcla_50_50": _metricas(y, (pa + pe) / 2),
            "meses_test": MESES_TEST,
            "n": int(len(y)),
        },
        "lectura": (
            "El AUC en el propio CSV no es comparable con el del colegio (el generador impone una "
            "persistencia de mora más fuerte). Lo relevante es la transferencia: si el modelo entrenado "
            "solo con el CSV rinde como el actual en el colegio, el enfoque generaliza."
        ),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    rep = validar(ap.parse_args().csv)
    (train.MODELS_DIR / "validacion_externa.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False))
    print(json.dumps(rep, indent=2, ensure_ascii=False))
