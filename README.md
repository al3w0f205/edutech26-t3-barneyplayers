# EduMatch — Conciliación inteligente de pagos escolares (Track 3)

**Equipo:** BarneyPlayers (Categoría Open · Track T3 · Soluciones comerciales y administrativas para instituciones)

---

## 1. Problema
En las instituciones educativas particulares de Ecuador, los padres de familia envían comprobantes de transferencias bancarias (fotos o PDF) por canales dispersos como WhatsApp o correo electrónico. El departamento financiero (colecturía) debe identificar manualmente a qué estudiante o familia corresponde cada abono, buscar el movimiento en el extracto bancario descargado en Excel/CSV, verificar monto y referencia, actualizar el estado de cuenta y detectar comprobantes duplicados o alterados.

En un colegio mediano (como el modelo de **240 estudiantes / 204 familias** del dataset oficial, con **36 familias con hermanos** y pagos recurrentes cada mes), esta conciliación manual consume `[COMPLETAR POR EL EQUIPO CON DATOS DE LA ENTREVISTA]`, retrasa la emisión de confirmaciones a los representantes y expone al plantel a errores de digitación y doble registro.

### ¿Por qué no bastan los convenios de recaudación bancaria?
Muchos colegios pequeños y medianos no cuentan con convenios de recaudación con referencia única por estudiante debido a costos fijos, comisiones por transacción o complejidad de integración con su sistema actual. Incluso cuando existen, **no cubren transferencias interbancarias directas** que las familias siguen enviando por mensajería. **EduMatch** se adapta a la cuenta bancaria y al flujo Excel/CSV que el colegio ya usa, con **cero migración**.

---

## 2. Usuario objetivo y validación
* **Usuario primario:** Analista de colecturía / Asistente financiero de unidad educativa particular (responsable de conciliar transferencias diarias contra el extracto bancario y actualizar estados de cuenta).
* **Usuario secundario:** Representantes legales / Padres de familia que realizan transferencias bancarias y necesitan confirmación ágil de que su pago fue aplicado.

### Evidencia de validación (entrevista de campo · Quito, 27 nov 2026)
Registros anonimizados conforme a la LOPDP:
* **`ADM-001` (Personal administrativo / colecturía):** Confirmó que el principal cuello de botella no es solo recibir transferencias, sino cruzar manualmente capturas de pantalla enviadas por WhatsApp contra el extracto del banco en Excel, especialmente en los primeros 10 días del mes y cuando una familia paga por varios hermanos en una sola transferencia. *(Línea base de volumen/horas a completar con la cifra exacta de la entrevista en sede para el cálculo de ahorro en el panel).*
* **`REP-001` (Representante legal):** Señaló que tras enviar el comprobante no recibe confirmación oportuna y desconoce si su abono ya fue registrado o si debe reenviarlo.

---

## 3. Alcance (qué NO haremos en este MVP)
* No reemplazamos el ERP contable del colegio ni emitimos facturación electrónica ante el SRI.
* No integramos pasarela bancaria en producción; trabajamos con extractos bancarios sintéticos en CSV y conciliación asistida.
* No aprobamos pagos automáticamente sin respaldo en el extracto bancario ni manejamos datos personales reales.

---

## 4. Solución y arquitectura propuesta
**EduMatch** automatiza la recepción, extracción, validación y conciliación de comprobantes integrando una interfaz web de baja fricción (2 clics), extracción con IA/OCR y **n8n** como motor de orquestación con **dos entradas de datos** (comprobante del representante y extracto CSV de colecturía) y **reconciliación diferida**:

