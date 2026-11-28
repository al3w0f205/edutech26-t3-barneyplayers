<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src/frontend/public/brand/edumatch-logo-oscuro.svg" />
    <source media="(prefers-color-scheme: light)" srcset="src/frontend/public/brand/edumatch-logo-claro.svg" />
    <img alt="EduMatch — Conciliación escolar inteligente" src="src/frontend/public/brand/edumatch-logo-claro.svg" width="240" />
  </picture>
</p>

# EduMatch — Conciliación inteligente de pagos y prevención de mora escolar (Track 3)

**Equipo:** BarneyPlayers (Categoría Open · Track T3 · Soluciones comerciales y administrativas para instituciones)

> *EduMatch no solo registra quién pagó: anticipa quién tiene riesgo de dejar de pagar y actúa antes, con planes de pago y comunicación oportuna.*

---

## 1. Problema

En las instituciones educativas particulares de Ecuador, los padres de familia envían comprobantes de transferencias bancarias (fotos o PDF) por canales dispersos como WhatsApp o correo electrónico. El departamento financiero (colecturía) debe identificar manualmente a qué estudiante o familia corresponde cada abono, buscar el movimiento en el extracto bancario descargado en Excel/CSV, verificar monto y referencia, actualizar el estado de cuenta y detectar comprobantes duplicados o alterados.

Este trabajo manual genera dos problemas encadenados:

1. **Conciliación lenta y propensa a errores.** En un colegio mediano (modelo del dataset oficial: **240 estudiantes / 204 familias**, **36 familias con hermanos**, pagos recurrentes cada mes) consume horas semanales, retrasa las confirmaciones a los representantes y expone al plantel a errores de digitación y doble registro.
2. **La mora se detecta tarde.** Como el estado de cuenta se actualiza con retraso, colecturía se entera de que una familia dejó de pagar cuando la deuda ya se acumuló. Las acciones (llamadas, cartas, planes de pago) llegan cuando es más difícil recuperar el pago y más costoso para ambas partes.

### ¿Por qué no bastan los convenios de recaudación bancaria?

Muchos colegios pequeños y medianos no cuentan con convenios de recaudación con referencia única por estudiante debido a costos fijos, comisiones por transacción o complejidad de integración con su sistema actual. Incluso cuando existen, **no cubren las transferencias interbancarias directas** que las familias siguen enviando por mensajería. **EduMatch** se adapta a la cuenta bancaria y al flujo Excel/CSV que el colegio ya usa, con **cero migración**.

### Contexto y evidencia externa

Las fuentes siguientes **contextualizan el problema**; no demuestran por sí solas el ahorro de tiempo del prototipo (ver sección 11 para los límites de esta evidencia).

- **El proceso ya ocurre por mensajería.** Instructivos de matrícula de colegios de Quito piden enviar el comprobante de pago a tesorería por correo o WhatsApp [1] y con los nombres y apellidos del estudiante [2], es decir, exigen asociar cada pago a un registro escolar.
- **Las excepciones son parte del proceso.** Hay instituciones que establecen un procedimiento formal de corrección o devolución para pagos erróneos o duplicados [3].
- **El control manual es un problema documentado.** Trabajos de titulación de la Universidad Politécnica Salesiana describen, en escuelas ecuatorianas, registros manuales inadecuados y dificultades para verificar cobros, y proponen automatizar el registro y la consulta [4][5].
- **Presión financiera en la educación particular.** La prensa reporta, a partir de un estudio regional, que aproximadamente 10 de cada 100 padres no pagan a tiempo [6], y describe una crisis económica con reducción de alumnos en la educación particular [7][8][9]. Esto motiva anticipar la mora, no solo conciliar pagos.

### Soluciones existentes y diferenciación

Ya existen proveedores comerciales de gestión financiera escolar, cobranza y conciliación, por ejemplo Mattilda [11][12], y colegios que adoptan plataformas digitales de gestión y pagos [13]. EduMatch no parte de que el problema esté sin atender, sino de una **hipótesis de diferenciación que debemos validar** comparando funcionalidades:

| Hipótesis de diferenciación | Estado |
|---|---|
| Se adapta al flujo CSV/Excel y a la cuenta bancaria que el colegio ya usa (cero migración) | _A validar con tesorería_ |
| Autohospedado: los datos del colegio no dependen de una plataforma de terceros (solo la IA es externa) | Decisión de arquitectura |
| Predicción de mora **explicable**, con acción preventiva y planes de pago en el mismo flujo | _A validar frente a la oferta de proveedores_ |
| Conciliación determinista contra el extracto, con la IA limitada a extraer campos y revisión humana en casos dudosos | Decisión de arquitectura |

> Las fuentes de proveedores (Mattilda) son empresariales; se usan para estudiar el mercado y comparar funcionalidades, no como evidencia independiente.

---

## 2. Usuario objetivo y validación

- **Usuario primario:** Analista de colecturía / Asistente financiero de unidad educativa particular (concilia transferencias diarias, actualiza estados de cuenta y gestiona la cartera vencida).
- **Usuario secundario:** Representantes legales / Padres de familia que realizan transferencias y necesitan confirmación ágil de que su pago fue aplicado, y opciones claras cuando enfrentan dificultades de pago.
- **Usuario terciario:** Dirección / Rectorado, que necesita proyección de recaudo y visibilidad del riesgo de cartera.

### Evidencia de validación (entrevista de campo · Quito, 27 nov 2026)

Registros anonimizados conforme a la LOPDP:

- **`ADM-001` (Personal administrativo / colecturía):** Confirmó que el principal cuello de botella no es solo recibir transferencias, sino cruzar manualmente capturas de pantalla enviadas por WhatsApp contra el extracto del banco en Excel, especialmente en los primeros 10 días del mes y cuando una familia paga por varios hermanos en una sola transferencia.
- **`REP-001` (Representante legal):** Señaló que tras enviar el comprobante no recibe confirmación oportuna y desconoce si su abono ya fue registrado o si debe reenviarlo.

**Línea base cuantitativa para el piloto (Fase 1):**

