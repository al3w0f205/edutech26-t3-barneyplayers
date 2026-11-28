"""EduMatch · Experimentos con el simulador de colegios (supuestos en simulador.py).

1. Curva de aprendizaje: AUC del modelo según nº de familias y meses de historial, frente al
   techo (AUC usando la probabilidad VERDADERA del simulador: ningún modelo puede superarlo).
2. Robustez de la elección de modelo: actual vs solo Beta-Binomial vs Gradient Boosting.
3. Regla PAGO_AL_LIMITE: ¿ayuda si existiera señal previa a un shock?
4. A/B del piloto: ¿con cuántos colegios y meses se detecta el efecto de los contactos?

Uso (desde la raíz del repo):  python -m src.scoring.experimentos [curva|modelos|senal|ab|todo]
Resultados en src/scoring/models/experimentos.json
"""

import json
import sys
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from . import simulador as sim
from . import train
from .features import FEATURES, dataset_entrenamiento, familia_mes, preparar

SEMILLAS = (11, 22, 33, 44, 55)


def _evaluar_colegio(c: sim.Colegio, n_test: int = 2, modelos: tuple[str, ...] = ("actual",)) -> dict[str, Any]:
    """Walk-forward en los últimos `n_test` meses: AUC por modelo y techo."""
    fm = familia_mes(preparar(c.pensiones, c.estudiantes))
    ds = dataset_entrenamiento(fm)
    meses = sorted(ds.mes_objetivo.unique())[-n_test:]
    real = c.prob_real.set_index(["representante_codigo", "mes"])["prob_real"]
    ys: list[Any] = []
    preds: dict[str, list[Any]] = {m: [] for m in (*modelos, "techo")}
    for t in meses:
        tr, te = ds[ds.mes_objetivo < t], ds[ds.mes_objetivo == t]
        if tr.y.nunique() < 2:
            continue
        ys += list(te.y)
        preds["techo"] += list(real.reindex(list(zip(te.representante_codigo, [t] * len(te), strict=True))))
        for m in modelos:
            if m == "actual":
                p = train.nuevo_modelo().fit(tr[FEATURES], tr.y).predict_proba(te[FEATURES])[:, 1]
            elif m == "solo_bayes":
                p = te.score_bayes.to_numpy()
            elif m == "gbm":
                g = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150)
                p = g.fit(tr[FEATURES], tr.y).predict_proba(te[FEATURES])[:, 1]
            preds[m] += list(p)
    y = np.asarray(ys)
    return {m: round(float(roc_auc_score(y, np.asarray(v))), 3) for m, v in preds.items()}


def curva_aprendizaje() -> list[dict[str, Any]]:
    out = []
    for n_meses in (5, 10):
        for n in (100, 204, 500, 1000, 2000):
            r = [_evaluar_colegio(sim.simular(n, n_meses, s)) for s in SEMILLAS]
            out.append(
                {
                    "familias": n,
                    "meses": n_meses,
                    "auc_modelo": round(float(np.mean([x["actual"] for x in r])), 3),
                    "auc_modelo_sd": round(float(np.std([x["actual"] for x in r])), 3),
                    "auc_techo": round(float(np.mean([x["techo"] for x in r])), 3),
                }
            )
            print(out[-1], flush=True)
    return out


def robustez_modelos() -> list[dict[str, Any]]:
    out = []
    for n, meses in ((204, 5), (1000, 10)):
        r = [_evaluar_colegio(sim.simular(n, meses, s), modelos=("actual", "solo_bayes", "gbm")) for s in SEMILLAS]
        fila: dict[str, Any] = {"familias": n, "meses": meses}
        fila.update({k: round(float(np.mean([x[k] for x in r])), 3) for k in r[0]})
        out.append(fila)
        print(fila, flush=True)
    return out


