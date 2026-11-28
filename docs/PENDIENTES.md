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
| ~~`feat/frontend-login` (`ae73ce9`)~~ | ~~Otra implementación de cobranza~~ | **Resuelto**: `service_blocks` en `main` ya envía `service.unblocked` por SMTP; se rescató `scripts/reconcile_services.py` (en `daily.sh`) y auditoría de pagos en `reconciliation.py`. Rama eliminada | — | Alejo |
| ~~`fix/portal-planes`, `fix/assistant-readability`, `integracion/final`~~ | Ya estaban en `main` | — | Eliminadas | Alejo / Emilio |

## 2. Afinamiento del producto

| # | Pendiente | Dueño | Detalle |
|---|---|---|---|
| A1 | ~~Simulador de planes en la web~~ | Back + Front | **Hecho**: `GET /api/v1/reports/plan-simulation?pct=&aceptacion=` (scoring `/simular-planes`) y el bloque "Simulador de planes de pago" en `/direccion` |
| A2 | ~~`openapi.json` sin los proxies de reportes~~ | Back | **Hecho**: regenerado desde la app (agrega `policy-simulation`, `plan-simulation` y `payment-plans/{id}/accept`) |
| A3 | ~~Escenario `planes_top20`~~ | Front | **Hecho**: ya tiene nombre en las tarjetas ("Plan de pagos al 20 % con más riesgo") |
| A4 | ~~Foto borrosa (caso 08)~~ | Back | **Hecho**: el backend mide la nitidez de la foto (`adapters/image_quality.py`, umbral `OCR_MIN_SHARPNESS`=0.12) y manda a revisión con `BLURRY_IMAGE` aunque Gemini diga confianza 1.00. La imagen 08 anterior no estaba borrosa (solo gris); la nueva sí (nitidez 0.01 frente a 0.25–0.80 de las nítidas) |
| A5 | ~~Correos reales~~ | Infra | **Hecho**: Gmail configurado en la LXC con `SMTP_ALLOWED_RECIPIENTS` |
| A6 | ~~Personal del colegio en el seed~~ | Back / Infra | **Hecho**: `SEED_STAFF=correo:ROL,correo:ROL` en `.env`; el seed los da de alta en cada carga. Falta llenarlo en la LXC |
| A7 | ~~Límite de login configurable~~ | Back | **Ya estaba en `main`**: `AUTH_IP_PER_MINUTE`, `AUTH_GLOBAL_PER_MINUTE`, `AUTH_ACCOUNT_FAILURES` y `AUTH_PAUSE_MINUTES` |
| A8 | **Recorrido completo de la demo** en el entorno desplegado | Front + todos | `docs/demo-comprobante-real.md` → Guion |
| A9 | ~~Paquete de más de 500 kB~~ | Front | **Hecho**: las pantallas del personal se cargan al abrirlas (paquete principal: 484 kB) |

## 2b. Botones que reemplazan comandos

- **Extractos → Registrar movimiento del banco**: lo que hacía `demo_en_vivo --fase movimiento`. Se copia la
  transferencia de la banca en línea del colegio y se cruzan los comprobantes pendientes al instante.
- **Extractos → Extractos de la demo**: carga `extracto_bancario_dia1.csv` o `dia2.csv` (solo el colegio de la demo).

## 3. Entrega

| # | Pendiente | Dueño |
|---|---|---|
| E1 | ~~`docs/pitch.pdf`~~ **Hecho** en `main` (`8a23836`, 7 diapositivas) | Felix |
| E2 | Números finales de `docs/ml/pitch.md` y `docs/pitch.pdf` revisados con ML | Felix + Arthur |
| E3 | ~~Origen de `datos_mora_v6.csv` en `PRIOR_WORK.md`~~ **Hecho** en `main` (`8a23836`, confirmar con Arthur si desea añadir algo) | Arthur |
| E4 | ~~README, `AI_USAGE.md`, `PRIOR_WORK.md`, `data/README.md`, `docs/arquitectura.png` al día~~ **Hecho** en `main` (`8a23836`, Telegram descartado + tabla T3) | Todos |
| E5 | Tag `entrega` sobre `main` antes de las 14:00, sin moverlo después (`git tag entrega && git push origin entrega`) | Alejo |

## 4. Infra

Decisión del equipo (28-nov-2026): para la demo **no** se instalan respaldos, cron diario ni IP fija.
La cobranza tiene botón en Cobranza y el riesgo se recalcula tras cada pago, así que el cron no hace falta.
