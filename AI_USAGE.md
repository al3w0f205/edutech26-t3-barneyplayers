# Declaración de Uso de Inteligencia Artificial (`AI_USAGE.md`)

En cumplimiento de las reglas del Hackathon EduTech Eight Academy 2026, declaramos de forma transparente las herramientas de IA utilizadas por el equipo **BarneyPlayers**:

## 1. IA en el desarrollo del proyecto
* **Asistentes de programación y documentación (Antigravity / LLMs):** Apoyo en estructuración de documentación, generación de boilerplates, diseño de arquitectura, revisión de código y diseño de flujos de n8n. Todo el código y los flujos son revisados, probados e integrados por el equipo.

## 2. IA dentro del producto (EduMatch)
* **Scoring de mora (`src/scoring/`): sin LLM.** El riesgo lo calcula un modelo estadístico (Beta-Binomial + regresión logística). Claude Code (Anthropic) apoyó en el desarrollo: análisis exploratorio, comparación de modelos y el borrador del código y de la documentación. El equipo revisó y validó todo.
* **Extracción OCR / Estructuración de comprobantes:** Modelo multimodal / LLM utilizado dentro del flujo de n8n para extraer únicamente campos estructurados (`monto`, `fecha`, `banco`, `numero_transaccion`) de comprobantes sintéticos.
* **Límites y guardrails:**
  * La conciliación numérica y la detección de duplicados son **100 % deterministas** (no delegadas a la IA).
  * Si hay discrepancia de monto, referencia repetida o baja confianza en el OCR, el flujo deriva obligatoriamente a la **cola de revisión humana**.
  * En caso de fallo o timeout del modelo externo, el flujo cuenta con fallback controlado a revisión manual / modelo local Ollama (`qwen3.5:4b`).