La entrevista inicial validó cualitativamente el dolor operativo (conciliación manual contra Excel y falta de confirmación oportuna). Para evitar cifras inventadas, la medición cuantitativa de línea base se levantará con el primer plantel piloto usando el guion de [`docs/guion_entrevista.md`](docs/guion_entrevista.md):

| Dato de línea base | Estado en el MVP |
|---|---|
| Horas semanales de conciliación manual | A medir en piloto Fase 1 (benchmark sintético disponible en `docs/backend/benchmark-reconciliation.md`) |
| % aproximado de familias que pagan después de la fecha de vencimiento | Referencia externa contextual: ~10 % en Ecuador [6]; dato propio del plantel a medir en piloto |
| Gestión actual de cartera vencida (llamadas, cartas y tiempo invertido) | Validado cualitativamente como proceso reactivo y manual; tiempos exactos a medir en piloto |
| Uso previo de planes de pago y tasa de recuperación | A levantar con colecturía durante el piloto |

---

## 3. Alcance (qué NO haremos en este MVP)

- No reemplazamos el ERP contable del colegio ni emitimos facturación electrónica ante el SRI.
- No integramos pasarela bancaria en producción; trabajamos con extractos bancarios sintéticos en CSV y conciliación asistida.
- No aprobamos pagos automáticamente sin respaldo en el extracto bancario.
- No manejamos datos personales reales ni tomamos decisiones sancionatorias: el score de riesgo **prioriza ayuda y contacto preventivo**, y toda decisión sobre una familia la toma una persona.
- WhatsApp Business queda fuera del MVP (requiere aprobación de Meta); el canal de demostración del chatbot y autoservicio para familias y colecturía es la **aplicación web** (`https://edumatch.rondira.com`).

---

## 4. Solución

EduMatch tiene tres capas que se alimentan entre sí:

| Capa | Qué hace |
|---|---|
| **1. Conciliación** | Recibe comprobantes y extractos, extrae datos con IA, cruza de forma determinista contra el banco y mantiene el estado de cuenta al día. |
| **2. Predicción de mora** | Con el historial de pagos ya conciliado, calcula un score de riesgo explicable por familia y lo actualiza con cada pago. |
| **3. Acción preventiva y chatbot** | Dispara recordatorios escalonados, ofrece planes de pago y permite a padres y a colecturía consultar el estado por chat. |

### 4.1 Funcionalidades principales

1. **Carga de comprobantes de baja fricción (2 clics)** con código `EST-###` + `REP-###`, o enviando la foto directamente al chatbot.
2. **Extracción con IA/OCR** de monto, fecha, banco y número de referencia.
3. **Conciliación determinista** contra el extracto CSV, con clave idempotente `banco + referencia + fecha + monto`.
4. **Reconciliación diferida:** si el comprobante llega antes que el extracto, queda `pendiente_extracto` y se reevalúa al cargar el siguiente CSV.
5. **Cola de revisión humana (1 clic)** para duplicados, montos distintos, pagos multi-hermano o parciales.
6. **Score de riesgo de mora explicable** (semáforo verde/amarillo/rojo) con los factores que lo motivan, por ejemplo: *"pagó después del día 12 en 3 de los últimos 4 meses; saldo creciente; 2 hermanos"*.
7. **Acción preventiva escalonada (n8n):** recordatorio antes del vencimiento → seguimiento si no hay respuesta → escalamiento a colecturía.
8. **Motor de planes de pago:** el colegio define sus reglas (máximo de cuotas, abono inicial mínimo); el sistema calcula 2–3 opciones de forma determinista, el representante elige y colecturía aprueba en 1 clic.
9. **Tracking de promesas de pago:** embudo *al día → recordatorio → promesa → plan → mora*; una promesa incumplida recalcula el score.
10. **Chatbot de doble perfil:**
    - *Representante:* consulta de saldo, estado del pago, solicitud de plan, envío de comprobante.
    - *Colecturía:* "¿qué familias están en riesgo esta semana?", "¿qué pagos están pendientes de revisión?".
11. **Panel financiero:** estados, cola humana, exportación Excel/CSV, métricas de ahorro y **proyección de recaudo** del mes para la dirección.

### 4.2 Arquitectura general

La [arquitectura verificable de la demo](docs/arquitectura.png) distingue la
integración OCR prevista del callback simulado usado en las pruebas.

Todo el stack se **autohospeda** con Docker Compose; lo único externo es el proveedor de IA por API. El backend es un **monolito modular**: una sola aplicación con fronteras internas claras, que puede partirse en servicios cuando el volumen lo justifique.

```mermaid
flowchart TB
    subgraph Usuarios
        P["Representante<br/>portal y chatbot web"]
        C["Colecturía<br/>panel web"]
        D["Dirección<br/>reportes y panel rector"]
    end

    FE["Frontend web<br/>React + Vite"]

    subgraph Orquestacion["Orquestación (autohospedado)"]
        N8N["n8n (n8n/workflows/edumatch-ocr.json)<br/>OCR de comprobantes"]
    end

    subgraph Backend["Backend · FastAPI (autohospedado)"]
        API["API REST /api/v1<br/>autenticación y roles"]
        SVC["Servicios<br/>casos de uso y transacciones"]
        DOM["Dominio puro<br/>conciliación · planes de pago · riesgo"]
        WK["Worker<br/>cola de trabajos + outbox"]
    end

    SC["Scoring ML<br/>FastAPI (src/scoring/)"]
    DB[("PostgreSQL 16")]
    FS[("Almacenamiento<br/>de comprobantes")]
    AI["Gemini OCR en n8n<br/>DeepSeek chat en backend"]

    P --> FE
    C --> FE
    D --> FE
    FE --> API
    N8N -->|"extracción OCR firmada HMAC"| API
    API --> SVC
    SVC --> DOM
    SVC --> SC
    SVC --> DB
    SVC --> FS
    SVC -->|"redacta chat"| AI
    WK --> DB
    WK -->|"evento OCR firmado HMAC"| N8N
    WK -->|"correo SMTP"| P
```

