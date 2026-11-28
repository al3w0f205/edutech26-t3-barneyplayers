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
