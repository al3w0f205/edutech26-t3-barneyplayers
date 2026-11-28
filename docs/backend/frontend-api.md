# Contrato del frontend · EduMatch API v1

**Base:** `/api/v1` · **OpenAPI:** [`openapi.json`](openapi.json) · **Fecha:** 28 de noviembre de 2026.

Este contrato documenta las rutas ya implementadas en `feat/backend` para que el frontend
pueda generar tipos y comenzar la integración. El OCR se realiza en n8n; el navegador no
envía extracciones ni claves de Gemini. Los importes se transmiten como cadenas decimales
(por ejemplo, `"185.00"`), nunca como números de punto flotante.

## Autenticación

`POST /auth/login` recibe JSON:

```json
{"school_id":"900cb965-4e11-55ba-8e09-07281583c7df","email":"demo@example.test","password":"<contraseña del seed>"}
```

Devuelve `{"access_token":"<JWT>","token_type":"bearer"}`. En las rutas privadas,
enviar `Authorization: Bearer <JWT>`. El token contiene `school_id`, rol e identidad; el
frontend no debe enviar `school_id` en operaciones de negocio. `GET /me` devuelve:

```json
{"id":"<uuid>","school_id":"<uuid>","role":"ADMIN","family_id":null}
```

Roles: `ADMIN`, `COLECTURIA`, `DIRECCION` y `GUARDIAN`. `ADMIN` o `COLECTURIA` puede llamar
`POST /auth/guardian-link` con `{"guardian_id":"<uuid>"}`. Devuelve un código de un solo
uso: `{"token":"<código>"}`. El representante lo canjea en `POST /auth/guardian-token`
con `{"token":"<código>"}` y recibe el mismo formato de JWT. El código vence en 15 minutos.

## Rutas disponibles

| Método | Ruta | Rol | Uso |
| --- | --- | --- | --- |
| GET | `/me` | Autenticado | Identidad y colegio actual |
| GET | `/families/{family_id}/balance` | Personal o representante de la familia | Saldo total y vencido |
| GET | `/families/{family_id}/charges` | Personal o representante de la familia | Cargos abiertos |
| POST | `/receipts` | Representante, colecturía o admin | Subir comprobante |
| GET | `/receipts/{receipt_id}` | Personal o representante de la familia | Estado del comprobante |
| GET | `/receipts/{receipt_id}/history` | Personal o representante de la familia | Historial de estados |
| POST | `/statements` | Colecturía o admin | Importar extracto CSV |
| GET | `/statements` | Personal | Listar lotes importados |
| GET | `/review-queue` | Colecturía o admin | Casos pendientes de revisión |
| GET | `/review-queue/{receipt_id}` | Colecturía o admin | Detalle de revisión |
| POST | `/review-queue/{receipt_id}/resolve` | Colecturía o admin | Resolver un caso |
| GET | `/families` | Personal | Buscar familias |
| GET | `/families/{family_id}/students` | Personal o representante de la familia | Estudiantes |
| GET | `/receipts/{receipt_id}/download` | Personal o representante de la familia | Descargar archivo |
| POST | `/payment-plans/simulate` | Autenticado | Simular cuotas |
| POST | `/payment-plans` | Autenticado | Proponer plan |
| POST | `/payment-plans/{plan_id}/approve` | Dirección o admin | Aprobar plan |
| POST | `/payment-plans/{plan_id}/reject` | Dirección o admin | Rechazar plan |
| GET | `/families/{family_id}/payment-plans` | Personal o representante de la familia | Listar planes |
| POST | `/promises` | Autenticado | Crear promesa de pago |
| GET | `/promises?family_id={uuid}` | Personal o representante de la familia | Listar promesas |
| GET | `/risk/top` | Personal | Familias de mayor riesgo |
| GET | `/families/{family_id}/risk` | Personal o representante de la familia | Riesgo actual |
| POST | `/risk/recompute` | Admin | Recalcular score de reglas |
| GET | `/reports/summary` | Personal | Resumen financiero |
| GET | `/reports/collection-projection` | Personal | Proyección de cobro |
| GET | `/reports/delinquency-aging` | Personal | Antigüedad de mora |
| GET | `/reports/export?type=csv\|xlsx` | Personal | Exportar reporte |
| POST | `/chat` | Autenticado | Consultar chatbot DeepSeek |
| GET | `/ops/outbox` | Admin | Estado del outbox |
| POST | `/ops/outbox/{event_id}/retry` | Admin | Reintentar evento fallido |

