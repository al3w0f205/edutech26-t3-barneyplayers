# Integración Backend + Infraestructura (`integration/backend-infra`)

Documento de referencia de la rama intermedia **`integration/backend-infra`**, creada para integrar y validar en conjunto las ramas `feat/backend` e `infra` antes de su integración final a `main`.

---

## 1. Trazabilidad de ramas y merges

| Rama / Referencia | Commit integrado | Rol en esta integración |
|---|---|---|
| `origin/main` | `7c9f176` | Base común (incluye workflow de conflictos `pr-conflicts.yml`) |
| `origin/feat/backend` | `fa4875f` | Backend FastAPI, PostgreSQL 16 + Alembic, ledger, conciliación, planes, riesgo, reportes, chat, notificaciones y pruebas |
| `origin/infra` | `7fb71c7` | Docker Compose multi-perfil, Caddy, PostgreSQL + pgvector, n8n, servicios `backend-migrate`/`backend-seed`/`backend`/`backend-worker` y scripts operativos |

**Notas del historial:**
- La rama `integration/backend-infra` partió de `origin/main` (`7c9f176`) e incorporó explícitamente `origin/feat/backend` (`fa4875f`) y `origin/infra` (`7fb71c7`) mediante commits de merge (`--no-ff`), sin conflictos.
- `origin/infra` ya contenía un merge previo de `origin/feat/backend` (`fd422a0`) más el ajuste `9568432` para migraciones automáticas y seed idempotente en Docker (`src/backend/Dockerfile`, `src/backend/scripts/seed.py`, `docker-compose.yml`, `infra/scripts/gen-env.sh`, `docs/infra/README.md`).
- No se modificaron archivos protegidos de la raíz (`README.md`, `AI_USAGE.md`, `PRIOR_WORK.md`, `LICENSE`, `.gitignore`) ni el dataset en `data/` durante esta integración.

---

## 2. Qué aporta cada rama en el stack integrado

### Desde `feat/backend` (`src/backend/` y `docs/backend/`)
- **API REST FastAPI** bajo `/api/v1` (puerto interno `8000`) con autenticación JWT + `SERVICE_API_KEY`, errores `application/problem+json` e idempotencia (`Idempotency-Key` + restricciones `UNIQUE`).
- **Esquema PostgreSQL 16 + Alembic** (`src/backend/alembic/versions/0001_initial.py`, `0002_guardian_email.py`) con aislamiento `school_id`, `UUID`, `NUMERIC(12,2)` y ledger inmutable (`charge`, `payment`, `payment_allocation`).
- **Módulos funcionales:** ingesta de comprobantes y extractos CSV, motor determinista de conciliación, revisión humana, predicción de riesgo por reglas, planes de pago, promesas de pago, reportes, chatbot (DeepSeek configurable) y notificaciones SMTP.
- **Worker de outbox** (`python -m app.workers`) y scripts operativos (`scripts/seed.py`, `scripts/cleanup_files.py`, `scripts/reconcile_promises.py`, `scripts/smoke.py`).
- **CI del backend:** `.github/workflows/backend.yml`.

### Desde `infra` (`docker-compose.yml`, `infra/`, `docs/infra/`)
- **Orquestación por perfiles** en `docker-compose.yml`:
  - Base (siempre): `postgres` (`pgvector/pgvector:0.8.7-pg16`), `n8n` (`n8nio/n8n:2.49.8`, base separada `n8n`), `caddy` (`caddy:2.11.9-alpine`).
  - Perfil `backend`: `backend-migrate` (`alembic upgrade head`), `backend` (API `:8000`), `backend-worker` (outbox).
  - Perfil `seed`: `backend-seed` (`python -m scripts.seed`, ejecución manual e idempotente sobre `/data/dataset-ficticio-colegio`).
  - Otros perfiles disponibles: `frontend`, `scoring` (ML), `tunnel` (Cloudflare).
- **Reverse proxy Caddy (`infra/caddy/Caddyfile`):**
  - `GET /healthz` → respuesta directa de Caddy (`{"ok":true}`).
  - `/api/*` → `backend:8000` (sin recortar `/api`).
  - `/webhook/*`, `/webhook-test/*` → `n8n:5678`.
  - `/scoring/*` → `scoring:8000` (recorta `/scoring`).
  - `/` → `frontend:3000`.
  - `:5678` → editor de n8n.
