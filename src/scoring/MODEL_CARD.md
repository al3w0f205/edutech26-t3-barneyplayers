# Ficha del modelo · Riesgo de mora EduMatch (`mora-2026-01-v2`)

> Investigación de soporte (Ecuador, regulación, literatura): [`docs/ml/investigacion.md`](../../docs/ml/investigacion.md)

## Qué predice
Para cada familia (`REP-###`), al inicio de un mes:

| Salida | Pregunta que responde | Uso |
|---|---|---|
| `prob_mora` | ¿Pagará **tarde o no pagará** este mes? | Semáforo, priorización de contactos |
| `prob_no_pago` | ¿Dejará la pensión **vencida** este mes? | Proyección de caja para Dirección |
| `confianza` | ¿Cuánto historial respalda el score? | Saber cuándo fiarse |
| `factores` | ¿Por qué? (códigos estables) | Explicación a colecturía |

No es un LLM. Son dos regresiones logísticas sobre un score bayesiano.

## Método
1. **Score Beta-Binomial:** `(meses_malos + 2·tasa_colegio) / (meses_observados + 2)`.
   Una familia nueva parte del promedio del colegio y no se la castiga por un único atraso.
2. **Regresión logística** sin `class_weight`, para que las probabilidades sean reales:
   - Atraso: score bayesiano, número de hermanos, valor mensual y si el último mes fue malo.
   - No pago: score bayesiano de meses vencidos, número de hermanos y valor mensual.
3. **Semáforo:** rojo ≥ 40 %, amarillo ≥ 20 %. Las reglas de negocio (promesa incumplida,
   abono parcial) solo pueden subir el nivel, nunca bajarlo.
4. Se exporta a JSON y se evalúa con `riesgo.py`, en Python puro, sin sklearn en producción.

## Datos
Dataset sintético oficial del hackathon: 240 estudiantes, 204 familias, pensiones de
septiembre 2025 a enero 2026 (5 meses cerrados). No se usan datos reales.

## Validación
Validación walk-forward: entrena con los meses pasados y predice el siguiente, sin mezclar el futuro.
Meses de prueba: diciembre 2025 y enero 2026 (408 familia-mes).

| Métrica | Atraso | No pago | Azar |
|---|---|---|---|
| AUC | **0.75** (IC95 0.68–0.81) | 0.65 (IC95 0.55–0.75) | 0.50 |
| Recall@top-20 % | **49 %** | 30 % | 20 % |
| Precisión@top-20 % | 39 % | 11 % | 16 % / 7 % |
| Calibración (predicho vs real) | 17.7 % vs 16.2 % | **7.5 % vs 7.4 %** | — |

**Validación externa:** un modelo entrenado *solo* con 100k casos sintéticos externos, que nunca
vio el colegio, logra AUC 0.743 en los mismos meses del colegio (`validacion_externa.py`). El
enfoque generaliza y no está sobreajustado a 204 familias.

**Alternativas probadas** (investigacion.md §3):
- Empirical Bayes: el prior estimado por los datos (k≈3.5) da el mismo AUC que el k=2 actual.
- Cadena de Markov: 0.62.
- Gradient Boosting y Random Forest: 0.70–0.73.

Ninguna supera al modelo actual fuera del margen de error.

**Contra Ecuador:** el dataset es más pesimista que el promedio nacional: 16 % de atraso contra ~10 % de
padres que no pagan a tiempo, y 7.4 % de no pago contra ~5–6 % de pensiones sin cobrar (estudio
regional de 2025). Para un colegio real, `train.recalibrar()` ajusta el modelo a su tasa conocida.

Por semáforo, en la prueba: el rojo acierta en el 48 % de los casos; amarillo y rojo juntos
capturan el 53 % de los morosos y marcan al 24 % de las familias.

## Para qué sirve, y para qué no
- ✅ Priorizar a quién contactar primero con la capacidad que tiene colecturía (`/riesgo/top?n=`).
- ✅ Proyectar la caja del mes y del resto del año con rango (`/proyeccion`, `/proyeccion/meses`).
- ✅ Explicar cada score con factores verificables.
- ❌ **No** sirve para sancionar, negar matrícula ni tomar decisiones automáticas sobre una familia.
  - El Reglamento LOEI prohíbe privar de clases, exámenes o documentos por deuda.
  - La LOPDP art. 20 prohíbe decisiones basadas "única o parcialmente" en perfiles automatizados.
  - Con 3 o más pensiones vencidas, el modelo solo sugiere `CONVENIO_PAGO_Y_REVISION_HUMANA`. Según el
    Memorando MINEDUC-VGE-2022-00081-M, el convenio va antes de cualquier gestión ante el Distrito.
- ❌ **No** detecta a los "morosos primerizos": de los 31 morosos que no detectó, 25 nunca
  se habían atrasado antes. No hay señal para ellos en el historial; se planean
  señales de comportamiento (promesas, abonos) para cubrir ese hueco.

## Equidad
El modelo no recibe género, necesidad educativa ni beca. La auditoría (`equidad.py`, `/equidad`)
compara los errores por grupo:
- **NEE y género:** sin diferencias relevantes.
- **A vigilar, no concluyentes** (8 morosos o menos por grupo):
  - Beca 50 %: 34 % de falsas alarmas, contra 18 % global.
  - Familias con hermanos de distinto género: 38 % de falsas alarmas.
- **Mitigación:** una falsa alarma solo genera un recordatorio o una oferta de plan, y siempre
  decide una persona.

## Límites conocidos
- Solo 5 meses y 204 familias: el AUC tiene ±0.07 de incertidumbre.
- En el dataset los días de pago parecen aleatorios. Por eso la regla `PAGO_AL_LIMITE` está
  **apagada**: subió a 34 familias y ninguna fue morosa.
- Notas, asistencia y curso no tienen señal de mora en estos datos.
- **El ROI depende de la efectividad del contacto.** Según experimentos de recordatorios de pago
  (Cadena & Schoar 2011, Bursztyn et al. 2019, leídos en texto completo) y la corrección por escala
  de DellaVigna & Linos (Econometrica 2022), se usa un rango de 3–15 %, con 9 % como valor central. La efectividad real se mide con el grupo de control aleatorio del 20 %
  (`en_grupo_control`). Ojo: para detectar un efecto del 9 % hacen falta ~9,800 familia-mes
  marcadas. La simulación muestra que se necesitan ~5 colegios de 1,000 familias durante 10 meses
  para tener 80 % de potencia (investigacion.md §2 y §7).

## Mantenimiento
- Reentrenar cada mes cerrado con `python -m src.scoring.train`. Sube `entrenado_hasta` y la versión.
- Repetir la auditoría con `python -m src.scoring.equidad` después de cada reentrenamiento.
- Guardar `modelo_version` en `RISK_ASSESSMENT` para saber qué modelo calculó cada score.
- Con datos reales del piloto:
  - recalibrar la tasa base con `train.recalibrar` y ajustar los umbrales;
  - validar `PAGO_AL_LIMITE`;
  - medir la efectividad real de los contactos contra el grupo de control.
- Antes de producción: hacer la evaluación de impacto (LOPDP art. 42), porque un score de mora es
  "elaboración de perfiles" sobre la situación económica (art. 4).
