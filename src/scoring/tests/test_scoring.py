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
    assert mods <= {"__future__", "collections.abc", "datetime", "hashlib", "math", "dataclasses", "decimal", "typing"}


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


def test_pago_al_limite_es_factor_y_solo_sube_si_se_activa():
    h = [
        riesgo.MesFamilia("2025-09", False, False, Decimal("185"), 1, dia_pago_max=2),
        riesgo.MesFamilia("2025-10", False, False, Decimal("185"), 1, dia_pago_max=3),
        riesgo.MesFamilia("2025-11", False, False, Decimal("185"), 1, dia_pago_max=9),
    ]
    ev = riesgo.evaluar(h, predict.params())
    assert "PAGO_AL_LIMITE" in {f.code for f in ev.factores}
    assert ev.nivel == riesgo.NIVEL_VERDE and ev.ajuste_regla is None  # apagada por defecto
    activa = {**predict.params(), "reglas": {"pago_al_limite_sube_nivel": True}}
    ev2 = riesgo.evaluar(h, activa)
    assert ev2.nivel == riesgo.NIVEL_AMARILLO and ev2.ajuste_regla == "PAGO_AL_LIMITE"


def test_promesa_incumplida_nunca_queda_verde():
    h = [
        mes("2025-09"),
        mes("2025-10"),
        riesgo.MesFamilia("2025-11", False, False, Decimal("185"), 1, promesa_incumplida=True),
    ]
    ev = riesgo.evaluar(h, predict.params())
    assert ev.nivel != riesgo.NIVEL_VERDE and ev.ajuste_regla == "PROMESA_INCUMPLIDA"


def test_reglas_no_bajan_el_nivel():
    morosa = [mes(f"2025-{m:02d}", vencido=True, hijos=2, valor="370") for m in range(9, 13)]
    ev = riesgo.evaluar(morosa, predict.params())
    assert ev.nivel == riesgo.NIVEL_ROJO and ev.ajuste_regla is None


def test_priorizar_respeta_capacidad_y_orden():
    p = predict.params()
    evs = {
        "REP-A": riesgo.evaluar([mes("2025-09", vencido=True), mes("2025-10", vencido=True)], p),
        "REP-B": riesgo.evaluar([mes("2025-09"), mes("2025-10")], p),
        "REP-C": riesgo.evaluar([mes("2025-09", tardio=True), mes("2025-10")], p),
    }
    orden = riesgo.priorizar(evs, 5)
    assert "REP-B" not in orden  # verde no se prioriza
    assert orden == sorted(orden, key=lambda k: (-riesgo._ORDEN[evs[k].nivel], -evs[k].prob_mora, k))
    assert riesgo.priorizar(evs, 1) == orden[:1]
    with pytest.raises(ValueError):
        riesgo.priorizar(evs, -1)


def test_api_top_por_capacidad_y_equidad():
    from src.scoring import equidad

    rep = equidad.auditar()
    assert rep["global"]["n"] == 408 and {"genero", "nee", "beca"} <= set(rep["grupos"])
    c = TestClient(predict_app())
    top = c.get("/riesgo/top?n=7").json()
    assert [r["prioridad"] for r in top] == list(range(1, 8))
    assert all(r["semaforo"] in ("rojo", "amarillo") for r in top)


def test_no_pago_es_subconjunto_del_atraso_y_esta_calibrado():
    s = predict.scorear()
    assert (s.prob_no_pago <= s.prob_mora).all()
    cal = train.entrenar()["no_pago"]["calibracion"]
    assert abs(cal["prob_media"] - cal["tasa_real"]) < 0.03


def test_confianza_por_historial():
    p = predict.params()
    corto = riesgo.evaluar([mes("2025-09")], p)
    largo = riesgo.evaluar([mes(f"2025-{m:02d}") for m in range(8, 13)], p)
    assert corto.confianza == riesgo.CONFIANZA_BAJA and "HISTORIAL_CORTO" in {f.code for f in corto.factores}
    assert largo.confianza == riesgo.CONFIANZA_ALTA


