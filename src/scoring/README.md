# Servicio de Scoring de Mora (EduMatch · capa 2)

> Ficha completa del modelo (qué predice, métricas, equidad, límites): [`MODEL_CARD.md`](MODEL_CARD.md)

Score de riesgo explicable por familia (`REP-###`): probabilidad de pagar después del día 10 o
quedar vencida el **próximo mes**, semáforo verde/amarillo/rojo, factores y acción sugerida. Sin LLM.

## Modelo
1. **Score Beta-Binomial** (riesgo histórico suavizado):
   `score_bayes = (meses_malos + k·tasa_colegio) / (meses_observados + k)`, con `k = 2`.
   Una familia sin historial parte de la tasa del colegio; no se castiga un único atraso.
2. **Regresión logística calibrada** (sin `class_weight`) sobre `score_bayes`, nº de hermanos,
   valor total mensual y si el último mes no pagó a tiempo.
3. Semáforo: rojo ≥ 40 %, amarillo ≥ 20 %, verde < 20 % (≈ 24 % de familias en amarillo/rojo, el volumen que colecturía puede contactar).

Variables excluidas a propósito (scoring responsable): género, necesidad educativa, curso, beca,
notas y asistencia. Además, en el análisis no aportaron señal.

## Validación (walk-forward, sin fuga temporal)
Entrena con los meses pasados y predice el siguiente; test dic-2025 y ene-2026 (408 familia-mes).
Resultados en `models/metricas.json` (se regeneran con `train`).

| Métrica | Modelo | Azar |
|---|---|---|
| **Recall@top-20 %** (morosos capturados si colecturía contacta al 20 % de mayor riesgo) | **49 %** | 20 % |
| Precisión@top-20 % | 39 % | 16 % |
| AUC | 0.747 (IC95 0.68–0.81) | 0.50 |
| PR-AUC | 0.41 | 0.16 |
| Brier (calibración) | 0.119 | — |

## Equidad (factores sociales)
El modelo **no recibe** género, necesidad educativa ni beca (scoring responsable, README §6).
Sí usa nº de hermanos y valor mensual, que son carga económica real de la familia.
`python -m src.scoring.equidad` audita, sin usarlos en el modelo, si algún grupo queda peor
tratado de forma indirecta (genera `models/equidad.json`, también en `GET /equidad`).

Resultado actual (validación dic-2025/ene-2026): género y NEE sin diferencias relevantes
(recall con NEE 48 % vs sin NEE 57 %, misma tasa de falsas alarmas 18 %). Alertas a vigilar,
**no concluyentes** por tamaño de muestra (≤ 8 morosos por grupo):
- Familias con beca 50 %: 34 % de falsas alarmas vs 18 % global.
- Familias con hermanos de distinto género (más hijos, más cuota): 38 % de falsas alarmas,
  aunque también tienen más mora real (28 % vs 16 %).
- Género X: 34 casos y 2 morosos; sin muestra suficiente.

Mitigación: el score nunca sanciona; una falsa alarma solo significa un recordatorio
preventivo o una oferta de plan, y una persona decide. Re-auditar con datos reales del piloto.

## Priorización por capacidad de colecturía
`GET /riesgo/top?n=25` devuelve las 25 familias a contactar primero (solo amarillo/rojo,
orden: nivel → probabilidad → código). Así la lista se ajusta a cuántas llamadas puede hacer
colecturía, en vez de depender solo de un umbral fijo. Puro: `riesgo.priorizar(evaluaciones, n)`.

## Señales de comportamiento (reglas, sin entrenar)
Campos opcionales de `MesFamilia` que el backend llena cuando tenga el dato:

| Campo | Factor | ¿Sube VERDE → AMARILLO? |
|---|---|---|
| `promesa_incumplida` | `PROMESA_INCUMPLIDA` | Sí |
| `abono_parcial` (últimos 2 meses) | `ABONO_PARCIAL` | Sí |
| `dia_pago_max` (antes pagaba ≤ día 5, ahora día 8–10) | `PAGO_AL_LIMITE` | **No por defecto** |

`PAGO_AL_LIMITE` se probó con el dataset: subió 34 familias y **ninguna** fue morosa (los días
de pago del dataset son aleatorios), por eso queda solo como factor explicativo. Se activa con
`"reglas": {"pago_al_limite_sube_nivel": true}` en `modelo_mora.json` tras validarla con datos
reales. Las reglas nunca bajan el nivel; `ajuste_regla` indica cuál actuó.

## Integración con el backend (`app/domain`)
`riesgo.py` es **puro** (solo biblioteca estándar, montos en `Decimal`) para cumplir `AGENTS.md`;
un test lo garantiza. El backend no necesita sklearn ni pandas:

```python
from decimal import Decimal
import json
from riesgo import MesFamilia, evaluar, debe_alertar

params = json.load(open("modelo_mora.json"))  # generado por train.py
hist = [MesFamilia("2025-12", vencido=False, tardio=True, valor_total=Decimal("370.00"), hijos=2), ...]
ev = evaluar(hist, params)  # -> prob_mora, score 0-100, nivel VERDE|AMARILLO|ROJO,
#    accion_sugerida, factores [(code, texto)], modelo_version
if debe_alertar(nivel_guardado, ev.nivel):  # solo si el riesgo SUBE
    ...  # outbox -> evento risk.alert a n8n
```

