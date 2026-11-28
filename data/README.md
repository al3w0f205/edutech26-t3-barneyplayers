# Datos del proyecto (`data/README.md`)

**Confirmación de privacidad:** Todos los datos en esta carpeta son **100 % sintéticos** y no corresponden a ninguna persona ni transacción bancaria real (cumplimiento LOPDP).

## Archivos incluidos
1. **`dataset-ficticio-colegio/`** (CC0, provisto por la organización del hackathon):
   - `estudiantes.csv` (240 estudiantes `EST-001`..`EST-240`, 204 representantes `REP-###`, 36 familias con hermanos).
   - `pensiones.csv` (2,400 registros de pensiones mensuales, base USD 185 menos becas 0/10/25/50 %).
   - `asistencia.csv`, `notas.csv`, `horarios.csv`, `docentes.csv`.
2. **`extracto_bancario_dia1.csv`** (sintético): 46 movimientos bancarios derivados de `pensiones.csv` (enero 2026) con columna `ordenante` (`REP-###`), incluyendo:
   - `EST-015` / `REP-013` (`Banco Pichincha`, `TRX-20260190`, `2026-01-27`, `$185.00`) para probar **coincidencia exacta** y **bloqueo de duplicado**.
   - `REP-006` (`Produbanco`, `TRX-20260195`, `2026-01-27`, `$370.00`) para probar **pago consolidado de hermanos** (`EST-006` + `EST-007`).
3. **`extracto_bancario_dia2.csv`** (sintético): 4 movimientos adicionales (con columna `ordenante`) para demostrar en vivo la **re-conciliación automática diferida** (`EST-023` / `REP-020`, `Banco Guayaquil`, `TRX-20260199`, `$166.50`), un **abono parcial** (`EST-024` / `REP-021`, `Banco Pichincha`, `TRX-20260200`, `$100.00`), y casos de fecha/foto borrosa (`EST-058`, `EST-091`).

## Comprobantes sintéticos incluidos (`data/comprobantes/`)
9 comprobantes 100 % sintéticos (8 PNG + 1 PDF) listos para OCR, pruebas de conciliación y demo en vivo:
1. `01_exacto_pichincha_EST015.png` — Coincidencia exacta (`EST-015` / `REP-013`).
2. `02_duplicado_pichincha_EST015.png` — Reenvío duplicado de la misma transferencia.
3. `03_monto_alterado_guayaquil_EST053.png` — Monto editado distinto al extracto bancario.
4. `04_hermanos_produbanco_REP006.png` y `04_hermanos_produbanco_REP006.pdf` — Pago consolidado de dos hermanos (`EST-006` + `EST-007`).
5. `05_parcial_pichincha_EST024.png` — Abono parcial (`$100.00` sobre pensión de `$166.50`).
6. `06_pendiente_extracto_guayaquil_EST023.png` — Llega antes que el extracto del día 2 (re-conciliación diferida).
7. `07_referencia_ajena_pacifico_REP013_usa_REP002.png` — Referencia de otro representante (`ordenante` distinto).
8. `08_borroso_baja_confianza_EST091.png` — Foto borrosa / baja confianza OCR.

## Comprobantes sintéticos generados por código (ML)
`src/scoring/comprobantes_sinteticos.py` genera **40 imágenes sintéticas de comprobantes** a partir de los extractos de esta carpeta: 24 legítimos y 16 alterados. Los alterados incluyen monto editado, editado con Photoshop, duplicado recortado, reenvío recomprimido, referencia inventada, fecha imposible, fecha futura y formato de referencia inválido. Se usan para medir el detector de comprobantes (`src/scoring/models/detector_comprobantes.json`). Se generan en memoria y no se guardan en el repo. Todos son ficticios: el beneficiario es "U.E. Particular (ficticia)" y llevan la leyenda "Comprobante generado para pruebas (sintético)".

También `src/scoring/simulador.py` genera colegios sintéticos, calibrados con cifras agregadas públicas de Ecuador, para los experimentos de `docs/ml/investigacion.md` §7.

## Comprobantes reales propios del equipo para prueba de OCR (`data/comprobantes_demo_real/`)
Capturas reales de transferencias entre cuentas de integrantes del equipo (con su consentimiento explícito, **sin datos de estudiantes ni familias reales**), usadas para probar en vivo el OCR de Gemini sobre comprobantes bancarios reales:
- `produbanco_real_423649.jpeg` — Produbanco (`$4.20`, ref. `423649`, `2026-11-25`).
- `pichincha_real_24861857.jpeg` — Banco Pichincha (`$2.50`, ref. `24861857`, `2026-11-26`).
- `guayaquil_real_0000129702.jpg` — Banco Guayaquil (`$10.00`, ref. `0000129702`, `2026-08-05`).
- `extracto_demo_real.csv` — Extracto bancario CSV emparejado con las tres transferencias para probar la conciliación en vivo.

## Plantillas de extractos bancarios (`extractos_bancos/`)

`extractos_bancos/` contiene CSV **100 % sintéticos y supuestos** para probar
la detección de parsers. Sus columnas no han sido verificadas contra exportaciones
reales de Pichincha, Guayaquil, Produbanco o Pacífico y no deben presentarse como
formatos oficiales. Para activar importaciones reales se necesitan muestras
anonimizadas de cada banco y validación de sus firmas.