def test_proyeccion_multimes_y_roi():
    from src.scoring import proyeccion

    pr = proyeccion.proyectar_meses(n_meses=2, simulaciones=50)
    assert [m["mes"] for m in pr["meses"]] == ["2026-02", "2026-03"]
    for m in pr["meses"]:
        lo, hi = map(Decimal, m["no_cobrado_rango90_usd"])
        assert lo <= Decimal(m["no_cobrado_usd"]) <= hi
    r = proyeccion.simular_roi(capacidad=25, efectividad=0.3)
    assert r["familias_contactadas"] == 25 and r["mejora_vs_azar"] > 1
    assert proyeccion.simular_roi(capacidad=25, efectividad=0)["usd_evitados_con_modelo"] == "0.00"
    with pytest.raises(ValueError):
        proyeccion.simular_roi(efectividad=1.5)
    c = TestClient(predict_app())
    assert c.get("/roi?capacidad=10&efectividad=0.5").status_code == 200
    assert c.get("/proyeccion/meses?n_meses=20").status_code == 422


def test_contrafactual_y_meta():
    p = predict.params()
    h = [mes(f"2025-{m:02d}", tardio=True, hijos=2, valor="370") for m in range(9, 13)]
    ev = riesgo.evaluar(h, p)
    esc = riesgo.contrafactual(h, p, max_meses=6)
    assert [e.meses_a_tiempo for e in esc] == [1, 2, 3, 4, 5, 6]
    assert all(a.score >= b.score for a, b in zip(esc, esc[1:], strict=False))  # pagar a tiempo nunca sube
    assert esc[0].score < ev.score
    meta = riesgo.meta_para_bajar(ev, esc)
    assert meta and meta.startswith("Si paga a tiempo este mes")


def test_mora_acumulada_pide_revision_humana():
    h = [mes(f"2025-{m:02d}", vencido=True) for m in range(9, 13)]
    ev = riesgo.evaluar(h, predict.params())
    assert ev.revision_humana and ev.accion_sugerida == riesgo.ACCION_MORA_ACUMULADA
    assert "MORA_ACUMULADA" in {f.code for f in ev.factores}
    assert not riesgo.evaluar([mes("2025-09", vencido=True), mes("2025-10")], predict.params()).revision_humana


def test_grupo_control_estable_y_proporcional():
    reps = [f"REP-{i:03d}" for i in range(1, 2001)]
    ctrl = [riesgo.en_grupo_control(r) for r in reps]
    assert ctrl == [riesgo.en_grupo_control(r) for r in reps]  # determinista
    assert 0.17 < sum(ctrl) / len(ctrl) < 0.23
    assert not any(riesgo.en_grupo_control(r, pct=0) for r in reps[:50])


def test_recalibrar_lleva_a_la_tasa_objetivo():
    fm = familia_mes(preparar(*cargar_csv()))
    filas = features_al_corte(fm, "2026-02")[FEATURES + ["score_bayes_v"]].to_dict("records")
    p2 = train.recalibrar(predict.params(), filas, 0.10)
    media = sum(riesgo.probabilidad(x, p2) for x in filas) / len(filas)
    assert abs(media - 0.10) < 0.001 and p2["calibrado_a"] == 0.10
    with pytest.raises(ValueError):
        train.recalibrar(predict.params(), filas, 1.5)


def test_capacidad_optima_y_sensibilidad_roi():
    from src.scoring import proyeccion

    r = proyeccion.capacidad_optima(efectividad=0.15)
    assert 0 < r["contactos_recomendados"] <= r["candidatas_amarillo_rojo"]
    caro = proyeccion.capacidad_optima(efectividad=0.15, minutos_por_contacto=600, costo_hora_usd=50)
    assert caro["contactos_recomendados"] < r["contactos_recomendados"]
    roi = proyeccion.simular_roi(capacidad=25)
    assert roi["efectividad_supuesta"] == proyeccion.EFECTIVIDAD_CENTRAL
    assert set(roi["sensibilidad_usd_evitados_mes"]) == {"3%", "9%", "15%"}
    assert TestClient(predict_app()).get("/capacidad-optima?efectividad=2").status_code == 422


def test_demo_pago_a_tiempo_baja_el_score():
    from src.scoring import demo

    antes, despues = demo.simular_pago("REP-131", dia=5)
    assert despues["score"] < antes["score"]
    _, tarde = demo.simular_pago("REP-131", dia=25)
    assert tarde["score"] >= despues["score"]


def test_fecha_contacto_dia_habil_antes_del_vencimiento():
    from datetime import date

    assert riesgo.fecha_contacto("2026-02", riesgo.NIVEL_VERDE) is None
    d = riesgo.fecha_contacto("2026-02", riesgo.NIVEL_ROJO)  # 8-feb-2026 es domingo
    assert d == date(2026, 2, 6) and d.weekday() < 5
    assert riesgo.fecha_contacto("2026-04", riesgo.NIVEL_AMARILLO, feriados=[date(2026, 4, 8)]) == date(2026, 4, 7)