- **Seguridad y operación:** PostgreSQL solo en red interna `internal`; volumen compartido `receipt_files` (`/app/files`) entre API y worker; dataset `./data` montado solo lectura en `/data`; scripts `infra/scripts/gen-env.sh` y `infra/scripts/backup.sh`.
- **CI de conflictos en PR a `main`:** `.github/workflows/pr-conflicts.yml`.

---

## 3. Variables de entorno requeridas

1. **Generadas automáticamente por `infra/scripts/gen-env.sh`** (crea `.env` con permisos `600`, no sobrescribe si ya existe):
   - Base de datos y n8n: `POSTGRES_PASSWORD`, `N8N_DB_PASSWORD`, `N8N_ENCRYPTION_KEY`.
   - Backend y seed: `APP_ENV`, `JWT_SECRET`, `SERVICE_API_KEY`, `WEBHOOK_HMAC_SECRET`, `SEED_ADMIN_PASSWORD`, `N8N_WEBHOOK_URL`.
2. **A completar manualmente en `.env` antes de demo completa o producción:**
   - `N8N_WEBHOOK_URL` (webhook OCR real de n8n; por defecto apunta a `http://n8n:5678/webhook/edumatch-ocr`).
   - `DEEPSEEK_API_KEY` (chatbot).
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS` (notificaciones por correo).
   - En despliegue detrás de túnel HTTPS: `N8N_EDITOR_BASE_URL`, `PUBLIC_WEBHOOK_URL`, `N8N_PROTOCOL=https`, `N8N_SECURE_COOKIE=true`, `CORS_ORIGINS`.

> **Importante:** Nunca commitear `.env` ni secretos reales.

---

## 4. Cómo levantar y verificar la integración

```bash
# 1. Ubicarse en la rama de integración
git checkout integration/backend-infra

# 2. Generar .env local con secretos aleatorios (solo si no existe)
infra/scripts/gen-env.sh

# 3. Levantar infraestructura base + migraciones + API + worker
docker compose --profile backend up -d --build

# 4. (Opcional, solo demo con datos sintéticos) Ejecutar seed idempotente
docker compose --profile backend --profile seed run --rm backend-seed

# 5. Verificar salud y carga
curl -fsS http://localhost/healthz
curl -fsS http://localhost/api/v1/health
curl -fsS http://localhost/api/v1/ready
docker compose exec postgres psql -U edumatch -d edumatch -c "SELECT count(*) FROM student;"
```

Para ejecutar la suite de calidad local del backend (requiere `uv` y Docker activo para `testcontainers`):

```bash
cd src/backend
uv run ruff check
uv run ruff format --check
uv run mypy --strict app
uv run pytest -q
```

---

## 5. Verificación ejecutada en esta rama

Ejecutado sobre `integration/backend-infra` tras integrar `origin/feat/backend` y `origin/infra`:

| Verificación | Comando | Resultado |
|---|---|---|
| Lint Python | `uv run ruff check` | OK (`All checks passed!`) |
| Formato Python | `uv run ruff format --check` | OK (`73 files already formatted`) |
| Tipado estricto | `uv run mypy --strict app` | OK (`Success: no issues found in 54 source files`) |
| Pruebas (incl. PostgreSQL con `testcontainers`) | `uv run pytest -q` | OK (`17 passed in 24.15s`) |
| Sintaxis Docker Compose (perfiles `backend` + `seed`) | `docker compose --profile backend --profile seed config --quiet` | OK (validado con variables requeridas definidas) |

---

## 6. Documentación relacionada y pendientes antes de merge a `main`

- **Backend:** [docs/backend/README.md](../backend/README.md), [docs/backend/CONTRACT.md](../backend/CONTRACT.md), [docs/backend/frontend-api.md](../backend/frontend-api.md), [docs/backend/openapi.json](../backend/openapi.json), [docs/backend/audit.md](../backend/audit.md).
- **Infraestructura:** [docs/infra/README.md](../infra/README.md).
- **Borradores de actualización de documentos compartidos:** revisar [docs/drafts/NOTAS_CAMBIOS.md](../drafts/NOTAS_CAMBIOS.md), [docs/drafts/AI_USAGE_backend.md](../drafts/AI_USAGE_backend.md) y [docs/drafts/PRIOR_WORK_backend.md](../drafts/PRIOR_WORK_backend.md) antes de actualizar `README.md`, `AI_USAGE.md` y `PRIOR_WORK.md` en `main`.
- **Pendiente fuera de esta rama:** integrar `frontend`, `scoring` (`beltranfuego`) y el workflow exportado de OCR en `n8n/`.
