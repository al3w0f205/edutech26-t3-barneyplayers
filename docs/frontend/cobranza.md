# Pantallas de cobranza (rama `feat/frontend-cobranza`)

Salen de la rama `frontend` sin tocar el login (la decisión entre el PR #10 y `feat/login-integracion` sigue pendiente). Usan el backend de `feat/cobranza-integrada`; en modo demostración muestran un aviso.

| Ruta | Pantalla | Rutas del backend |
|---|---|---|
| `/familias?codigo=REP-013` | Ficha: saldo, cargos, riesgo, qué recomienda el modelo, plan según su forma de pagar, suspender servicios no académicos, contactos y código de acceso del representante | `/families/{id}/overview`, `/recommended-action`, `/payment-plans/recommended`, `/payment-plans/suggest`, `/service-blocks`, `POST /auth/guardian-link` |
| `/planes` | Bandeja por estado. Aprobar un plan sugerido se lo **ofrece** a la familia | `GET /payment-plans?state=`, `/payment-plans/{id}/approve` y `/reject` |
| `/cobranza` | Simular o ejecutar la cobranza del día y ver los contactos enviados | `POST /collections/run`, `GET /collections/contacts` |
| `/asistente` | Chat de colecturía y dirección (opcionalmente sobre una familia) | `POST /chat` |

Archivos nuevos:
- `src/api/cobranza.ts`
- `src/pages/{Familias,Planes,Cobranza,Chat}.tsx`
- `src/components/cobranza.tsx`
- `src/lib/labelsCobranza.ts`

Además, unos estilos del chat al final de `app.css`.
