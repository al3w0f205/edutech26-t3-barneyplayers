# Integración Backend + Infraestructura + ML (`integration/backend-infra-ml`)

Documento de referencia de la rama intermedia **`integration/backend-infra-ml`**, creada para integrar la rama de Machine Learning (`beltranfuego`) sobre la integración previa de backend e infraestructura (`integration/backend-infra`), antes de su paso final a `main`.

---

## 1. Trazabilidad de ramas y merges

| Rama / Referencia | Commit integrado | Rol en esta integración |
|---|---|---|
| `integration/backend-infra` | `5565115` | Base intermedia (`origin/main` `7c9f176` + `origin/feat/backend` `fa4875f` + `origin/infra` `7fb71c7`) |
| `origin/beltranfuego` | `b1a7b8b` | Microservicio de scoring y prescripción de mora (`src/scoring/`), documentación ML (`docs/ml/`) y actualizaciones en `AI_USAGE.md` y `PRIOR_WORK.md` |

**Notas del historial:**
- El merge de `origin/beltranfuego` (`b1a7b8b`) en `integration/backend-infra-ml` se realizó con `--no-ff` (`7a281a8`) y **cero conflictos** (34 archivos nuevos/actualizados, +4,162 líneas).
- Se mantuvieron intactas las ramas `main`, `feat/backend`, `infra`, `beltranfuego` e `integration/backend-infra`.

---

## 2. Qué aporta la rama `beltranfuego` (`src/scoring/` y `docs/ml/`)

### Servicio FastAPI de Scoring y Prescripción (`src/scoring/`)
- **Modelo predictivo portable (sin LLM ni pickle):** dos regresiones logísticas sobre score Beta-Binomial exportadas a JSON (`src/scoring/models/modelo_mora.json`) y evaluadas en Python puro (`src/scoring/riesgo.py`, con `Decimal` y códigos de razón estables).
  - Predice `prob_mora` (semáforo y prioridad de contacto) y `prob_no_pago` (proyección de caja).
  - Incluye `riesgo.como_risk_assessment(ev)` compatible con la forma de la tabla `risk_assessment` del backend (`score`, `traffic_light`, `model_version`, `features`, `reasons`).
- **Capa prescriptiva (`src/scoring/prescripcion.py`):**
  - `mejor_accion`: compara valor esperado (dinero evitado menos costo del canal: sin acción, WhatsApp, llamada, descuento) y calcula planes de pago asequibles deterministas.
  - `riesgo_retiro`: indicador heurístico para acompañamiento preventivo (no sancionador).
- **Simulador de políticas y proyecciones (`src/scoring/proyeccion.py`, `simulador.py`):** proyección de recaudo febrero–junio, ROI de contactos, capacidad óptima por canal y simulación "¿qué pasa si...?" con Monte Carlo pareado.
- **Herramientas de chatbot por perfil (`src/scoring/chatbot.py`):** *function calling* de solo lectura; los representantes nunca ven su semáforo, score ni riesgo de retiro (solo pensión, vencimiento, deuda y planes disponibles).
- **Auditoría de equidad y monitoreo (`src/scoring/equidad.py`, `monitoreo.py`, `validacion_externa.py`):** auditoría por género, NEE y beca (regla de los 4/5; variables sensibles nunca entran al modelo) y monitoreo de degradación (AUC/calibración).
- **Contenedorización (`src/scoring/Dockerfile`):** `python:3.12-slim`, entrena y genera `modelo_mora.json` y `equidad.json` en build, y expone `uvicorn src.scoring.api:app --host 0.0.0.0 --port 8000`.
- **Documentación ML:** [docs/ml/README.md](../ml/README.md), [docs/ml/investigacion.md](../ml/investigacion.md), [docs/ml/pitch.md](../ml/pitch.md), [src/scoring/MODEL_CARD.md](../../src/scoring/MODEL_CARD.md) y [src/scoring/README.md](../../src/scoring/README.md).

---

