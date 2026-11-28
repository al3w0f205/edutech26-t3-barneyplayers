# EduMatch — Conciliación inteligente de pagos escolares (Track 3)

**Equipo:** BarneyPlayers (Categoría Open · Track T3 · Soluciones comerciales y administrativas para instituciones)

---

## 1. Problema
En las instituciones educativas particulares de Ecuador, los padres de familia envían comprobantes de transferencias bancarias (fotos o PDF) por canales dispersos como WhatsApp o correo electrónico. El departamento financiero (colecturía) debe identificar manualmente a qué estudiante corresponde cada abono, cruzar el número de referencia y monto contra los extractos bancarios en Excel, actualizar el estado de cuenta y detectar errores o comprobantes duplicados.

Además, según el estudio regional *Panorama financiero de las Instituciones Educativas en LATAM* (Mattilda, 2025), cerca del **10 % de los padres en Ecuador no paga las pensiones a tiempo** y Ecuador registra una morosidad al cierre del ciclo escolar del **6,1 %** (superando el 10 % en ciudades como Guayaquil y llegando al 20 % en pensiones menores a USD 100), lo cual agrava la carga operativa del equipo administrativo.

## 2. Usuario objetivo y validación
* **Usuario primario:** Analista de colecturía / Asistente financiero de unidad educativa particular (responsable de validar pagos diarios y emitir recibos).
* **Usuario secundario:** Representantes legales / Padres de familia que realizan transferencias bancarias y requieren confirmación ágil de su pago.
* **Evidencia de validación (entrevista de campo):** Durante la validación con personal administrativo y representantes de instituciones educativas en Quito (registrados bajo códigos anónimos `ADM-001` y `REP-001` en cumplimiento de la LOPDP), se confirmó que el cruce manual de comprobantes enviados por mensajería retrasa la actualización de cartera, genera fricción con las familias y expone al plantel a errores de digitación o recibos duplicados.

## 3. Alcance (qué NO haremos en este MVP)
* No reemplazamos el ERP contable del colegio ni emitimos facturación electrónica ante el SRI.
* No integramos pasarela bancaria en producción; trabajamos con extractos bancarios sintéticos y conciliación asistida.
* No manejamos datos personales reales de estudiantes ni representantes.

## 4. Solución y arquitectura propuesta
**EduMatch** automatiza la recepción, extracción, validación y conciliación de comprobantes de pago con una experiencia práctica de baja fricción (subir comprobante o extracto CSV en 2 clics), integrando una interfaz web, inteligencia artificial (OCR) y **n8n** como motor de orquestación:

```text
[Página web: Subir comprobante (Foto/PDF)]
                    │
                    ▼
        [Webhook de n8n: Recibir archivo]
                    │
                    ▼
    [IA / OCR: Extraer monto, fecha y # transacción]
                    │
                    ▼
[Motor de conciliación (n8n): Cruce vs. movimientos bancarios]
        ├── Coincidencia exacta ──► Conciliado automáticamente
        ├── Duplicado / Monto distinto ──► Cola de revisión humana
        └── No encontrado ──► Alerta de verificación pendiente
                    │
                    ▼
[Base de datos y Panel Financiero: Actualizar estado y métricas]
```

### Componentes principales
1. **Frontend Web (`src/`):** Formulario accesible donde el representante carga la imagen o PDF del comprobante usando el código de estudiante sintético (ej. `EST-014`) y panel financiero para colecturía con cola de revisión humana y exportación compatible con Excel.
2. **Orquestación con n8n (`n8n/`):** Flujo disparado por Webhook que recibe el archivo, valida idempotencia (bloqueo de comprobantes duplicados por `# transacción`) y ejecuta las reglas deterministas de conciliación.
3. **Extracción con IA / OCR y Guardrails:** Procesamiento del comprobante para estructurar valor, fecha, banco origen y número de transacción. La IA **nunca** aprueba pagos con diferencias o baja confianza: cualquier anomalía pasa a revisión humana (*Human-in-the-Loop*) y existe fallback ante indisponibilidad del modelo.
4. **Base de datos y Panel Financiero:** Registro auditable de transacciones, estados de conciliación (`conciliado`, `revision_humana`, `pendiente`) y cálculo de ahorro de tiempo operativo (horas/mes y USD conciliados).

## 5. Privacidad y datos (LOPDP)
Todo el desarrollo, las pruebas y la demostración en vivo operan exclusivamente con **datos sintéticos y códigos anonimizados** (`EST-014`, `REP-001`, `ADM-001`), respetando la Ley Orgánica de Protección de Datos Personales (LOPDP) de Ecuador. En una implementación real con menores de edad, toda interacción financiera se restringe a representantes legales adultos con cifrado en tránsito/reposo, control de acceso por rol y retención mínima de comprobantes.

## 6. Equipo · BarneyPlayers
| Integrante | GitHub | Rol |
| --- | --- | --- |
| Emilio Cuenca (Capitán) | `@cripsitorey` | Construcción |
| Miguel Alejandro Figueroa Vásquez | `@al3w0f205` | Construcción |
| Mathias Yupa | `@mathiasyupa` | Automatización (n8n) |
| Arthur Beltrán | `@beltranfuego` | Automatización (n8n) |
| Felix Ye | `@felixye496-pixel` | Pitch y Producto |

## 7. Cómo ejecutarlo (en construcción)
Las instrucciones completas de instalación y ejecución local/n8n se actualizarán conforme avance la implementación en `src/` y `n8n/`.
