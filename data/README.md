# Datos del proyecto (`data/README.md`)

**Confirmación de privacidad:** Todos los datos en esta carpeta son **100 % sintéticos** y no corresponden a ninguna persona ni transacción bancaria real (cumplimiento LOPDP).

## Archivos incluidos
1. **`dataset-ficticio-colegio/`** (CC0, provisto por la organización del hackathon):
   - `estudiantes.csv` (240 estudiantes `EST-001`..`EST-240`, 204 representantes `REP-###`, 36 familias con hermanos).
   - `pensiones.csv` (2,400 registros de pensiones mensuales, base USD 185 menos becas 0/10/25/50 %).
   - `asistencia.csv`, `notas.csv`, `horarios.csv`, `docentes.csv`.
2. **`extracto_bancario_dia1.csv`** (sintético): 22 movimientos bancarios derivados de `pensiones.csv` (enero 2026), incluyendo:
   - `EST-015` / `REP-013` (`Banco Pichincha`, `TRX-20260190`, `2026-01-27`, `$185.00`) para probar **coincidencia exacta** y **bloqueo de duplicado**.
   - `REP-006` (`Produbanco`, `TRX-20260195`, `2026-01-27`, `$370.00`) para probar **pago consolidado de hermanos** (`EST-006` + `EST-007`).
3. **`extracto_bancario_dia2.csv`** (sintético): 2 movimientos adicionales para demostrar en vivo la **re-conciliación automática diferida** (`EST-023` / `REP-020`, `Banco Guayaquil`, `TRX-20260199`, `$166.50`) y un **abono parcial** (`EST-024` / `REP-021`, `Banco Pichincha`, `TRX-20260200`, `$100.00`).

## Esquema pendiente en extractos sintéticos
* **Columna `ordenante` (pendiente de implementación):** Los extractos sintéticos (`extracto_bancario_dia1.csv` y `extracto_bancario_dia2.csv`) deberán incluir la columna `ordenante` con el código `REP-###` o nombre ficticio del titular de la cuenta origen, necesaria para validar el paso 5 del motor determinista (mitigación de referencias ajenas).

## Comprobantes sintéticos generados por código (ML)
`src/scoring/comprobantes_sinteticos.py` genera **40 imágenes sintéticas de comprobantes** a partir de los extractos de esta carpeta: 24 legítimos y 16 alterados. Los alterados incluyen monto editado, editado con Photoshop, duplicado recortado, reenvío recomprimido, referencia inventada, fecha imposible, fecha futura y formato de referencia inválido. Se usan para medir el detector de comprobantes (`src/scoring/models/detector_comprobantes.json`). Se generan en memoria y no se guardan en el repo. Todos son ficticios: el beneficiario es "U.E. Particular (ficticia)" y llevan la leyenda "Comprobante generado para pruebas (sintético)".

También `src/scoring/simulador.py` genera colegios sintéticos, calibrados con cifras agregadas públicas de Ecuador, para los experimentos de `docs/ml/investigacion.md` §7.

## Catálogo planeado: `data/comprobantes/`
Especificación de los comprobantes sintéticos a generar para pruebas de OCR y conciliación (sin datos reales):
1. **Captura nítida:** Comprobante de banca móvil en alta resolución (PNG/JPG) con campos claros.
2. **Foto inclinada:** Fotografía rotada o con perspectiva/iluminación irregular para probar robustez y umbral de confianza del OCR.
3. **PDF:** Comprobante descargado directamente desde banca web en formato PDF.
4. **Formato de otro banco:** Plantilla visual distinta (ej. Banco Pichincha, Produbanco, Banco Guayaquil, Banco del Pacífico) para validar normalización de banco y referencia.
5. **Comprobante con monto alterado:** Comprobante sintético cuyo monto visible difiere del movimiento real en el extracto CSV para verificar derivación obligatoria a `revision_humana`.
# Plantillas de extractos bancarios

`extractos_bancos/` contiene CSV **100 % sintéticos y supuestos** para probar
la detección de parsers. Sus columnas no han sido verificadas contra exportaciones
reales de Pichincha, Guayaquil, Produbanco o Pacífico y no deben presentarse como
formatos oficiales. Para activar importaciones reales se necesitan muestras
anonimizadas de cada banco y validación de sus firmas.
