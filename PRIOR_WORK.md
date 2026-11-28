# Trabajo Previo y Librerías de Terceros (`PRIOR_WORK.md`)

Todo el código fuente, flujos de n8n y diseño de **EduMatch** se escriben dentro de la ventana oficial del Hackathon EduTech Eight Academy 2026 (viernes 27 nov 17:00 a sábado 28 nov 14:00, UTC-5).

## Recursos públicos y librerías reutilizadas
* **Dataset sintético oficial:** `dataset-ficticio-colegio.zip` (CC0) provisto por la organización del hackathon.
* **Backend e infraestructura:** Python, FastAPI, Uvicorn, SQLAlchemy, psycopg, Alembic, PostgreSQL 16, Pillow, openpyxl, Docker Compose, Caddy y n8n. Las versiones del backend se registran en `src/backend/uv.lock` y las imágenes, en `docker-compose.yml`.
* **Licencia base:** MIT.

## Referencias externas de automatización

Las plantillas de OCR de n8n y el nodo Extract From File citados en el README son
referencias de diseño. El repositorio todavía no incluye una exportación del
workflow OCR. Al publicarla, registrar aquí cualquier plantilla incorporada.

## Servicio de scoring de mora (`src/scoring/`)
* **Metodología previa de un integrante (Arthur Beltrán):** un notebook de predicción de mora para una cooperativa de ahorro y crédito, hecho para otra competencia. De ese trabajo solo reutilizamos *ideas*: target de mora futura con corte temporal, regresión logística con imputer + scaler, niveles de riesgo y explicación del riesgo en texto. **No se reutilizó ni su código ni sus datos.** El pipeline de `src/scoring/` se escribió durante el evento, sobre el dataset sintético oficial.
* **Librerías:** pandas, numpy, scikit-learn, FastAPI, uvicorn, Pillow (open source). Para desarrollo: pytest, ruff y mypy.
* **Dataset sintético externo de validación (`datos_mora_v6.csv`, 100k filas):** lo aportó un integrante del equipo con una estructura de *behavioral scoring*. **No se versiona** en el repo y **no se usa para entrenar** el modelo que se entrega: solo sirve para la validación externa (`src/scoring/validacion_externa.py`, resultado en `src/scoring/models/validacion_externa.json`). Origen y método de generación: `[COMPLETAR POR EL EQUIPO]`.
* **Fuentes de investigación** (papers, normativa ecuatoriana, estudio de Mattilda, tesis): solo como referencia, citadas en `docs/ml/investigacion.md`. No se copió código ni datos de ellas.
