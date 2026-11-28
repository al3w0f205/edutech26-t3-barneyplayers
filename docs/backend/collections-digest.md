# collections-digest

Ejecuta python -m scripts.send_collections_digest SCHOOL_UUID EMAIL PORTAL_URL --preview. Para enviar, quita --preview y configura SMTP. Programa el comando en el host a las 08:00 America/Guayaquil. En Compose, antepone docker compose --profile backend exec -T backend. Se cuentan los conciliados del día anterior y el backlog actual. Si SMTP acepta y falla el commit, un reintento puede repetir el envío.