**Principio central:** n8n solo hace OCR (`n8n/workflows/edumatch-ocr.json`). El backend concilia, gestiona planes, consulta el servicio de scoring ML, responde por chat web con DeepSeek y envía avisos por SMTP. La IA extrae campos o redacta texto; nunca decide dinero. Si las claves de Gemini fallan o se agota la cuota, n8n rota claves/modelos de respaldo y, en último caso, devuelve `confidence: 0` (`model: "sin-ocr"`) para derivar el comprobante a revisión humana (`NEEDS_REVIEW`) sin inventar datos.

#### Flujo principal: del comprobante a la acción preventiva

```mermaid
sequenceDiagram
    autonumber
    actor Padre as Representante
    participant FE as Web / Chatbot
    participant API as Backend
    participant IA as API de IA
    participant DB as PostgreSQL
    participant N8N as n8n
    actor Col as Colecturía

    Padre->>FE: Sube comprobante con sus códigos EST y REP
    FE->>API: POST /receipts
    API->>DB: Guarda archivo (hash) y comprobante RECIBIDO
    API->>IA: Extraer monto, fecha, banco, referencia
    IA-->>API: Campos estructurados + confianza
    alt Movimiento ya está en el extracto
        API->>DB: Concilia: crea pago y asignaciones
        API->>N8N: Evento payment.reconciled
        N8N-->>Padre: Confirmación de pago
    else Aún no aparece en el extracto
        API->>DB: Estado PENDIENTE_EXTRACTO
        Col->>API: Sube extracto CSV
        API->>DB: Importa movimientos y re-concilia pendientes
        API->>N8N: Evento payment.reconciled
    else Duplicado, monto distinto, multi-hermano o baja confianza
        API->>DB: Cola de revisión humana
        Col->>API: Aprueba o rechaza en 1 clic
    end
    API->>DB: Recalcula score de riesgo de la familia
    opt El riesgo sube de nivel
        API->>N8N: Evento risk.alert
        N8N-->>Padre: Recordatorio preventivo y oferta de plan de pago
    end
```

#### Máquina de estados del comprobante

```mermaid
stateDiagram-v2
    [*] --> RECEIVED
    RECEIVED --> EXTRACTED: OCR correcto
    RECEIVED --> NEEDS_REVIEW: OCR falla o baja confianza
    EXTRACTED --> MATCHED: coincidencia exacta con el extracto
    EXTRACTED --> PENDING_STATEMENT: aún no está en el extracto
    EXTRACTED --> NEEDS_REVIEW: duplicado, monto distinto, parcial o multi-hermano
    PENDING_STATEMENT --> MATCHED: llega el extracto
    PENDING_STATEMENT --> NEEDS_REVIEW: llega el extracto con discrepancia
    NEEDS_REVIEW --> MATCHED: colecturía aprueba
    NEEDS_REVIEW --> REJECTED: colecturía rechaza
    NEEDS_REVIEW --> RECEIVED: se solicita reenvío
    MATCHED --> [*]
    REJECTED --> [*]
```

> Los diagramas se generan con Mermaid, que GitHub dibuja directamente en el README. Para la entrega se exporta además la versión en imagen a `docs/arquitectura.png`.

### 4.3 Decisiones de IA: qué usa LLM y qué no

| Tarea | Enfoque | Por qué |
|---|---|---|
| Predicción de mora | **Modelo estadístico simple, sin LLM** | Costo cero, explicable y auditable; adecuado al volumen de datos de un colegio. |
| Extracción del comprobante (OCR) | **Modelo multimodal por API** (familia Gemini Flash, configurable) | Calidad suficiente a bajo costo; no consume recursos locales. |
| Chatbot y redacción de mensajes | **DeepSeek Flash desde el backend** (configurable por entorno) | Lenguaje natural sin infraestructura propia. |
| Montos, fechas y planes de pago | **Código determinista** | La IA nunca calcula ni aprueba dinero. |

Control de costo y riesgo: caché por hash del archivo (nunca se procesa dos veces el mismo comprobante), salida JSON estructurada con temperatura 0, y proveedor intercambiable mediante credenciales de n8n. **Si el OCR devuelve baja confianza o falla, el comprobante pasa a revisión humana.**

**Por qué no modelos locales en el MVP:** el colegio objetivo no cuenta con hardware para inferencia local, y optimizar/cuantizar modelos propios consumiría el tiempo limitado del hackathon. Queda como optimización futura (ver sección 9).

### 4.4 Reglas técnicas clave y casos borde

1. **Reconciliación automática diferida** cuando llega el extracto.
2. **Idempotencia compuesta** `banco + referencia + fecha + monto`, para evitar falsos duplicados entre bancos con referencias similares.
3. **Anti-fraude por diseño:** un comprobante editado o falsificado nunca se concilia automáticamente, porque la fuente de verdad es el movimiento real en el extracto.
4. **Human-in-the-loop:** pagos consolidados para varios hermanos, abonos parciales o diferencias de centavos van a la cola de revisión con el detalle extraído.
5. **La IA solo extrae y redacta;** toda comparación numérica, cálculo de plan y decisión de conciliación es determinista.
6. **El chatbot de colecturía consulta solo vistas de solo lectura o herramientas predefinidas,** nunca SQL generado libremente.
7. **Score con validación temporal:** el modelo se entrena con los meses antiguos y se evalúa con los recientes, nunca con mezcla aleatoria que filtre información del futuro.

### 4.5 Arquitectura interna del backend

Capas con dependencias en un solo sentido; la lógica de negocio no depende de ningún framework.

```mermaid
flowchart LR
    R["api/v1<br/>routers finos"] --> S["services<br/>casos de uso"]
    S --> D["domain<br/>lógica pura, sin I/O"]
    S --> RP["repositories<br/>único lugar con SQL"]
    S --> PT["ports<br/>interfaces"]
    PT --> AD["adapters<br/>IA, almacenamiento, n8n"]
    RP --> DB[("PostgreSQL")]
    BP["bank_parsers<br/>un parser por banco"] --> S
    W["workers<br/>cola y outbox"] --> S
```

