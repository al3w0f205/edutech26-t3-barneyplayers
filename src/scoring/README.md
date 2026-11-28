# Servicio de Scoring de Mora (EduMatch · capa 2)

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

## Integración con el backend (`app/domain`)
`riesgo.py` es **puro** (solo biblioteca estándar, montos en `Decimal`) para cumplir `AGENTS.md`;
un test lo garantiza. El backend no necesita sklearn ni pandas:

```python
from decimal import Decimal
import json
from riesgo import MesFamilia, evaluar, debe_alertar

params = json.load(open("modelo_mora.json"))          # generado por train.py
hist = [MesFamilia("2025-12", vencido=False, tardio=True, valor_total=Decimal("370.00"), hijos=2), ...]
ev = evaluar(hist, params)        # -> prob_mora, score 0-100, nivel VERDE|AMARILLO|ROJO,
                                  #    accion_sugerida, factores [(code, texto)], modelo_version
if debe_alertar(nivel_guardado, ev.nivel):   # solo si el riesgo SUBE
    ...  # outbox -> evento risk.alert a n8n
```

Códigos de razón estables: `PAGOS_TARDIOS`, `MESES_VENCIDOS`, `TENDENCIA_CRECIENTE`,
`ULTIMO_MES_ATRASADO`, `VARIOS_HERMANOS`, `HISTORIAL_PUNTUAL`. Guardar `modelo_version`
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
| Método | Ruta | Uso |
|---|---|---|
| GET | `/health` | estado |
| GET | `/scores?semaforo=rojo` | todas las familias (filtro opcional) |
| GET | `/scores/{REP-###}` | una familia (chatbot / panel) |
| GET | `/riesgo/top?n=10` | "¿qué familias están en riesgo esta semana?" |
| GET | `/proyeccion` | proyección de recaudo del mes para dirección |
| POST | `/recalcular` | recalcula con el historial conciliado `{pensiones:[{codigo_estudiante, mes, valor, estado, fecha_pago}]}` |
| POST | `/entrenar` | reentrena y devuelve métricas |

## Límites
Datos sintéticos de solo 5 meses y 204 familias: el AUC tiene un IC95 de ±0.07. El score prioriza
contacto preventivo; nunca sanciona ni decide solo — una persona aprueba cualquier acción.