`GET /health` y `GET /ready` están fuera de `/api/v1`. El primero comprueba el proceso; el
segundo verifica PostgreSQL. `GET /docs` muestra Swagger UI.

### Saldo y cargos

`GET /families/{family_id}/balance` devuelve:

```json
{"family_id":"<uuid>","balance":"370.00","overdue_balance":"185.00"}
```

`GET /families/{family_id}/charges` devuelve una lista con `id`, `student_id`, `concept`,
`period`, `due_date`, `amount` y `balance` (cadenas decimales). Un representante solo puede
consultar su propia familia; el backend valida la propiedad.

### Comprobantes

`POST /receipts` es `multipart/form-data` con `file` (PNG, JPEG o PDF, máximo 10 MiB),
`family_id` (UUID) y `student_codes` (códigos `EST-###` separados por coma). Requiere
`Idempotency-Key` (UUID generado por el frontend y reutilizado en reintentos de la misma
operación). Respuesta:

```json
{"id":"<uuid>","family_id":"<uuid>","state":"RECEIVED","source":"web","student_codes":["EST-015"]}
```

El frontend consulta `GET /receipts/{receipt_id}` para mostrar el estado. Estados:
`RECEIVED`, `EXTRACTED`, `PENDING_STATEMENT`, `MATCHED`, `NEEDS_REVIEW`, `REJECTED`.
`MATCHED` confirma que existe un movimiento bancario; `PENDING_STATEMENT` significa que
todavía no ha llegado el extracto. `GET /receipts/{receipt_id}/history` entrega una lista
de `{action, old_state, new_state, at}` ordenada por fecha.

### Colecturía

`POST /statements` recibe `multipart/form-data` con `file` CSV y `Idempotency-Key`.
El CSV sintético tiene `banco,referencia,fecha,monto,ordenante,descripcion,codigo_sugerido`.
Respuesta: `statement_id`, `inserted`, `duplicates_ignored`, `invalid_rows`.

`GET /review-queue?limit=50` devuelve los comprobantes en `NEEDS_REVIEW` del colegio.
`POST /review-queue/{receipt_id}/resolve` recibe `Idempotency-Key` y JSON:

```json
{"action":"APPROVE","movement_id":"<uuid>","allocations":{"<charge_uuid>":"185.00"}}
```

También acepta `{"action":"REJECT","reason":"Motivo"}` o
`{"action":"REQUEST_RESUBMIT"}`. El backend comprueba el movimiento, la suma y la
pertenencia de cada cargo a la familia.

## Errores

Los errores de dominio usan `Content-Type: application/problem+json`:

```json
{"type":"about:blank","title":"Error de solicitud","status":409,"detail":"Comprobante ya recibido: <uuid>","code":"RECEIPT_DUPLICATE","request_id":"<uuid>"}
```

El frontend debe basarse en `code`, no en `detail`. Códigos actuales: `AUTH_REQUIRED`,
`INVALID_TOKEN`, `FORBIDDEN`, `FAMILY_FORBIDDEN`, `FAMILY_NOT_FOUND`,
`STUDENT_FAMILY_MISMATCH`, `RECEIPT_NOT_FOUND`, `RECEIPT_DUPLICATE`,
`INVALID_STATE_TRANSITION`, `MOVEMENT_NOT_FOUND`, `MOVEMENT_ALREADY_USED`,
`ALLOCATION_INVALID`, `VALIDATION_ERROR`, `FILE_SIZE_INVALID`, `FILE_TYPE_INVALID`,
`DATABASE_UNAVAILABLE`.

## Integración interna de OCR

`GET /receipts/{receipt_id}/file` y `POST /receipts/{receipt_id}/extraction` son solo para
n8n. Requieren `X-API-Key`, `X-School-Id`, `X-Timestamp` y `X-Signature` HMAC. El navegador
no debe llamarlas. El backend envía `receipt.received` al webhook de n8n; n8n solo extrae
campos y devuelve el resultado firmado. La conciliación ocurre en el backend.

## Nuevas escrituras

`POST /payment-plans`, las decisiones de planes y `POST /promises` requieren
`Idempotency-Key`. Los cuerpos, tipos, respuestas y códigos de error exactos están en
[`openapi.json`](openapi.json). El frontend debe generar tipos desde ese archivo. Los
importes son cadenas decimales. El chat usa DeepSeek en el servidor y requiere que el
equipo configure `DEEPSEEK_API_KEY`; el frontend nunca recibe esa clave.