def test_plantilla_mensaje_sin_amenazas_ni_estudiante():
    p = predict.params()
    rojo = riesgo.evaluar([mes(f"2025-{m:02d}", vencido=True) for m in range(9, 13)], p)
    txt = riesgo.plantilla_mensaje(rojo, Decimal("185"), "Ana Pérez", "U.E. Ejemplo", "10 de febrero", None)
    assert "Ana Pérez" in txt and "USD 185.00" in txt and "plan de pago" in txt
    for prohibido in ("estudiante", "hijo", "expuls", "retener", "recargo", "demanda"):
        assert prohibido not in txt.lower()


def test_curva_calibracion_y_monitoreo():
    from src.scoring import monitoreo

    curva = train.entrenar()["curva_calibracion"]
    assert len(curva) == 5 and curva[-1]["predicho"] > curva[0]["predicho"]
    reps = [f"REP-{i:03d}" for i in range(100)]
    pred = {r: (0.8 if i < 20 else 0.1) for i, r in enumerate(reps)}
    ok = monitoreo.monitorear(pred, {r: int(i < 20) for i, r in enumerate(reps)})
    assert ok["estado"] == "OK"
    mal = monitoreo.monitorear(pred, {r: int(i % 2) for i, r in enumerate(reps)})
    assert mal["estado"] == "DEGRADADO" and "REENTRENAR" in mal["acciones"]
    assert monitoreo.monitorear({"REP-1": 0.1}, {"REP-1": 0})["estado"] == "INSUFICIENTE"


def test_api_accion_familia():
    c = TestClient(predict_app())
    r = c.get("/scores/REP-067/accion?nombre_contacto=Ana&colegio=UE").json()
    assert r["nivel"] in ("ROJO", "AMARILLO") and r["fecha_contacto"] and "Ana" in r["borrador_mensaje"]
    assert len(r["escenarios_pagando_a_tiempo"]) == 6
    assert c.get("/scores/REP-001/accion").json()["borrador_mensaje"] is None  # verde: sin preventivo
    assert c.get("/scores/REP-999/accion").status_code == 404


def test_capacidad_por_canal_y_feriados_por_defecto():
    from datetime import date

    from src.scoring import proyeccion

    wa = proyeccion.capacidad_optima(canal="whatsapp")
    llamada = proyeccion.capacidad_optima(canal="llamada")
    assert Decimal(wa["costo_por_contacto_usd"]) < Decimal(llamada["costo_por_contacto_usd"])
    with pytest.raises(ValueError):
        proyeccion.capacidad_optima(canal="paloma")
    assert date(2026, 2, 16) in riesgo.FERIADOS_NACIONALES  # Carnaval 2026
    assert all(d.weekday() < 5 for d in (riesgo.fecha_contacto(f"2026-{m:02d}", "ROJO") for m in range(1, 13)))


def test_simulador_formato_y_calibracion():
    from src.scoring import simulador as sim

    c = sim.simular(300, 5, semilla=3)
    assert {"codigo_estudiante", "mes", "valor", "estado", "fecha_pago"} <= set(c.pensiones.columns)
    assert {"codigo", "representante_codigo"} <= set(c.estudiantes.columns)
    fm = familia_mes(preparar(c.pensiones, c.estudiantes))
    assert 0.06 < fm.malo.mean() < 0.16  # ~10 % como Ecuador
    assert fm.vencido.mean() < fm.malo.mean()
    pd.testing.assert_frame_equal(c.pensiones, sim.simular(300, 5, semilla=3).pensiones)  # reproducible


def test_simulador_efecto_contacto_reduce_mora():
    from src.scoring import simulador as sim

    todos = lambda mes, reps, filas: set(reps)  # noqa: E731
    base = sim.simular(800, 6, semilla=5)
    con = sim.simular(800, 6, semilla=5, contactar=todos, efecto_contacto=0.5)
    tasa = lambda c: familia_mes(preparar(c.pensiones, c.estudiantes)).malo.mean()  # noqa: E731
    assert tasa(con) < tasa(base)


