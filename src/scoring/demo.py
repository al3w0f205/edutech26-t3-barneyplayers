"""EduMatch · Demo en vivo del scoring: llega un pago y el riesgo se recalcula.

Muestra, para una familia, el score antes y después de conciliar su pensión de febrero:
  1. Riesgo para febrero con el historial hasta enero.
  2. Llega el pago de febrero (a tiempo o tarde, según `--dia`).
  3. Riesgo para marzo recalculado con ese pago, y si dispara `risk.alert`.

Uso (desde la raíz del repo):
  python -m src.scoring.demo                    # REP-131 paga el día 5
  python -m src.scoring.demo REP-097 --dia 25   # paga tarde: el riesgo sigue alto
"""

import argparse

import pandas as pd

from . import predict, riesgo
from .features import cargar_csv


def _fila(s: pd.DataFrame, rep: str) -> pd.Series:
    f = s[s["representante_codigo"] == rep]
    if f.empty:
        raise SystemExit(f"{rep} no existe en el dataset")
    return f.iloc[0]


def _imprimir(titulo: str, r: pd.Series) -> None:
    icono = {"verde": "🟢", "amarillo": "🟡", "rojo": "🔴"}[r["semaforo"]]
    print(f"\n{titulo}")
    probs = f"P atraso {r['prob_mora']:.0%}, P no pago {r['prob_no_pago']:.0%}"
    print(f"  {icono} {r['nivel']}  score {r['score']}  ({probs})")
    print(f"  Por qué: {r['explicacion']}")
    print(f"  Acción sugerida: {r['accion_sugerida']}")
    if r.get("meta_para_bajar"):
        print(f"  Meta: {r['meta_para_bajar']}")


def simular_pago(rep: str, dia: int) -> tuple[pd.Series, pd.Series]:
    pensiones, estudiantes = cargar_csv()
    antes = _fila(predict.scorear(pensiones, estudiantes), rep)
    hijos = estudiantes.loc[estudiantes["representante_codigo"] == rep, "codigo"]
    p = pensiones.copy()
    mask = p["codigo_estudiante"].isin(hijos) & (p["mes"] == "2026-02")
    p.loc[mask, "estado"] = "pagado"
    p.loc[mask, "fecha_pago"] = f"2026-02-{dia:02d}"
    # El resto de familias aún no cierra febrero: se excluye para no inventar sus pagos
    otros = (p["mes"] == "2026-02") & ~mask
    p = p[~otros]
    despues = _fila(predict.scorear(p, estudiantes, mes_objetivo="2026-03"), rep)
    return antes, despues


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("representante", nargs="?", default="REP-131")
    ap.add_argument("--dia", type=int, default=5, help="día de febrero en que llega el pago (1-28)")
    a = ap.parse_args()
    if not 1 <= a.dia <= 28:
        raise SystemExit("--dia debe estar entre 1 y 28")
    rep = a.representante.upper()
    antes, despues = simular_pago(rep, a.dia)
    _imprimir(f"[1] {rep} · riesgo para febrero (historial hasta enero)", antes)
    estado = "a tiempo" if a.dia <= riesgo.DIA_LIMITE else "TARDE"
    print(f"\n[2] 💸 Llega y se concilia el pago de febrero: día {a.dia} ({estado})")
    _imprimir(f"[3] {rep} · riesgo recalculado para marzo", despues)
    alerta = riesgo.debe_alertar(antes["nivel"], despues["nivel"])
    print(f"\n  risk.alert a n8n/backend: {'SÍ (el riesgo subió)' if alerta else 'no'}")


if __name__ == "__main__":
    main()