`ev` incluye además `prob_no_pago` (modelo de no pago, para caja) y `confianza`
(`BAJA` ≤ 2 meses de historial, `MEDIA` 3–4, `ALTA` ≥ 5).

Códigos de razón estables: `PAGOS_TARDIOS`, `MESES_VENCIDOS`, `TENDENCIA_CRECIENTE`,
`ULTIMO_MES_ATRASADO`, `PAGO_AL_LIMITE`, `PROMESA_INCUMPLIDA`, `ABONO_PARCIAL`,
`VARIOS_HERMANOS`, `HISTORIAL_CORTO`, `MORA_ACUMULADA`, `HISTORIAL_PUNTUAL`.

Otras funciones puras para el backend:
- `como_risk_assessment(ev)`: el dict con la forma de la tabla `risk_assessment` de `feat/backend`
  (`score`, `traffic_light`, `model_version`, `features`, `reasons`).
- `contrafactual()` y `meta_para_bajar()`: la meta concreta para la familia.
- `en_grupo_control()`: el A/B del piloto.
- `POLITICA_CONTACTO`: el horario y los límites de cobranza (LODC art. 49).
- `revision_humana` en la evaluación: hay 3 o más pensiones vencidas y la gestión la decide una
  persona (LOEI / LOPDP art. 20).

Demo en vivo: `python -m src.scoring.demo REP-131 --dia 5`.
Validación externa: `python -m src.scoring.validacion_externa ../datos_mora_v6.csv`. Guardar `modelo_version`
en `RISK_ASSESSMENT` para auditar qué modelo calculó cada score.

Un `MesFamilia` es un mes **cerrado**: `tardio` = alguna pensión pagada después del día 10;
`vencido` = alguna pensión sin pagar. Pasar solo meses anteriores al mes que se quiere predecir.

## Uso (desde la raíz del repo)
```bash
pip install -r src/scoring/requirements.txt
python -m src.scoring.train          # entrena y genera models/modelo_mora.json + metricas.json
python -m src.scoring.predict        # imprime proyección y top 10
uvicorn src.scoring.api:app --port 8000
```
Pruebas y estilo: `pip install -r src/scoring/requirements-dev.txt && pytest src/scoring && ruff check src/scoring`

Docker: `docker build -f src/scoring/Dockerfile -t edumatch-scoring .` → puerto 8000.

## Endpoints
Errores en `application/problem+json` con `code` estable (p. ej. `FAMILIA_NO_ENCONTRADA`).

| Método | Ruta | Uso |
|---|---|---|
| GET | `/health` | estado |
| GET | `/scores?semaforo=rojo` | todas las familias (filtro opcional) |
| GET | `/scores/{REP-###}` | una familia (chatbot / panel) |
| GET | `/riesgo/top?n=10` | "¿qué familias están en riesgo esta semana?" (n = capacidad de colecturía) |
| GET | `/proyeccion/meses?n_meses=5` | recaudo esperado feb–jun con rango 90 % (Monte Carlo) |
| GET | `/roi?capacidad=25&efectividad=0.09` | USD de no pago evitados vs. contactar al azar (sensibilidad 3/9/15 %) |
| GET | `/capacidad-optima` | cuántas familias conviene contactar según costo y efectividad |
| GET | `/equidad` | auditoría de equidad por género, NEE y beca |
| GET | `/proyeccion` | proyección de recaudo del mes para dirección |
| POST | `/recalcular` | recalcula con el historial conciliado `{pensiones:[{codigo_estudiante, mes, valor, estado, fecha_pago}], eventos:[{representante_codigo, mes, promesa_incumplida, abono_parcial}]}` (eventos opcionales) |
| GET | `/panel-rector` | panel del rector (secciones A–F) en una llamada; contrato en `docs/ml/panel-rector.md` |
| GET | `/simular-planes?pct=0.2&aceptacion=0.5` | ¿qué pasa si ofrecemos planes de pago al X % con más riesgo? (supuestos en la respuesta) |
| GET | `/simular-planes/sensibilidad` | beneficio neto para 10/20/30 % × aceptación 30/50/70 % |
| GET | `/retiro?min_nivel=MEDIO` | familias en riesgo de retiro y pensiones en juego (heurístico) |
| GET | `/simular-politica?cobertura=AMARILLO,ROJO&canal=whatsapp&descuento=0` | ¿qué pasa si...? resto del año sin acción vs con la política |
| POST | `/comprobantes/evaluar` | score 0–100 del comprobante con códigos de razón (campos OCR + contexto + imagen opcional) |
| GET | `/comprobantes/reporte` | medición del detector en el set sintético |
| GET | `/chatbot/herramientas` | definiciones de herramientas (function calling) por perfil |
| POST | `/chatbot/ejecutar` | ejecuta una herramienta: `{nombre, perfil, argumentos}` (403 si el perfil no puede) |
| POST | `/entrenar` | reentrena y devuelve métricas |

## Límites
Datos sintéticos de solo 5 meses y 204 familias: el AUC tiene un IC95 de ±0.07. El score prioriza
contacto preventivo; nunca sanciona ni decide solo — una persona aprueba cualquier acción.