```text
  [Entrada A: Representante]                     [Entrada B: Colecturía]
  Sube comprobante (Foto/PDF)                    Sube extracto bancario (CSV)
  con EST-###, REP-### y correo                          │
               │                                         ▼
               ▼                            [Webhook n8n: Ingesta Extracto]
  [Webhook n8n: Recibir archivo]            Almacena movimientos bancarios
               │                            y dispara RE-CONCILIACIÓN automática
               ▼                            de comprobantes pendientes
  [IA / OCR: Extraer monto, fecha,                       │
   banco y # referencia]                                 │
               │                                         │
               ▼                                         ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │       Motor de Conciliación Determinista (n8n)                      │
  │  Búsqueda en extracto: banco + referencia normalizados              │
  │  Hash (banco+ref+fecha+monto): solo reenvío exacto del comprobante  │
  ├─────────────────────────────────────────────────────────────────────┤
  │  • Coincidencia exacta verificada   ──► conciliado                  │
  │  • Duplicado / Monto distinto /                                     │
  │    Ordenante / Multi-hermano / Otro ──► revision_humana             │
  │  • Aún no aparece en extracto       ──► pendiente_extracto          │
  │                                         (se reintenta al subir CSV) │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 │
               ┌─────────────────┴─────────────────┐
               ▼                                   ▼
  [Base de datos y Panel Financiero]   [Notificación por Correo (n8n)]
  Estados, cola humana, exportación    Confirmación de "conciliado" o
  Excel/CSV y métricas de ahorro       "en revisión" (sin causa interna)
```

> *Diagrama fuente en Mermaid disponible en [`docs/arquitectura.mmd`](docs/arquitectura.mmd); debe exportarse a `docs/arquitectura.png` para la entrega.*

### Reglas técnicas clave y orden de decisión
1. **Re-conciliación automática cuando llega el extracto:** Si el padre sube el comprobante antes de que colecturía cargue el CSV del banco, el comprobante queda en estado `pendiente_extracto`. Apenas colecturía carga el siguiente CSV, el webhook de ingesta de n8n re-evalúa automáticamente todos los pendientes.
2. **Búsqueda normalizada vs. hash de reenvío:** La búsqueda en el extracto bancario se realiza por **`banco` y `referencia` normalizados** (fecha en un solo formato ISO `YYYY-MM-DD`, referencia sin ceros a la izquierda, texto en mayúsculas), **nunca por el hash**. El hash compuesto `hash(banco + referencia + fecha + monto)` se usa únicamente para detectar el mismo comprobante enviado dos veces (reenvío idéntico), sin impedir detectar diferencias de monto sobre una misma referencia.
3. **Orden de decisión del motor determinista:**
   1. Si no existe el movimiento en el extracto: estado `pendiente_extracto`.
   2. Si el movimiento ya fue reclamado por otro comprobante: `revision_humana` por duplicado.
   3. Si el monto del comprobante difiere del movimiento: `revision_humana` por monto distinto.
   4. Si la fecha difiere en más de un día: `revision_humana`.
   5. Si el ordenante no corresponde al representante: `revision_humana` por posible referencia ajena.
   6. Si el monto equivale a la suma de varios hijos o es un abono parcial: `revision_humana`.
   7. Si el monto coincide con la pensión pendiente del estudiante: `conciliado`.
   8. Cualquier otro caso: `revision_humana`.
4. **Mitigación de referencias ajenas y fraude:** El extracto prueba que entró el dinero, pero no a quién pertenece; el uso de referencias ajenas se mitiga comparando el ordenante y permitiendo que cada movimiento se reclame una sola vez. *Límite conocido:* si el extracto del banco no expone el nombre del ordenante o un tercero reclama antes un movimiento legítimo, la asignación requiere verificación manual en colecturía.
5. **Límites de la IA, OCR y fallback (C4):** La IA solo extrae campos del comprobante; toda comparación numérica es determinista. En la **demo**, el modelo externo recibe exclusivamente **imágenes sintéticas** (con fallback a **Ollama local `qwen3.5:4b`** o derivación a `revision_humana`); en **producción**, debe ejecutarse el modelo local para que los comprobantes no salgan de la red del plantel.
6. **Notificaciones del MVP:** El canal de confirmación del MVP es **correo electrónico** (solicitado al representante en el formulario de carga). Cuando un caso pasa a `revision_humana`, el correo indica únicamente que el comprobante está **"en revisión"**, sin revelar la causa interna.

