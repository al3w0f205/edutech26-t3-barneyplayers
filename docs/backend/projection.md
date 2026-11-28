# Proyección de recaudo

Para cada familia, el reporte toma el saldo abierto de los cargos que vencen en el mes
solicitado y el último score disponible. Estima el recaudo como
`saldo × (100 − score) / 100`, suma por colegio y redondea a centavos con
`ROUND_HALF_UP`. El rango bajo es 80 % del esperado; el alto es 120 %, limitado al
saldo total. `at_risk` es saldo total menos esperado. Si no hay score, se usa 50.

Es una heurística de demostración con datos sintéticos, no un pronóstico calibrado.
No se debe usar para decisiones sobre personas reales sin validación temporal y
calibración del modelo de ML del equipo.
