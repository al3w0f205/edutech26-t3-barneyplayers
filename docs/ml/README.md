# ML · Scoring de mora (EduMatch, capa 2)

Rama: `beltranfuego` · Responsable: Arthur Beltrán (`@beltranfuego`) · Código: `src/scoring/`

## Qué hace
Para cada familia (`REP-###`) predice el mes siguiente:
- `prob_mora`: probabilidad de pagar tarde o no pagar. Define el semáforo y la prioridad de contacto.
- `prob_no_pago`: probabilidad de dejar la pensión vencida. Se usa en la proyección de caja.
- Los factores que explican el score, con códigos estables. También una meta para bajar de nivel
  ("si paga a tiempo este mes, su score baja de 82 a 75"), la confianza y la acción sugerida.
- La proyección de recaudo del mes y de febrero a junio, el ROI de los contactos y la capacidad óptima.
- La auditoría de equidad por género, necesidad educativa y beca. Estos datos se usan **solo** para
  auditar: nunca entran al modelo.

No usa LLM. Son dos regresiones logísticas sobre un score bayesiano, exportadas a JSON y evaluadas
con Python puro (`riesgo.py`), que el backend puede copiar a `app/domain`.

Documentos:
- [`src/scoring/MODEL_CARD.md`](../../src/scoring/MODEL_CARD.md): ficha del modelo (métricas, límites, equidad).
- [`src/scoring/README.md`](../../src/scoring/README.md): detalle técnico e integración.
- [`investigacion.md`](investigacion.md): investigación de soporte (Ecuador, tesis, regulación, literatura verificada, simulaciones).
- [`pitch.md`](pitch.md): números y respuestas para el pitch.

## Cómo se ejecuta
```bash
pip install -r src/scoring/requirements-dev.txt
python -m src.scoring.train          # entrena y genera models/modelo_mora.json + metricas.json
python -m src.scoring.equidad        # auditoría → models/equidad.json
python -m src.scoring.demo           # demo en vivo: llega el pago de REP-131 y se recalcula
python -m src.scoring.experimentos   # simulaciones: curva de aprendizaje, robustez, A/B del piloto
pytest src/scoring && ruff check src/scoring && mypy --strict src/scoring/riesgo.py
uvicorn src.scoring.api:app --port 8000
```
Docker (lo usa infra con el perfil `scoring`): `docker build -f src/scoring/Dockerfile .`.
Escucha en `0.0.0.0:8000`. Caddy lo publica en `/scoring/*` (solo GET) y recorta el prefijo
`/scoring`. El backend lo llama por la red interna con `SCORING_URL=http://scoring:8000`.

No necesita variables de entorno ni base de datos: lee el CSV oficial de
`data/dataset-ficticio-colegio/` o el historial que le envía el backend en `POST /recalcular`.

## Qué expone
| Método | Ruta | Para quién |
|---|---|---|
| GET | `/health` | infra |
| GET | `/scores?semaforo=rojo` · `/scores/{REP}` | panel, chatbot |
| GET | `/riesgo/top?n=25` | colecturía ("¿a quién llamo hoy?") |
| GET | `/proyeccion` · `/proyeccion/meses` | dirección |
| GET | `/roi` · `/capacidad-optima` | pitch / dirección |
| GET | `/equidad` | auditoría |
| POST | `/recalcular` | backend, interno: historial conciliado → scores |
| POST | `/entrenar` | interno |

## Resultados clave
Validación walk-forward sobre el dataset oficial, en diciembre 2025 y enero 2026:

| Métrica | Resultado |
|---|---|
| Recall@top-20 % | **49 %**, contra 20 % al azar |
| AUC | **0.75** (IC95 0.68–0.81) |
| Calibración del no pago | 7.5 % predicho vs 7.4 % real |
| Validación externa (entrenado solo con 100k casos sintéticos, evaluado en el colegio) | AUC 0.743: el enfoque generaliza |
| Proyección febrero–junio | 91.4 % de cobro |
| ROI (25 contactos, efectividad del 9 %) | 2.2 veces más dinero evitado que contactar al azar (USD 83/mes; rango 28–138 con 3–15 %) |

## Lo que consume del backend (pendiente de integrar)
El backend envía el historial conciliado a `POST /recalcular`, o copia `riesgo.py` más
`modelo_mora.json` y llama a `evaluar()`. `riesgo.como_risk_assessment(ev)` devuelve el dict con
la forma exacta de la tabla `risk_assessment` de la rama `feat/backend` (`score`, `traffic_light`,
`model_version`, `features`, `reasons`), listo para insertar. Una `Promise` en estado incumplido
se pasa como `promesa_incumplida=True` en el `MesFamilia` de ese mes. Debe guardar `modelo_version` y
emitir `risk.alert` cuando `debe_alertar()` sea verdadero. También debe respetar `POLITICA_CONTACTO`
(LODC art. 49) y `revision_humana` (LOPDP art. 20). Los campos opcionales `promesa_incumplida`,
`abono_parcial` y `dia_pago_max` se llenan cuando el backend registre esos eventos.