### Modelo de estados
| Estado | Significado | Quién lo asigna | Transiciones posibles |
| :--- | :--- | :--- | :--- |
| `pendiente_extracto` | Comprobante recibido cuyo movimiento aún no aparece en el extracto bancario cargado. | Motor determinista (n8n) | `conciliado`, `revision_humana`, `rechazado` |
| `conciliado` | Coincidencia exacta validada contra el extracto bancario y la pensión pendiente del estudiante. | Motor determinista (n8n) | *(Estado final)* |
| `revision_humana` | Caso con duplicado, diferencia de monto/fecha, ordenante distinto, pago multi-hermano, abono parcial o baja confianza de OCR. | Motor determinista (n8n) | `resuelto_manual`, `rechazado` |
| `resuelto_manual` | Pago validado y aplicado manualmente por colecturía tras revisar la evidencia. | Analista de colecturía (humano) | *(Estado final)* |
| `rechazado` | Comprobante descartado por duplicado inválido, error irrecuperable o falta de respaldo bancario. | Analista de colecturía (humano) | *(Estado final)* |

* **Auditoría de decisiones humanas:** Toda transición hacia `resuelto_manual` o `rechazado` registra obligatoriamente **quién** tomó la decisión, **cuándo** (timestamp) y **por qué** (motivo).
* **Garantía de unicidad en base de datos:** Que un movimiento bancario solo pueda ser reclamado una vez se garantiza mediante una **restricción única (`UNIQUE`) en la base de datos** sobre el movimiento reclamado, no únicamente con una consulta previa en n8n (evitando condiciones de carrera ante envíos simultáneos).

### Stack tecnológico y componentes
* **Base de datos:** **SQLite** *(decisión del equipo, confirmar)* para almacenar movimientos del extracto, comprobantes, estados, auditoría humana y garantizar la restricción `UNIQUE` sobre cada movimiento reclamado.

| Capa | Tecnología | Notas |
| :--- | :--- | :--- |
| **Frontend** | Next.js + React + Tailwind CSS (Node.js) | Formulario de carga (`EST-###`, `REP-###`, correo) y panel financiero |
| **Orquestación** | n8n (Docker) | Webhooks de comprobante/extracto, motor determinista, correo SMTP y purga programada |
| **Base de datos** | SQLite *(decisión del equipo, confirmar)* | Persistencia local auditable con restricción `UNIQUE` por movimiento |
| **OCR principal** | API LLM / OCR multimodal externo (`[COMPLETAR POR EL EQUIPO]`) | Solo imágenes sintéticas en la demo |
| **Fallback local** | Ollama (`qwen3.5:4b`) | Respaldo offline en demo y opción recomendada en producción dentro de la red del plantel |

---

## 5. Métricas de éxito del MVP
| Métrica | Meta del MVP | Conjunto de prueba (`docs/matriz_pruebas.md`) |
| :--- | :--- | :--- |
| **Falsos positivos en conciliación automática** (aprobar pago inexistente, duplicado o ajeno) | **0 casos sobre el total de la matriz de pruebas** | Casos negativos (`TC-02`, `TC-03`, `TC-04`, `TC-05`, `TC-07`, `TC-08`) |
| **Conciliación automática en coincidencias exactas** | **≥ 85 %** *(medido solo sobre coincidencias exactas; los pagos de varios hermanos van a `revision_humana` por diseño)* | Casos de coincidencia exacta (`TC-01`, `TC-06` fase 2) |
| **Tiempo de procesamiento por comprobante (modelo externo)** | **`[POR MEDIR]`** | Todos los casos (`TC-01` a `TC-08`) |
| **Tiempo de procesamiento por comprobante (modelo local Ollama `qwen3.5:4b`)** | **`[POR MEDIR]`** | Todos los casos (`TC-01` a `TC-08`) |
| **Trazabilidad** | **100 %** de comprobantes con estado auditable y notificación al representante | Todos los casos (`TC-01` a `TC-08`) |