def test_experimento_evalua_colegio_simulado():
    from src.scoring import experimentos, simulador

    r = experimentos._evaluar_colegio(simulador.simular(300, 6, semilla=8), modelos=("actual", "solo_bayes"))
    assert 0.5 < r["actual"] <= r["techo"] + 0.05 and r["techo"] > 0.7


def test_como_risk_assessment_forma_tabla_backend():
    import json

    ev = riesgo.evaluar([mes(f"2025-{m:02d}", tardio=True) for m in range(9, 13)], predict.params())
    ra = riesgo.como_risk_assessment(ev)
    assert set(ra) == {"score", "traffic_light", "model_version", "features", "reasons"}
    assert ra["traffic_light"] in ("VERDE", "AMARILLO", "ROJO") and isinstance(ra["score"], int)
    assert {"score_bayes", "prob_mora"} <= set(ra["features"]) and ra["reasons"][0]["code"]
    json.dumps(ra)  # serializable a JSONB


def test_recalcular_con_eventos_de_comportamiento():
    p, _ = cargar_csv()
    p = p.astype(object).where(p.notna(), None)
    c = TestClient(predict_app())
    body = {"pensiones": p.to_dict(orient="records")}
    sin = {r["representante_codigo"]: r for r in c.post("/recalcular", json=body).json()["scores"]}
    verde = next(k for k, v in sin.items() if v["semaforo"] == "verde")
    body["eventos"] = [{"representante_codigo": verde, "mes": "2026-01", "promesa_incumplida": True}]
    con = {r["representante_codigo"]: r for r in c.post("/recalcular", json=body).json()["scores"]}
    assert con[verde]["semaforo"] == "amarillo" and con[verde]["ajuste_regla"] == "PROMESA_INCUMPLIDA"


def test_prescripcion_es_pura():
    tree = ast.parse((AQUI / "prescripcion.py").read_text(encoding="utf-8"))
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "collections.abc", "dataclasses", "decimal", "typing", "riesgo"}


def test_mejor_accion_y_planes():
    from src.scoring import prescripcion as px

    p = predict.params()
    puntual = [mes(f"2025-{m:02d}") for m in range(9, 13)]
    r = px.mejor_accion(riesgo.evaluar(puntual, p), puntual)
    assert r.accion in ("SIN_ACCION", "RECORDATORIO_WHATSAPP") and r.plan_sugerido is None
    morosa = [mes(f"2025-{m:02d}", vencido=True, valor="185") for m in range(9, 13)]
    r2 = px.mejor_accion(riesgo.evaluar(morosa, p), morosa)
    assert r2.deuda_vencida_usd == Decimal("740.00") and r2.requiere_aprobacion_humana
    assert r2.plan_sugerido.valor_cuota <= Decimal("185.00")  # cuota extra ≤ una pensión
    assert r2.plan_sugerido.cuotas == 4 and r2.plan_sugerido.recuperacion_esperada <= r2.deuda_vencida_usd
    assert r2.valor_esperado_usd == max(v for _, v in r2.alternativas)
    # el descuento general no conviene a una familia puntual (lo cobraría igual pagando a tiempo)
    assert dict(r.alternativas).get("DESCUENTO_PRONTO_PAGO", Decimal(0)) <= Decimal(0)


def test_mejor_accion_descuento_configurable():
    from src.scoring import prescripcion as px

    p = predict.params()
    morosa = [mes(f"2025-{m:02d}", vencido=True, valor="185") for m in range(9, 13)]
    ev = riesgo.evaluar(morosa, p)
    base = px.mejor_accion(ev, morosa)
    # sin el parámetro = con el valor por defecto (3 %): compatibilidad hacia atrás
    assert base == px.mejor_accion(ev, morosa, descuento_pct=px.DESCUENTO_PRONTO_PAGO)
    assert px.DESCUENTO_PRONTO_PAGO == Decimal("0.03")
    alto = px.mejor_accion(ev, morosa, descuento_pct=Decimal("0.10"))
    sin = px.mejor_accion(ev, morosa, descuento_pct=Decimal("0"))
    d = {k: dict(r.alternativas)["DESCUENTO_PRONTO_PAGO"] for k, r in (("base", base), ("alto", alto), ("sin", sin))}
    # mismo beneficio: un descuento mayor solo sube el costo, así que baja el valor esperado
    assert d["sin"] > d["base"] > d["alto"]
    p_np = Decimal(str(ev.prob_no_pago if ev.prob_no_pago is not None else ev.prob_mora))
    p_atiempo = 1 - Decimal(str(ev.prob_mora))
    extra = Decimal("185") * Decimal("0.07") * (p_atiempo + p_np * px.ACCIONES["DESCUENTO_PRONTO_PAGO"]["efecto"])
    assert abs((d["base"] - d["alto"]) - extra) <= Decimal("0.01")
    # las demás acciones no dependen del descuento
    otras = {k: v for k, v in base.alternativas if k != "DESCUENTO_PRONTO_PAGO"}
    assert otras == {k: v for k, v in alto.alternativas if k != "DESCUENTO_PRONTO_PAGO"}
    with pytest.raises(ValueError):
        px.mejor_accion(ev, morosa, descuento_pct=Decimal("0.6"))


