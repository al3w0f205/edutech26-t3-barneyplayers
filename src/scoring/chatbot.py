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

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from . import predict, riesgo
from . import proyeccion as proy

HERRAMIENTAS: list[dict[str, Any]] = [
    {
        "perfil": "representante",
        "name": "mi_estado_de_pago",
        "description": (
            "Asistente para el representante: pensión y fechas del mes, opciones comparadas para ponerse al día, "
            "pago en dos partes si le conviene, consejos prácticos, ahorro para la matrícula y siguientes pasos. "
            "No incluye score ni clasificación de riesgo."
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
        "name": "guion_llamada",
        "description": "Guion para llamar a una familia: datos, qué ofrecer, objeciones y qué no decir.",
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


MATRICULA_MAX_PCT_PENSION = Decimal("0.75")  # Res. distrital MINEDEC-SEDMQ-17D06-2025-0123-R (Acuerdo 2025-00030-A)

_CONSEJOS = {
    "ATRASO_FIJO": [
        "Si recibe su ingreso después del día 10, pagar en dos partes le evita atrasos: la primera el día 10 "
        "y la segunda el día en que recibe su ingreso.",
        "Puede dejar programada la transferencia en su banca móvil para la fecha que elija.",
    ],
    "ALTERNADO": [
        "Dividir la pensión en dos pagos quincenales (días 10 y 25) hace que cada pago sea la mitad y no se acumule.",
        "Apartar la mitad de la pensión cada quincena, apenas recibe su ingreso, ayuda a tenerla lista.",
    ],
    "ACUMULA": [
        "Ponerse al día por partes es más fácil que esperar a juntar todo: "
        "elija la opción de cuotas que le quede cómoda.",
        "Pague primero la pensión del mes y luego la cuota: así no se suma un mes nuevo a lo pendiente.",
    ],
    "DETERIORO": [
        "Si su situación cambió este año, cuéntenos: colecturía puede proponerle un plan antes de que se acumule.",
        "Pagar en dos partes por quincena puede aliviar el mes mientras se estabiliza.",
    ],
    "OCASIONAL": ["Le enviaremos un recordatorio un par de días antes de la fecha límite."],
    "PUNTUAL": ["¡Gracias por pagar a tiempo! Le seguiremos recordando antes de cada fecha límite."],
}


def _fecha_es(iso: str) -> str:
    anio, m, d = iso.split("-")
    return f"{int(d)} de {predict._MESES[int(m) - 1]}"


def mi_estado_de_pago(representante_codigo: str) -> dict[str, Any]:
    """Asistente para el REPRESENTANTE: su mes, opciones comparadas, consejos y siguiente paso.

    Nunca expone score, semáforo, patrón ni riesgo de retiro: solo información accionable.
    """
    a = predict.accion_familia(representante_codigo)
    ma, plan = a["mejor_accion"], a["plan_recomendado"]
    deuda = Decimal(ma["deuda_vencida_usd"])
    mes = a["mes_objetivo"]
    nombre_mes = predict._MESES[int(mes[5:]) - 1]
    s = predict.scorear()
    fila = s[s["representante_codigo"] == a["representante_codigo"]].iloc[0]
    pension = Decimal(str(fila["valor_total"])).quantize(Decimal("0.01"))
    calendario_mes = [p for p in plan["calendario"] if p["fecha"].startswith(mes)]

    partes = [f"Su pensión de {nombre_mes} es de USD {pension} y la fecha límite es el 10 de {nombre_mes}."]
    if deuda > 0:
        partes.append(f"Tiene USD {deuda} pendientes de meses anteriores.")
    opciones = []
    if deuda > 0:
        for etiqueta, o in zip("ABC", ma["opciones_plan"][:3], strict=False):
            ultimo = predict._MESES[(int(mes[5:]) - 2 + o["cuotas"]) % 12]
            opciones.append(
                {
                    "opcion": etiqueta,
                    "cuotas": o["cuotas"],
                    "valor_cuota_usd": o["valor_cuota"],
                    "pago_mensual_total_usd": str(pension + Decimal(o["valor_cuota"])),
                    "al_dia_en": ultimo,
                    "texto": (
                        f"Opción {etiqueta}: {o['cuotas']} {'cuota' if o['cuotas'] == 1 else 'cuotas'} de USD "
                        f"{o['valor_cuota']} junto a su pensión "
                        f"(USD {pension + Decimal(o['valor_cuota'])} al mes); queda al día en {ultimo}."
                    ),
                }
            )
        partes.append("Puede ponerse al día por partes; estas son sus opciones:")
        partes += [o["texto"] for o in opciones]
    if plan["tipo"] in ("PAGO_DIVIDIDO", "QUINCENAL") and len(calendario_mes) >= 2:
        f1, f2 = calendario_mes[0], calendario_mes[1]
        partes.append(
            f"También puede pagar la pensión en dos partes: USD {f1['monto']} el {_fecha_es(f1['fecha'])} y "
            f"USD {f2['monto']} el {_fecha_es(f2['fecha'])}."
        )
    ahorro = (pension * MATRICULA_MAX_PCT_PENSION / 5).quantize(Decimal("0.01"))
    matricula = (pension * MATRICULA_MAX_PCT_PENSION).quantize(Decimal("0.01"))
    partes.append(
        f"Para la matrícula del próximo año (hasta USD {matricula}), "
        f"apartar unos USD {ahorro} al mes desde ahora la deja lista sin apuros."
    )
    acciones = ["VER_COMO_PAGAR", "ENVIAR_COMPROBANTE", "HABLAR_CON_COLECTURIA"]
    if opciones:
        acciones = [f"SOLICITAR_PLAN_{o['opcion']}" for o in opciones] + acciones
    if plan["tipo"] in ("PAGO_DIVIDIDO", "QUINCENAL"):
        acciones.insert(0, "SOLICITAR_PAGO_EN_DOS_PARTES")
    return {
        "perfil": "representante",
        "respuesta": " ".join(partes),
        "pension_mes_usd": str(pension),
        "fecha_limite": f"{mes}-10",
        "deuda_pendiente_usd": str(deuda),
        "opciones_para_ponerse_al_dia": opciones,
        "planes_que_puede_solicitar": [
            {"cuotas": o["cuotas"], "valor_cuota_usd": o["valor_cuota_usd"]} for o in opciones
        ],
        "plan_sugerido": {"tipo": plan["tipo"], "descripcion": plan["descripcion"], "calendario": plan["calendario"]},
        "consejos": _CONSEJOS.get(plan["patron"], []),
        "ahorro_sugerido_matricula_usd": str(ahorro),
        "acciones_disponibles": acciones,
        "nota_para_el_llm": (
            "Usa solo estos datos y montos; no los recalcules. No menciones riesgo, score, semáforo, patrón "
            "ni clasificación. Toda solicitud de plan la aprueba colecturía: no la des por aprobada. No prometas "
            "condonaciones, no amenaces ni menciones consecuencias académicas. Tono cercano y respetuoso."
        ),
    }


def guion_llamada(representante_codigo: str) -> dict[str, Any]:
    """Guion para COLECTURÍA: qué decir, qué ofrecer y qué evitar en la llamada a una familia."""
    a = predict.accion_familia(representante_codigo)
    ma, plan = a["mejor_accion"], a["plan_recomendado"]
    deuda = Decimal(ma["deuda_vencida_usd"])
    datos = [f["texto"] for f in a["factores"] if f["code"] != "HISTORIAL_PUNTUAL"]
    ofrecer = []
    if ma.get("plan_sugerido"):
        ps = ma["plan_sugerido"]
        palabra = "cuota" if ps["cuotas"] == 1 else "cuotas"
        ofrecer.append(f"Plan de {ps['cuotas']} {palabra} de USD {ps['valor_cuota']} junto a la pensión.")
    if plan["tipo"] in ("PAGO_DIVIDIDO", "QUINCENAL"):
        ofrecer.append(plan["descripcion"])
    if not ofrecer:
        ofrecer.append("Recordatorio de la fecha límite y medios de pago.")
    return {
        "perfil": "colecturia",
        "representante_codigo": a["representante_codigo"],
        "nivel": a["nivel"],
        "objetivo": "Acordar una forma de pago realista, no presionar." if deuda > 0 else "Prevenir el atraso.",
        "apertura": (
            "Buenos días, le saluda [nombre] de colecturía. Le llamo para ayudarle a organizar los pagos de este "
            "mes, ¿tiene un minuto?"
        ),
        "datos_para_usted": datos + ([f"Deuda vencida: USD {deuda}."] if deuda > 0 else []),
        "patron_de_pago": plan["patron_descripcion"],
        "ofrecer_en_orden": ofrecer,
        "si_dice_que_no_puede": [
            "Preguntar qué monto y qué fecha sí le son posibles, y registrarlo como promesa de pago.",
            "Ofrecer la opción con más cuotas (cuota menor), dentro del año lectivo.",
            "Si es un cambio grave (pérdida de empleo, enfermedad), escalar a dirección para evaluar apoyo o beca.",
        ],
        "no_decir": [
            "Nada sobre el estudiante, sus clases, notas o documentos (Reglamento LOEI).",
            "Amenazas, recargos no autorizados o exposición de la deuda a terceros (LODC art. 49).",
            "Que un sistema 'lo clasificó' como moroso: el score es interno (LOPDP art. 20).",
        ],
        "cierre": "Confirmar fecha y monto acordados y avisar que llegará un recordatorio dos días antes.",
        "registrar": "Resultado de la llamada y promesa (fecha, monto) en el backend: recalcula el score.",
        "politica_contacto": riesgo.POLITICA_CONTACTO,
        "fecha_contacto_sugerida": a["fecha_contacto"],
    }


def familias_a_contactar(n: int = 10) -> dict[str, Any]:
    s = predict.scorear(capacidad=n)
    s = s[s["contactar"]].sort_values("prioridad")
    filas = [
        {
            "prioridad": int(float(str(r.prioridad))),
            "representante_codigo": r.representante_codigo,
            "nivel": r.nivel,
            "accion_sugerida": r.accion_sugerida,
            "por_que": r.explicacion,
        }
        for r in s.itertuples()
    ]
    return {"perfil": "colecturia", "familias": filas, "politica_contacto": riesgo.POLITICA_CONTACTO}


def detalle_familia(representante_codigo: str) -> dict[str, Any]:
    return {"perfil": "colecturia", **predict.accion_familia(representante_codigo)}


def riesgo_de_retiro() -> dict[str, Any]:
    return {"perfil": "colecturia", **predict.riesgo_retiro_colegio("MEDIO")}


def proyeccion_de_caja() -> dict[str, Any]:
    return {
        "perfil": "direccion",
        "mes": predict.proyeccion_recaudo(predict.scorear()),
        "resto_del_anio": proy.proyectar_meses(simulaciones=150)["total"],
    }


EJECUTORES: dict[str, Callable[..., dict[str, Any]]] = {
    "mi_estado_de_pago": mi_estado_de_pago,
    "familias_a_contactar": familias_a_contactar,
    "detalle_familia": detalle_familia,
    "guion_llamada": guion_llamada,
    "riesgo_de_retiro": riesgo_de_retiro,
    "proyeccion_de_caja": proyeccion_de_caja,
}


def ejecutar(nombre: str, perfil: str, argumentos: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta una herramienta verificando que el perfil que llama tenga permiso."""
    meta = next((h for h in HERRAMIENTAS if h["name"] == nombre), None)
    if meta is None:
        raise KeyError("HERRAMIENTA_DESCONOCIDA")
    permitidos = {"representante": {"representante"}, "colecturia": {"colecturia", "direccion"}}
    if meta["perfil"] not in permitidos.get(perfil, {perfil}):
        raise PermissionError("PERFIL_NO_AUTORIZADO")
    resultado: dict[str, Any] = EJECUTORES[nombre](**argumentos)
    return resultado
