# Prueba de integración con scoring

Activar el perfil `scoring` junto con `backend` y configurar
`SCORING_URL=http://scoring:8000`. El detector evalúa los campos OCR y los
movimientos candidatos del colegio. Guarda el score y las razones en auditoría,
visibles en el detalle de revisión. Con un score mayor que 30 o si falla el
detector configurado, el comprobante pasa a revisión. La conciliación sigue
requiriendo un movimiento del extracto.

`GET /api/v1/reports/rector-panel` requiere DIRECCION o ADMIN. Devuelve los
conteos de conciliación automática y manual del colegio. El panel de scoring y
las predicciones de mora del servicio usan el dataset sintético incluido en
scoring. Activarlos solo para el UUID del colegio demo con
`SCORING_DEMO_SCHOOL_ID`. Para los demás colegios, el backend conserva el
score de reglas. Caddy reserva el acceso a scoring para la red interna.

Pendientes para publicar: recalcular el riesgo con el historial conciliado
enviado por el backend, aplicar recomendaciones a recordatorios y propuestas
de planes, y conectar el desbloqueo con el sistema de servicios del colegio.
