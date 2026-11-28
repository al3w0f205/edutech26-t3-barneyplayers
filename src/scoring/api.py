"""EduMatch · Servicio de Scoring de Mora (FastAPI, sin LLM).

Uso (desde la raíz del repo):  uvicorn src.scoring.api:app --port 8000

Endpoints para n8n, el chatbot de colecturía y el panel (todos de solo lectura salvo /recalcular y /entrenar):
  GET  /health
  GET  /scores?semaforo=rojo           todas las familias, opcionalmente filtradas
  GET  /scores/{representante}         una familia (REP-###)
  GET  /riesgo/top?n=10                "¿qué familias están en riesgo esta semana?"
  GET  /equidad                       auditoría de equidad (género, NEE, beca)
  GET  /proyeccion                     proyección de recaudo del mes
  POST /recalcular                     recalcula con el historial conciliado que envía el backend
  POST /entrenar                       reentrena con el CSV oficial y devuelve métricas
"""

import json

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import predict, train
from .features import cargar_csv

app = FastAPI(title="EduMatch · Scoring de mora", version="1.0")


class Pension(BaseModel):
    codigo_estudiante: str
    mes: str  # AAAA-MM
    valor: float
    estado: str  # pagado | vencido | por_vencer
    fecha_pago: str | None = None  # AAAA-MM-DD


class Historial(BaseModel):
    pensiones: list[Pension]
    mes_objetivo: str | None = None


def _registros(df: pd.DataFrame) -> list[dict]:
    df = df.drop(columns=["tasa_base"], errors="ignore").astype(object)
    return df.where(df.notna(), None).to_dict(orient="records")


@app.get("/health")
def health():
    existe = predict.PARAMS_PATH.exists()
    return {"ok": existe, "modelo_version": predict.params()["version"] if existe else None}


@app.get("/scores")
def scores(semaforo: str | None = None, mes: str | None = None):
    s = predict.scorear(mes_objetivo=mes)
    if semaforo:
        s = s[s["semaforo"] == semaforo]
    return _registros(s)


@app.get("/scores/{representante}")
def score_familia(representante: str, mes: str | None = None):
    s = predict.scorear(mes_objetivo=mes)
    fila = s[s["representante_codigo"] == representante.upper()]
    if fila.empty:
        raise HTTPException(404, "Representante no encontrado")
    return _registros(fila)[0]


@app.get("/riesgo/top")
def riesgo_top(n: int = 10, mes: str | None = None):
    """Las n familias a contactar según la capacidad de colecturía (solo amarillo/rojo)."""
    if n < 0:
        raise HTTPException(422, "n debe ser >= 0")
    s = predict.scorear(mes_objetivo=mes, capacidad=n)
    s = s[s["contactar"]].sort_values("prioridad")
    cols = ["prioridad", "representante_codigo", "score", "semaforo", "accion_sugerida", "explicacion", "valor_total"]
    return _registros(s[cols])


@app.get("/equidad")
def equidad():
    """Auditoría de equidad por género, NEE y beca (generada por `python -m src.scoring.equidad`)."""
    ruta = train.MODELS_DIR / "equidad.json"
    if not ruta.exists():
        raise HTTPException(404, "Auditoría no generada")
    return json.loads(ruta.read_text())


@app.get("/proyeccion")
def proyeccion(mes: str | None = None):
    return predict.proyeccion_recaudo(predict.scorear(mes_objetivo=mes))


@app.post("/recalcular")
def recalcular(h: Historial):
    if not h.pensiones:
        raise HTTPException(422, "El historial de pensiones está vacío")
    _, estudiantes = cargar_csv()
    pensiones = pd.DataFrame([p.model_dump() for p in h.pensiones])
    try:
        s = predict.scorear(pensiones, estudiantes, h.mes_objetivo)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"proyeccion": predict.proyeccion_recaudo(s), "scores": _registros(s)}


@app.post("/entrenar")
def entrenar():
    reporte = train.entrenar()
    predict.recargar_modelo()
    return reporte
