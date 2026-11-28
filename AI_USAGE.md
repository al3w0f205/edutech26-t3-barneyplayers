# Declaración de Uso de Inteligencia Artificial (`AI_USAGE.md`)

En cumplimiento de las reglas del Hackathon EduTech Eight Academy 2026, declaramos de forma transparente las herramientas de IA utilizadas por el equipo **BarneyPlayers**:

## 1. IA en el desarrollo del proyecto
* **Antigravity (asistente de desarrollo y documentación):**
  * **Qué genera el asistente:** borradores de documentación, especificaciones técnicas, matrices de prueba y `[COMPLETAR POR EL EQUIPO]`.
  * **Qué verifica manualmente el equipo:** veracidad de datos y citas, coherencia de reglas de negocio, revisión de diffs antes de `git push`, ejecución de pruebas y `[COMPLETAR POR EL EQUIPO]`.
* **Codex (OpenAI):** apoyó la implementación del backend, las migraciones y el seed de PostgreSQL, la integración Docker, las pruebas y la documentación de API. El equipo conserva la responsabilidad de revisar los cambios, configurar los servicios externos y aprobar la integración a `main`.
* **Otros asistentes usados en revisión de la documentación:** `[COMPLETAR]`

## 2. IA dentro del producto (EduMatch)
* **Scoring de mora (`src/scoring/`): sin LLM.** El riesgo lo calcula un modelo estadístico (Beta-Binomial + regresión logística). Claude Code (Anthropic) apoyó en el desarrollo: análisis exploratorio, comparación de modelos y el borrador del código y de la documentación. El equipo revisó y validó todo.
* **Extracción OCR / Estructuración de comprobantes:** `[COMPLETAR: nombre exacto del modelo y proveedor del OCR principal]` utilizado dentro del flujo de n8n para extraer únicamente campos estructurados (`monto`, `fecha`, `banco`, `numero_transaccion`, `ordenante`) de comprobantes sintéticos.
* **Límites y guardrails:**
  * La conciliación numérica y la detección de duplicados son **100 % deterministas** (no delegadas a la IA).
  * Si hay discrepancia de monto, referencia repetida o baja confianza en el OCR, el flujo deriva obligatoriamente a la **cola de revisión humana**.
  * En caso de fallo o timeout del modelo externo, el flujo cuenta con fallback controlado a revisión manual / modelo local Ollama (`qwen3.5:4b`).