## 3. Encaje con Infraestructura y Backend

| Capa | Integración actual |
|---|---|
| **Docker Compose (`docker-compose.yml`)** | Ya define el servicio `scoring` bajo `profiles: [scoring]`, construyendo desde `context: .` con `dockerfile: src/scoring/Dockerfile`, expuesto internamente en `:8000` dentro de la red `internal`. |
| **Caddy (`infra/caddy/Caddyfile`)** | Publica `/scoring/*` (recortando `/scoring`) hacia `scoring:8000` solo para `GET`/`HEAD`. Los endpoints `POST` (`/recalcular`, `/entrenar`, `/chatbot/ejecutar`) quedan bloqueados desde fuera (`405`) y accesibles solo por la red interna. |
| **n8n (`docker-compose.yml`)** | Ya recibe `EDUMATCH_SCORING_URL=http://scoring:8000`. |
| **Backend (`src/backend/`)** | Aún calcula el riesgo con su motor de reglas local (`app/domain/risk.py`). El contrato para conectar ambos servicios (`POST http://scoring:8000/recalcular` o uso directo de `riesgo.py` + `modelo_mora.json` vía `como_risk_assessment`) ya está listo en `src/scoring/`. |

### Puntos técnicos detectados para la siguiente iteración (cableado runtime)
1. **Variable `SCORING_URL` en `docker-compose.yml`:** aunque [docs/infra/README.md](../infra/README.md) y [docs/ml/README.md](../ml/README.md) referencian `SCORING_URL=http://scoring:8000` para el backend, aún falta declararla en `&backend-environment` cuando el backend implemente el adaptador HTTP hacia `scoring:8000`.
2. **Integración de `POST /recalcular` y `/chatbot/ejecutar`:** queda pendiente conectar el servicio de riesgo y el chat del backend con `scoring:8000` (o importar `riesgo.py` en `app/domain`) y emitir `risk.alert` desde la evaluación ML.

---

## 4. Cómo levantar el stack integrado (Base + Backend + ML)

```bash
# 1. Ubicarse en la rama de integración completa
git checkout integration/backend-infra-ml

# 2. Generar .env local (solo si no existe)
infra/scripts/gen-env.sh

# 3. Levantar base + backend + scoring
docker compose --profile backend --profile scoring up -d --build

# 4. (Opcional, demo con datos sintéticos) Ejecutar seed idempotente
docker compose --profile backend --profile seed run --rm backend-seed

# 5. Verificaciones vía Caddy
curl -fsS http://localhost/healthz
curl -fsS http://localhost/api/v1/ready
curl -fsS http://localhost/scoring/health
curl -fsS "http://localhost/scoring/riesgo/top?n=5"
```

---

## 5. Verificación ejecutada en esta rama

| Área | Verificación | Resultado |
|---|---|---|
| **Infra + Compose** | `docker compose --profile backend --profile seed --profile scoring config --quiet` | OK (`exit 0` con variables requeridas definidas) |
| **ML (`src/scoring`)** | `pytest src/scoring/tests -q` | OK (`44 passed in 44.78s`) |
| **ML (`src/scoring`)** | `ruff check --config src/scoring/ruff.toml src/scoring` | OK (`All checks passed!`) |
| **ML (`src/scoring`)** | `ruff format --check --config src/scoring/ruff.toml src/scoring` | OK (`19 files already formatted`) |
| **Backend (`src/backend`)** | Heredado sin cambios de `integration/backend-infra` (`ruff`, `mypy --strict`, `pytest`) | OK (`17 passed`, ver [backend-infra.md](backend-infra.md)) |

---

## 6. Documentación relacionada
- Integración previa Backend + Infra: [backend-infra.md](backend-infra.md)
- Documentación de ML: [docs/ml/README.md](../ml/README.md)
- Documentación de Backend: [docs/backend/README.md](../backend/README.md)
- Documentación de Infraestructura: [docs/infra/README.md](../infra/README.md)
