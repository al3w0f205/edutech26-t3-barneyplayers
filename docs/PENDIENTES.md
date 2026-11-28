# Pendientes para el afinamiento (después del merge a `main`)

Actualizado el 28-nov-2026, al unir `beltranfuego` (ML: simulador de planes, simulaciones
manuales y plan con deuda) sobre `main` (`6e6cd1f`), que ya traía `fix/portal-planes`, la bitácora,
los parsers por banco y las opciones de pago en el chat.

Antes de empezar, revisa si hay ramas nuevas: `git fetch --all --prune` y
`git log --oneline origin/main..origin/<rama>` para cada una.

## 1. Ramas sin integrar

| Rama | Qué trae | Por qué no se unió | Qué hacer | Dueño |
|---|---|---|---|---|
| `frontend` (`f94143e`, `01b4dd7`) | Página `Auditoria.tsx` más completa (unas 360 líneas) y su propio backend de auditoría y parsers | `main` ya tiene otra versión del backend (`services/audit.py`, `c6417c9`, `49804c9`) y adaptó la página (`3694ab9`). Unir la rama da conflictos en 21 archivos y deja dos backends de auditoría | Portar las mejoras de `Auditoria.tsx` sobre el contrato `/audit` de `main`, sin traer `01b4dd7`. Después, `git merge origin/main` en `frontend` | Yupa |
| `feat/frontend-login` (`ae73ce9`) | Otra implementación de cobranza: `service_access` (migración `0006_service_access`), `scoring_history`, `reconcile_services` y un `recompute` distinto en `api/v1/risk.py` | `main` ya cubre lo mismo con `domain/service_blocks.py`, `services/ml.py` (`school_scores`), `recompute_school` y el chat con opciones de pago (`cbea752`). Unirla da 8 conflictos y deja dos sistemas para lo mismo | Rescatar sobre `service_blocks` lo que falte (por ejemplo, el aviso por SMTP al reactivar un servicio) y borrar la rama | Alejo |
| `fix/portal-planes`, `fix/assistant-readability`, `integracion/final` | Nada nuevo (ya están en `main`) | — | Se pueden borrar | Alejo / Emilio |

## 2. Afinamiento del producto

| # | Pendiente | Dueño | Detalle |
|---|---|---|---|
| A1 | ~~Simulador de planes en la web~~ | Back + Front | **Hecho**: `GET /api/v1/reports/plan-simulation?pct=&aceptacion=` (scoring `/simular-planes`) y el bloque "Simulador de planes de pago" en `/direccion` |
| A2 | ~~`openapi.json` sin los proxies de reportes~~ | Back | **Hecho**: regenerado desde la app (agrega `policy-simulation`, `plan-simulation` y `payment-plans/{id}/accept`) |
| A3 | ~~Escenario `planes_top20`~~ | Front | **Hecho**: ya tiene nombre en las tarjetas ("Plan de pagos al 20 % con más riesgo") |
| A4 | **Foto borrosa (caso 08)** | n8n / ML | Gemini devuelve `confidence` 1.00 en todos los comprobantes de producción, así que el umbral `OCR_CONFIDENCE_THRESHOLD` (0.85) nunca se activa. Hay que medir la nitidez por otro lado (pedir confianza por campo en el prompt de n8n o una señal de desenfoque en `scoring/forense.py`) y probarlo con Gemini real |
| A5 | **Correos reales** | Infra | Ya existe `SMTP_ALLOWED_RECIPIENTS` (correos o `@dominio`, separados por coma): lo que no está en la lista se descarta sin reintentar. Falta poner las variables `SMTP_*` de Gmail en el `.env` de la LXC, con la lista (REP-205 y el personal, porque el código MFA también es un correo) |
| A6 | ~~Personal del colegio en el seed~~ | Back / Infra | **Hecho**: `SEED_STAFF=correo:ROL,correo:ROL` en `.env`; el seed los da de alta en cada carga. Falta llenarlo en la LXC |
| A7 | ~~Límite de login configurable~~ | Back | **Ya estaba en `main`**: `AUTH_IP_PER_MINUTE`, `AUTH_GLOBAL_PER_MINUTE`, `AUTH_ACCOUNT_FAILURES` y `AUTH_PAUSE_MINUTES` |
| A8 | **Recorrido completo de la demo** en el entorno desplegado | Front + todos | `docs/demo-comprobante-real.md` → Guion |
| A9 | ~~Paquete de más de 500 kB~~ | Front | **Hecho**: las pantallas del personal se cargan al abrirlas (paquete principal: 484 kB) |

## 3. Entrega

| # | Pendiente | Dueño |
|---|---|---|
| E1 | `docs/pitch.pdf` (no existe en `main`) | Felix |
| E2 | Números finales de `docs/ml/pitch.md` revisados con ML | Felix + Arthur |
| E3 | Origen de `datos_mora_v6.csv` en `PRIOR_WORK.md` | Arthur |
| E4 | README, `AI_USAGE.md` y `PRIOR_WORK.md` al día (roles, cómo ejecutarlo, Telegram descartado) | Todos |
| E5 | Tag `entrega` sobre `main`, sin moverlo después (`git tag entrega && git push origin entrega`) | Alejo |

## 4. Infra (a mano, en el host)

Están en `docs/infra/README.md` → Pendientes: respaldo vzdump de la LXC 111, IP fija
`192.168.100.116`, cron diario (`infra/scripts/install-cron.sh`) y clave de DeepSeek.
