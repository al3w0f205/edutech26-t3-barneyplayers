"""Deriva los datos del modo demostración a partir de los archivos de data/.

No inventa montos: todo sale de los CSV sintéticos del repositorio. Los tres
casos en revisión son los del catálogo de docs/matriz_pruebas.md.

Uso (desde src/frontend): python3 scripts/generar_datos_demo.py
"""

import csv
import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
DATOS = RAIZ / "data"
SALIDA = Path(__file__).resolve().parents[1] / "src" / "data" / "demo.json"
MES = "2026-01"  # último mes con pagos en el dataset
DIA_LIMITE = 10
CENTAVO = Decimal("0.01")


def filas(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def usd(valor: Decimal) -> str:
    return str(valor.quantize(CENTAVO, rounding=ROUND_HALF_UP))


def suma(valores) -> Decimal:
    return sum(valores, Decimal("0"))


estudiantes = filas(DATOS / "dataset-ficticio-colegio" / "estudiantes.csv")
pensiones = filas(DATOS / "dataset-ficticio-colegio" / "pensiones.csv")
familia_de = {e["codigo"]: e["representante_codigo"] for e in estudiantes}
movimientos = filas(DATOS / "extracto_bancario_dia1.csv") + filas(
    DATOS / "extracto_bancario_dia2.csv"
)
por_referencia = {m["referencia"]: m for m in movimientos}

meses = []
for mes in sorted({p["mes"] for p in pensiones if p["mes"] <= MES}):
    del_mes = [p for p in pensiones if p["mes"] == mes]
    pagadas = [p for p in del_mes if p["estado"] == "pagado"]
    a_tiempo = [p for p in pagadas if int(p["fecha_pago"][-2:]) <= DIA_LIMITE]
    meses.append(
        {
            "month": mes,
            "billed": usd(suma(Decimal(p["valor"]) for p in del_mes)),
            "collected": usd(suma(Decimal(p["valor"]) for p in pagadas)),
            "onTime": usd(suma(Decimal(p["valor"]) for p in a_tiempo)),
        }
    )

del_mes = [p for p in pensiones if p["mes"] == MES]
vencidas = [p for p in del_mes if p["estado"] == "vencido"]

por_familia: dict[str, list[dict[str, str]]] = defaultdict(list)
for p in pensiones:
    if p["estado"] == "vencido":
        por_familia[familia_de[p["codigo_estudiante"]]].append(p)
familias = sorted(
    (
        {
            "familyCode": codigo,
            "students": sorted({p["codigo_estudiante"] for p in lista}),
            "overdueCount": len(lista),
            "overdue": usd(suma(Decimal(p["valor"]) for p in lista)),
        }
        for codigo, lista in por_familia.items()
    ),
    key=lambda f: (-Decimal(f["overdue"]), f["familyCode"]),
)[:4]


def caso(identificador: str, referencia: str, estudiantes_caso: list[str], motivo: str):
    movimiento = por_referencia[referencia]
    cargos = [
        {
            "id": f"{p['codigo_estudiante']}:{p['mes']}",
            "studentCode": p["codigo_estudiante"],
            "period": p["mes"],
            "balance": usd(Decimal(p["valor"])),
        }
        for p in pensiones
        if p["codigo_estudiante"] in estudiantes_caso
        and p["estado"] != "pagado"
        and p["mes"] <= "2026-02"
    ]
    campos = {
        "bank": movimiento["banco"],
        "reference": referencia,
        "date": movimiento["fecha"],
        "amount": usd(Decimal(movimiento["monto"])),
        "sender": movimiento["ordenante"],
    }
    return {
        "id": identificador,
        "familyCode": familia_de[estudiantes_caso[0]],
        "studentCodes": estudiantes_caso,
        "state": "NEEDS_REVIEW",
        "reasons": [motivo],
        "extraction": campos,
        "candidates": [{"id": referencia, **campos}],
        "charges": cargos,
        "history": [],
    }


demo = {
    "month": MES,
    "billed": meses[-1]["billed"],
    "collected": meses[-1]["collected"],
    "overdue": usd(suma(Decimal(p["valor"]) for p in vencidas)),
    "overdueCount": len(vencidas),
    "movementCount": len(movimientos),
    "movementTotal": usd(suma(Decimal(m["monto"]) for m in movimientos)),
    "months": meses,
    "families": familias,
    "cases": [
        caso("caso-abono-parcial", "TRX-20260200", ["EST-024"], "MULTI_STUDENT_OR_PARTIAL"),
        caso("caso-duplicado", "TRX-20260190", ["EST-015"], "DUPLICATE_RECEIPT"),
        caso("caso-hermanos", "TRX-20260195", ["EST-006", "EST-007"], "MULTI_STUDENT_OR_PARTIAL"),
    ],
}

SALIDA.write_text(json.dumps(demo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Escrito {SALIDA.relative_to(RAIZ)}")
