"""EduMatch · Servicio de Scoring de Mora (FastAPI, sin LLM).

Uso (desde la raíz del repo):  uvicorn src.scoring.api:app --port 8000

Endpoints para n8n, el chatbot de colecturía y el panel (todos de solo lectura salvo /recalcular y /entrenar):
  GET  /health
  GET  /scores?semaforo=rojo           todas las familias, opcionalmente filtradas
  GET  /scores/{representante}         una familia (REP-###)
  GET  /scores/{representante}/accion  escenarios, fecha de contacto y borrador de mensaje (?descuento_pct=0.03)
  POST /comprobantes/evaluar · GET /comprobantes/reporte   detector de comprobantes sospechosos
  GET  /panel-rector                    panel del rector (A–F) en una llamada
  GET  /retiro?min_nivel=MEDIO          familias en riesgo de retiro y pensiones en juego
  GET  /simular-politica?cobertura=AMARILLO,ROJO&canal=whatsapp&descuento=0  ¿qué pasa si...?
  GET  /chatbot/herramientas · POST /chatbot/ejecutar   herramientas para el chatbot (por perfil)
  GET  /riesgo/top?n=10                "¿qué familias están en riesgo esta semana?"
  GET  /proyeccion/meses               proyección feb–jun con rango (Monte Carlo)
  GET  /roi?capacidad=25&efectividad=0.09  dinero evitado vs. contactar al azar
  GET  /capacidad-optima               cuántas familias conviene contactar (costo vs beneficio)
  GET  /equidad                       auditoría de equidad (género, NEE, beca)
  GET  /proyeccion                     proyección de recaudo del mes
  POST /recalcular                     recalcula con el historial conciliado que envía el backend
  POST /entrenar                       reentrena con el CSV oficial y devuelve métricas
"""

