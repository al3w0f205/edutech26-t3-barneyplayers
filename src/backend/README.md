# Backend EduMatch

Requiere Python 3.12, uv y PostgreSQL 16. El OCR se ejecuta en n8n; este servicio recibe
extracciones firmadas y concilia contra movimientos bancarios reales.

```powershell
docker compose -f compose.dev.yml up -d
uv sync --frozen
uv run alembic upgrade head
$env:SEED_ADMIN_PASSWORD='un-valor-local-de-al-menos-12-caracteres'
uv run python -m scripts.seed
uv run uvicorn app.main:app --reload
```

El worker de eventos salientes se ejecuta aparte con `uv run python -m app.workers`.
La documentación OpenAPI está en `/docs` y `/openapi.json`.
