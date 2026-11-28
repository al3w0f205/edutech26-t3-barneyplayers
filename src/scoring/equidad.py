"""EduMatch · Auditoría de equidad del scoring de mora.

El modelo NO usa variables sociales sensibles (género, necesidad educativa, beca). Esta
auditoría comprueba que, aun sin usarlas, no termine tratando peor a ningún grupo
(sesgo indirecto). Para cada grupo compara, sobre la validación temporal:

- tasa_real:       % de meses malos reales del grupo
- prob_media:      riesgo medio que el modelo asigna
- pct_marcadas:    % de familias en amarillo/rojo (las que recibirán contacto)
- recall:          % de los morosos del grupo que el modelo detecta
- falsas_alarmas:  % de familias cumplidas del grupo que igual son marcadas

Regla de alerta: si `prob_media / tasa_real` de un grupo se aleja más de 25 % del total,
o su tasa de falsas alarmas supera en más de 10 puntos a la global, se reporta.

Uso (desde la raíz del repo):  python -m src.scoring.equidad
"""

import json
from typing import Any

import pandas as pd

from .features import FEATURES, cargar_csv, dataset_entrenamiento, familia_mes, preparar
from .train import MODELS_DIR, UMBRAL_AMARILLO, nuevo_modelo

MIN_GRUPO = 20  # no se reporta un grupo con menos casos (no sería concluyente)


def atributos_familia(estudiantes: pd.DataFrame) -> pd.DataFrame:
    """Atributos sociales por familia, solo para auditar (nunca entran al modelo)."""
    g = estudiantes.groupby("representante_codigo")
    return pd.DataFrame(
        {
            "genero": g["genero"].agg(lambda s: s.iloc[0] if s.nunique() == 1 else "mixto"),
            "nee": g["necesidad_educativa"].agg(lambda s: "con_NEE" if (s != "ninguna").any() else "sin_NEE"),
            "beca": g["beca_porcentaje"].max().map(lambda b: "sin_beca" if b == 0 else f"beca_{b}"),
        }
    )


def predicciones_validacion() -> pd.DataFrame:
    p, e = cargar_csv()
    ds = dataset_entrenamiento(familia_mes(preparar(p, e)))
    filas = []
    for t in sorted(ds.mes_objetivo.unique())[1:]:
        tr, te = ds[ds.mes_objetivo < t], ds[ds.mes_objetivo == t].copy()
        te["p"] = nuevo_modelo().fit(tr[FEATURES], tr.y).predict_proba(te[FEATURES])[:, 1]
        filas.append(te)
    out: pd.DataFrame = pd.concat(filas).merge(atributos_familia(e), left_on="representante_codigo", right_index=True)
    return out


def _resumen(d: pd.DataFrame) -> dict[str, Any]:
    marcada = d.p >= UMBRAL_AMARILLO
    pos, neg = d.y == 1, d.y == 0
    return {
        "n": int(len(d)),
        "tasa_real": round(float(d.y.mean()), 3),
        "prob_media": round(float(d.p.mean()), 3),
        "pct_marcadas": round(float(marcada.mean()), 3),
        "recall": round(float(marcada[pos].mean()), 3) if pos.any() else None,
        "falsas_alarmas": round(float(marcada[neg].mean()), 3) if neg.any() else None,
    }


def auditar() -> dict[str, Any]:
    d = predicciones_validacion()
    glob = _resumen(d)
    ratio_global = glob["prob_media"] / glob["tasa_real"]
    reporte: dict[str, Any] = {"global": glob, "grupos": {}, "alertas": []}
    for attr in ["genero", "nee", "beca"]:
        reporte["grupos"][attr] = {}
        for valor, sub in d.groupby(attr):
            if len(sub) < MIN_GRUPO:
                continue
            r = _resumen(sub)
            reporte["grupos"][attr][str(valor)] = r
            if r["tasa_real"] > 0:
                desvio = (r["prob_media"] / r["tasa_real"]) / ratio_global - 1
                if abs(desvio) > 0.25:
                    lado = "sobrestima" if desvio > 0 else "subestima"
                    reporte["alertas"].append(f"{attr}={valor}: {lado} el riesgo en {abs(desvio):.0%}")
            if r["falsas_alarmas"] is not None and r["falsas_alarmas"] - glob["falsas_alarmas"] > 0.10:
                reporte["alertas"].append(f"{attr}={valor}: falsas alarmas {r['falsas_alarmas']:.0%}")
        # Regla de los 4/5 (EEOC) sobre la tasa de contacto: ningún grupo debería ser contactado
        # más de 1.25× (o menos de 0.8×) que el grupo menos contactado sin que su mora lo justifique.
        tasas = {k: v["pct_marcadas"] for k, v in reporte["grupos"][attr].items() if v["pct_marcadas"]}
        if tasas:
            ref = min(tasas.values())
            reporte.setdefault("regla_80", {})[attr] = {k: round(ref / v, 2) for k, v in tasas.items()}
    reporte["nota"] = (
        "Atributos usados solo para auditar; el modelo no los recibe. Grupos con menos de "
        f"{MIN_GRUPO} casos no se reportan. Muestras pequeñas: diferencias < 10 puntos no son concluyentes. "
        "regla_80 = tasa de contacto del grupo menos contactado / la del grupo; < 0.8 indica que el grupo "
        "recibe desproporcionadamente más contactos (revisar si su mora real lo justifica)."
    )
    return reporte


if __name__ == "__main__":
    rep = auditar()
    MODELS_DIR.mkdir(exist_ok=True)
    (MODELS_DIR / "equidad.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False))
    print(json.dumps(rep, indent=2, ensure_ascii=False))
