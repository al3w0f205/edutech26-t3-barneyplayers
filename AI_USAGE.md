# Declaración de Uso de Inteligencia Artificial (`AI_USAGE.md`)

En cumplimiento de las reglas del Hackathon EduTech Eight Academy 2026, declaramos de forma transparente las herramientas de IA utilizadas por el equipo **BarneyPlayers**:

## 1. IA en el desarrollo del proyecto
* **Antigravity (asistente de desarrollo y documentación):**
  * **Qué genera el asistente:** borradores de documentación técnica y de entrega (`README.md`, `AI_USAGE.md`), matrices de prueba, auditorías del repositorio y verificación/cierre de integraciones entre ramas.
  * **Qué verifica manualmente el equipo:** veracidad de datos y citas, coherencia de reglas de negocio, revisión de diffs antes de `git push`, ejecución de pruebas automatizadas y pruebas manuales en local.
* **Codex (OpenAI):** apoyó la implementación del backend FastAPI, migraciones y seed de PostgreSQL, endurecimiento de autenticación del personal (cookies `HttpOnly`, Google OAuth/OIDC, MFA de dos códigos y rate limiting), bandeja priorizada de colecturía, confirmación detallada de pagos, resumen diario de colecturía, chatbot de autoservicio para familias, integración del login OAuth en el frontend, pruebas y documentación de API. El equipo revisa los cambios, configura los servicios externos y aprueba cada integración.
* **Claude / Claude Code (Anthropic):** apoyó el análisis exploratorio, comparación de modelos y código del servicio de scoring y detector de comprobantes (`src/scoring/`), el diseño de maquetas y construcción inicial del frontend (`src/frontend/`, `docs/frontend/`),, la infraestructura Docker Compose + Caddy (`infra/`), el workflow OCR de n8n, el descuento por pronto pago (dominio, migración `0007`, API, conciliación, frontend y pruebas), la relectura OCR, el chat del personal, correcciones del detector, el guion del pitch, estos documentos y la integración y despliegue final (merge de `feat/pronto-pago`). El equipo revisó, probó y validó cada entrega.

## 2. IA dentro del producto (EduMatch)
* **Scoring de mora y detector de comprobantes (`src/scoring/`): sin LLM.** El riesgo de mora lo calcula un modelo estadístico explicable (Beta-Binomial + regresión logística) y el detector de comprobantes sospechosos usa reglas deterministas, hashes perceptuales y señales forenses/de consistencia.
* **Extracción OCR:** workflow exportado en `n8n/workflows/edumatch-ocr.json` usando Gemini vía n8n (`gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` y `gemini-flash-lite-latest`, con respaldo entre modelos) para extraer monto, fecha, banco, referencia y ordenante con firma HMAC, rotación de claves/modelos ante `429`/`5xx` y respaldo seguro (`confidence: 0`, `model: "sin-ocr"` → `NEEDS_REVIEW`) si las claves fallan. Las pruebas automatizadas usan callbacks firmados con HMAC y campos sintéticos (ver `docs/backend/CONTRACT.md`).
* **Chat del backend:** DeepSeek (`deepseek-flash` por defecto, configurable por entorno). Para familias recibe la pregunta y el contexto financiero acotado únicamente a la familia autorizada; para el personal redacta sobre datos ya verificados por el backend; las pruebas automatizadas usan un proveedor simulado.
* **Límites y guardrails:**
  * La conciliación numérica, los saldos derivados, los planes de pago, el descuento por pronto pago y la detección de duplicados son **100 % deterministas** (no delegadas a ningún LLM).
  * Si hay discrepancia de monto, referencia repetida, sospecha del detector o baja confianza en el OCR, el flujo deriva obligatoriamente a la **cola de revisión humana**.
  * El worker reintenta de forma confiable la entrega de eventos OCR y notificaciones cuando falla el webhook o el servicio externo.