def test_api_accion_descuento_pct():
    c = TestClient(predict_app())
    base = c.get("/scores/REP-067/accion").json()["mejor_accion"]  # ROJO/AMARILLO: ve el descuento
    assert c.get("/scores/REP-067/accion?descuento_pct=0.03").json()["mejor_accion"] == base

    def desc(r):
        return {k: Decimal(v) for k, v in r["alternativas"]}["DESCUENTO_PRONTO_PAGO"]

    alto = c.get("/scores/REP-067/accion?descuento_pct=0.2").json()["mejor_accion"]
    assert desc(alto) < desc(base)
    for malo in ("-0.01", "0.51", "abc"):
        r = c.get(f"/scores/REP-067/accion?descuento_pct={malo}")
        assert r.status_code == 422 and r.json()["code"] == "VALIDACION_INVALIDA"


def test_riesgo_retiro_heuristico():
    from src.scoring import prescripcion as px

    p = predict.params()
    h = [mes(f"2025-{m:02d}", vencido=True) for m in range(9, 13)]
    rr = px.riesgo_retiro(riesgo.evaluar(h, p), h, meses_restantes=5)
    assert rr.nivel == "ALTO" and not rr.validado and rr.valor_en_juego_usd == Decimal("2775.00")
    ok = [mes(f"2025-{m:02d}") for m in range(9, 13)]
    assert px.riesgo_retiro(riesgo.evaluar(ok, p), ok, 5).nivel == "BAJO"


def test_api_retiro_y_simular_politica():
    c = TestClient(predict_app())
    r = c.get("/retiro").json()
    assert r["familias"] >= 1 and all(f["nivel"] in ("MEDIO", "ALTO") for f in r["detalle"])
    s = c.get("/simular-politica?cobertura=AMARILLO,ROJO&canal=whatsapp&simulaciones=50").json()
    assert Decimal(s["usd_recuperados"]) > 0 and Decimal(s["beneficio_neto_usd"]) > 0
    assert c.get("/simular-politica?cobertura=AZUL").status_code == 422
    a = c.get("/scores/REP-131/accion").json()
    assert a["mejor_accion"]["accion"] and a["riesgo_retiro"]["nivel"] in ("BAJO", "MEDIO", "ALTO")


def test_chatbot_representante_no_ve_su_riesgo():
    from src.scoring import chatbot

    r = chatbot.mi_estado_de_pago("REP-131")
    for prohibido in ("rojo", "amarillo", "score", "riesgo", "retiro", "prob_"):
        assert prohibido not in r["respuesta"].lower()
    assert not {"score", "nivel", "semaforo", "prob_mora", "riesgo_retiro"} & set(r)
    assert r["planes_que_puede_solicitar"] and Decimal(r["deuda_pendiente_usd"]) > 0
    with pytest.raises(PermissionError):
        chatbot.ejecutar("detalle_familia", "representante", {"representante_codigo": "REP-131"})
    assert chatbot.ejecutar("familias_a_contactar", "colecturia", {"n": 3})["familias"]
    assert {h["name"] for h in chatbot.HERRAMIENTAS} == set(chatbot.EJECUTORES)


def test_api_chatbot():
    c = TestClient(predict_app())
    assert len(c.get("/chatbot/herramientas").json()) == 6
    r = c.post(
        "/chatbot/ejecutar",
        json={
            "nombre": "mi_estado_de_pago",
            "perfil": "representante",
            "argumentos": {"representante_codigo": "REP-001"},
        },
    )
    assert r.status_code == 200 and "pensión" in r.json()["respuesta"]
    r = c.post("/chatbot/ejecutar", json={"nombre": "riesgo_de_retiro", "perfil": "representante", "argumentos": {}})
    assert r.status_code == 403


