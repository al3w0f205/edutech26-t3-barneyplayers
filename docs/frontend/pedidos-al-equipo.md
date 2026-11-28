# Lo que el frontend todavía necesita del backend

Actualizado el 28 de noviembre de 2026, sobre `main`.

El frontend se construye con lo que el backend ya ofrece. Esta lista solo incluye lo que hace falta para mostrar algo que hoy no se puede.

| # | Pedido | Para qué | Qué se muestra mientras tanto |
|---|---|---|---|
| 1 | **Bitácora de auditoría:** `GET /api/v1/audit` con filtros (entidad, id, actor, acción, fechas) y paginación; solo `DIRECCION` y `ADMIN` | Pantalla de bitácora de todo el colegio, con exportación | La línea de vida de cada caso, en Revisión, usando `/receipts/{id}/history` |
| 2 | **Quién hizo cada cambio:** incluir el actor (rol o "sistema") en `/receipts/{id}/history` o en la bitácora | Mostrar "aprobado por colecturía a las 11:05" | Solo el qué y el cuándo |
| 3 | **Lista de comprobantes:** `GET /api/v1/receipts` con estado, fecha, monto y código de familia | Actividad reciente y una pantalla de comprobantes | Conteos por estado |

Contrato del panel de dirección: `docs/ml/panel-rector.md`.

La vista se adaptó al contrato de backend en desarrollo: `GET /api/v1/audit` con `limit=25`, `cursor` y filtros opcionales `entity`, `entity_id`, `actor`, `action`, `desde`, `hasta`; respuesta `{ "items": [...], "next_cursor": null }`. Cada evento trae `id`, `cuando`, `quien`, `entity`, `entity_id`, `action`, `old_state`, `new_state` y `summary`. La exportación completa de los filtros usa `GET /api/v1/audit/export?format=csv`. Falta publicar y probar ese backend; el colegio sale de la sesión y solo acceden `DIRECCION` y `ADMIN`.
