# Contrato de integración · Backend

## Arranque

Desde `src/backend/`: `uv sync --frozen`, `docker compose -f compose.dev.yml up -d`,
`uv run alembic upgrade head`, `uv run uvicorn app.main:app --host 0.0.0.0 --port 8000`.
Ejecutar **otro proceso** de la misma imagen con `uv run python -m app.workers`.
La imagen se construye con `docker build -t edumatch-backend src/backend`. En Docker se
debe asignar un `DATABASE_URL` con hostname del servicio PostgreSQL, y persistir el
volumen `FILE_STORE_PATH`. Antes del arranque de API y worker, ejecutar la migración.

`GET /health` devuelve `{"status":"ok"}` sin tocar la base. `GET /ready` devuelve
`{"status":"ready"}` cuando PostgreSQL responde y `503` con `DATABASE_UNAVAILABLE`
en caso contrario. Publicar la API detrás de un proxy HTTPS; no exponer PostgreSQL.
Realizar respaldos diarios de PostgreSQL y del almacén de comprobantes.

## Variables de entorno

| Variable | Uso | Obligatoria en producción | Secreto | Ejemplo |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | PostgreSQL con `postgresql+psycopg` | Sí | Sí | `postgresql+psycopg://user:pass@postgres:5432/edumatch` |
| `APP_ENV` | `development` o `production` | Sí | No | `production` |
| `JWT_SECRET` | Firma JWT, mínimo 32 caracteres | Sí | Sí | `<aleatorio>` |
| `SERVICE_API_KEY` | Credencial de n8n | Sí | Sí | `<aleatorio>` |
| `WEBHOOK_HMAC_SECRET` | Firma de mensajes hacia y desde n8n | Sí | Sí | `<aleatorio>` |
| `FILE_STORE_PATH` | Volumen persistente de comprobantes | Sí | No | `/app/files` |
| `N8N_WEBHOOK_URL` | URL del webhook OCR de n8n | Sí | No | `https://n8n.example/webhook/ocr` |
| `OCR_CONFIDENCE_THRESHOLD` | Umbral por defecto; el colegio puede sobrescribirlo | No | No | `0.85` |
| `MAX_UPLOAD_BYTES` | Tamaño máximo del comprobante | No | No | `10485760` |
| `CORS_ORIGINS` | Orígenes web separados por coma | Sí | No | `https://app.example` |
| `SMTP_HOST`, `SMTP_PORT` | Servidor de correo | Sí | No | `smtp.example:587` |
| `SMTP_USER`, `SMTP_PASSWORD` | Autenticación SMTP | Según servidor | Sí | `<credenciales>` |
| `SMTP_FROM`, `SMTP_STARTTLS` | Remitente y TLS | Sí | No | `cobros@example.test`, `true` |
| `DEEPSEEK_API_KEY` | Chatbot | Sí para chat | Sí | `<clave>` |
| `DEEPSEEK_MODEL` | Modelo configurable | No | No | `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | Endpoint API | No | No | `https://api.deepseek.com` |
| `DEEPSEEK_DAILY_BUDGET_USD` | Reserva máxima diaria por colegio | No | No | `1.00` |
| `SEED_ADMIN_PASSWORD` | Contraseña del usuario demo, solo durante seed | Solo demo | Sí | `<12+ caracteres>` |

## Contrato OCR de n8n

n8n **solo** extrae campos; el backend decide estados, conciliación y dinero. El worker
envía `receipt.received` a `N8N_WEBHOOK_URL` mediante POST JSON:

```json
{"event_id":"<uuid>","schema_version":1,"school_id":"<uuid>","type":"receipt.received","occurred_at":"<UTC>","payload":{"receipt_id":"<uuid>","school_id":"<uuid>"}}
```