def test_patron_y_plan_recomendado():
    from src.scoring import prescripcion as px

    p = predict.params()

    def m(mm, t=False, v=False, dia=None):
        return riesgo.MesFamilia(mm, v, t, Decimal("185"), 1, dia_pago_max=dia)

    fijo = [m("2025-09", t=True, dia=18), m("2025-10"), m("2025-11", t=True, dia=19), m("2025-12", t=True, dia=17)]
    assert px.patron_pago(fijo)[0] == "ATRASO_FIJO"
    plan = px.plan_recomendado(riesgo.evaluar(fijo, p), fijo, "2026-01", 5)
    d = px.plan_como_dict(plan)
    assert plan.tipo == "PAGO_DIVIDIDO" and all(Decimal(v) == Decimal("185.00") for v in d["total_por_mes"].values())
    assert {x["fecha"][8:] for x in d["calendario"]} == {"10", "18"}
    acumula = [m("2025-09"), m("2025-10", v=True), m("2025-11", v=True), m("2025-12")]
    pa = px.plan_recomendado(riesgo.evaluar(acumula, p), acumula, "2026-01", 5)
    assert pa.patron == "ACUMULA" and pa.tipo == "REGULARIZACION" and pa.requiere_aprobacion
    cuotas = sum(x.monto for x in pa.calendario if "cuota" in x.concepto)
    assert cuotas == Decimal("370.00")  # la deuda se cubre exacta
    alt = [m("2025-09", t=True, dia=15), m("2025-10"), m("2025-11", t=True, dia=25), m("2025-12")]
    assert px.patron_pago(alt)[0] == "ALTERNADO"
    assert px.patron_pago([m("2025-09"), m("2025-10")])[0] == "PUNTUAL"


def test_chatbot_padre_util_y_guion():
    from src.scoring import chatbot

    r = chatbot.mi_estado_de_pago("REP-067")
    assert len(r["opciones_para_ponerse_al_dia"]) >= 2 and r["consejos"] and r["ahorro_sugerido_matricula_usd"]
    assert "SOLICITAR_PLAN_A" in r["acciones_disponibles"]
    assert not any(w in r["respuesta"].lower() for w in ("riesgo", "rojo", "score", "patrón", "moroso"))
    g = chatbot.guion_llamada("REP-067")
    assert g["ofrecer_en_orden"] and any("LOEI" in x for x in g["no_decir"])
    assert chatbot.ejecutar("guion_llamada", "colecturia", {"representante_codigo": "REP-067"})["apertura"]


def test_panel_rector():
    from src.scoring import panel

    p = panel.panel_rector(simulaciones=50)
    assert set(p) >= {
        "a_como_estamos",
        "b_cierre_del_anio",
        "c_riesgo_de_retiro",
        "d_que_hago",
        "e_esta_semana",
        "f_confianza",
    }
    esc = p["d_que_hago"]["escenarios"]
    assert esc["whatsapp_todos"]["conviene"] and p["d_que_hago"]["recomendado"] in esc
    assert len(p["b_cierre_del_anio"]["meses"]) == 5 and p["e_esta_semana"]["contactar"]


def test_comprobantes_es_puro_y_detector_mide_bien():
    tree = ast.parse((AQUI / "comprobantes.py").read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "re", "collections.abc", "dataclasses", "datetime", "decimal"}
    from src.scoring import comprobantes_sinteticos as cs

    r = cs.generar_y_evaluar()["reporte"]
    assert r["fraudes_conciliados_por_error"] == 0
    assert r["deteccion_fraudes"] >= 0.9 and r["falsas_alarmas_legitimos"] <= 0.1


