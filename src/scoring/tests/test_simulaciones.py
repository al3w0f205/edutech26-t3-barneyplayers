"""Pruebas del simulador de planes y del comando de simulaciones manuales."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from src.scoring import politica_planes, predict, prescripcion, riesgo, simular, train


@pytest.fixture(scope="module", autouse=True)
def _modelo() -> None:
    train.entrenar()
    predict.recargar_modelo()


def test_simular_planes_coherente() -> None:
    r = politica_planes.simular_planes(0.20, 0.5)
    assert r["familias_ofrecidas"] + r["sin_plan_necesario"] == r["familias_candidatas"]
    assert "ESTANDAR" not in r["planes_por_tipo"]  # a quien no necesita plan no se le ofrece
    rec = Decimal(r["de_deuda_vencida_usd"]) + Decimal(r["de_no_pagos_futuros_evitados_usd"])
    assert abs(rec - Decimal(r["usd_recuperados"])) <= Decimal("0.02")
    assert Decimal(r["beneficio_neto_usd"]) == Decimal(r["usd_recuperados"]) - Decimal(r["costo_usd"])
    nada = politica_planes.simular_planes(0.20, 0.0)
    assert Decimal(nada["usd_recuperados"]) == 0  # sin aceptación no se recupera nada
    with pytest.raises(ValueError):
        politica_planes.simular_planes(1.5)


def test_mas_aceptacion_recupera_mas() -> None:
    filas = politica_planes.sensibilidad((0.2,), (0.3, 0.5, 0.7))
    netos = [Decimal(f["usd_recuperados"]) for f in filas]
    assert netos == sorted(netos)


def test_plan_con_deuda_siempre_incluye_cuotas() -> None:
    p = predict.params()

    def m(mm: str, t: bool = False, v: bool = False, dia: int | None = None) -> riesgo.MesFamilia:
        return riesgo.MesFamilia(mm, v, t, Decimal("185"), 1, dia_pago_max=dia)

    # atraso fijo (paga ~día 18) Y una pensión vencida: pago dividido + cuota de la deuda
    h = [m("2025-09", t=True, dia=18), m("2025-10", v=True), m("2025-11", t=True, dia=19), m("2025-12", t=True, dia=17)]
    plan = prescripcion.plan_recomendado(riesgo.evaluar(h, p), h, "2026-01", 5)
    assert plan.tipo == "PAGO_DIVIDIDO" and "ponerse al día" in plan.descripcion
    cuotas = sum((x.monto for x in plan.calendario if "cuota" in x.concepto), Decimal(0))
    assert cuotas == Decimal("185.00")


def test_api_simular_planes() -> None:
    from src.scoring.api import app

    c = TestClient(app)
    r = c.get("/simular-planes?pct=0.1&aceptacion=0.5")
    assert r.status_code == 200 and r.json()["familias_ofrecidas"] > 0
    bad = c.get("/simular-planes?pct=2")
    assert bad.status_code == 422 and bad.json()["code"] == "PARAMETROS_INVALIDOS"
    assert len(c.get("/simular-planes/sensibilidad").json()) == 9


def test_comando_simular_guarda_resultados() -> None:
    simular.main(["planes", "--pct", "0.2", "--aceptacion", "0.5"])
    assert (simular.SALIDA / "planes.json").exists() and (simular.SALIDA / "planes.csv").exists()
    assert simular._celda("=HYPERLINK(1)") == "'=HYPERLINK(1)"  # anti inyección de fórmulas en CSV
