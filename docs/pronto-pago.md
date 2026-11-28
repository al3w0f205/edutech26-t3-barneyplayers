# ProntoPago: descuento por pronto pago

Documento para el equipo que despliega. Cubre la rama `feat/pronto-pago`, que agrega la
migración `0007_pronto_pago`.

**La función llega apagada.** Después de migrar, ningún colegio tiene descuento hasta que
DIRECCION o ADMIN lo active con `PUT /api/v1/settings/early-payment`.

---

## 1. Qué hace y reglas de negocio

Si una familia paga la pensión unos días antes del vencimiento, el colegio le descuenta un
porcentaje. El cargo (`charge.amount`) **nunca se modifica**. El descuento se guarda como
un ajuste aparte (nota de crédito interna) en `charge_adjustment`, atado al pago que lo
generó. Así el pago neto más el ajuste dejan el saldo del cargo en cero.

Reglas vigentes (código: `app/domain/early_payment.py`, `app/services/early_payment.py`):

| Regla | Detalle |
|---|---|
| Porcentaje | 3 % por defecto (`early_payment_discount_pct`). Se calcula sobre el saldo con `ROUND_HALF_UP` a centavos. Ejemplo: $200,00 → descuento $6,00, neto $194,00. |
| Plazo | Hasta 5 días antes del vencimiento, **ese día incluido**: `cutoff = due_date - days_before_due`. Si vence el 10/03, el último día con descuento es el 05/03. |
| Rubros | Solo `PENSION` por defecto (`early_payment_concepts`). |
| Cargo completo | Solo aplica si el cargo no tiene abonos previos (saldo = monto original). |
| Sin mora previa | Con `require_no_overdue = true` (default), no aplica si la familia tiene otro cargo vencido con saldo a la fecha evaluada. **Excepción:** los cargos cubiertos por un plan de pago `APPROVED` sin cuotas `PENDING` vencidas no cuentan como mora. |
| Fecha que manda | La del **movimiento del extracto bancario** (`bank_movement.date`), nunca la fecha que dice el comprobante (OCR). |
| Pago tardío | Si el banco registra el pago después del corte, no hay descuento: los $194 entran como **abono parcial** y quedan $6 pendientes. |
| Multi-hermano | Si la familia tiene más de un estudiante, el sistema no propone el descuento: el caso sigue el flujo normal de revisión. |
| Revisión humana | Por defecto (`auto_reconcile = false`) el sistema solo **propone** el descuento (`EARLY_PAYMENT_CANDIDATE`) y colecturía lo aprueba. Solo con `auto_reconcile = true` concilia solo (`EARLY_PAYMENT_APPLIED`). |
| Uno por cargo | `UNIQUE (school_id, charge_id, kind)`: como máximo un descuento por cargo. |
| Riesgo / ML | Un cargo saldado con descuento cuenta como **pagado completo**: el monto exigido en `risk_inputs` y `ml_history_rows` es el original menos los ajustes vigentes a la fecha. |

Cuándo entra el descuento en la conciliación automática (`reconcile_receipt`): solo cuando
`decide_match` devuelve exactamente `MULTI_STUDENT_OR_PARTIAL` con un movimiento. Es decir,
el movimiento existe y cuadra con el comprobante, pero no con el saldo completo. Además deben
cumplirse tres condiciones: la familia tiene un solo estudiante, hay **un único** cargo
elegible y el monto del movimiento es exactamente su neto.

La familia ve la cotización antes de pagar en tres lugares:

- el `overview`;
- el chat de familias, cuando el mensaje contiene "pronto pago", "descuento", "pago antes"
  o "pagar antes";
- el recordatorio preventivo, que agrega una cláusula con el monto exacto solo si **todos**
  los cargos abiertos del periodo son elegibles.

---

## 2. Contrato API

### `GET /api/v1/settings/early-payment`

Roles: `COLECTURIA`, `DIRECCION`, `ADMIN`. Devuelve la política vigente del colegio del token:

```json
{
  "enabled": false,
  "discount_pct": "3.00",
  "days_before_due": 5,
  "concepts": ["PENSION"],
  "require_no_overdue": true,
  "auto_reconcile": false
}
```

### `PUT /api/v1/settings/early-payment`

- **Roles:** `DIRECCION`, `ADMIN`.
- **Header `Idempotency-Key`:** obligatorio. Sin él, responde `400 IDEMPOTENCY_KEY_REQUIRED`.
  Si se repite la clave, devuelve la respuesta guardada sin volver a aplicar el cambio. Si la
  clave ya se usó en otra operación, responde `409 IDEMPOTENCY_KEY_REUSED`.