| Capa | Responsabilidad |
|---|---|
| `api/v1` | Valida entrada, autentica, llama al servicio y responde. Sin lógica de negocio. |
| `services` | Casos de uso. Abren una transacción por caso y orquestan repositorios, dominio y puertos. |
| `domain` | Conciliación, reparto de pagos, planes de pago y riesgo. Funciones puras, sin red ni base de datos; se prueban de forma aislada. |
| `repositories` | Único lugar con SQL. Todas las consultas filtran por `school_id`. |
| `ports` / `adapters` | Cada dependencia externa (OCR, LLM, almacenamiento, notificaciones) detrás de una interfaz. Cambiar de proveedor toca un archivo. |
| `bank_parsers` | Un parser por banco que normaliza cada extracto a un formato canónico. |
| `workers` | Entrega confiable de eventos OCR a n8n y avisos por SMTP; la reconciliación se dispara al importar extractos. |

**Decisiones que evitan reescrituras al crecer:**

- **Multi-colegio desde el inicio:** `school_id` en todas las tablas y en toda consulta; el identificador sale del token, nunca del cliente.
- **Dinero exacto:** `NUMERIC(12,2)` en base de datos y `Decimal` en código; nunca `float`.
- **Idempotencia en la base de datos:** restricciones `UNIQUE` sobre la clave `banco + referencia + fecha + monto` y sobre el hash del archivo. Los reintentos no duplican nada.
- **Entrega confiable de eventos (patrón outbox):** el evento se escribe en la misma transacción que el cambio de estado. El worker envía solicitudes OCR a n8n con HMAC y avisos por SMTP, ambos con reintentos.
- **Auditoría completa:** toda transición de estado queda en una tabla de solo-inserción.

### 4.6 Modelo de datos

El saldo no se guarda: se **deriva** de cargos menos asignaciones. Así se resuelven sin trucos los pagos multi-hermano, los parciales y las correcciones (se compensa con un registro nuevo, nunca se edita un monto).

```mermaid
erDiagram
    SCHOOL ||--o{ FAMILY : tiene
    FAMILY ||--o{ GUARDIAN : "representantes"
    FAMILY ||--o{ STUDENT : "estudiantes"
    STUDENT ||--o{ CHARGE : "cargos"
    BANK_STATEMENT ||--o{ BANK_MOVEMENT : contiene
    FAMILY ||--o{ RECEIPT : envia
    RECEIPT ||--o{ RECEIPT_EXTRACTION : "extracciones OCR"
    RECEIPT ||--o| MATCH : "se concilia en"
    BANK_MOVEMENT ||--o| MATCH : "coincide con"
    BANK_MOVEMENT ||--o| PAYMENT : "origina"
    PAYMENT ||--o{ PAYMENT_ALLOCATION : "se reparte en"
    CHARGE ||--o{ PAYMENT_ALLOCATION : "recibe"
    FAMILY ||--o{ PAYMENT_PLAN : negocia
    PAYMENT_PLAN ||--o{ INSTALLMENT : "cuotas"
    FAMILY ||--o{ PROMISE : promete
    FAMILY ||--o{ RISK_ASSESSMENT : "historial de riesgo"
```

Tablas de soporte: `school_settings` (reglas por colegio), `audit_event` (solo-inserción), `outbox_event`, `app_user`, `guardian_access_token`, `chat_identity`.

#### Guía de PostgreSQL y entidades para el equipo de base de datos

El esquema ejecutable está en `src/backend/app/models/tables.py`
y las migraciones en `src/backend/alembic/versions/`. PostgreSQL 16 se inicializa con
`alembic upgrade head`; cualquier cambio posterior exige una migración nueva. La API y
el worker comparten la misma base. Cada entidad tiene `id` UUID, `created_at` y
`updated_at` con zona horaria. Todas salvo `school` tienen `school_id` FK a `school.id`.

| Grupo | Entidades y campos principales | Relaciones y operaciones |
|---|---|---|
| Colegio y acceso | `school` (nombre); `school_settings` (cuotas, abono mínimo, vencimiento, tolerancias, umbral OCR); `app_user` (email, hash Argon2, rol); `guardian_access_token` (hash, caducidad, uso); `chat_identity` (canal, chat, identidad) | Colegio 1:N usuarios; crear/leer configuración; emitir y canjear enlaces de representante una sola vez. |
| Personas y obligaciones | `family` (código REP); `guardian` (familia, código, nombre, email); `student` (familia, código EST, nombre); `charge` (estudiante, concepto, periodo, fecha límite, monto) | Familia 1:N representantes y estudiantes; estudiante 1:N cargos. Crear/leer; saldo derivado, nunca almacenado. |
| Banco | `bank_statement` (banco, SHA-256 del CSV, rango de fechas); `bank_movement` (lote, banco, referencia, fecha, monto, ordenante, descripción, JSON original) | Lote 1:N movimientos. Importar de forma idempotente y consultar lotes; no editar movimientos usados. |
| Comprobantes | `receipt` (familia, SHA-256, ruta, MIME, estado, origen, estudiantes); `receipt_extraction` (comprobante, proveedor, modelo, versión, campos JSON, confianza, costo, latencia); `match` (comprobante, movimiento opcional, estado, razones) | Familia 1:N comprobantes; comprobante 1:N extracciones. Subir, recibir OCR firmado de n8n, consultar y resolver revisión. |
| Pagos | `payment` (movimiento, familia, monto); `payment_allocation` (pago, cargo, monto) | Movimiento 0:1 pago; pago 1:N asignaciones; cargo 1:N asignaciones. Crear solo con movimiento real; asignaciones ≤ pago. Corregir con registros compensatorios. |
| Cobranza | `payment_plan` (familia, estado, total); `installment` (plan, fecha, monto, estado); `promise` (familia, fecha, monto, estado) | Familia 1:N planes y promesas; plan 1:N cuotas. Simular, proponer, aprobar/rechazar, consultar y actualizar estados. |
| Analítica | `risk_assessment` (familia, score, semáforo, versión, factores, razones, fecha); `api_usage` (día, reserva USD, llamadas) | Snapshots de riesgo y límite diario del chatbot; reportes calculados de cargos y pagos. |
| Operación | `audit_event` (entidad, acción, estados, actor, JSON); `outbox_event` (evento, tipo, payload, estado, intentos); `idempotency_record` (ruta, clave, respuesta) | Auditoría append-only; outbox con reintentos; escrituras repetidas devuelven respuesta previa. |

