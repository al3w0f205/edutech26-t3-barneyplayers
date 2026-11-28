# Números del modelo para el pitch (ML)

Todos los números salen del dataset sintético oficial del colegio (204 familias) con validación
temporal: el modelo predice meses que no vio.

## La idea en grande
> "EduMatch no solo te dice quién va a pagar tarde: te dice **qué hacer** con cada familia y te
> avisa **antes de perder un alumno**."

- **Predice:** riesgo de atraso y de no pago, calibrado.
- **Decide:** mejor acción y plan de pago asequible por familia, por valor esperado.
- **Anticipa:** 15 familias (23 estudiantes, **USD 59,801 en pensiones en juego**) con señales de
  riesgo de retiro. Es un indicador heurístico, sin validar.
- **Simula:** "WhatsApp a todos recupera USD 1,704 hasta junio; un descuento general del 3 % le
  cuesta dinero al colegio."
- **Conversa:** un chatbot con herramientas por perfil. El padre ve su plan, nunca su "riesgo".

## Detector de comprobantes (si preguntan por fraude)
- En un set sintético de 40 comprobantes: **16/16 fraudes detectados, 0 falsas alarmas, 0 fraudes
  conciliados**.
- Lo honesto: la imagen sola no basta. El hash perceptual y el ELA no distinguen comprobantes con la
  misma plantilla. Lo que protege de verdad es **cruzar contra el extracto del banco** y que cada
  referencia se use una sola vez.

## Planes de pago (si preguntan "¿y qué hacen con los que ya deben?")
- Ofrecer un plan ajustado a cómo paga cada familia al 20 % con más riesgo: 37 familias, y **+USD 3,167
  netos hasta junio** si acepta la mitad (de +USD 1,884 a +USD 4,451 según la aceptación).
- Junto con el WhatsApp a todos: hasta ~+USD 4,870 (techo optimista).
- Supuestos explícitos en `/simular-planes`, a validar en el piloto.

## Una frase
> "Llamando solo al 20 % de las familias encontramos a la mitad de los morosos, proyectamos la caja
> con 91 % de cobro y auditamos que el modelo no discrimine. Además, nunca decide solo: sugiere un
> plan de pago y una persona aprueba."

## Lo que logra
| Qué | Número | Cómo decirlo |
|---|---|---|
| Detección | **49 %** de los morosos en el 20 % de familias con más riesgo (al azar: 20 %) | "2.5 veces mejor que llamar al azar" |
| Precisión | **48 %** de las familias en rojo se atrasan | "una de cada dos en rojo necesita ayuda" |
| Calibración | Riesgo de no pago predicho 7.5 % vs real 7.4 % | "cuando decimos 40 %, pasa el 40 %" |
| Caja | Feb–jun: **91.4 %** de cobro esperado, con rango del 90 % | "dirección sabe cuánto va a entrar" |
| ROI | 2.2 veces más dinero recuperado que contactar al azar | (efectividad del contacto: 3–15 %, central 9 %, según experimentos corregidos por sesgo de publicación) |
| Generaliza | Entrenado solo con 100k casos sintéticos externos, rinde igual en el colegio (AUC 0.743 vs 0.747) | "no está memorizando a 204 familias" |

## Lo que lo hace responsable (preguntas típicas del jurado)
- **¿Usa variables sociales?** No. Probamos estado civil y educación: no predicen nada (AUC 0.51).
  Juzgamos por cómo paga la familia, no por quién es. Género, NEE y beca solo se usan para
  **auditar** que no discrimine (`/equidad`, regla de los 4/5).
- **¿Puede expulsar o retener notas?** No. El Reglamento LOEI lo prohíbe. Con 3 o más pensiones
  vencidas, el sistema solo sugiere un convenio de pago y una persona decide (LOPDP art. 20 y
  Memorando MINEDUC-VGE-2022-00081-M).
- **¿Molesta a las familias?** Respeta la Ley de Defensa del Consumidor: un contacto al día por
  canal, de lunes a viernes de 07h a 20h, sin feriados, solo al representante y con un mensaje
  amable que ofrece ayuda.
- **¿Por qué no un modelo más complejo?** Probamos Gradient Boosting, Random Forest, Markov y
  empirical Bayes: ninguno le gana. El modelo simple es explicable y cada score dice por qué.
- **¿Qué no detecta?** A las familias que fallan por primera vez sin aviso, que son ~17–38 % de los
  morosos. Para ellas dejamos listas reglas sobre promesas incumplidas y abonos parciales, que
  EduMatch va a registrar.

## Si preguntan "¿cómo saben que funciona?"
- Validación temporal: el modelo predice meses que no vio.
- Validación externa: entrenado solo con 100k casos sintéticos, rinde igual en el colegio.
- Simulación: con 2,000 familias el AUC se mantiene en ~0.79–0.81 y la incertidumbre baja de ±0.07
  a ±0.01. El modelo no depende de tener pocas familias.
- Honestidad sobre el ROI: la efectividad real del contacto se mide en el piloto con un grupo de
  control. Según la simulación, para medirla bien hacen falta ~5 colegios.

## Contexto de Ecuador (para abrir el pitch)
- ~10 de cada 100 padres no pagan la pensión a tiempo. En colegios con pensión menor a USD 100,
  la mora llega al 20 % (estudio regional de 2025, El Universo y Ecuavisa).
- 64 % de los colegios particulares tiene mora y cierra cada mes con ~5 % de las pensiones sin
  cobrar (Primicias, ago-2025).
- En casos concretos, ~30 % de las familias está en mora: Loja (10 colegios) y Cuenca (tesis de
  2022). La mora llega al máximo en noviembre–diciembre.

## Demo en vivo (30 segundos)
```bash
python -m src.scoring.demo REP-131 --dia 5
```
1. REP-131 está en rojo (82). Factores: pagó tarde en 4 de 5 meses y tiene 2 hermanos.
2. "Llega su pago de febrero el día 5."
3. El score baja a 75, con la meta: "si paga a tiempo este mes, su score baja a 68".

Fuentes y detalle: [`investigacion.md`](investigacion.md) · [`MODEL_CARD.md`](../../src/scoring/MODEL_CARD.md)