- **Reemplazo completo:** es un reemplazo completo, no un PATCH. `require_no_overdue` y
  `auto_reconcile` son opcionales, pero si se omiten vuelven a `true` y `false`.
- **Respuesta:** la política resultante, con el mismo formato que el GET.
- **Auditoría:** escribe `audit_event` con la acción `early_payment_updated` (entidad
  `school_settings`), con payload `{before, after}`.

Validaciones (Pydantic, y también un `CHECK` en la base):

| Campo | Regla |
|---|---|
| `enabled` | boolean, obligatorio |
| `discount_pct` | decimal 0–50, máximo 2 decimales (`0` equivale a desactivado: el motivo es `DISABLED`) |
| `days_before_due` | entero 1–25 |
| `concepts` | lista de 1 a 10 elementos. Se recortan espacios, se pasan a mayúsculas y se quitan duplicados. No puede quedar vacía. |
| `require_no_overdue` | boolean, default `true` |
| `auto_reconcile` | boolean, default `false` |

Ejemplo de activación:

```bash
curl -X PUT https://<host>/api/v1/settings/early-payment \
  -H "Authorization: Bearer <token DIRECCION>" \
  -H "Idempotency-Key: pp-activar-2026-03" \
  -H "Content-Type: application/json" \
  -d '{"enabled": true, "discount_pct": "3.00", "days_before_due": 5,
       "concepts": ["PENSION"], "require_no_overdue": true, "auto_reconcile": false}'
```

### `GET /api/v1/families/{family_id}/overview`: campo `early_payment`

Cada elemento de `open_charges` trae la cotización a la fecha de hoy (America/Guayaquil):

```json
"early_payment": {
  "eligible": true,
  "reason_code": "ELIGIBLE",
  "discount_pct": "3.00",
  "discount_usd": "6.00",
  "net_usd": "194.00",
  "cutoff_date": "2026-03-05"
}
```

Valores de `reason_code`: `ELIGIBLE`, `DISABLED`, `CONCEPT_EXCLUDED`,
`PARTIAL_CHARGE_NOT_ELIGIBLE`, `HAS_OVERDUE_DEBT`, `PAST_CUTOFF`. Cuando no es elegible,
`discount_usd` es `"0.00"` y `net_usd` es el saldo.

### Razones en `match.reasons`

| Razón | Cuándo | Estado |
|---|---|---|
| `EARLY_PAYMENT_CANDIDATE` | El movimiento es exactamente el neto con descuento de un cargo elegible y `auto_reconcile = false` | `NEEDS_REVIEW` |
| `EARLY_PAYMENT_APPLIED` | Se conciliaron el descuento y el pago, ya sea en automático (`MATCHED_AUTO`) o con aprobación manual (`MATCHED_MANUAL`) | `MATCHED` |

### `POST /api/v1/review-queue/{receipt_id}/resolve`: `apply_early_payment_charge_ids`

Roles `COLECTURIA` y `ADMIN`. El header `Idempotency-Key` es obligatorio. El campo nuevo es
opcional y acepta como máximo 20 elementos:

```json
{
  "action": "APPROVE",
  "movement_id": "<uuid del movimiento>",
  "allocations": {"<charge_id>": "194.00"},
  "apply_early_payment_charge_ids": ["<charge_id>"]
}
```

El backend **recalcula** el descuento con la fecha del extracto y nunca acepta un monto de
descuento enviado por el cliente. Para cada cargo indicado exige cuatro cosas: que sea
elegible a la fecha del movimiento, que su asignación sea exactamente el neto, que su saldo
sea el monto original y que no tenga ya un descuento.

Errores:

| Código | HTTP | Causa |
|---|---|---|
| `EARLY_PAYMENT_NOT_ELIGIBLE` | 400 | El cargo no es elegible (el mensaje incluye el `reason_code`, o `CHARGE_NOT_OPEN`), o la asignación no es el neto exacto |
| `EARLY_PAYMENT_ALREADY_APPLIED` | 409 | El cargo ya tiene un `EARLY_PAYMENT_DISCOUNT` |
| `MOVEMENT_NOT_FOUND` | 404 | El `movement_id` no existe |

Si el campo se omite, el comportamiento es el de siempre: un pago de $194 sobre $200 queda
como abono parcial.

### Eventos de auditoría

| Acción | Entidad | Payload |
|---|---|---|
| `early_payment_updated` | `school_settings` | `{before, after}` |
| `early_payment_applied` | `charge_adjustment` | `charge_id`, `payment_id`, `discount_usd`, `net_usd` |
| `reconciled` | `payment` | (ya existía) |

