# Borrador de declaración de IA: backend

- Desarrollo: este backend fue escrito con ayuda de Codex (GPT-6) para código, pruebas y documentación. El equipo debe confirmar otras herramientas usadas por sus integrantes, incluidas Antigravity y sus modelos [VERIFICAR].
- OCR: n8n, fuera de este backend, usará Gemini [VERIFICAR modelo exacto]. Recibe imágenes de comprobantes sintéticos y devuelve banco, referencia, fecha, monto, ordenante y confianza. El backend valida la estructura y envía casos dudosos a revisión humana.
- Chat: el backend usa la API de DeepSeek con `DEEPSEEK_MODEL=deepseek-flash` por defecto y `DEEPSEEK_API_KEY` por entorno. Envía la pregunta y un contexto acotado de datos de la familia o colegio autorizado. El límite diario por colegio se reserva en PostgreSQL. El modelo redacta una respuesta; no ejecuta consultas SQL ni autoriza pagos.
- Las decisiones de conciliación, asignación, saldo, riesgo y planes son deterministas. No se envían imágenes al chatbot. En la demo se usan datos sintéticos; para un piloto real se requiere una revisión de privacidad y consentimiento [VERIFICAR].
- Revisión: `ruff`, `mypy --strict`, pruebas con PostgreSQL y revisión manual de los flujos financieros. La API real de DeepSeek y el workflow n8n quedan pendientes de probar con credenciales e infraestructura del equipo.