def senal_previa() -> dict[str, Any]:
    """Con señal previa al shock, ¿la regla PAGO_AL_LIMITE encuentra primerizos?"""
    from . import predict, riesgo

    res = {}
    for senal in (False, True):
        hits = marcadas = primerizos = 0
        for s in SEMILLAS:
            c = sim.simular(1000, 6, s, senal_previa=senal)
            fm = familia_mes(preparar(c.pensiones, c.estudiantes))
            t = sorted(fm.mes.unique())[-1]
            hs = predict.historiales(fm, t)
            y = fm[fm.mes == t].set_index("representante_codigo").malo
            for rep, h in hs.items():
                limpio = not any(m.malo for m in h)
                if not limpio:
                    continue
                primerizos += int(y.get(rep, 0))
                if riesgo._pago_al_limite(sorted(h, key=lambda m: m.mes)):
                    marcadas += 1
                    hits += int(y.get(rep, 0))
        res["con_senal" if senal else "sin_senal"] = {
            "familias_marcadas_por_regla": marcadas,
            "de_ellas_morosas": hits,
            "precision": round(hits / marcadas, 3) if marcadas else None,
            "primerizos_capturados_pct": round(hits / primerizos, 3) if primerizos else None,
        }
        print(senal, res, flush=True)
    return res


def ab_piloto(efecto: float = 0.09) -> list[dict[str, Any]]:
    """Potencia empírica del A/B: grupo control 20 % sin contacto; se contacta a amarillo/rojo."""
    from . import riesgo

    def contactar(mes: str, reps: list[str], hist: list[dict[str, Any]]) -> set[str]:
        return {r for r in reps if not riesgo.en_grupo_control(r)}  # simplificación: contacto a todos

    out = []
    for colegios, n_fam, meses in ((1, 204, 10), (1, 1000, 10), (5, 1000, 10), (10, 1000, 10)):
        detecciones = 0
        efectos = []
        for s in range(20):
            datos = []
            for k in range(colegios):
                c = sim.simular(n_fam, meses, 1000 * s + k, contactar=contactar, efecto_contacto=efecto)
                fm = familia_mes(preparar(c.pensiones, c.estudiantes))
                fm["control"] = fm.representante_codigo.map(riesgo.en_grupo_control)
                datos.append(fm)
            d = pd.concat(datos)
            # se compara solo entre familias con historial malo previo (las que serían amarillo/rojo)
            d = d.sort_values("mes")
            d["malo_previo"] = d.groupby("representante_codigo").malo.transform(lambda x: x.shift().cummax())
            d = d[d.malo_previo == 1]
            pc, pt = d[d.control].malo.mean(), d[~d.control].malo.mean()
            nc, nt = int(d.control.sum()), int((~d.control).sum())
            pp = (pc * nc + pt * nt) / (nc + nt)
            se = (pp * (1 - pp) * (1 / nc + 1 / nt)) ** 0.5
            z = (pc - pt) / se if se else 0
            detecciones += int(z > NormalDist().inv_cdf(0.975))
            efectos.append((pc - pt) / pc if pc else 0)
        fila = {
            "colegios": colegios,
            "familias_por_colegio": n_fam,
            "meses": meses,
            "efecto_real": efecto,
            "potencia_empirica": round(detecciones / 20, 2),
            "efecto_estimado_medio": round(float(np.mean(efectos)), 3),
        }
        out.append(fila)
        print(fila, flush=True)
    return out


if __name__ == "__main__":
    que = sys.argv[1] if len(sys.argv) > 1 else "todo"
    ruta = train.MODELS_DIR / "experimentos.json"
    res = json.loads(ruta.read_text()) if ruta.exists() else {}
    if que in ("curva", "todo"):
        res["curva_aprendizaje"] = curva_aprendizaje()
    if que in ("modelos", "todo"):
        res["robustez_modelos"] = robustez_modelos()
    if que in ("senal", "todo"):
        res["senal_previa"] = senal_previa()
    if que in ("ab", "todo"):
        res["ab_piloto"] = ab_piloto()
    res["nota"] = "Simulación con supuestos explícitos (simulador.py); no es evidencia empírica."
    ruta.write_text(json.dumps(res, indent=2, ensure_ascii=False))