### Fórmula de ahorro de tiempo operativo
```text
horas_ahorradas_mes = comprobantes_mes × minutos_manual × tasa_automática ÷ 60
```
* `comprobantes_mes` y `minutos_manual`: `[COMPLETAR POR EL EQUIPO CON DATOS DE LA ENTREVISTA]` (levantados con el guion en `docs/guion_entrevista.md`).
* El panel financiero mostrará explícitamente los supuestos ingresados y aclarará que cualquier cifra calculada es una **estimación** hasta contar con el dato real de la institución.

---

## 6. Seguridad, privacidad y datos (LOPDP)
* **Datos 100 % sintéticos:** Todo el desarrollo y la demo usan únicamente el dataset oficial sintético (`EST-###`, `REP-###`) y extractos bancarios ficticios (`data/README.md`).
* **Control de acceso en carga:** Dado que los códigos `EST-###` y `REP-###` son secuenciales y adivinables, en la **demo** el formulario aplica un **límite de intentos por IP** y responde con un **mensaje de error genérico** (sin confirmar si un código existe). En **producción**, evoluciona a **enlaces firmados** o sesión autenticada del representante legal adulto (nunca se interactúa con menores de edad).
* **Notificaciones con reserva de causa:** El canal del MVP es **correo electrónico** (solicitado en el formulario). Ante cualquier caso derivado a `revision_humana`, el correo informa solo **"en revisión"**, evitando filtrar la causa interna (duplicado, ordenante distinto o monto diferente).
* **Privacidad del OCR:** En la **demo**, el modelo externo recibe únicamente **imágenes sintéticas**. En **producción**, **debe** usarse el modelo local (ej. Ollama dentro de la red del plantel) para que los comprobantes reales no salgan de la infraestructura institucional.
* **Retención y borrado automático:** Un **flujo programado de n8n** elimina automáticamente las imágenes crudas una vez cumplido el plazo definido, conservando solo el registro contable estructurado. En **producción** el plazo es de **30 días** tras la conciliación; para la **demo** se configura con un **plazo corto** para validar la purga en vivo.

---

## 7. Equipo · BarneyPlayers
| Integrante | GitHub | Rol principal |
| --- | --- | --- |
| Emilio Cuenca (Capitán) | `@cripsitorey` | Construcción (Backend / API / Conciliación) |
| Miguel Alejandro Figueroa Vásquez | `@al3w0f205` | Construcción (Frontend / Panel / Integración) |
| Mathias Yupa | `@mathiasyupa` | Automatización (n8n · Webhooks y Notificaciones) |
| Arthur Beltrán | `@beltranfuego` | Automatización + **Datos e IA** (OCR / Guardrails / Datos sintéticos) |
| Felix Ye | `@felixye496-pixel` | Producto + Pitch (Entrevistas, ROI y Show and Tell) |

---

## 8. Siguientes pasos (post-hackathon)
* Integración directa por API / SFTP bancario para evitar la carga manual del CSV diario.
* Prorrateo automático asistido para transferencias multi-hermano y múltiples rubros (pensión, transporte, alimentación).
* Conector bidireccional con Runachay / sistemas contables escolares y envío de confirmación por WhatsApp Business API.

## 9. Cómo ejecutarlo

### 1. Requisitos previos
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`

### 2. Levantar n8n con Docker
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`

### 3. Importar el flujo
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`

### 4. Configurar credenciales
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`

### 5. Ejecutar el frontend
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`

### 6. Probar con los archivos de muestra
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`

### 7. Resultados esperados
`[COMPLETAR CUANDO EXISTA EL CÓDIGO]`