Restricciones: `UNIQUE(school_id, file_sha256)` en comprobantes y lotes;
`UNIQUE(school_id, bank, reference, date, amount)` en movimientos;
`UNIQUE(bank_movement_id)` en pagos. Los montos son `NUMERIC(12,2)` y `Decimal` en Python.
Las vistas `v_charge_balance` y `v_family_balance` derivan saldo y mora. Un trigger impide
`UPDATE` y `DELETE` de `audit_event`. Las FK y columnas de consulta tienen índices.

Para probar: `docker compose -f src/backend/compose.dev.yml up -d`; desde
`src/backend/`, `uv run alembic upgrade head` y `uv run python -m scripts.seed` con
`SEED_ADMIN_PASSWORD` configurada. El seed es sintético e idempotente. El CRUD externo
está en `docs/backend/frontend-api.md` y `docs/backend/openapi.json`. Pagos, movimientos
usados y auditoría no tienen edición genérica: sus escrituras pasan por servicios que
validan la conciliación y registran eventos en una transacción.

### 4.7 Stack tecnológico

| Capa | Elección |
|---|---|
| Base de datos | PostgreSQL 16 (pgvector solo si el chatbot usa RAG) |
| Backend y scoring | Python 3.12 · FastAPI · SQLAlchemy 2 (asíncrono) · Alembic · pandas · scikit-learn |
| Frontend | React 19 · Vite · TypeScript · CSS tokens propios · Vitest |
| Orquestación | n8n autohospedado |
| Proxy y despliegue | Caddy · Docker Compose |
| IA | API multimodal para OCR y chatbot, intercambiable por configuración |
| Calidad | pytest + testcontainers · Hypothesis · ruff · mypy estricto · GitHub Actions |

---

## 5. Métricas de éxito del MVP

| Métrica | Meta del MVP |
|---|---|
| Falsos positivos en conciliación automática (aprobar pago inexistente o duplicado) | **0 %** |
| Conciliación automática en casos de coincidencia exacta | **≥ 85 %** |
| Tiempo de procesamiento por comprobante | **< 10 s** (vs. 3–5 min manual) |
| Trazabilidad | **100 %** de comprobantes con estado auditable y notificación al representante |
| Capacidad de detección de mora | **Logrado: 49 %** de las familias morosas dentro del 20 % de mayor riesgo (recall@top-20 %, contra 20 % al azar). AUC 0.75 (IC95 0.68–0.81), validación walk-forward. Ver `src/scoring/MODEL_CARD.md` |
| Detector de comprobantes sospechosos | **Logrado en set sintético:** 16/16 fraudes detectados, 0/24 falsas alarmas, 0 fraudes conciliados (`docs/ml/README.md`) |
| Horas de conciliación ahorradas por mes | Medición de tiempo activo con colecturía planificada para piloto Fase 1; benchmark técnico sintético en `docs/backend/benchmark-reconciliation.md` |

---

## 6. Seguridad, privacidad y datos (LOPDP)

- **Datos 100 % sintéticos:** todo el desarrollo y la demo usan únicamente el dataset oficial sintético (`EST-###`, `REP-###`) y extractos bancarios ficticios (ver `data/README.md`).
- **Control de acceso y autenticación endurecida:**
  - Personal institucional (`ADMIN`, `COLECTURIA`, `DIRECCION`): sesiones en base de datos con cookie `HttpOnly` + `SameSite=Lax` (`Secure` fuera de desarrollo), protección `X-CSRF-Protection: 1`, inicio con **Google OAuth/OIDC** (Gmail o Workspace previamente autorizado con `scripts.staff_access invite`), **verificación MFA de dos códigos** (app TOTP 6 dígitos + correo 8 dígitos, secreto cifrado con Fernet), recuperación de contraseña por enlace de un solo uso y rate limiting compartido en PostgreSQL (ver `docs/backend/staff-auth.md`).
  - Representantes legales: acceso acotado a su familia mediante enlaces firmados / token Bearer (`EST-###` + `REP-###`), sin exponer datos de otras familias ni interactuar con menores de edad.
- **Scoring responsable:**
  - El score **no sanciona**: solo prioriza contacto preventivo y oferta de planes de pago.
  - Es **explicable**: cada score muestra sus factores.
  - Una persona decide cualquier acción sobre una familia.
  - No se usan variables sensibles (etnia, salud, ubicación, discapacidad, etc.).
- **Privacidad hacia el proveedor de IA:** solo se envía lo necesario (imagen del comprobante o texto mínimo), sin códigos que identifiquen a menores. En producción se firmaría un acuerdo de tratamiento de datos con el proveedor y se evaluaría procesamiento en la región o un modelo propio.
- **Retención:** imagen cruda del comprobante con retención máxima de **30 días** tras la conciliación; se conserva solo el registro contable estructurado.
- **Secretos:** claves de API únicamente en `.env` (nunca en el repositorio); `.env.example` sin valores reales.

---

## 7. Escalabilidad y continuación

**Fase 1 — Piloto (0–3 meses)**
- Un colegio real, con consentimiento informado, delegado de protección de datos y datos reales bajo LOPDP.
- Medir línea base real: horas de conciliación, % de mora y % de recuperación.

**Fase 2 — Integración (3–6 meses)**
- API/SFTP bancario para eliminar la carga manual del CSV.
- WhatsApp Business API para confirmaciones y recordatorios.
- Conectores con Runachay y otros sistemas contables escolares.
- Prorrateo automático asistido para pagos multi-hermano y múltiples rubros (pensión, transporte, alimentación).
- Reentrenamiento del modelo de mora con resultados reales (qué planes funcionaron).

**Fase 3 — Multi-colegio (6–12 meses)**
- Arquitectura multi-tenant con aislamiento por colegio en PostgreSQL.
- n8n en modo cola (Redis + workers) y almacenamiento de objetos para comprobantes.
- Modelos de scoring por institución y benchmarks anonimizados entre colegios.

**Optimización de costos**
- Cuando el volumen lo justifique, sustituir el OCR/LLM por API por un modelo propio cuantizado en GPU dedicada.

**Estimación de ahorro e impacto económico (Track 3 · colegio modelo de 240 estudiantes / 204 familias)**

