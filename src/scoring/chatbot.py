"""EduMatch · Herramientas del scoring para el chatbot (backend, Telegram/web).

El chatbot lo implementa el backend con un LLM. Este módulo le da herramientas de SOLO
LECTURA con respuestas ya armadas, para que el LLM no invente números ni decida nada
(AGENTS.md regla 6; README §4.4 regla 6: herramientas predefinidas, nunca SQL libre).

Dos perfiles, con información distinta a propósito:
- REPRESENTANTE: nunca ve su semáforo, score ni "riesgo de retiro" (evita estigmatizar; LOPDP
  art. 20 limita el uso de perfiles). Ve lo accionable: monto, próxima fecha, cómo mantenerse al
  día y, si tiene deuda, opciones de plan para SOLICITAR (las aprueba colecturía).
- COLECTURÍA: ve el detalle (score, factores, mejor acción, retiro, simulaciones).

`HERRAMIENTAS` describe cada herramienta en formato de function calling (nombre, descripción,
parámetros JSON Schema) para registrarlas en el LLM del backend.
"""

from decimal import Decimal

from . import predict
from . import proyeccion as proy

HERRAMIENTAS: list[dict] = [
    {
        "perfil": "representante",
        "name": "mi_estado_de_pago",
        "description": (
            "Resumen amable para el representante: pensión del mes, fecha límite, deuda pendiente y "
            "opciones de plan de pago que puede solicitar. No incluye score ni clasificación de riesgo."
        ),
        "parameters": {
            "type": "object",
            "properties": {"representante_codigo": {"type": "string", "pattern": "^REP-\\d{3,6}$"}},
            "required": ["representante_codigo"],
        },
    },
    {
        "perfil": "colecturia",
        "name": "familias_a_contactar",
        "description": "Familias a contactar esta semana, priorizadas por riesgo, con la acción sugerida.",
        "parameters": {
            "type": "object",
            "properties": {"n": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10}},
        },
    },
    {
        "perfil": "colecturia",
        "name": "detalle_familia",
        "description": "Score, factores, mejor acción, plan sugerido y riesgo de retiro de una familia.",
        "parameters": {
            "type": "object",
            "properties": {"representante_codigo": {"type": "string", "pattern": "^REP-\\d{3,6}$"}},
            "required": ["representante_codigo"],
        },
    },
    {
        "perfil": "colecturia",
        "name": "riesgo_de_retiro",
        "description": "Familias en riesgo de no terminar el año o no re-matricularse y las pensiones en juego.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "perfil": "direccion",
        "name": "proyeccion_de_caja",
        "description": "Recaudo esperado del mes y del resto del año lectivo, con rango del 90 %.",
        "parameters": {"type": "object", "properties": {}},
    },
]


def mi_estado_de_pago(representante_codigo: str) -> dict:
    """Respuesta para el REPRESENTANTE (sin score, nivel ni riesgo de retiro)."""
    a = predict.accion_familia(representante_codigo)
    ma = a["mejor_accion"]
    deuda = Decimal(ma["deuda_vencida_usd"])
    mes = a["mes_objetivo"]
    nombre_mes = predict._MESES[int(mes[5:]) - 1]
    s = predict.scorear()
    fila = s[s["representante_codigo"] == a["representante_codigo"]].iloc[0]
    pension = Decimal(str(fila["valor_total"])).quantize(Decimal("0.01"))
    texto = f"Su pensión de {nombre_mes} es de USD {pension} y vence el 10 de {nombre_mes}."
    planes = []
    if deuda > 0:
        texto += (
            f" Tiene USD {deuda} pendientes de meses anteriores. Si le ayuda, puede solicitar un plan de "
            "pago; colecturía lo revisa y le confirma."
        )
        planes = [{"cuotas": o["cuotas"], "valor_cuota_usd": o["valor_cuota"]} for o in ma["opciones_plan"][:3]]
    else:
        texto += " Está al día. ¡Gracias por su puntualidad!"
    return {
        "perfil": "representante",
        "respuesta": texto,
        "pension_mes_usd": str(pension),
        "fecha_limite": f"{mes}-10",
        "deuda_pendiente_usd": str(deuda),
        "planes_que_puede_solicitar": planes,
        "nota_para_el_llm": (
            "No menciones riesgo, score, semáforo ni clasificación. No prometas aprobación del plan "
            "ni condonaciones. No amenaces ni menciones consecuencias académicas."
        ),
    }


def familias_a_contactar(n: int = 10) -> dict:
    s = predict.scorear(capacidad=n)
    s = s[s["contactar"]].sort_values("prioridad")
    filas = [
        {
            "prioridad": int(r.prioridad),
            "representante_codigo": r.representante_codigo,
            "nivel": r.nivel,
            "accion_sugerida": r.accion_sugerida,
            "por_que": r.explicacion,
        }
        for r in s.itertuples()
    ]
    return {"perfil": "colecturia", "familias": filas, "politica_contacto": predict.riesgo.POLITICA_CONTACTO}


def detalle_familia(representante_codigo: str) -> dict:
    return {"perfil": "colecturia", **predict.accion_familia(representante_codigo)}


def riesgo_de_retiro() -> dict:
    return {"perfil": "colecturia", **predict.riesgo_retiro_colegio("MEDIO")}


def proyeccion_de_caja() -> dict:
    return {
        "perfil": "direccion",
        "mes": predict.proyeccion_recaudo(predict.scorear()),
        "resto_del_anio": proy.proyectar_meses(simulaciones=150)["total"],
    }


EJECUTORES = {
    "mi_estado_de_pago": mi_estado_de_pago,
    "familias_a_contactar": familias_a_contactar,
    "detalle_familia": detalle_familia,
    "riesgo_de_retiro": riesgo_de_retiro,
    "proyeccion_de_caja": proyeccion_de_caja,
}


def ejecutar(nombre: str, perfil: str, argumentos: dict) -> dict:
    """Ejecuta una herramienta verificando que el perfil que llama tenga permiso."""
    meta = next((h for h in HERRAMIENTAS if h["name"] == nombre), None)
    if meta is None:
        raise KeyError("HERRAMIENTA_DESCONOCIDA")
    permitidos = {"representante": {"representante"}, "colecturia": {"colecturia", "direccion"}}
    if meta["perfil"] not in permitidos.get(perfil, {perfil}):
        raise PermissionError("PERFIL_NO_AUTORIZADO")
    return EJECUTORES[nombre](**argumentos)
