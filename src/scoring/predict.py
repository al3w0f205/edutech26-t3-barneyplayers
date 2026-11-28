"""EduMatch · Scoring de mora — score, semáforo y factores explicativos por familia.

Uso (desde la raíz del repo):  python -m src.scoring.predict
"""
import joblib
import pandas as pd

from .features import cargar_csv, familia_mes, features_al_corte, preparar, siguiente_mes
from .train import MODELS_DIR

# Umbrales sobre la probabilidad calibrada de pagar tarde o no pagar el próximo mes
UMBRAL_AMARILLO = 0.20
UMBRAL_ROJO = 0.40

ACCION = {
    "verde": "recordatorio_estandar",
    "amarillo": "recordatorio_previo_vencimiento",
    "rojo": "contacto_colecturia_y_oferta_plan",
}

_cache = {}


def _modelo():
    if "art" not in _cache:
        _cache["art"] = joblib.load(MODELS_DIR / "modelo_mora.joblib")
    return _cache["art"]


def recargar_modelo():
    _cache.clear()


def semaforo(prob: float) -> str:
    if prob >= UMBRAL_ROJO:
        return "rojo"
    if prob >= UMBRAL_AMARILLO:
        return "amarillo"
    return "verde"


def factores(r) -> list[str]:
    f = []
    n = int(r.meses_obs)
    if r.meses_tardios > 0:
        f.append(f"pagó después del día 10 en {int(r.meses_tardios)} de los últimos {n} meses")
    if r.meses_vencidos > 0:
        f.append(f"tiene {int(r.meses_vencidos)} mes(es) con pensión vencida")
    if r.malo_ult:
        f.append("el último mes no pagó a tiempo")
    if r.hijos > 1:
        f.append(f"{int(r.hijos)} hermanos (USD {r.valor_total:.2f}/mes)")
    return f or ["historial de pago puntual"]


def scorear(pensiones=None, estudiantes=None, mes_objetivo: str | None = None) -> pd.DataFrame:
    """Devuelve una fila por familia con score, semáforo, factores y acción sugerida."""
    if pensiones is None:
        pensiones, estudiantes = cargar_csv()
    fm = familia_mes(preparar(pensiones, estudiantes))
    mes_objetivo = mes_objetivo or siguiente_mes(fm["mes"].max())
    art = _modelo()
    f = features_al_corte(fm, mes_objetivo)
    f["prob_mora"] = art["modelo"].predict_proba(f[art["features"]])[:, 1].round(3)
    f["score"] = (f["prob_mora"] * 100).round().astype(int)
    f["semaforo"] = f["prob_mora"].apply(semaforo)
    f["accion_sugerida"] = f["semaforo"].map(ACCION)
    f["factores"] = f.apply(factores, axis=1)
    f["explicacion"] = f["factores"].apply(lambda x: (lambda t: t[0].upper() + t[1:] + ".")("; ".join(x)))
    return f.reset_index().sort_values("prob_mora", ascending=False).reset_index(drop=True)


def proyeccion_recaudo(scores: pd.DataFrame) -> dict:
    """Recaudo esperado a tiempo del mes objetivo (para la dirección)."""
    total = float(scores["valor_total"].sum())
    a_tiempo = float((scores["valor_total"] * (1 - scores["prob_mora"])).sum())
    return {
        "mes_objetivo": scores["mes_objetivo"].iloc[0],
        "familias": int(len(scores)),
        "por_semaforo": scores["semaforo"].value_counts().to_dict(),
        "facturacion_usd": round(total, 2),
        "recaudo_a_tiempo_esperado_usd": round(a_tiempo, 2),
        "usd_con_riesgo_de_atraso": round(total - a_tiempo, 2),
        "pct_recaudo_a_tiempo": round(a_tiempo / total * 100, 1) if total else None,
    }


if __name__ == "__main__":
    s = scorear()
    print(proyeccion_recaudo(s))
    print(s.head(10)[["representante_codigo", "score", "semaforo", "accion_sugerida", "explicacion"]].to_string(index=False))