Cabeceras: `X-Event-Id`, `X-Event-Type`, `X-Timestamp` (segundos Unix) y
`X-Signature: sha256=<hex>`. La firma es `HMAC-SHA256(WEBHOOK_HMAC_SECRET,
X-Timestamp + "." + bytes exactos del cuerpo)`. n8n debe verificarla y deduplicar por
`event_id`. El worker reintenta con backoff exponencial y jitter, hasta 8 intentos;
después el evento queda `DEAD` y un administrador lo reintenta por API.

n8n descarga el archivo con `GET /api/v1/receipts/{receipt_id}/file` y devuelve el
resultado con `POST /api/v1/receipts/{receipt_id}/extraction`:

```json
{"bank":"Banco Pichincha","reference":"TRX-20260190","date":"2026-01-27","amount":"185.00","sender":"REP-013","confidence":"0.99","model":"<modelo-Gemini-configurado>","prompt_version":"v1","tokens":300,"latency_ms":1200}
```

Para ambas peticiones incluir `X-API-Key`, `X-School-Id`, `X-Timestamp` y `X-Signature`.
La firma de entrada es `HMAC-SHA256(WEBHOOK_HMAC_SECRET, X-Timestamp + "." +
X-School-Id + "." + bytes exactos del cuerpo)`. Para GET, el cuerpo es vacío. La marca
de tiempo admite ±5 minutos. `X-API-Key` debe igualar `SERVICE_API_KEY`. Si el OCR no
puede leer un campo, enviar `null`; nunca inventar. El backend responde con
`{"receipt_id":"<uuid>","state":"MATCHED|PENDING_STATEMENT|NEEDS_REVIEW"}`.

Nombres de banco y referencia deben coincidir exactamente con el CSV importado. n8n
puede reintentar la misma extracción: el backend conserva la primera versión procesada.
No enviar claves de Gemini al backend. La rotación de claves, cuotas y manejo de `429`
pertenecen al workflow OCR. Las claves de un mismo proyecto de Google comparten cuota.

## Frontend, SMTP y DeepSeek

El frontend usa JWT y el esquema OpenAPI publicado en `main` bajo `docs/backend/`.
Las rutas principales son `/api/v1/auth/*`, `/families/*`, `/receipts/*`,
`/review-queue/*`, `/statements`, `/payment-plans/*`, `/risk/*`, `/reports/*` y `/chat`.
Errores: `application/problem+json` con `code` estable. Para escrituras financieras
enviar `Idempotency-Key` único por operación y repetir el mismo valor en reintentos.

El worker SMTP envía avisos de conciliación, rechazo y planes a `guardian.email`.
El seed usa correos `@example.test`, aptos para un servidor de captura local. El chat
usa `deepseek-flash` solo para redactar respuestas sobre datos ya consultados y
filtrados por colegio y familia; no ejecuta SQL ni decide pagos. No enviar datos
personales reales a proveedores externos en esta demo.

## Operación programada

- Recalcular riesgo a diario: `POST /api/v1/risk/recompute` con token `ADMIN`.
- Limpiar archivos conciliados o rechazados con más de 30 días: `uv run python -m scripts.cleanup_files` diario.
- Actualizar promesas vencidas: `uv run python -m scripts.reconcile_promises` diario.
- Revisar outbox: `GET /api/v1/ops/outbox`; reintentar un evento `DEAD` con
  `POST /api/v1/ops/outbox/{id}/retry` y token `ADMIN`.

## Lista de integración

1. PostgreSQL 16 responde a la API y al worker.
2. `alembic upgrade head` terminó antes del arranque.
3. API y worker son procesos separados de la misma imagen.
4. Volumen `FILE_STORE_PATH` persistente y con permisos de escritura.
5. Proxy HTTPS publica solo la API y el frontend.
6. JWT, API key y HMAC usan secretos distintos y de al menos 32 caracteres.
7. n8n verifica HMAC y deduplica `event_id`.
8. n8n descarga el comprobante y devuelve JSON con firma válida.
9. SMTP entrega avisos a un buzón de prueba; DeepSeek responde con su clave propia.
10. Se probaron respaldo, limpieza diaria y reintento de eventos `DEAD`.
