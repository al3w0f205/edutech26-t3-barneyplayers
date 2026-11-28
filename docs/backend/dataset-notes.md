# Dataset sintético inspeccionado

El dataset oficial `data/dataset-ficticio-colegio/` contiene 240 estudiantes, 204
representantes/familias y 36 familias con hermanos. `estudiantes.csv` identifica
estudiantes con `codigo` (`EST-###`) y familias por `representante_codigo` (`REP-###`).
`pensiones.csv` tiene 2.400 filas, 10 meses (`2025-09` a `2026-06`), con
`codigo_estudiante`, `mes`, `valor`, `estado` y `fecha_pago`. `valor` se carga como
`Decimal`; `fecha_pago` solo está poblada para pagos registrados. El seed crea un cargo
por fila y movimientos/pagos históricos sintéticos únicamente para filas `pagado`.

Los extractos `extracto_bancario_dia1.csv` y `dia2.csv` tienen 46 y 4 movimientos,
respectivamente, con columnas `banco`, `referencia`, `fecha`, `monto`, `ordenante`,
`descripcion` y `codigo_sugerido`. `data/comprobantes/` tiene 8 PNG y 1 PDF de prueba.
Todos los datos son sintéticos. No se usan `genero`, `necesidad_educativa`, notas ni
asistencia para el score financiero.