> *Nota metodológica:* cifras paramétricas calculadas sobre el colegio sintético oficial (240 estudiantes / 204 familias) como estimación de viabilidad para validar con la línea base real en el piloto Fase 1 (`docs/guion_entrevista.md` y `docs/backend/benchmark-reconciliation.md`).

| Dimensión | Proceso manual actual | Con EduMatch (estimado) | Impacto / ahorro |
|---|---|---|---|
| **Tiempo de conciliación mensual** (~204 pagos/mes) | 3–5 min por comprobante = **10.2–17.0 h/mes** | ≥ 85 % automático (< 10 s) + 15 % revisión 1 clic = **~1.5–2.5 h/mes** | **~8–14 horas/mes ahorradas** (reducción del ~75–85 % del tiempo de cruce) |
| **Recuperación preventiva de mora** | Reactiva (cuando ya hay cuotas vencidas) | Contacto preventivo priorizado (simulación ML: WhatsApp a riesgo alto/medio) | **+USD 1,704 estimados** feb–jun frente a **~USD 12** en mensajería (2.2× vs. contactar al azar) |
| **Costo operativo autohospedado** | Horas de personal + errores/reprocesos | VPS/LXC (2 vCPU, 4–6 GB RAM: ~USD 12–20/mes) + API OCR/Chat (~USD 2–5/mes) | **~USD 15–25/mes** por institución |

**Adopción y modelo de negocio (hipótesis a validar)**
- **Quién la usa:** Analista de colecturía (operación diaria), representantes legales (carga de comprobante y chatbot web) y dirección/rectorado (panel de salud financiera y proyección de caja).
- **Quién paga y sostiene:** La administración/rectorado de la unidad educativa particular.
- **Precio objetivo (hipótesis):** Suscripción mensual de **USD 0.50–1.00 por estudiante** (~USD 120–240/mes en un colegio de 240 estudiantes), con margen positivo desde el primer plantel frente al costo operativo (~USD 15–25/mes).
- **Siguiente paso concreto:** Piloto controlado de 3 meses en 1 unidad educativa particular en Quito (Fase 1) con acuerdo LOPDP, medición cronometrada de línea base y evaluación de tasa de recuperación.
- **Licencia:** n8n Community usa la licencia *Sustainable Use*; antes de comercializar como servicio a terceros se evaluará la licencia comercial correspondiente.

---

## 8. Equipo · BarneyPlayers

| Integrante | GitHub | Rol principal |
|---|---|---|
| Miguel Alejandro Figueroa Vásquez | `@al3w0f205` | **Backend y Seguridad** (API, conciliación, auth/OAuth/MFA, integración scoring) |
| Emilio Cuenca (Capitán) | `@cripsitorey` | **Coordinación, Integración e Infraestructura** (Docker Compose, Caddy, despliegue) |
| Mathias Yupa | `@mathiasyupa` | **Automatización** (n8n · flujos, webhooks y notificaciones) |
| Arthur Beltrán | `@beltranfuego` | **ML, Datos e IA** (scoring de mora, detector de comprobantes, panel del rector) |
| Felix Ye | `@felixye496-pixel` | **Frontend, Producto y Pitch** (interfaz web React, identidad visual, entrevistas y Show and Tell) |

### 8.1 Reparto de las nuevas funcionalidades

Estas tres funcionalidades amplían EduMatch: el padre paga fácil, el colegio concilia y reactiva
servicios solo, y el rector ve el futuro y decide. Cada una tiene un responsable principal; las
que cruzan áreas indican qué entrega cada parte.

| # | Funcionalidad | Área principal | Responsable |
|---|---|---|---|
| 1 | Desbloqueo automático al pagar | **Backend** | Miguel (`@al3w0f205`) |
| 2 | Detector de comprobantes falsos | **ML + Backend + n8n** | Arthur (score), Miguel (cruce con extracto), Mathias (OCR) |
| 3 | Panel de salud financiera del rector | **Frontend + ML** | Felix (`@felixye496-pixel`, pantalla), Arthur (endpoint de datos) |

#### 1. Desbloqueo automático al pagar · Backend
**Problema:** el padre paga, pero un servicio sigue bloqueado hasta que reclama por mensaje.
**Solución:** al conciliar un pago, el servicio se reactiva solo y se avisa al padre.

- **Backend (Miguel):**
  - Escuchar el evento `payment.reconciled` (outbox) y reactivar el servicio con un conector por
    servicio (transporte, comedor, extracurriculares).
  - Notificar al representante: "su pago fue confirmado y su acceso está activo".
  - Revisión nocturna de **bloqueos huérfanos** (familia al día pero todavía bloqueada): se
    desbloquea y se alerta a colecturía.
  - Registrar cada desbloqueo en `audit_event`.
  - Métrica: tiempo desde que se concilia el pago hasta el desbloqueo (meta: < 1 minuto).
- ⚠️ **Límite legal:** EduMatch **solo gestiona servicios no académicos**. El Reglamento LOEI
  prohíbe conculcar el derecho a la educación por deuda, así que nunca se bloquean el aula virtual,
  las notas, las clases ni los documentos. Si el colegio ya bloquea algo académico, EduMatch lo
  levanta en cuanto se concilia el pago.

#### 2. Detector de comprobantes falsos · ML + Backend + n8n
**Principio:** un comprobante nunca se aprueba solo por verse bien. La fuente de verdad es el
extracto del banco. El detector prioriza la revisión humana y detecta el fraude antes de que
llegue el extracto. Nunca acusa: marca "requiere verificación".

| Capa | Qué revisa | Quién |
|---|---|---|
| A. Contra el banco (decisiva) | El movimiento existe en el extracto con el mismo monto, fecha y referencia | **Backend** |
| B. Duplicados | Hash exacto (SHA-256), hash perceptual de la imagen, referencia ya usada | **ML** (Backend guarda los hashes con `UNIQUE`) |
| C. Consistencia de datos | Formato de referencia por banco, fecha imposible o futura, monto vs pensión, confianza del OCR | **ML** (n8n entrega los campos y la confianza) |
| D. Forense de imagen | Metadatos de software de edición, análisis de niveles de error (ELA) | **ML** |
| E. Comportamiento | Muchos comprobantes seguidos, subido antes de la hora de la transferencia, rechazos previos | **ML** |

