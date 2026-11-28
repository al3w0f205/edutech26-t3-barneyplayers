# AGENTS.md — Reglas permanentes de EduMatch (Backend)

Lee y cumple este archivo en toda tarea sobre este repositorio.

---

## Contexto
**EduMatch** es un backend para colegios particulares de Ecuador (~1,500 estudiantes por colegio, multi-colegio a futuro) con cuatro capacidades principales:
1. Conciliación de comprobantes de transferencia subidos por padres contra extractos bancarios CSV.
2. Predicción de riesgo de mora por familia con un score explicable.
3. Propuesta y gestión de planes de pago.
4. Exposición de herramientas para un chatbot.

**n8n** (gestionado por otra persona) orquesta notificaciones y consume nuestros webhooks.

---

## Stack (versiones fijadas con `uv.lock`)
- **Lenguaje y gestor:** Python 3.12 · `uv` (`uv.lock` obligatorio).
- **Web y validación:** FastAPI · Pydantic v2.
- **Datos:** SQLAlchemy 2 asíncrono · `psycopg` 3 · Alembic · PostgreSQL 16.
- **Calidad y pruebas:** `pytest` · `testcontainers` · `Hypothesis` · `ruff` · `mypy --strict`.

---

## Arquitectura (monolito modular por capas)
Ubicación exclusiva del backend: `src/backend/`.

```text
app/api/v1        → Routers finos (HTTP, validación de entrada/salida)
  ↓
app/services      → Casos de uso (abren y confirman la transacción)
  ↓
app/domain        → Lógica PURA (reglas, estados, decisiones con códigos de razón)
  ↓
app/repositories  → Único lugar con SQL (PostgreSQL vía SQLAlchemy 2 async)
```

Módulos transversales:
- `app/ports` (interfaces) y `app/adapters` (implementaciones externas + adaptadores fake para pruebas).
- `app/bank_parsers`, `app/workers`, `app/core`, `app/models`, `app/schemas`.

---

## Reglas innegociables
1. **Pureza de dominio:** `app/domain` NUNCA importa FastAPI, SQLAlchemy, `httpx` ni nada de I/O. Solo funciones puras que reciben datos y devuelven decisiones con códigos de razón.
2. **Dinero exacto:** Usa SIEMPRE `Decimal` en Python y `NUMERIC(12,2)` en base de datos. Prohibido `float` para montos. Aplica redondeo explícito `ROUND_HALF_UP`.
3. **Aislamiento multi-colegio:** Todas las tablas llevan `school_id` y todo repositorio filtra por `school_id`. Obtén `school_id` del token de autenticación, NUNCA del cliente.
4. **IDs y fechas:** Usa IDs `UUID` (`uuid7` si está disponible). Guarda toda fecha-hora en `timestamptz` UTC; calcula fechas de negocio (vencimientos) en zona `America/Guayaquil`.
5. **Ledger inmutable:** Nunca actualices ni borres un monto financiero; corrige con registros compensatorios. Deriva el saldo de cargos menos asignaciones; no lo almacenes como columna mutable.
6. **Límite estricto de la IA:** La IA (OCR/LLM) solo extrae datos y redacta texto. NUNCA decide conciliaciones, montos, planes ni aprueba pagos. Toda comparación numérica es determinista.
7. **Fuente de verdad bancaria:** Nunca concilies un comprobante sin un movimiento real en el extracto bancario.
8. **Human-in-the-Loop:** Envía a revisión humana todo caso dudoso (duplicado, monto distinto, abono parcial, multi-hermano, baja confianza del OCR). Ante la duda, revisión humana.
9. **Idempotencia:** Garantiza unicidad en base de datos (`UNIQUE`) y exige header `Idempotency-Key` en endpoints de escritura. Los reintentos no deben duplicar registros.
10. **Transacciones:** Un caso de uso = una transacción abierta en `app/services`. Los repositorios NUNCA hacen `commit`.
11. **Estados y auditoría:** Permite cambios de estado únicamente mediante transiciones válidas definidas en `app/domain/`. Cada transición escribe un registro en `audit_event` (tabla append-only).
12. **Puertos y adaptadores:** Coloca toda dependencia externa (OCR, LLM, almacenamiento, notificaciones) detrás de un puerto en `app/ports` con adaptador en `app/adapters` y un adaptador fake para pruebas.
13. **Errores de API:** Devuelve errores en formato `application/problem+json` con un campo `code` estable en `UPPER_SNAKE_CASE` (ej. `RECEIPT_DUPLICATE`). Redacta los mensajes para humanos en español sin alterar el `code`.
14. **SQLAlchemy explícito:** Prohibido lazy loading; usa cargas explícitas y `expire_on_commit=False`. Los repositorios NUNCA devuelven entidades ORM a capas superiores.
15. **Logs seguros:** Nunca registres datos personales ni contenido de comprobantes en logs. Emite logs estructurados incluyendo `request_id`.
16. **Seguridad:** Valida tipo de archivo por contenido (magic bytes), limita tamaño, ignora el nombre original, no expongas PostgreSQL, carga secretos solo por variables de entorno y escapa celdas que empiecen con `=`, `+`, `-`, `@` en exportaciones CSV/Excel.
17. **Datos sintéticos:** Trabaja exclusivamente con datos 100 % sintéticos (`EST-###`, `REP-###`). Prohibido usar datos personales reales.

---

## Protección de archivos existentes
- Escribe todo el backend nuevo SOLO dentro de `src/backend/` y archivos nuevos en `docs/`.
- No modifiques `n8n/`, `data/` (solo lectura), `README.md`, `AI_USAGE.md`, `PRIOR_WORK.md`, `LICENSE` ni `.gitignore`, salvo instrucción explícita en la tarea.
- Verifica si un archivo ya existe antes de crearlo o editarlo. Si existe y no lo creaste tú en la tarea actual, NO lo sobrescribas: reporta el conflicto y espera confirmación.
- Nunca borres ni muevas archivos que no sean tuyos. Para `.env.example` y `.gitignore` de la raíz, solo propón líneas a **añadir** sin reemplazar contenido existente.

---

## Flujo de trabajo
- Inspecciona el código existente antes de escribir y sigue sus convenciones.
- Justifica en el mensaje final cualquier dependencia nueva que agregues.
- Incluye pruebas en toda funcionalidad nueva. Usa PostgreSQL real con `testcontainers` en pruebas de integración (prohibido SQLite).
- Antes de dar una tarea por terminada, ejecuta y verifica en verde:
  - `ruff check`
  - `ruff format --check`
  - `mypy --strict`
  - `pytest`
  No declares la tarea terminada si alguno falla.
- Haz estrictamente lo que pide la tarea. Si detectas mejoras o problemas adicionales, lístalos al final sin ejecutarlos.
- Realiza commits pequeños con mensajes descriptivos (`feat:`, `fix:`, `test:`, `chore:`, `docs:`).

---

## Fuera de alcance de este repo de backend
**n8n**, el `docker-compose` de infraestructura y el despliegue los gestiona otra persona. En este alcance solo se mantienen el `Dockerfile` del backend y un `compose.dev.yml` mínimo (solo PostgreSQL) para desarrollo local.
