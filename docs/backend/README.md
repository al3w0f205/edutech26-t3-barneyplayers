# Backend EduMatch

Código: `src/backend/`. API FastAPI en puerto 8000, PostgreSQL 16 en 5432 y worker separado
para outbox. El backend recibe extracciones OCR de n8n, concilia contra extractos, administra
saldos y planes, calcula un score de reglas, genera reportes, responde por chat con
DeepSeek Flash y envía avisos por SMTP.

La instalación local y los comandos están en `src/backend/README.md`. El contrato de
integración con n8n e infraestructura está en [CONTRACT.md](CONTRACT.md). El contrato
del frontend se publicará en `main` bajo `docs/backend/frontend-api.md`.
