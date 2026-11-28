# Migración 0005 · Integridad del modelo y cobranza

Archivo: `src/backend/alembic/versions/0005_integridad_cobranza.py` (va después de `0004_staff_google_mfa`).

## Qué corrige

| # | Problema | Solución |
|---|---|---|
| 1 | El aislamiento entre colegios solo existía en el código: una fila podía apuntar a una familia de otro colegio | `UNIQUE (school_id, id)` en las tablas padre y **FK compuestas** `(school_id, x_id)` en 27 relaciones |
| 2 | Se podían duplicar cargos | `UNIQUE (school_id, student_id, concept, period)` en `charge` |
| 3 | Estados en texto libre | `CHECK` en `receipt`, `match`, `payment_plan`, `installment`, `promise`, `outbox_event`, `risk_assessment`, `app_user.role` y los rangos de `school_settings` |
| 4 | Las asignaciones podían sumar más que el pago o que el cargo | `CHECK amount <> 0` y un trigger diferido `allocation_totals` (`ALLOCATION_EXCEEDS_PAYMENT` / `ALLOCATION_EXCEEDS_CHARGE`). Las correcciones compensatorias negativas siguen permitidas |
| 5 | `receipt.student_codes` era un arreglo JSON | Tabla `receipt_student (receipt_id, student_id)` con FK y backfill. La columna JSON queda como copia de compatibilidad |
| 6 | Un plan no decía qué deuda cubría | `payment_plan_charge (plan_id, charge_id, amount)`, `promise.plan_id` y `payment_plan.source` / `rationale` |
| 7 | Saldos atados a `CURRENT_DATE` (la demo mostraba todo vencido) | Funciones `charge_balance_as_of(school, fecha)` y `family_balance_as_of(school, fecha)`. Cuentan solo los pagos con fecha bancaria hasta el corte. Las vistas `v_*` se mantienen |
| 8 | Sin registro de contactos | `contact_log`, con `UNIQUE (school_id, family_id, kind, period)`: un mismo tipo de mensaje, una vez por periodo |
| 9 | Desbloqueo de servicios sin modelo | `service_block`: solo `TRANSPORTE`, `COMEDOR` y `EXTRACURRICULAR`; un índice único parcial impide dos bloqueos activos iguales |
| 10 | El score del detector solo quedaba en auditoría | `receipt.fraud_score` (0–100) y `receipt.fraud_reasons` |
| 11 | Consulta del último riesgo lenta | Índice `(school_id, family_id, calculated_at DESC)` |

## La 0001 ya no crea tablas futuras

Antes, la `0001_initial` ejecutaba `create_all` con **todos** los modelos actuales, así que en una base nueva cada tabla posterior ya existía antes de su migración. Ahora la 0001 crea solo sus 24 tablas originales (`INITIAL_TABLES`).

Regla para las migraciones siguientes: escribir el DDL explícito y usar `IF NOT EXISTS` para las columnas que también estén en el modelo.

## Verificado
`tests/test_database.py` corre sobre PostgreSQL 16 real:
- migra y carga el seed;
- intenta romper cada regla nueva: FK entre colegios, estado inválido, cargo duplicado, asignación excesiva;
- baja hasta la base vacía.