def test_comprobante_reglas_clave():
    from src.scoring import comprobantes as cp

    mov = cp.Movimiento("Banco Pichincha", "TRX-20260101", "2026-01-06", Decimal("185.00"))
    ctx = cp.Contexto(hoy="2026-01-29", extracto=(mov,), extracto_hasta="2026-01-27")
    ok = cp.Comprobante("Banco Pichincha", "TRX-20260101", "2026-01-06", "185.00", "2026-01-06T18:00:00")
    assert cp.evaluar(ok, ctx).accion == "CONCILIAR"
    editado = cp.Comprobante("Banco Pichincha", "TRX-20260101", "2026-01-06", "370.00", "2026-01-06T18:00:00")
    assert "EN_EXTRACTO_MONTO_DISTINTO" in {k for k, _ in cp.evaluar(editado, ctx).razones}
    pendiente = cp.Comprobante("Banco Pichincha", "TRX-20260300", "2026-01-28", "185.00", "2026-01-28T18:00:00")
    assert cp.evaluar(pendiente, ctx).accion == "ESPERAR_EXTRACTO"  # el extracto aún no cubre la fecha
    usado = cp.Contexto(
        hoy="2026-01-29", extracto=(mov,), extracto_hasta="2026-01-27", referencias_usadas=frozenset({"TRX-20260101"})
    )
    assert cp.evaluar(ok, usado).accion != "CONCILIAR"  # nunca se concilia dos veces el mismo movimiento
    ps = cp.Comprobante(
        "Banco Pichincha",
        "TRX-20260101",
        "2026-01-06",
        "185.00",
        "2026-01-06T18:00:00",
        software="Adobe Photoshop 25.0",
    )
    assert cp.evaluar(ps, ctx).nivel != cp.NIVEL_CONFIABLE


def test_api_comprobantes():
    import base64

    from src.scoring import comprobantes_sinteticos as cs

    img = cs._jpeg(cs.dibujar("Banco Pichincha", "TRX-20260101", "2026-01-06", "185.00", "EST-001"))
    body = {
        "banco": "Banco Pichincha", "referencia": "TRX-20260101", "fecha": "2026-01-06", "monto": "185.00",
        "subido_en": "2026-01-06T18:00:00", "hoy": "2026-01-29", "extracto_hasta": "2026-01-27",
        "extracto": [
            {"banco": "Banco Pichincha", "referencia": "TRX-20260101", "fecha": "2026-01-06", "monto": "185.00"}
        ],
        "imagen_base64": base64.b64encode(img).decode(),
    }  # fmt: skip
    c = TestClient(predict_app())
    r = c.post("/comprobantes/evaluar", json=body).json()
    assert r["accion"] == "CONCILIAR" and r["senales_imagen"]["dhash"]
    r2 = c.post("/comprobantes/evaluar", json={**body, "referencia": "TRX-20269999"}).json()
    assert r2["nivel"] != "CONFIABLE" and r2["razones"][0]["code"]


def test_contrato_con_el_backend():
    """Payloads exactos que envía src/backend (reconciliation.py y risk.py)."""
    c = TestClient(predict_app())
    body = {
        "banco": "Banco Pichincha", "referencia": "TRX-20260101", "fecha": "2026-01-06", "monto": "185.00",
        "subido_en": "2026-01-06T18:00:00+00:00", "confianza_ocr": "0.95", "hoy": "2026-01-29",
        "extracto": [
            {"banco": "Banco Pichincha", "referencia": "TRX-20260101", "fecha": "2026-01-06", "monto": "185.00"}
        ],
    }  # fmt: skip
    r = c.post("/comprobantes/evaluar", json=body)
    assert r.status_code == 200 and type(r.json()["score"]) is int and 0 <= r.json()["score"] <= 100
    sin_fecha = c.post("/comprobantes/evaluar", json={**body, "fecha": None})
    assert sin_fecha.status_code == 200 and "FECHA_IMPOSIBLE" in {x["code"] for x in sin_fecha.json()["razones"]}
    s = c.get("/scores/REP-131").json()
    assert type(s["score"]) is int and s["nivel"] in ("VERDE", "AMARILLO", "ROJO")
    assert isinstance(s["modelo_version"], str) and 0 < len(s["modelo_version"]) <= 45


