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
| A1 | **Simulador de planes en la web** | Back + Front | Ya existe el proxy de `/simular-politica` en `api/v1/reports.py`. Falta el de `GET /reports/simular-planes?pct=&aceptacion=` (scoring `/simular-planes`, que llegó con `beltranfuego`) y los controles en `Direccion.tsx` (pedidos B1 y F3 en `docs/ml/pedidos-al-equipo.md`) |
| A2 | **`openapi.json`** sin los proxies de reportes | Back | Documentar `/reports/rector-panel`, `/reports/simular-politica` y `/reports/simular-planes` (pedido B4) |
| A3 | **Escenario `planes_top20`** en las tarjetas "¿qué hago?" | Front | `Direccion.tsx` recorre todos los escenarios, así que ya aparece. Falta revisar su texto en la web |
| A4 | **Foto borrosa (caso 08)** | n8n / ML | Gemini la leyó con buena confianza y se concilió; debería ir a revisión. Revisar el umbral o la imagen |
| A5 | **Correos reales** | Infra | Hoy van a Mailpit. Para Gmail: variables `SMTP_*` y una lista de correos permitidos (solo REP-205 en la demo) |
| A6 | **Personal del colegio en el seed** | Back / Infra | Cada reinicio de la base borra las cuentas invitadas. Crearlas desde una lista en `.env` |
| A7 | **Límite de login configurable** (`AUTH_*`) | Back | Ver la fila 5 de Pendientes en `docs/infra/README.md` |
| A8 | **Recorrido completo de la demo** en el entorno desplegado | Front + todos | `docs/demo-comprobante-real.md` → Guion |
| A9 | **Chunk de más de 500 kB** en el build del frontend | Front | Separar con `import()` las páginas pesadas (dirección, auditoría) |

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
