# Matriz de Pruebas · EduMatch (`docs/matriz_pruebas.md`)

Especificación de casos de prueba sintéticos para validar el motor determinista, el OCR/fallback y las métricas de éxito definidas en `README.md` (sección 5).

* **Cobertura implementada:** 9 comprobantes sintéticos en `data/comprobantes/` (cubriendo `TC-01` a `TC-08`), 40 comprobantes sintéticos generados por código en `src/scoring/comprobantes_sinteticos.py` (24 legítimos + 16 alterados) y suite automatizada `pytest` + `Vitest`.
* **Privacidad:** 100 % datos sintéticos (`data/README.md`).

---

## 1. Catálogo de tipos de casos

| ID | Tipo de caso | Entrada esperada (comprobante + extracto) | Resultado esperado | Métricas del README que mide |
| :--- | :--- | :--- | :--- | :--- |
| **TC-01** | **Coincidencia exacta** | `01_exacto_pichincha_EST015.png` · `EST-015` / `REP-013` · `Banco Pichincha` · `TRX-20260190` · `2026-01-27` · `$185.00` (en `extracto_bancario_dia1.csv`) | Estado `MATCHED` automático + notificación al representante | Conciliación automática (≥ 85 %), Tiempo (< 10 s), Trazabilidad (100 %) |
| **TC-02** | **Mismo comprobante enviado dos veces** | `02_duplicado_pichincha_EST015.png` · Reenvío de `EST-015` / `REP-013` · `TRX-20260190` tras TC-01 | Estado `NEEDS_REVIEW` por duplicado (hash + restricción `UNIQUE`); no se concilia dos veces | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-03** | **Monto alterado** | `03_monto_alterado_guayaquil_EST053.png` · `EST-053` · monto editado distinto al valor del extracto CSV para la misma `banco + referencia` | Estado `NEEDS_REVIEW` por monto distinto; nunca pasa a `MATCHED` | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-04** | **Pago consolidado de hermanos** | `04_hermanos_produbanco_REP006.png` / `.pdf` · `REP-006` (`EST-006` + `EST-007`) · `Produbanco` · `TRX-20260195` · `$370.00` (en `dia1.csv`) | Estado `NEEDS_REVIEW` (suma de varios hijos) con detalle para asignación en colecturía | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-05** | **Abono parcial** | `05_parcial_pichincha_EST024.png` · `EST-024` / `REP-021` · `Banco Pichincha` · `TRX-20260200` · `$100.00` vs. pensión `$166.50` (en `dia2.csv`) | Estado `NEEDS_REVIEW` por abono parcial; no cierra la pensión automáticamente | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-06** | **Comprobante antes del extracto (re-conciliación diferida)** | `06_pendiente_extracto_guayaquil_EST023.png` · `EST-023` / `REP-020` · `Banco Guayaquil` · `TRX-20260199` · `$166.50` (ausente en `dia1`, presente en `dia2.csv`) | Fase 1: `PENDING_STATEMENT`. Fase 2 (al subir `dia2`): pasa automáticamente a `MATCHED` + notificación | Conciliación automática (≥ 85 %), Tiempo (< 10 s), Trazabilidad (100 %) |
| **TC-07** | **Referencia ajena** | `07_referencia_ajena_pacifico_REP013_usa_REP002.png` · comprobante enviado por `REP-013` cuya columna `ordenante` en el extracto corresponde a `REP-002` | Estado `NEEDS_REVIEW` por posible referencia ajena | Falsos positivos (0 %), Trazabilidad (100 %) |
| **TC-08** | **OCR con baja confianza** | `08_borroso_baja_confianza_EST091.png` · `EST-091` · imagen borrosa / baja confianza OCR | Fallback controlado y derivación a `NEEDS_REVIEW`; nunca concilia con campos incompletos | Falsos positivos (0 %), Trazabilidad (100 %) |

---

## 2. Cómo se mide cada métrica del `README.md` contra esta matriz

| Métrica en `README.md` (sección 5) | Fórmula de medición sobre la matriz | Casos aplicables | Meta |
| :--- | :--- | :--- | :--- |
| **Falsos positivos en conciliación automática** | `(Casos negativos marcados erróneamente como conciliado) / (Total casos negativos)` | TC-02, TC-03, TC-04, TC-05, TC-07, TC-08 | **0 %** |
| **Conciliación automática en coincidencia exacta** | `(Casos exactos conciliados automáticamente) / (Total casos de coincidencia exacta)` | TC-01, TC-06 (fase 2) | **≥ 85 %** |
| **Tiempo de procesamiento por comprobante** | Promedio de latencia desde recepción en webhook hasta registro de estado en BD | Todos (TC-01 a TC-08) | **< 10 s** |
| **Trazabilidad** | `(Casos con estado auditable + registro de auditoría/notificación) / (Total casos)` | Todos (TC-01 a TC-08) | **100 %** |
