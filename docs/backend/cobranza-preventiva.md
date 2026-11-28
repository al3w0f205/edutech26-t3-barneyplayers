# Cobranza preventiva, planes por tendencia y servicios

Rama: `feat/cobranza-integrada` (sale de `main` + PRs #5–#9 + `beltranfuego` + `infra-deploy`).

## Qué hace

| Momento | Qué pasa | Quién decide |
|---|---|---|
| **Cada día (antes de la mora)** | Se recalcula el riesgo de todas las familias con el ML, usando el historial conciliado de la base. A las familias **amarillas o rojas** con una pensión por vencer se les envía un recordatorio con el borrador y la fecha que sugiere el ML. | Automático, con la política de contacto |
| **Después de la mora** | A las familias **rojas con 15 días o más de mora**, o con 30 días o más en cualquier nivel, se les prepara un plan **según su patrón de pago** (`plan_recomendado` del ML). Queda en `SUGGESTED`. | **Colecturía aprueba**; recién entonces se le ofrece a la familia |
| **Al conciliar un pago** | 1. Se recalcula el riesgo de la familia (evento `risk.recompute`).<br>2. Si la familia quedó al día, se reactivan sus servicios bloqueados. | Automático |
| **Cada noche** | Se liberan los bloqueos de familias que ya están al día pero siguen bloqueadas. | Automático |

**Reglas que no cambian:**
- **Los montos siempre salen del ledger del backend.** El ML decide la *forma* del plan (cuántas cuotas y en qué fechas); el backend reparte el saldo vencido real con `Decimal`.
- **Al representante nunca se le muestra** su score, su semáforo ni su riesgo.
- **Política de contacto:**
  - el mismo tipo de mensaje, una vez por familia y periodo (`UNIQUE` en `contact_log`);
  - entre un contacto y otro, al menos `contact_min_days_between` días (7 por defecto);
  - las familias del grupo de control del piloto no reciben el preventivo.
- **Solo se bloquean servicios no académicos:** `TRANSPORTE`, `COMEDOR`, `EXTRACURRICULAR`. Pedir algo académico (aula, notas, clases…) responde `422 ACADEMIC_SERVICE_FORBIDDEN` (Reglamento LOEI).

## API nueva

| Método y ruta | Rol | Para qué |
|---|---|---|
| `POST /api/v1/collections/run` `{as_of?, window_days?, dry_run?}` | ADMIN | Corre la cobranza del día (la misma que el cron). `window_days` amplía la ventana del recordatorio para la demo |
| `GET /api/v1/collections/contacts?family_id=` | Personal | Historial de contactos enviados |
| `GET /api/v1/families/{id}/overview` | Personal o la propia familia | Ficha en una llamada: saldo, cargos, riesgo (solo personal), planes, bloqueos y contactos |
| `GET /api/v1/families/{id}/recommended-action` | Personal | Lo que sugiere el ML: nivel, factores, fecha de contacto, borrador, mejor acción, plan y riesgo de retiro |
| `GET /api/v1/families/{id}/payment-plans/recommended` | Personal o la propia familia | Plan por tendencia con los montos del saldo real (`source: ML`; si el ML no responde, `MANUAL`) |
| `POST /api/v1/families/{id}/payment-plans/suggest` (con `Idempotency-Key`) | COLECTURIA, ADMIN | Guarda el plan recomendado como `SUGGESTED` |
| `GET /api/v1/payment-plans?state=SUGGESTED` | Personal | Bandeja de planes por aprobar |
| `POST /api/v1/payment-plans/{id}/approve` | COLECTURIA, ADMIN | Si el plan venía `SUGGESTED`, se le **ofrece** a la familia con su calendario (`payment_plan.offered`) |
| `POST /api/v1/families/{id}/service-blocks` `{service, student_id?, reason}` | COLECTURIA, ADMIN | Bloquea un servicio no académico (solo si la familia tiene mora) |
| `GET /api/v1/families/{id}/service-blocks` | Personal o la propia familia | Bloqueos y desbloqueos |
| `POST /api/v1/auth/guardian-link` `{guardian_code: "REP-013"}` | COLECTURIA, ADMIN | Ahora acepta el código del representante, además del UUID |
| `POST /api/v1/chat` | Todos | **Un solo chat** (ver abajo) |
| `POST /api/v1/telegram/webhook` | Telegram | Bot para representantes |
| `GET /api/v1/reports/summary?month=AAAA-MM&as_of=` y `/delinquency-aging` | Personal | Ahora aceptan fecha de corte; sin parámetros usan `BUSINESS_DATE` |

## Chat único
- **Representante:** saldo, vencimiento y estado del comprobante salen del backend (las respuestas deterministas de `/chat/self-service`). Si pregunta por un plan, recibe el plan por tendencia con los montos reales. El ML aporta consejos y acciones (`mi_estado_de_pago`), sin riesgo.
- **Colecturía:**
  - "¿a quién contactar?" usa `familias_a_contactar` del ML;
  - "¿qué está en revisión?" usa la cola real;
  - "proyección" usa `proyeccion_de_caja`;
  - con `family_id`, usa `guion_llamada`.
- **Redacción:** con `DEEPSEEK_API_KEY`, DeepSeek redacta sobre esos datos. Sin la clave, el chat responde igual, de forma determinista (`model: "determinista"`).

## Telegram
1. Colecturía genera el código: `POST /auth/guardian-link {"guardian_code":"REP-013"}`.
2. El representante escribe al bot `/start <código>` (un solo uso) y su chat queda vinculado en `chat_identity`.
3. Desde ahí pregunta por chat, y los avisos de cobranza le llegan también por Telegram.

Configuración: `TELEGRAM_BOT_TOKEN` y `TELEGRAM_WEBHOOK_SECRET` en `.env`. Luego se registra el webhook:

```
https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://edumatch.rondira.com/api/v1/telegram/webhook&secret_token=<SECRETO>
```

## Variables nuevas
| Variable | Uso |
|---|---|
| `BUSINESS_DATE` | Fecha de negocio fija para la demo (`2026-01-28`). Vacía = hoy |
| `SCHOOL_DISPLAY_NAME` | Nombre que firma los mensajes |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET` | Bot de Telegram (opcional) |

## Tareas programadas
- `python -m scripts.run_collections`: diario a las 08:15. Opciones `--dry-run` y `--window-days N`.
- `python -m scripts.recompute_risk`: recálculo del riesgo sin el resto del flujo.

## ML (cambios en `src/scoring`)
- Contexto de datos por petición (`features.usar_datos`): con historial del backend, **ninguna** función lee el CSV.
- `POST /accion`: igual que `GET /scores/{REP}/accion`, pero con el historial de la base.
- `/recalcular` y `/chatbot/ejecutar` aceptan `estudiantes` (código → representante) e `historial`.

## Pruebas
- `tests/test_cobranza.py`: reglas puras. Incluye una propiedad Hypothesis que verifica que las cuotas suman exacto.
- `scripts/smoke_cobranza.py`: recorrido completo con PostgreSQL real y un ML simulado. Se ejecuta desde `tests/test_database.py`.
- `src/scoring/tests`: `/accion` coincide con el CSV, y el score cambia si se envía otro historial.