Un pago con descuento **no** genera el evento `partial`.

---

## 3. Modelo de datos (migración `0007_pronto_pago`, revisa `0006_statement_parser`)

### Tabla nueva `charge_adjustment`

| Columna | Tipo | Nota |
|---|---|---|
| `id` | uuid PK | |
| `school_id` | uuid NOT NULL | FK `school` |
| `charge_id` | uuid NOT NULL | FK `charge`, y FK compuesta `(school_id, charge_id)` |
| `payment_id` | uuid NULL | FK `payment`, y FK compuesta `(school_id, payment_id)` |
| `kind` | varchar(40) | hoy solo `EARLY_PAYMENT_DISCOUNT` |
| `amount` | numeric(12,2) | `CHECK (amount > 0)` |
| `effective_date` | date | fecha del movimiento bancario |
| `rule_snapshot` | jsonb | `discount_pct`, `cutoff_date`, `movement_date`, `original_balance`, `net_amount` |
| `reason`, `actor`, `created_at`, `updated_at` | | |

- **`UNIQUE (school_id, charge_id, kind)`** (`uq_charge_adjustment_kind`).
- Índices en `school_id`, `charge_id` y `payment_id`.
- **Append-only:** el trigger `charge_adjustment_immutable` (función
  `reject_adjustment_mutation()`) rechaza todo `UPDATE` o `DELETE` con
  `'charge_adjustment is append-only'`.
- El constraint trigger diferido `adjustment_totals` (función `check_adjustment_totals()`)
  exige que asignaciones más ajustes no superen el monto del cargo
  (`ADJUSTMENT_EXCEEDS_CHARGE`). La validación ocurre al hacer commit.

### Columnas nuevas en `school_settings`

| Columna | Tipo / default |
|---|---|
| `early_payment_enabled` | boolean NOT NULL DEFAULT `false` |
| `early_payment_discount_pct` | numeric(5,2) NOT NULL DEFAULT `3.00` |
| `early_payment_days_before_due` | integer NOT NULL DEFAULT `5` |
| `early_payment_concepts` | jsonb NOT NULL DEFAULT `["PENSION"]` |
| `early_payment_require_no_overdue` | boolean NOT NULL DEFAULT `true` |
| `early_payment_auto_reconcile` | boolean NOT NULL DEFAULT `false` |

Las columnas usan `ADD COLUMN IF NOT EXISTS`, porque en una base nueva `0001` crea
`school_settings` desde el modelo actual. El constraint `ck_settings_early_payment` exige
`discount_pct BETWEEN 0 AND 50` y `days_before_due BETWEEN 1 AND 25`.

### Objetos SQL reemplazados

| Objeto | Cambio |
|---|---|
| `v_charge_balance` (vista) | `balance = amount - asignaciones - ajustes`. `days_overdue` también considera los ajustes. Agrega la columna **`adjusted` al final**. `allocated` sigue siendo solo dinero asignado. |
| `charge_balance_as_of(uuid, date)` | Resta los ajustes con `effective_date <= p_as_of`. La firma no cambia, así que `family_balance_as_of` y los reportes la heredan. |
| `check_allocation_totals()` | La suma de asignaciones de un cargo **más sus ajustes** no puede superar el cargo (`ALLOCATION_EXCEEDS_CHARGE`). |

En el código, `Store.open_charges`, `risk_inputs` y `ml_history_rows` también restan los
ajustes.

---

## 4. Runbook de despliegue

**Orden: primero migrar, después desplegar el código.** El código nuevo consulta
`charge_adjustment` en `open_charges`, así que sin la migración falla con `UndefinedTable`.
El código anterior es compatible con el esquema `0007`. Con `docker compose`, `backend`
ya espera a que `backend-migrate` termine bien.

### 4.1 Backup

```bash
infra/scripts/backup.sh          # pg_dump -Fc de edumatch y n8n en $BACKUP_DIR
```

Antes de migrar, guarda también la línea base de saldos. Debe coincidir exactamente
después de migrar, porque todavía no hay ajustes:

```sql
SELECT school_id, count(*), sum(balance) FROM v_charge_balance GROUP BY school_id;
```

### 4.2 Migración

```bash
docker compose --profile backend run --rm --no-deps -T backend-migrate alembic upgrade head
# local: cd src/backend && uv run alembic upgrade head
```

### 4.3 Verificación post-migración

