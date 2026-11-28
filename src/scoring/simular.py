"""EduMatch · Simulaciones para correr A MANO (no desde el panel web).

Escenarios con los datos del colegio (`data/dataset-ficticio-colegio/`) o con colegios simulados.
Imprime una tabla comparativa y guarda cada resultado en
`src/scoring/models/simulaciones/<escenario>.json` y `.csv`.

Uso (desde la raíz del repo):
  python -m src.scoring.simular                      # todos los escenarios
  python -m src.scoring.simular planes               # ofrecer planes al 10/20/30 % × aceptación 30/50/70 %
  python -m src.scoring.simular planes --pct 0.25 --aceptacion 0.6
  python -m src.scoring.simular recordatorios        # WhatsApp / SMS / llamada / descuento
  python -m src.scoring.simular combinado            # planes al 20 % + WhatsApp a todos
  python -m src.scoring.simular colegios             # colegios simulados de 100 a 2.000 familias
  python -m src.scoring.simular caja --simulaciones 300   # proyección feb–jun con rango
"""

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import politica_planes
from . import proyeccion as proy
from .train import MODELS_DIR

SALIDA = MODELS_DIR / "simulaciones"

RECORDATORIOS: dict[str, dict[str, Any]] = {
    "whatsapp_amarillo_rojo": {"cobertura": ("AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.0},
    "whatsapp_todos": {"cobertura": ("VERDE", "AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.0},
    "sms_todos": {"cobertura": ("VERDE", "AMARILLO", "ROJO"), "canal": "sms", "descuento": 0.0},
    "llamada_rojos": {"cobertura": ("ROJO",), "canal": "llamada", "descuento": 0.0},
    "llamada_amarillo_rojo": {"cobertura": ("AMARILLO", "ROJO"), "canal": "llamada", "descuento": 0.0},
    "descuento_3pct_amarillo_rojo": {"cobertura": ("AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.03},
    "descuento_5pct_todos": {"cobertura": ("VERDE", "AMARILLO", "ROJO"), "canal": "whatsapp", "descuento": 0.05},
}


def _guardar(nombre: str, filas: list[dict[str, Any]], extra: dict[str, Any] | None = None) -> Path:
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / f"{nombre}.json").write_text(
        json.dumps({"filas": filas, **(extra or {})}, indent=2, ensure_ascii=False, default=str)
    )
    if filas:
        campos = list(filas[0])
        with (SALIDA / f"{nombre}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
            w.writeheader()
            for fila in filas:
                w.writerow({k: _celda(v) for k, v in fila.items()})
    return SALIDA / f"{nombre}.json"


def _celda(v: Any) -> Any:
    """Escapa celdas que Excel interpretaría como fórmula (AGENTS.md regla 16)."""
    if isinstance(v, (list, tuple, dict)):
        v = json.dumps(v, ensure_ascii=False, default=str)
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def _tabla(filas: list[dict[str, Any]], columnas: list[str]) -> None:
    anchos = {c: max(len(c), *(len(str(f.get(c, ""))) for f in filas)) for c in columnas}
    print("  ".join(c.ljust(anchos[c]) for c in columnas))
    print("  ".join("-" * anchos[c] for c in columnas))
    for f in filas:
        print("  ".join(str(f.get(c, "")).ljust(anchos[c]) for c in columnas))


def escenario_planes(pct: float | None, aceptacion: float | None) -> list[dict[str, Any]]:
    if pct is not None or aceptacion is not None:
        r = politica_planes.simular_planes(pct if pct is not None else 0.20, aceptacion or politica_planes.ACEPTACION)
        filas = [
            {
                k: r[k]
                for k in ("pct_ofrecido", "familias_ofrecidas", "usd_recuperados", "costo_usd", "beneficio_neto_usd")
            }
        ]
        filas[0]["aceptacion"] = r["supuestos"]["aceptacion"]
        _guardar("planes", filas, {"detalle": r})
        print(f"\nPlanes de pago · {r['familias_ofrecidas']} familias ofrecidas · tipos {r['planes_por_tipo']}")
        print(f"Deuda vencida en juego USD {r['deuda_vencida_en_juego_usd']} · supuestos {r['supuestos']}")
    else:
        filas = politica_planes.sensibilidad()
        _guardar("planes", filas)
        print("\nPlanes de pago · sensibilidad (% de familias con más riesgo × aceptación)")
    _tabla(
        filas,
        ["pct_ofrecido", "aceptacion", "familias_ofrecidas", "usd_recuperados", "costo_usd", "beneficio_neto_usd"],
    )
    return filas


def escenario_recordatorios(simulaciones: int) -> list[dict[str, Any]]:
    filas = []
    for nombre, e in RECORDATORIOS.items():
        r = proy.simular_politica(e["cobertura"], e["canal"], e["descuento"], simulaciones=simulaciones)
        filas.append(
            {
                "escenario": nombre,
                "usd_recuperados": r["usd_recuperados"],
                "costo_usd": r["costo_usd"],
                "beneficio_neto_usd": r["beneficio_neto_usd"],
                "conviene": Decimal(r["beneficio_neto_usd"]) > 0,
            }
        )
    _guardar("recordatorios", filas)
    print(f"\nRecordatorios y descuentos · feb–jun · {simulaciones} simulaciones Monte Carlo")
    _tabla(filas, ["escenario", "usd_recuperados", "costo_usd", "beneficio_neto_usd", "conviene"])
    return filas


def escenario_combinado(simulaciones: int) -> list[dict[str, Any]]:
    """Planes al 20 % + WhatsApp a todos. Se suman: los planes atacan deuda y meses futuros de
    las familias ofrecidas; el recordatorio, a todo el colegio. Puede haber algo de solapamiento
    en los meses futuros, así que el total es un techo optimista."""
    p = politica_planes.simular_planes(0.20, detalle=0)
    w = proy.simular_politica(("VERDE", "AMARILLO", "ROJO"), "whatsapp", 0.0, simulaciones=simulaciones)
    total = Decimal(p["beneficio_neto_usd"]) + Decimal(w["beneficio_neto_usd"])
    filas = [
        {"componente": "planes_top20", "beneficio_neto_usd": p["beneficio_neto_usd"]},
        {"componente": "whatsapp_todos", "beneficio_neto_usd": w["beneficio_neto_usd"]},
        {"componente": "total (techo optimista)", "beneficio_neto_usd": str(total)},
    ]
    _guardar("combinado", filas)
    print("\nCombinado: planes al 20 % + WhatsApp a todos")
    _tabla(filas, ["componente", "beneficio_neto_usd"])
    return filas


def escenario_colegios() -> list[dict[str, Any]]:
    from . import experimentos
    from . import simulador as sim
    from .features import familia_mes, preparar

    filas = []
    for n in (100, 204, 500, 1000, 2000):
        c = sim.simular(n, 10, semilla=11)
        fm = familia_mes(preparar(c.pensiones, c.estudiantes))
        auc = experimentos._evaluar_colegio(c)
        filas.append(
            {
                "familias": n,
                "meses": 10,
                "tasa_atraso_mensual": round(float(fm["malo"].mean()), 3),
                "tasa_no_pago_mensual": round(float(fm["vencido"].mean()), 3),
                "auc_modelo": auc["actual"],
                "auc_techo": auc["techo"],
            }
        )
    _guardar("colegios", filas)
    print("\nColegios simulados (calibrados con Ecuador; supuestos en simulador.py)")
    _tabla(filas, ["familias", "meses", "tasa_atraso_mensual", "tasa_no_pago_mensual", "auc_modelo", "auc_techo"])
    return filas


def escenario_caja(simulaciones: int) -> list[dict[str, Any]]:
    r = proy.proyectar_meses(simulaciones=simulaciones)
    filas = [
        {
            "mes": m["mes"],
            "facturacion_usd": m["facturacion_usd"],
            "recaudo_a_tiempo_usd": m["recaudo_a_tiempo_usd"],
            "no_cobrado_usd": m["no_cobrado_usd"],
            "no_cobrado_rango90_usd": " – ".join(m["no_cobrado_rango90_usd"]),
            "pct_cobrado": m["pct_cobrado"],
        }
        for m in r["meses"]
    ]
    _guardar("caja", filas, {"total": r["total"], "supuestos": r["supuestos"]})
    print(
        f"\nCaja feb–jun sin acción · {simulaciones} simulaciones · total no cobrado USD {r['total']['no_cobrado_usd']}"
    )
    _tabla(
        filas,
        ["mes", "facturacion_usd", "recaudo_a_tiempo_usd", "no_cobrado_usd", "no_cobrado_rango90_usd", "pct_cobrado"],
    )
    return filas


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "escenario",
        nargs="?",
        default="todo",
        choices=["todo", "planes", "recordatorios", "combinado", "colegios", "caja"],
    )
    ap.add_argument("--pct", type=float, help="planes: fracción de familias con más riesgo (0–1)")
    ap.add_argument("--aceptacion", type=float, help="planes: fracción que acepta el plan (0–1)")
    ap.add_argument("--simulaciones", type=int, default=150, help="Monte Carlo (recordatorios, combinado, caja)")
    a = ap.parse_args(argv)
    if a.escenario in ("todo", "caja"):
        escenario_caja(a.simulaciones)
    if a.escenario in ("todo", "planes"):
        escenario_planes(a.pct, a.aceptacion)
    if a.escenario in ("todo", "recordatorios"):
        escenario_recordatorios(a.simulaciones)
    if a.escenario in ("todo", "combinado"):
        escenario_combinado(a.simulaciones)
    if a.escenario in ("todo", "colegios"):
        escenario_colegios()
    print(f"\nResultados guardados en {SALIDA}/")


if __name__ == "__main__":
    main()
