# Trabajo Previo y Librerías de Terceros (`PRIOR_WORK.md`)

Todo el código fuente, flujos de n8n y diseño de **EduMatch** se escriben dentro de la ventana oficial del Hackathon EduTech Eight Academy 2026 (viernes 27 nov 17:00 a sábado 28 nov 14:00, UTC-5).

## Recursos públicos y librerías reutilizadas
* **Dataset sintético oficial:** `dataset-ficticio-colegio.zip` (CC0) provisto por la organización del hackathon.
* **Herramientas open source y frameworks:** Next.js, React, Tailwind CSS, Node.js, n8n (Docker oficial `docker.n8n.io/n8nio/n8n`).
* **Licencia base:** MIT.

*(Este archivo se actualizará con cualquier librería adicional instalada durante el desarrollo).*

## Servicio de scoring de mora (`src/scoring/`)
* **Metodología previa de un integrante (Arthur Beltrán):** un notebook de predicción de mora para una cooperativa de ahorro y crédito, hecho para otra competencia. De ese trabajo solo reutilizamos *ideas*: target de mora futura con corte temporal, regresión logística con imputer + scaler, niveles de riesgo y explicación del riesgo en texto. **No se reutilizó ni su código ni sus datos.** El pipeline de `src/scoring/` se escribió durante el evento, sobre el dataset sintético oficial.
* **Librerías:** pandas, scikit-learn, joblib, FastAPI, uvicorn (open source).
