# Documentación del equipo · BarneyPlayers

**Regla:** cada integrante trabaja en **su propia rama** y documenta su parte en **su carpeta dentro de `docs/`**, con al menos un `README.md` que explique qué hace, cómo se ejecuta y qué expone o consume (puertos, endpoints, variables de entorno). La documentación se sube en la misma rama que el código.

| Área | Rama | Carpeta de docs | Código |
|---|---|---|---|
| Infraestructura (Docker Compose, Caddy, PostgreSQL, despliegue de n8n) | `infra` | `docs/infra/` | `docker-compose.yml`, `infra/` |
| Frontend (panel financiero) | `frontend` | `docs/frontend/` | `src/frontend/` |
| Backend (API, conciliación, planes de pago, notificaciones, chatbot) | `backend` | `docs/backend/` | `src/backend/` |
| Datos (dataset sintético, extractos, comprobantes) | `data` | `docs/data/` | `data/` |
| n8n (solo OCR de comprobantes) | `n8n` | `docs/n8n/` | `n8n/` |
| ML (scoring de mora) | `ml` | `docs/ml/` | `src/scoring/` |

Notas:

- La rama de ML ya existe como `beltranfuego`.
- La infra (rama `infra`) espera que cada servicio tenga un `Dockerfile` en su carpeta de `src/`. El contrato de puertos y rutas está en `docs/infra/README.md`.
- Documentos compartidos que ya existen: `arquitectura.mmd`, `matriz_pruebas.md` y `guion_entrevista.md`.
- Nunca subas `.env` ni claves; usa `.env.example`.

## Para continuar

Guion de la demo con comprobante real, cómo verifica EduMatch un pago y **todo lo que falta**, con su dueño: [`demo-comprobante-real.md`](demo-comprobante-real.md).
