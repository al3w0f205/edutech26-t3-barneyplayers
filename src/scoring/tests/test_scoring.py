"""Pruebas del scoring de mora.  Ejecutar desde la raíz:  pytest src/scoring"""

import ast
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.scoring import predict, riesgo, train
from src.scoring.features import FEATURES, cargar_csv, familia_mes, features_al_corte, preparar

AQUI = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def modelo_entrenado():
    train.entrenar()
    predict.recargar_modelo()


def mes(m, vencido=False, tardio=False, valor="185", hijos=1):
    return riesgo.MesFamilia(m, vencido, tardio, Decimal(valor), hijos)


def test_riesgo_es_puro():
    """riesgo.py debe poder ir a app/domain: solo biblioteca estándar."""
    tree = ast.parse((AQUI / "riesgo.py").read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "collections.abc", "math", "dataclasses", "decimal", "typing"}


def test_paridad_scorer_puro_vs_sklearn():
    """El JSON + riesgo.py reproduce exactamente la regresión de sklearn."""
    p, e = cargar_csv()
    fm = familia_mes(preparar(p, e))
    f = features_al_corte(fm, "2026-02")
    modelo = train.nuevo_modelo().fit(*_train_xy())
    params = train.exportar_params(modelo, train.dataset_entrenamiento(fm), {"modelo": {}})
    ref = modelo.predict_proba(f[FEATURES])[:, 1]
    puro = [riesgo.probabilidad(r._asdict(), params) for r in f[FEATURES].itertuples(index=False)]
    np.testing.assert_allclose(puro, ref, atol=1e-5)


def _train_xy():
    p, e = cargar_csv()
    ds = train.dataset_entrenamiento(familia_mes(preparar(p, e)))
    return ds[FEATURES], ds.y


def test_sin_fuga_de_informacion():
    """Cambiar el mes objetivo (futuro) no altera las features calculadas con el pasado."""
    p, e = cargar_csv()
    fm = familia_mes(preparar(p, e))
    a = features_al_corte(fm, "2025-12")
    fm_alterado = fm.copy()
    fm_alterado.loc[fm_alterado.mes >= "2025-12", "malo"] = 1
    b = features_al_corte(fm_alterado, "2025-12")
    pd.testing.assert_frame_equal(a, b)


def test_familia_puntual_es_verde_y_morosa_es_roja():
    params = predict.params()
    puntual = [mes(f"2025-{m:02d}") for m in range(9, 13)]
    morosa = [mes(f"2025-{m:02d}", vencido=True, hijos=2, valor="370") for m in range(9, 13)]
    a, b = riesgo.evaluar(puntual, params), riesgo.evaluar(morosa, params)
    assert a.nivel == riesgo.NIVEL_VERDE and a.factores[0].code == "HISTORIAL_PUNTUAL"
    assert b.nivel == riesgo.NIVEL_ROJO and b.prob_mora > a.prob_mora
    assert {f.code for f in b.factores} >= {"MESES_VENCIDOS", "ULTIMO_MES_ATRASADO", "VARIOS_HERMANOS"}


def test_tendencia_creciente():
    h = [mes("2025-09"), mes("2025-10"), mes("2025-11", tardio=True), mes("2025-12", tardio=True)]
    assert "TENDENCIA_CRECIENTE" in {f.code for f in riesgo.factores(h)}


def test_historial_vacio():
    with pytest.raises(ValueError, match="HISTORIAL_VACIO"):
        riesgo.evaluar([], predict.params())


@pytest.mark.parametrize(
    "antes,despues,alerta",
    [
        (None, "VERDE", False),
        (None, "ROJO", True),
        ("VERDE", "AMARILLO", True),
        ("AMARILLO", "ROJO", True),
        ("ROJO", "ROJO", False),
        ("ROJO", "AMARILLO", False),
    ],
)
def test_debe_alertar_solo_si_sube(antes, despues, alerta):
    assert riesgo.debe_alertar(antes, despues) is alerta


def test_metricas_superan_azar():
    m = train.entrenar()["modelo"]
    assert m["auc"] > 0.65 and m["recall_top20"] > 0.35


def test_api():
    c = TestClient(predict_app())
    assert c.get("/health").json()["ok"]
    rojos = c.get("/scores?semaforo=rojo").json()
    assert rojos and all(r["semaforo"] == "rojo" for r in rojos)
    fam = c.get("/scores/rep-006").json()
    assert fam["representante_codigo"] == "REP-006" and fam["factores"][0]["code"]
    assert c.get("/scores/REP-999").status_code == 404
    assert len(c.get("/riesgo/top?n=5").json()) == 5
    assert c.post("/recalcular", json={"pensiones": []}).status_code == 422
    p, _ = cargar_csv()
    p = p.astype(object).where(p.notna(), None)
    r = c.post("/recalcular", json={"pensiones": p.to_dict(orient="records")})
    assert r.status_code == 200 and r.json()["proyeccion"]["familias"] == 204


def predict_app():
    from src.scoring.api import app

    return app