```sql
-- Revisión
SELECT version_num FROM alembic_version;                       -- 0007_pronto_pago

-- Columnas y política apagada en todos los colegios
SELECT school_id, early_payment_enabled, early_payment_discount_pct,
       early_payment_days_before_due, early_payment_concepts,
       early_payment_require_no_overdue, early_payment_auto_reconcile
FROM school_settings;                                          -- enabled = false

-- Tabla vacía y triggers presentes
SELECT count(*) FROM charge_adjustment;                        -- 0
SELECT tgname FROM pg_trigger
WHERE tgrelid = 'charge_adjustment'::regclass AND NOT tgisinternal;
-- charge_adjustment_immutable, adjustment_totals
SELECT conname FROM pg_constraint WHERE conrelid = 'charge_adjustment'::regclass;
-- incluye uq_charge_adjustment_kind y ck_charge_adjustment_positive

-- La vista tiene la columna nueva y los saldos no cambiaron
SELECT count(*) FROM v_charge_balance WHERE adjusted <> 0;     -- 0
SELECT school_id, count(*), sum(balance) FROM v_charge_balance GROUP BY school_id;
-- = línea base del paso 4.1
```

Smoke completo sobre una base de prueba migrada y con seed (no en producción, porque crea
familias `REP-99x` y activa y desactiva la política):

```bash
cd src/backend && BUSINESS_DATE=2026-03-01 uv run python -m scripts.smoke_pronto_pago
# imprime: smoke_pronto_pago OK
```

### 4.4 Activación

Con un token de DIRECCION o ADMIN, ejecuta el `PUT` de la sección 2 con `"enabled": true`.
Se recomienda dejar `auto_reconcile: false` al inicio. Para verificar:

```sql
SELECT action, payload, created_at FROM audit_event
WHERE action = 'early_payment_updated' ORDER BY created_at DESC LIMIT 1;
```

Para apagar la función sin rollback, haz el mismo `PUT` con `"enabled": false` y una
`Idempotency-Key` nueva. Los descuentos ya aplicados se conservan.

### 4.5 Rollback

```bash
docker compose --profile backend run --rm --no-deps -T backend-migrate \
  alembic downgrade 0006_statement_parser
```

Efectos del downgrade:

- Restaura `v_charge_balance`, `v_family_balance`, `charge_balance_as_of` y
  `check_allocation_totals` a su versión de `0006`.
- **Elimina la tabla `charge_adjustment` con todos sus datos** y borra las columnas
  `early_payment_*` de `school_settings`.

> **Solo es seguro si no se aplicó ningún descuento.** Si hubo descuentos, cada cargo
> afectado vuelve a mostrar el descuento como deuda (por ejemplo, $6 pendientes y la familia
> puede aparecer en mora). Además, los eventos `early_payment_applied` de `audit_event`
> quedan apuntando a filas que ya no existen.

Verifícalo **antes** de bajar:

```sql
SELECT school_id, count(*) AS descuentos, sum(amount) AS total_usd
FROM charge_adjustment GROUP BY school_id;     -- debe devolver 0 filas
```

Si devuelve filas, no hagas el downgrade. En su lugar:

1. Apaga la función con el `PUT` (`enabled: false`).
2. Si hace falta, revierte solo el código: el anterior es compatible con el esquema
   `0007`, pero tampoco resta ajustes, así que mostraría los mismos $6 como deuda.
3. Si aun así se requiere el downgrade, exporta antes `charge_adjustment`
   (`\copy charge_adjustment TO 'charge_adjustment.csv' CSV HEADER`) y decide con
   colecturía cómo compensar esos cargos.

---

## 5. Limitaciones conocidas

- **La configuración no está versionada.** Cada conciliación usa la política vigente en ese
  momento. Un cambio de porcentaje o de días aplica a todo lo que se concilie después,
  incluso a pagos hechos antes del cambio que todavía estén en revisión. La regla usada queda
  congelada en `charge_adjustment.rule_snapshot` solo para los descuentos ya aplicados.
- **No hay crédito a favor.** Si la familia paga el monto completo ($200) dentro del plazo,
  se concilia como un pago normal y no se genera saldo a favor ni devolución por los $6.
  Por una regla anterior a esta rama, ese pago adelantado completo además va a revisión
  manual: `charge_for_auto` exige `due_date <= fecha del comprobante`.
- **El descuento es todo o nada por cargo.** No aplica a cargos con abonos previos, ni cuando
  el movimiento no es exactamente el neto. Tampoco lo propone el sistema en familias con
  varios estudiantes: colecturía puede aplicarlo a mano con
  `apply_early_payment_charge_ids` si el cargo es elegible.
- **n8n solo reenvía el texto.** La cláusula de descuento se agrega al mensaje del
  recordatorio preventivo (`reminder.preventive`) en el backend. n8n no conoce la regla, no
  recalcula montos y no tiene campos estructurados del descuento.
