# Extractos bancarios, auditoría y cobranza

## Importación de extractos

`POST /api/v1/statements` conserva el CSV canónico y añade las cuatro firmas
sintéticas de `data/extractos_bancos/`. Cada firma bancaria usa la cabecera
exacta, el separador y la convención decimal de su plantilla. Se importan
créditos y se ignoran débitos. Una fila con débito y crédito se marca inválida.
El lote guarda `parser_name` y `parser_version`, también disponibles en
`GET /api/v1/statements`. Los lotes históricos pueden mostrar `null`.

Un encabezado desconocido devuelve `400 application/problem+json`, con
`code: EXTRACTO_FORMATO_DESCONOCIDO` y `columns`. Estas firmas son supuestas.
Para admitir exportaciones reales, confirmar cabeceras con muestras
anonimizadas y versionar los parsers.

## Auditoría para Dirección y Administración

- `GET /api/v1/audit?entity=receipt&desde=2026-11-01&hasta=2026-11-28&limit=50`
  devuelve `items` y `next_cursor`. Se pueden combinar `entity_id`, `actor`
  y `action`. Las fechas son inclusivas en Guayaquil y el cursor usa un
  orden estable por fecha e ID. Para continuar, mantén los filtros y envía
  el cursor devuelto.
- `GET /api/v1/audit/receipt/{id}` o `/api/v1/audit/payment/{id}` devuelve
  la historia en orden cronológico. Para pagos conciliados también incluye
  la historia del comprobante asociado.
- `GET /api/v1/audit/export?formato=csv` o `formato=xlsx` acepta los mismos
  filtros y permite hasta 5000 filas. Si el rango es más grande, devuelve
  413 y pide acotarlo.

El colegio se toma de la sesión. El payload se resume con campos explícitos,
sin entregar texto del OCR ni datos personales. El actor visible es el rol,
«Sistema» o «Usuario». El esquema y un ejemplo están en el [OpenAPI](openapi.json).

## Cobranza y servicios

- El recálculo de riesgo envía el padrón y el historial conciliado del colegio
  en una llamada a scoring, con eventos de promesas incumplidas y abonos
  parciales por mes. Scoring aplica los eventos al historial de meses cerrados.
  Si el servicio no está disponible o una familia no tiene resultado ML, el
  backend usa las reglas. La fuente queda registrada en la versión del score.
- Para preguntas de planes y cuotas, el chatbot consulta `mi_estado_de_pago`
  con el perfil y código de familia decididos por la sesión. Esa herramienta
  lee el dataset sintético propio de scoring y solo se habilita para el colegio
  demarcado por `SCORING_DEMO_SCHOOL_ID`. Los demás reciben orientación de contacto.
- El registro interno de EduMatch admite bloqueos preexistentes de transporte,
  alimentación y extracurriculares. Un pago conciliado reactiva el servicio
  si ya no hay un saldo vencido de ese concepto. El worker avisa por SMTP y
  la tarea nocturna también revisa los registros pendientes. El cambio se
  audita y se ejecuta una vez. Para comenzar, registra un bloqueo ya existente:

  ```bash
  python -m scripts.reconcile_services register-existing-block \
    --school UUID_COLEGIO --family UUID_FAMILIA --service TRANSPORTE
  python -m scripts.reconcile_services reconcile
  ```

El estado se actualiza dentro de EduMatch. Una reactivación en plataformas de
transporte o comedor externas requiere un conector propio del colegio.