def test_errores_problem_json():
    c = TestClient(predict_app())
    r = c.get("/scores/REP-999")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["code"] == "FAMILIA_NO_ENCONTRADA"
    r = c.post("/comprobantes/evaluar", json={"banco": "X"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDACION_INVALIDA"
    r = c.post("/chatbot/ejecutar", json={"nombre": "riesgo_de_retiro", "perfil": "representante", "argumentos": {}})
    assert r.status_code == 403 and r.json()["code"] == "PERFIL_NO_AUTORIZADO"


def _historial_backend(hasta_mes: str = "2026-01") -> dict:
    """Historial con la forma que envía el backend: solo meses cerrados y montos como texto."""
    pensiones, estudiantes = cargar_csv()
    cerrados = pensiones[pensiones["mes"] <= hasta_mes]
    return {
        "pensiones": [
            {
                "codigo_estudiante": r.codigo_estudiante,
                "mes": r.mes,
                "valor": f"{r.valor:.2f}",
                "estado": "pagado" if r.estado == "pagado" else "vencido",
                "fecha_pago": r.fecha_pago if isinstance(r.fecha_pago, str) else None,
            }
            for r in cerrados.itertuples()
        ],
        "estudiantes": [
            {"codigo": r.codigo, "representante_codigo": r.representante_codigo} for r in estudiantes.itertuples()
        ],
    }


def test_accion_con_historial_del_backend_coincide_con_el_csv():
    c = TestClient(predict_app())
    hist = _historial_backend()
    desde_csv = c.get("/scores/REP-131/accion").json()
    r = c.post("/accion", json={"representante_codigo": "REP-131", "historial": hist})
    assert r.status_code == 200, r.text
    con_bd = r.json()
    assert con_bd["mes_objetivo"] == desde_csv["mes_objetivo"] == "2026-02"
    assert con_bd["score"] == desde_csv["score"] and con_bd["nivel"] == desde_csv["nivel"]
    assert con_bd["plan_recomendado"]["calendario"] == desde_csv["plan_recomendado"]["calendario"]
    # El contexto no se filtra a la siguiente petición
    assert c.get("/scores/REP-131/accion").json()["score"] == desde_csv["score"]


def test_accion_y_chatbot_usan_el_historial_enviado():
    c = TestClient(predict_app())
    hist = _historial_backend()
    # Si REP-131 pagó a tiempo todo, su score con el historial de la BD debe bajar
    para_131 = {e["codigo"] for e in hist["estudiantes"] if e["representante_codigo"] == "REP-131"}
    for p in hist["pensiones"]:
        if p["codigo_estudiante"] in para_131:
            p["estado"], p["fecha_pago"] = "pagado", p["mes"] + "-05"
    base = c.get("/scores/REP-131/accion").json()["score"]
    al_dia = c.post("/accion", json={"representante_codigo": "REP-131", "historial": hist}).json()
    assert al_dia["score"] < base
    r = c.post(
        "/chatbot/ejecutar",
        json={"nombre": "mi_estado_de_pago", "perfil": "representante",
              "argumentos": {"representante_codigo": "REP-131"}, "historial": hist},
    )  # fmt: skip
    assert r.status_code == 200 and "score" not in r.json()
    vacio = c.post("/accion", json={"representante_codigo": "REP-131", "historial": {"pensiones": []}})
    assert vacio.status_code == 422 and vacio.json()["code"] == "HISTORIAL_VACIO"


def test_comprobantes_reales_no_se_marcan_sospechosos():
    """Capturas reales (data/comprobantes_demo_real y transferencias del equipo, nov-2026)."""
    from src.scoring import comprobantes as cp

    reales = [
        ("Banco Pichincha", "30993406", "2026-11-30", "31.50"),  # sábado: fecha valor del lunes
        ("Banco Pichincha", "77412593", "2026-11-26", "1.75"),
        ("Banco Pichincha", "24861857", "2026-11-26", "2.50"),
        ("Produbanco", "423649", "2026-11-25", "4.20"),
        ("Banco Guayaquil", "0000129702", "2026-08-05", "10.00"),
    ]
    ctx = cp.Contexto(hoy="2026-11-28")
    for banco, ref, fecha, monto in reales:
        r = cp.evaluar(cp.Comprobante(banco, ref, fecha, monto, "2026-11-28T13:19:00"), ctx)
        assert r.nivel == cp.NIVEL_CONFIABLE, (ref, r.razones)
        assert "REFERENCIA_FORMATO_INVALIDO" not in dict(r.razones)


def test_fecha_futura_mas_alla_de_la_fecha_valor_sigue_siendo_sospechosa():
    from src.scoring import comprobantes as cp

    ctx = cp.Contexto(hoy="2026-11-28")
    lunes = cp.evaluar(cp.Comprobante("Banco Pichincha", "30993406", "2026-12-01", "31.50", "x"), ctx)
    assert "FECHA_FUTURA" not in dict(lunes.razones)
    lejos = cp.evaluar(cp.Comprobante("Banco Pichincha", "30993406", "2026-12-15", "31.50", "x"), ctx)
    assert "FECHA_FUTURA" in dict(lejos.razones)
    raro = cp.evaluar(cp.Comprobante("Banco Pichincha", "ABC", "2026-11-26", "31.50", "x"), ctx)
    assert "REFERENCIA_FORMATO_INVALIDO" in dict(raro.razones)