- **ML (Arthur):**
  - Función `score_comprobante(...)` → score 0–100 con códigos de razón (`NO_EN_EXTRACTO`,
    `DUPLICADO_PERCEPTUAL`, `REFERENCIA_FORMATO_INVALIDO`, `EDITADO_SOFTWARE`, `FECHA_IMPOSIBLE`…).
  - Niveles: 🟢 0–30 (se concilia **solo si el extracto lo confirma**), 🟡 31–70 (revisión
    humana), 🔴 71–100 (revisión prioritaria y sin aviso de "pago recibido").
  - Set sintético de comprobantes legítimos y alterados para medir detección y falsas alarmas.
- **n8n (Mathias):** el OCR entrega `monto`, `fecha`, `banco`, `referencia`, `ordenante` y la
  confianza de cada campo.
- **Backend (Miguel):**
  - Cruce con el extracto (capa A).
  - Guardar el score y las razones en el comprobante.
  - Enviar los 🟡/🔴 a la cola de revisión humana.

#### 3. Panel de salud financiera del rector · Frontend + ML
**Para quién:** la dirección, que decide y paga la suscripción. Una pantalla que responde
"¿cómo estamos?, ¿cómo cerraremos el año?, ¿a quién podemos perder? y ¿qué hago?".

| Sección | Contenido | Fuente de datos (ML, `src/scoring`) |
|---|---|---|
| A. ¿Cómo estamos? | Cobrado del mes, mora del colegio vs Ecuador (6.1 %, Mattilda 2025), familias por semáforo, % de conciliación automática | `/proyeccion`, `/scores` + backend (conciliación) |
| B. ¿Cómo cerraremos el año? | Caja mensual de febrero a junio con rango del 90 % | `/proyeccion/meses` |
| C. ¿A quién podemos perder? | Familias en riesgo de retiro, estudiantes y pensiones en juego (indicador preventivo, no sanción) | `/retiro` |
| D. ¿Qué hago? | Simulador con controles: canal, a quién contactar, descuento por pronto pago → caja recalculada y beneficio neto | `/simular-politica` |
| E. Esta semana | Top de familias a contactar con acción y borrador de mensaje, planes por aprobar, comprobantes sospechosos | `/riesgo/top`, `/scores/{REP}/accion`, detector |
| F. Confianza | Métricas del modelo, equidad y "decisiones siempre humanas" (LOPDP art. 20) | `/health`, `/equidad` |

- **ML (Arthur):** endpoint `/panel-rector` que entrega las secciones A–F en una sola llamada.
- **Frontend (Felix):** la pantalla, los gráficos (caja con banda de rango)
  y los controles deslizables del simulador.
- **Backend (Miguel):** el dato de conciliación automática y el proxy hacia el scoring
  (`SCORING_URL`).
- **Guion de demo (60 s):**
  1. "16 % de mora, casi el triple que el promedio del país."
  2. "Sin hacer nada, se pierden ~USD 17k hasta junio."
  3. "23 estudiantes en riesgo de retiro, ~USD 60k en juego."
  4. Se mueve el control a "WhatsApp a todos": "+USD 1,700, por USD 12".
  5. Se prueba un descuento del 3 %: "pierde dinero; EduMatch evita una mala decisión".

---

## 9. Cómo ejecutarlo y demo en vivo

- **Demo desplegada en vivo:** <https://edumatch.rondira.com/login> (incluye botón *"Ver demostración con datos simulados"* sin necesidad de credenciales y portal de representantes en `/enviar`).
- **Workflow OCR de n8n exportado:** [`n8n/workflows/edumatch-ocr.json`](n8n/workflows/edumatch-ocr.json) (importable con `infra/scripts/n8n-import.sh`).

Desde la raíz del repositorio, con Docker Compose y Bash disponibles, levanta
PostgreSQL, FastAPI, la interfaz web React (`src/frontend/`) y el servicio de
scoring (`src/scoring/`):

```bash
bash infra/scripts/gen-env.sh
export SCORING_URL=http://scoring:8000
export SCORING_DEMO_SCHOOL_ID=900cb965-4e11-55ba-8e09-07281583c7df
docker compose --profile backend --profile frontend --profile scoring up -d --build
docker compose --profile backend --profile seed run --rm backend-seed
docker compose --profile backend exec backend python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/ready").read().decode())'
```

El seed crea `demo@example.test` con la contraseña local `SEED_ADMIN_PASSWORD`.
Para habilitar el **inicio de sesión con Google OAuth** y la **verificación MFA de dos códigos**,
completa `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`
(`http://localhost/api/v1/auth/google/callback` con Docker o
`http://localhost:3000/api/v1/auth/google/callback` con `npm run dev`), `CORS_ORIGINS` y
autoriza el correo con `python -m scripts.staff_access invite` (guía paso a paso en
[`docs/frontend/README.md`](docs/frontend/README.md) y [`docs/backend/staff-auth.md`](docs/backend/staff-auth.md)).

### Guías y módulos implementados

- **Interfaz web (`src/frontend/`):** [`docs/frontend/README.md`](docs/frontend/README.md) — login con cookie, Google OAuth, MFA de dos códigos, activación/recuperación (`/acceso`), inicio de colecturía, cola de revisión, extractos, reportes, envío de comprobantes y modo demostración.
- **API y nuevos módulos de colecturía/familias:**
  - [Contrato de API](docs/backend/frontend-api.md) y [acceso del personal (OAuth + MFA)](docs/backend/staff-auth.md)
  - [Bandeja priorizada de colecturía](docs/backend/prioritized-worklist.md)
  - [Confirmación de pago con detalle](docs/backend/payment-confirmation.md)
  - [Resumen diario de colecturía](docs/backend/collections-digest.md)
  - [Chatbot de autoservicio para familias](docs/backend/guardian-self-service.md)
  - [Integración de scoring y panel del rector](docs/backend/scoring-integration.md) · [Contrato ML](docs/ml/panel-rector.md)
  - [Contrato OCR](docs/backend/CONTRACT.md) · [Guía de infraestructura](docs/infra/README.md)