import json
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Annotated, Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import chatbot, comprobantes, panel, predict, prescripcion, train
from . import proyeccion as proy
from .features import cargar_csv, usar_datos


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Calcula el panel del rector en segundo plano al arrancar (las simulaciones tardan ~20 s)."""
    threading.Thread(target=panel.panel_rector, daemon=True).start()
    yield


app = FastAPI(title="EduMatch · Scoring de mora", version="1.0", lifespan=_lifespan)

# Descuento por pronto pago del colegio como fracción de la pensión (0.03 = 3 %), validado 0–0.5.
DescuentoPct = Annotated[Decimal, Query(ge=Decimal(0), le=Decimal("0.5"))]


def problema(status: int, code: str, detalle: str) -> HTTPException:
    """Error de API con `code` estable en UPPER_SNAKE_CASE (AGENTS.md regla 13)."""
    return HTTPException(status, {"code": code, "detail": detalle})


def _problem_json(status: int, code: str, detalle: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={"type": "about:blank", "title": code, "status": status, "code": code, "detail": detalle},
    )


@app.exception_handler(HTTPException)
async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    d = exc.detail
    if isinstance(d, dict) and "code" in d:
        return _problem_json(exc.status_code, str(d["code"]), str(d.get("detail", "")))
    codigos = {404: "NO_ENCONTRADO", 405: "METODO_NO_PERMITIDO", 422: "PARAMETROS_INVALIDOS"}
    return _problem_json(exc.status_code, codigos.get(exc.status_code, "ERROR"), str(d))


@app.exception_handler(RequestValidationError)
async def _validacion(_: Request, exc: RequestValidationError) -> JSONResponse:
    campos = ", ".join(".".join(str(x) for x in e.get("loc", ())) for e in exc.errors()[:5])
    return _problem_json(422, "VALIDACION_INVALIDA", f"Datos inválidos en: {campos}")


# Simulaciones de políticas de planes: router aparte (api_simulaciones.py)
from .api_simulaciones import router as _router_simulaciones  # noqa: E402

app.include_router(_router_simulaciones)


class Pension(BaseModel):
    codigo_estudiante: str
    mes: str  # AAAA-MM
    valor: float
    estado: str  # pagado | vencido | por_vencer
    fecha_pago: str | None = None  # AAAA-MM-DD


class Evento(BaseModel):
    representante_codigo: str
    mes: str  # AAAA-MM
    promesa_incumplida: bool = False
    abono_parcial: bool = False


class EstudianteIn(BaseModel):
    codigo: str
    representante_codigo: str


class Historial(BaseModel):
    """Historial conciliado que envía el backend. Con `estudiantes`, no se usa el CSV oficial."""

    pensiones: list[Pension]
    mes_objetivo: str | None = None
    eventos: list[Evento] = []
    estudiantes: list[EstudianteIn] | None = None


def _tablas(h: Historial) -> tuple[pd.DataFrame, pd.DataFrame]:
    pensiones = pd.DataFrame([p.model_dump() for p in h.pensiones])
    if h.estudiantes:
        estudiantes = pd.DataFrame([e.model_dump() for e in h.estudiantes])
    else:
        _, estudiantes = cargar_csv()
    return pensiones, estudiantes


def _registros(df: pd.DataFrame) -> list[dict[str, Any]]:
    df = df.drop(columns=["tasa_base"], errors="ignore").astype(object)
    return [{str(k): v for k, v in r.items()} for r in df.where(df.notna(), None).to_dict(orient="records")]


@app.get("/health")
def health() -> Any:
    existe = predict.PARAMS_PATH.exists()
    return {"ok": existe, "modelo_version": predict.params()["version"] if existe else None}


@app.get("/scores")
def scores(semaforo: str | None = None, mes: str | None = None) -> Any:
    s = predict.scorear(mes_objetivo=mes)
    if semaforo:
        s = s[s["semaforo"] == semaforo]
    return _registros(s)


@app.get("/scores/{representante}")
def score_familia(representante: str, mes: str | None = None) -> Any:
    s = predict.scorear(mes_objetivo=mes)
    fila = s[s["representante_codigo"] == representante.upper()]
    if fila.empty:
        raise problema(404, "FAMILIA_NO_ENCONTRADA", "Representante no encontrado")
    return _registros(fila)[0]


@app.get("/scores/{representante}/accion")
def accion_familia(
    representante: str,
    nombre_contacto: str = "colecturía",
    colegio: str = "la institución",
    descuento_pct: DescuentoPct = prescripcion.DESCUENTO_PRONTO_PAGO,
) -> Any:
    """Escenarios para bajar de nivel, fecha de contacto en día hábil y borrador de mensaje.

    Si la familia está en el grupo de control del piloto, el backend no envía el preventivo
    (pero atiende cualquier solicitud de la familia). `descuento_pct` (fracción, 0–0.5) es el
    descuento por pronto pago del colegio con el que se valora esa acción; por defecto 0.03.
    """
    try:
        return predict.accion_familia(representante, nombre_contacto, colegio, descuento_pct=descuento_pct)
    except KeyError:
        raise problema(404, "FAMILIA_NO_ENCONTRADA", "Representante no encontrado") from None


class MovimientoIn(BaseModel):
    banco: str
    referencia: str
    fecha: str
    monto: str


class EvaluarComprobante(BaseModel):
    """Campos del OCR (n8n) + contexto que conoce el backend. `imagen_base64` es opcional."""

    banco: str
    referencia: str
    fecha: str | None = None  # None si el OCR no la leyó
    monto: str
    subido_en: str
    hora_transferencia: str | None = None
    confianza_ocr: float = 1.0
    imagen_base64: str | None = None
    hoy: str
    extracto: list[MovimientoIn] = []
    extracto_hasta: str | None = None
    sha_previos: list[str] = []
    referencias_usadas: list[str] = []
    pensiones_pendientes: list[str] = []
    subidas_ultimos_10_min: int = 0
    rechazos_previos: int = 0


@app.post("/comprobantes/evaluar")
def evaluar_comprobante(e: EvaluarComprobante) -> Any:
    """Score 0–100 del comprobante con códigos de razón. Nunca concilia solo: el backend decide."""
    from decimal import Decimal

    senales: dict[str, Any] = {}
    if e.imagen_base64:
        import base64

        from . import forense

        try:
            senales = forense.analizar(base64.b64decode(e.imagen_base64))
        except Exception as err:  # noqa: BLE001 - imagen corrupta: se evalúa solo con los campos
            senales = {"error_imagen": str(err)}
    c = comprobantes.Comprobante(
        banco=e.banco,
        referencia=e.referencia,
        fecha=e.fecha or "",
        monto=e.monto,
        subido_en=e.subido_en,
        hora_transferencia=e.hora_transferencia,
        confianza_ocr=e.confianza_ocr,
        **{k: v for k, v in senales.items() if k in ("sha256", "dhash", "software", "ela_ratio")},
    )
    ctx = comprobantes.Contexto(
        hoy=e.hoy,
        extracto=tuple(comprobantes.Movimiento(m.banco, m.referencia, m.fecha, Decimal(m.monto)) for m in e.extracto),
        extracto_hasta=e.extracto_hasta,
        sha_previos=frozenset(e.sha_previos),
        referencias_usadas=frozenset(x.upper() for x in e.referencias_usadas),
        pensiones_pendientes=tuple(Decimal(x) for x in e.pensiones_pendientes),
        subidas_ultimos_10_min=e.subidas_ultimos_10_min,
        rechazos_previos=e.rechazos_previos,
    )
    try:
        r = comprobantes.evaluar(c, ctx)
    except ValueError as err:
        raise problema(422, "COMPROBANTE_INVALIDO", str(err)) from err
    return {
        "score": r.score,
        "nivel": r.nivel,
        "accion": r.accion,
        "puede_conciliarse": r.puede_conciliarse,
        "coincide_extracto": r.coincide_extracto,
        "razones": [{"code": k, "texto": t} for k, t in r.razones],
        "detalle": r.detalle,
        "senales_imagen": {k: v for k, v in senales.items() if k != "sha256"}
        | ({"sha256": c.sha256} if c.sha256 else {}),
    }


@app.get("/comprobantes/reporte")
def reporte_detector() -> Any:
    """Medición del detector sobre el set sintético (python -m src.scoring.comprobantes_sinteticos)."""
    ruta = train.MODELS_DIR / "detector_comprobantes.json"
    if not ruta.exists():
        raise problema(404, "REPORTE_NO_GENERADO", "Reporte no generado")
    return json.loads(ruta.read_text())


@app.get("/panel-rector")
def panel_rector() -> Any:
    """Datos del panel de salud financiera del rector (secciones A–F) en una sola llamada."""
    return panel.panel_rector()


@app.get("/retiro")
def retiro(min_nivel: str = "MEDIO") -> Any:
    """Familias en riesgo de no terminar el año o no re-matricularse, con pensiones en juego."""
    if min_nivel not in ("BAJO", "MEDIO", "ALTO"):
        raise problema(422, "PARAMETROS_INVALIDOS", "min_nivel debe ser BAJO, MEDIO o ALTO")
    return predict.riesgo_retiro_colegio(min_nivel)


@app.get("/simular-politica")
def simular_politica(
    cobertura: str = "AMARILLO,ROJO",
    canal: str = "whatsapp",
    descuento: float = 0.0,
    efectividad: float = proy.EFECTIVIDAD_CENTRAL,
    simulaciones: int = 150,
) -> Any:
    """¿Qué pasa si...? Resto del año sin acción vs con la política (Monte Carlo pareado)."""
    niveles = tuple(x.strip().upper() for x in cobertura.split(",") if x.strip())
    if not set(niveles) <= {"VERDE", "AMARILLO", "ROJO"} or not 50 <= simulaciones <= 500:
        raise problema(422, "PARAMETROS_INVALIDOS", "cobertura con VERDE/AMARILLO/ROJO y simulaciones entre 50 y 500")
    try:
        return proy.simular_politica(niveles, canal, descuento, efectividad, simulaciones=simulaciones)
    except ValueError as e:
        raise problema(422, "PARAMETROS_INVALIDOS", str(e)) from e


class LlamadaHerramienta(BaseModel):
    nombre: str
    perfil: str  # representante | colecturia (el backend lo toma de la sesión, nunca del usuario)
    argumentos: dict[str, Any] = {}
    historial: Historial | None = None  # si llega, la herramienta usa los datos de la BD


class AccionIn(BaseModel):
    representante_codigo: str
    historial: Historial
    nombre_contacto: str = "colecturía"
    colegio: str = "la institución"


@app.get("/chatbot/herramientas")
def chatbot_herramientas() -> Any:
    """Definiciones de herramientas (function calling) para registrar en el LLM del backend."""
    return chatbot.HERRAMIENTAS


@app.post("/chatbot/ejecutar")
def chatbot_ejecutar(llamada: LlamadaHerramienta) -> Any:
    """Ejecuta una herramienta de solo lectura respetando el perfil (representante no ve su riesgo)."""
    try:
        if llamada.historial is not None:
            if not llamada.historial.pensiones:
                raise problema(422, "HISTORIAL_VACIO", "El historial de pensiones está vacío")
            with usar_datos(*_tablas(llamada.historial)):
                return chatbot.ejecutar(llamada.nombre, llamada.perfil, llamada.argumentos)
        return chatbot.ejecutar(llamada.nombre, llamada.perfil, llamada.argumentos)
    except PermissionError:
        raise problema(403, "PERFIL_NO_AUTORIZADO", "El perfil no puede usar esta herramienta") from None
    except KeyError:
        raise problema(404, "HERRAMIENTA_NO_ENCONTRADA", "Herramienta o familia no encontrada") from None
    except TypeError as e:
        raise problema(422, "ARGUMENTOS_INVALIDOS", str(e)) from None


@app.get("/riesgo/top")
def riesgo_top(n: int = 10, mes: str | None = None) -> Any:
    """Las n familias a contactar según la capacidad de colecturía (solo amarillo/rojo)."""
    if n < 0:
        raise problema(422, "PARAMETROS_INVALIDOS", "n debe ser >= 0")
    s = predict.scorear(mes_objetivo=mes, capacidad=n)
    s = s[s["contactar"]].sort_values("prioridad")
    cols = ["prioridad", "representante_codigo", "score", "semaforo", "accion_sugerida", "explicacion", "valor_total"]
    return _registros(s[cols])


@app.get("/proyeccion/meses")
def proyeccion_meses(n_meses: int = 5, simulaciones: int = 200) -> Any:
    """Recaudo esperado mes a mes del resto del año lectivo, con rango del 90 % (Monte Carlo)."""
    if not (1 <= n_meses <= 10 and 50 <= simulaciones <= 1000):
        raise problema(422, "PARAMETROS_INVALIDOS", "n_meses debe estar entre 1 y 10 y simulaciones entre 50 y 1000")
    return proy.proyectar_meses(n_meses, simulaciones)


@app.get("/roi")
def roi(capacidad: int = 25, efectividad: float = proy.EFECTIVIDAD_CENTRAL) -> Any:
    """USD de no pago evitados contactando a las familias priorizadas vs. al azar."""
    if capacidad < 0 or not 0 <= efectividad <= 1:
        raise problema(422, "PARAMETROS_INVALIDOS", "capacidad >= 0 y efectividad entre 0 y 1")
    return proy.simular_roi(capacidad, efectividad)


@app.get("/capacidad-optima")
def capacidad_optima(
    efectividad: float = proy.EFECTIVIDAD_CENTRAL,
    minutos_por_contacto: float = 10.0,
    costo_hora_usd: float = proy.COSTO_HORA_COLECTURIA_USD,
    canal: str = "llamada",
) -> Any:
    """Cuántas familias conviene contactar este mes según costo y efectividad del contacto."""
    try:
        return proy.capacidad_optima(efectividad, minutos_por_contacto, costo_hora_usd, canal=canal)
    except ValueError as e:
        raise problema(422, "PARAMETROS_INVALIDOS", str(e)) from e


@app.get("/equidad")
def equidad() -> Any:
    """Auditoría de equidad por género, NEE y beca (generada por `python -m src.scoring.equidad`)."""
    ruta = train.MODELS_DIR / "equidad.json"
    if not ruta.exists():
        raise problema(404, "AUDITORIA_NO_GENERADA", "Auditoría no generada")
    return json.loads(ruta.read_text())


@app.get("/proyeccion")
def proyeccion(mes: str | None = None) -> Any:
    return predict.proyeccion_recaudo(predict.scorear(mes_objetivo=mes))


@app.post("/recalcular")
def recalcular(h: Historial) -> Any:
    if not h.pensiones:
        raise problema(422, "HISTORIAL_VACIO", "El historial de pensiones está vacío")
    pensiones, estudiantes = _tablas(h)
    try:
        s = predict.scorear(pensiones, estudiantes, h.mes_objetivo, eventos=[e.model_dump() for e in h.eventos])
    except ValueError as e:
        raise problema(422, "PARAMETROS_INVALIDOS", str(e)) from e
    return {"proyeccion": predict.proyeccion_recaudo(s), "scores": _registros(s)}


@app.post("/accion")
def accion_con_historial(a: AccionIn, descuento_pct: DescuentoPct = prescripcion.DESCUENTO_PRONTO_PAGO) -> Any:
    """Igual que GET /scores/{REP}/accion, pero con el historial conciliado que envía el backend.

    Devuelve score, nivel, factores, fecha de contacto, borrador de mensaje, mejor acción y el
    plan recomendado según el patrón de pago. Todo es propuesta: colecturía aprueba.
    `?descuento_pct=` (fracción, 0–0.5): descuento por pronto pago del colegio; por defecto 0.03.
    """
    if not a.historial.pensiones:
        raise problema(422, "HISTORIAL_VACIO", "El historial de pensiones está vacío")
    try:
        with usar_datos(*_tablas(a.historial)):
            return predict.accion_familia(
                a.representante_codigo, a.nombre_contacto, a.colegio, descuento_pct=descuento_pct
            )
    except KeyError:
        raise problema(404, "FAMILIA_NO_ENCONTRADA", "Representante sin historial") from None
    except ValueError as e:
        raise problema(422, "PARAMETROS_INVALIDOS", str(e)) from e


@app.post("/entrenar")
def entrenar() -> Any:
    reporte = train.entrenar()
    predict.recargar_modelo()
    panel.limpiar_cache()
    return reporte
