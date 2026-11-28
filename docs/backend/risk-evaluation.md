# Evaluación del score de mora

La versión `rules-v1` usa saldo vencido, días máximos de atraso, proporción de pagos
tardíos y meses desde el último pago. Los pesos y umbrales están versionados en
`src/backend/app/core/risk_rules.json`. El cálculo es determinista y usa solo pagos con
fecha anterior o igual al corte. Cada evaluación guarda features y razones.

**No hay métricas de recall, precisión ni AUC todavía.** Es un modelo de reglas,
no entrenado. El integrante de ML trabaja en `src/scoring/`; cuando entregue un modelo
con evaluación temporal sobre datos sintéticos, se integrará detrás de la API de
riesgo. Hasta entonces, los scores son una prioridad operativa provisional y no una
predicción validada para producción.