DeepSeek, SMTP y Google OAuth requieren credenciales propias en `.env` para pruebas contra
servicios externos. El workflow OCR importable de n8n se conecta mediante el contrato HMAC
documentado. El [benchmark sintético de conciliación](docs/backend/benchmark-reconciliation.md)
verifica los casos técnicos; la medición de tiempo activo con colecturía queda para el piloto.

---

## 10. Estructura del repositorio

```
├── README.md
├── PRIOR_WORK.md      # trabajo previo declarado
├── AI_USAGE.md        # uso de herramientas de IA
├── LICENSE            # MIT
├── .env.example
├── docs/              # arquitectura (arquitectura.png), guías técnicas y pitch
├── n8n/               # workflow OCR exportado (n8n/workflows/edumatch-ocr.json)
├── infra/             # Docker Compose, Caddy, scripts de despliegue y backup
├── data/              # README.md con origen de datos sintéticos, extractos y comprobantes
└── src/               # frontend (React), backend (FastAPI) y servicio de scoring (ML)
```

---

## 11. Fuentes y límites de la evidencia

### Evidencia del proceso administrativo
1. Liceo Internacional (Quito), *Proceso de matriculación 2026-2027*: envío de comprobantes de pago a tesorería por correo o WhatsApp. <https://sites.google.com/liceointernacional.edu.ec/liceo-internacional-26-27/proceso-de-matriculaci%C3%B3n>
2. Andes College, *Matrícula*: comprobante de transferencia con nombres y apellidos del estudiante. <https://andescollege.edu.ec/matricula/>
3. Unidad Educativa Ecuador, *Términos y condiciones*: corrección o devolución de pagos erróneos o duplicados. <https://www.unidadeducativaecuador.edu.ec/terminos>
4. Universidad Politécnica Salesiana (2016), *Sistema de control de matrículas y pensiones* (Unidad Educativa Mercedes de Jesús Molina). <https://dspace.ups.edu.ec/handle/123456789/12298?locale=en>
5. Universidad Politécnica Salesiana (2017), trabajo sobre la Escuela Golfo de Guayaquil: registros manuales y dificultad para verificar cobros. <https://dspace.ups.edu.ec/handle/123456789/14315>

### Contexto económico ecuatoriano
6. El Universo (31 de julio de 2025), *Morosidad escolar en Ecuador: 10 de cada 100 padres no pagan a tiempo, según estudio regional*. <https://www.eluniverso.com/noticias/ecuador/morosidad-escolar-en-ecuador-10-de-cada-100-padres-no-pagan-a-tiempo-segun-estudio-regional-nota/>
7. Ecuavisa (5 de agosto de 2025), *La educación particular en Ecuador enfrenta una crisis económica y recibe cada vez menos alumnos*. <https://www.ecuavisa.com/ecuador/la-educacion-particular-en-ecuador-que-enfrenta-una-crisis-economica-recibe-cada-vez-menos-alumnos-20250805-0029.html>
8. Primicias / Revista Gestión, educación privada y economía de los hogares. <https://www.primicias.ec/revistagestion/analisis/clases-ecuador-estudiantes-economia-hogares-educacion-privada-103881/>
9. La Hora (5 de agosto de 2025), educación particular en Loja: baja demanda y mayor morosidad. <https://www.lahora.com.ec/loja/La-educacion-particular-en-Loja-enfrenta-baja-demanda-y-mayor-morosidad-20250805-0070.html>
10. Mattilda (2025), *Panorama financiero de las instituciones educativas en Latinoamérica* (informe empresarial citado por varios medios). <https://ciec.edu.co/wp-content/uploads/2025/05/PANORAMA-FINANCIERO-DE-LAS-INSTITUCIONES-EDUCATIVAS-EN-LATINOAMERICA-mattilda.pdf>

### Mercado y soluciones existentes
11. Mattilda Ecuador, plataforma financiera escolar. <https://www.mattilda.com.ec/>
12. Mattilda, *Conciliación bancaria en colegios* (perspectiva de proveedor). <https://mattilda.io/conciliacion-bancaria-en-colegios/>
13. Unidad Educativa Particular Porvenir, plataformas. <https://www.ueporvenir.edu.ec/plataformas/>
14. El Universo, startup mexicana en Ecuador: flujo de efectivo y gestión de cobranza en colegios de la región. <https://www.eluniverso.com/noticias/economia/startup-mexicana-opera-en-ecuador-falta-de-flujo-de-efectivo-y-la-gestion-de-cobranza-es-un-problema-comun-en-colegios-de-la-region-nota/>

### Recursos técnicos de n8n (plantillas y documentación)
15. n8n, *Parse invoices and documents with Gemini AI OCR and Google Sheets*. <https://n8n.io/workflows/7239-parse-invoices-and-documents-with-gemini-ai-ocr-and-google-sheets-integration/>
16. n8n, *Extract invoice data into CSV files and Google Sheets using OCR.space*. <https://n8n.io/workflows/20158-extract-invoice-data-into-csv-files-and-google-sheets-using-ocrspace/>
17. n8n, documentación del nodo *Extract From File* (CSV y PDF; no sustituye el OCR de imágenes). <https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.extractfromfile/>

### Límites de la evidencia (lo que estas fuentes NO demuestran)
- **No hay medición local** del tiempo de conciliación. Las horas ahorradas del panel deben calcularse con la línea base obtenida de la entrevista a tesorería (sección 2) y compararse con los tiempos del prototipo.
- La cifra de **10 de cada 100** proviene de una nota de prensa sobre un estudio regional: contextualiza la presión financiera, **no** el tiempo de conciliación ni la tasa de mora de un colegio concreto.
- Las fuentes 1 a 5 fueron localizadas nuevamente al preparar el dossier; las fuentes 6 a 17 conservan los enlaces recopilados previamente y **no se verificaron individualmente** en esa edición.
- Las fuentes de Mattilda son empresariales y las notas que las reproducen no son estudios independientes.
- Los datos del proyecto son exclusivamente **sintéticos**.

### Plantillas y herramientas de terceros (declaración)
Las plantillas de n8n [15][16] y el nodo *Extract From File* [17] se usan como **referencia o punto de partida** y deben declararse en `PRIOR_WORK.md`, igual que el uso de IA en `AI_USAGE.md`.
