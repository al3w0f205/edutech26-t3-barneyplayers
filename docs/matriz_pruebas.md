# Matriz de Pruebas · EduMatch (`docs/matriz_pruebas.md`)

Especificación de casos de prueba sintéticos para validar el motor determinista, el OCR/fallback y las métricas de éxito definidas en `README.md` (sección 5).

* **Objetivo de cobertura:** ~50 casos en total distribuidos entre los tipos listados abajo (el desglose exacto de cantidad por tipo queda `[COMPLETAR POR EL EQUIPO]`).
* **Privacidad:** 100 % datos sintéticos (`data/README.md`).

---

## 1. Catálogo de tipos de casos

| ID | Tipo de caso | Entrada esperada (comprobante + extracto) | Resultado esperado | Métricas del README que mide |
| :--- | :--- | :--- | :--- | :--- |
| **TC-01** | **Coincidencia exacta** | `EST-015` / `REP-013` · `Banco Pichincha` · `TRX-20260190` · `2026-01-27` · `$185.00` (presente en `extracto_bancario_dia1.csv`) | Estado `conciliado` automático + notificación al representante | Conciliación automática (≥ 85 %), Tiempo (< 10 s), Trazabilidad (100 %) |
| **TC-02** | **Mismo comprobante enviado dos veces** | Reenvío de `EST-015` / `REP-013` · `Banco Pichincha` · `TRX-20260190` · `2026-01-27` · `$185.00` tras TC-01 | Estado `revision_humana` por duplicado (detectado por hash de reenvío y restricción `UNIQUE`); no se concilia dos veces | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-03** | **Monto alterado** | `[COMPLETAR POR EL EQUIPO]` (comprobante con monto editado distinto al valor registrado en el extracto CSV para la misma `banco + referencia`) | Estado `revision_humana` por monto distinto; nunca pasa a `conciliado` | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-04** | **Pago consolidado de hermanos** | `REP-006` (`EST-006` + `EST-007`) · `Produbanco` · `TRX-20260195` · `2026-01-27` · `$370.00` (presente en `extracto_bancario_dia1.csv`) | Estado `revision_humana` (suma de varios hijos) con detalle para asignación en colecturía | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-05** | **Abono parcial** | `EST-024` / `REP-021` · `Banco Pichincha` · `TRX-20260200` · `2026-01-28` · `$100.00` vs. pensión pendiente `$166.50` (presente en `extracto_bancario_dia2.csv`) | Estado `revision_humana` por abono parcial; no cierra la pensión automáticamente | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-06** | **Comprobante antes del extracto (re-conciliación diferida)** | `EST-023` / `REP-020` · `Banco Guayaquil` · `TRX-20260199` · `2026-01-28` · `$166.50` (ausente en `dia1`, presente al cargar `extracto_bancario_dia2.csv`) | Fase 1: `pendiente_extracto`. Fase 2 (al subir `dia2`): pasa automáticamente a `conciliado` + notificación | Conciliación automática (≥ 85 %), Tiempo (< 10 s), Trazabilidad (100 %) |
| **TC-07** | **Referencia ajena** | `[COMPLETAR POR EL EQUIPO]` (comprobante enviado por un representante cuya columna `ordenante` en el extracto corresponde a otro `REP-###`) | Estado `revision_humana` por posible referencia ajena | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-08** | **OCR con baja confianza** | `[COMPLETAR POR EL EQUIPO]` (foto inclinada, borrosa o con campos ilegibles del catálogo `data/comprobantes/`) | Fallback controlado y derivación a `revision_humana`; nunca concilia con campos incompletos | Falsos positivos (0 %), Trazabilidad (100 %) |

---

## 2. Cómo se mide cada métrica del `README.md` contra esta matriz

| Métrica en `README.md` (sección 5) | Fórmula de medición sobre la matriz | Casos aplicables | Meta |
| :--- | :--- | :--- | :--- |
| **Falsos positivos en conciliación automática** | `(Casos negativos marcados erróneamente como conciliado) / (Total casos negativos)` | TC-02, TC-03, TC-04, TC-05, TC-07, TC-08 | **0 %** |
| **Conciliación automática en coincidencia exacta** | `(Casos exactos conciliados automáticamente) / (Total casos de coincidencia exacta)` | TC-01, TC-06 (fase 2) | **≥ 85 %** |
| **Tiempo de procesamiento por comprobante** | Promedio de latencia desde recepción en webhook hasta registro de estado en BD | Todos (TC-01 a TC-08) | **< 10 s** |
| **Trazabilidad** | `(Casos con estado auditable + registro de auditoría/notificación) / (Total casos)` | Todos (TC-01 a TC-08) | **100 %** |
