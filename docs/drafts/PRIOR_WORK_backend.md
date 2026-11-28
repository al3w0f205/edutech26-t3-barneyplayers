# Borrador de trabajo previo y terceros: backend

El backend en `src/backend/` se desarrolló para este proyecto con apoyo de Codex. No se identificó código previo propio reutilizado [VERIFICAR con el equipo]. El dataset sintético de `data/` fue provisto por el proyecto; su licencia y procedencia deben confirmarse [VERIFICAR]. No se incorporó una plantilla de n8n al backend.

Dependencias directas declaradas en `pyproject.toml`: FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, psycopg, Alembic, httpx, python-multipart, structlog, PyJWT, argon2-cffi, Pillow y openpyxl. Para desarrollo: pytest, pytest-asyncio, testcontainers, Hypothesis, Ruff, mypy, pre-commit y types-openpyxl. Las versiones exactas están fijadas en `uv.lock`; licencias individuales [VERIFICAR en el paquete distribuido antes de publicar].

La integración de OCR por n8n/Gemini y las posibles plantillas mencionadas en el README las gestiona otra persona [VERIFICAR qué se reutilizó]. La API de DeepSeek es un servicio externo y requiere una clave proporcionada por el equipo.
