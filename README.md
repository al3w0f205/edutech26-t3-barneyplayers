# EduMatch — Conciliación inteligente de pagos escolares (Track 3)

**Equipo:** BarneyPlayers (Categoría Open · Track T3 · Soluciones comerciales y administrativas para instituciones)

---

## 1. Problema
En las instituciones educativas particulares de Ecuador, los padres de familia envían comprobantes de transferencias bancarias (fotos o PDF) por canales dispersos como WhatsApp o correo electrónico. El departamento financiero (colecturía) debe identificar manualmente a qué estudiante o familia corresponde cada abono, buscar el movimiento en el extracto bancario descargado en Excel/CSV, verificar monto y referencia, actualizar el estado de cuenta y detectar comprobantes duplicados o alterados.

En un colegio mediano (como el modelo de **240 estudiantes / 204 familias** del dataset oficial, con **36 familias con hermanos** y pagos recurrentes cada mes), esta conciliación manual consume varias horas semanales, retrasa la emisión de confirmaciones a los representantes y expone al plantel a errores de digitación y doble registro.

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
  con código EST-### + REP-###                           │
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
  │  Clave idempotente: hash(banco + referencia + fecha + monto)        │
  ├─────────────────────────────────────────────────────────────────────┤
  │  • Coincidencia exacta en extracto  ──► Conciliado automáticamente  │
  │  • Duplicado / Monto distinto /                                     │
  │    Pago multi-hermano o parcial     ──► Cola de revisión humana     │
  │  • Aún no aparece en extracto       ──► Pendiente de extracto       │
  │                                         (se reintenta al subir CSV) │
  └──────────────────────────────┬──────────────────────────────────────┘
                                 │
               ┌─────────────────┴─────────────────┐
               ▼                                   ▼
  [Base de datos y Panel Financiero]   [Notificación al Representante]
  Estados, cola humana, exportación    Confirmación automática de pago
  Excel/CSV y métricas de ahorro       conciliado o en revisión (n8n)
```

### Reglas técnicas clave y casos borde
1. **Re-conciliación automática cuando llega el extracto:** Si el padre sube el comprobante antes de que colecturía cargue el CSV del banco, el comprobante queda en estado `pendiente_extracto`. Apenas colecturía carga el siguiente CSV, el webhook de ingesta de n8n re-evalúa automáticamente todos los pendientes.
2. **Idempotencia compuesta (sin colisiones entre bancos):** Cada transacción se indexa por clave compuesta `banco + referencia + fecha + monto`, evitando falsos duplicados cuando dos bancos distintos generan números de referencia similares.
3. **Anti-fraude por diseño:** Un comprobante editado o falsificado **nunca** se concilia automáticamente, porque la fuente de verdad es el movimiento real en el extracto bancario CSV.
4. **Casos borde (Human-in-the-Loop):** Pagos consolidados para varios hermanos (`REP-###`), abonos parciales o diferencias de centavos se derivan automáticamente a la **cola de revisión humana** con el detalle extraído para aprobación en 1 clic.
5. **Límites de la IA y fallback (C4):** La IA solo extrae campos del comprobante; toda comparación numérica es determinista. Si el OCR externo falla o devuelve baja confianza, existe fallback a **Ollama local (`qwen3.5:4b`)** o derivación segura a revisión humana.

---

## 5. Métricas de éxito del MVP
| Métrica | Meta del MVP |
| :--- | :--- |
| **Falsos positivos en conciliación automática** (aprobar pago inexistente o duplicado) | **0 %** |
| **Conciliación automática en casos de coincidencia exacta** | **≥ 85 %** |
| **Tiempo de procesamiento por comprobante** | **< 10 segundos** (vs. 3–5 min manual) |
| **Trazabilidad** | **100 %** de comprobantes con estado auditable y notificación al representante |

---

## 6. Seguridad, privacidad y datos (LOPDP)
* **Datos 100 % sintéticos:** Todo el desarrollo y la demo usan únicamente el dataset oficial sintético (`EST-###`, `REP-###`) y extractos bancarios ficticios (`data/README.md`).
* **Control de acceso en carga:** El formulario valida el par código de estudiante + código de representante (`EST-###` + `REP-###`); en producción se protege con enlaces firmados o sesión del representante legal adulto (nunca se interactúa con menores de edad).
* **Privacidad del OCR y retención:** En despliegue institucional, el OCR puede ejecutarse en modelo local (ej. Ollama) para que las imágenes no salgan de la red del plantel, con una política explícita de **retención máxima de 30 días** para la imagen cruda tras la conciliación (conservando únicamente el registro contable estructurado).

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
*(Se completará con comandos exactos de arranque para `src/` y `n8n/` antes del Checkpoint 2 del sábado 12:30).*
