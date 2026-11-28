# Servicio de Scoring de Mora (EduMatch · capa 2)

Score de riesgo explicable por familia (`REP-###`): probabilidad de pagar después del día 10 o
quedar vencida el **próximo mes**, semáforo verde/amarillo/rojo, factores y acción sugerida. Sin LLM.

## Modelo
1. **Score Beta-Binomial** (riesgo histórico suavizado):
   `score_bayes = (meses_malos + k·tasa_colegio) / (meses_observados + k)`, con `k = 2`.
   Una familia sin historial parte de la tasa del colegio; no se castiga un único atraso.
2. **Regresión logística calibrada** (sin `class_weight`) sobre `score_bayes`, nº de hermanos,
   valor total mensual y si el último mes no pagó a tiempo.
3. Semáforo: rojo ≥ 40 %, amarillo ≥ 20 %, verde < 20 %.

Variables excluidas a propósito (scoring responsable): género, necesidad educativa, curso, beca,
notas y asistencia. Además, en el análisis no aportaron señal.

## Validación (walk-forward, sin fuga temporal)
Entrena con los meses pasados y predice el siguiente; test dic-2025 y ene-2026 (408 familia-mes).
Resultados en `models/metricas.json` (se regeneran con `train`).

## Uso (desde la raíz del repo)
```bash
pip install -r src/scoring/requirements.txt
python -m src.scoring.train          # entrena y guarda src/scoring/models/
python -m src.scoring.predict        # imprime proyección y top 10
uvicorn src.scoring.api:app --port 8000
```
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
