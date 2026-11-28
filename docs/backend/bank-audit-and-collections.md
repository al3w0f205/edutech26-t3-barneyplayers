# Extractos bancarios y auditoría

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
