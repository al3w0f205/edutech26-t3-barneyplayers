# Notas para actualizar documentos compartidos

- `AI_USAGE.md`: el fallback a Ollama `qwen3.5:4b` no está implementado. Propuesta: «Si el OCR falla, el comprobante queda para revisión humana; la estrategia de respaldo de n8n está pendiente de confirmar».
- `AI_USAGE.md`: completar chatbot con DeepSeek `deepseek-flash` como modelo predeterminado configurable y aclarar que n8n hace el OCR, mientras el backend concilia.
- `PRIOR_WORK.md`: reemplazar el ejemplo de SQLite por PostgreSQL 16, SQLAlchemy 2 y psycopg 3. La licencia exacta de cada dependencia está [VERIFICAR].
- `README.md`: revisar cualquier afirmación de que n8n concilia o envía notificaciones. Propuesta: «n8n extrae campos del comprobante; el backend concilia y envía avisos por SMTP».
- `README.md`: revisar si menciona un modelo de riesgo ML ya operativo. La rama de backend contiene un score de reglas; el componente ML lo desarrolla otro integrante.

No se modificaron los documentos compartidos. Confirmar con el equipo el contenido antes de copiar estos borradores.
