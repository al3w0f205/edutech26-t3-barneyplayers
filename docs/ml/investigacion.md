# Investigación de soporte · Scoring de mora EduMatch

Investigación hecha el 27-nov-2026 durante el hackathon para calibrar, validar y acotar
el modelo de riesgo de mora (`src/scoring/`). Marcas: **[L]** = fuente abierta y leída;
**[S]** = solo se vio un extracto de búsqueda (verificar antes de citar en el pitch).

## 1. Contexto de mora escolar en Ecuador

| Dato | Cifra | Fuente |
|---|---|---|
| Padres que no pagan a tiempo | ~10 de cada 100 | El Universo, 31-jul-2025, sobre el estudio regional de Mattilda (173 colegios de Ecuador) [L] <https://www.eluniverso.com/noticias/ecuador/morosidad-escolar-en-ecuador-10-de-cada-100-padres-no-pagan-a-tiempo-segun-estudio-regional-nota/> |
| Mora mensual promedio (Ecuador, Colombia, México) | 6 % | El mismo artículo [L] |
| Colegios afectados por mora | 64 %, que cierran cada mes con ~5 % de las pensiones sin cobrar | Primicias, 4-ago-2025 [L] <https://www.primicias.ec/sociedad/desaparece-lista-espera-matricula-alumnos-colegios-particulares-demanda-alumnado-planteles-estudio-101995/> |
| Pensión menor a USD 100 | La mora llega al 20 % | Ecuavisa, 5-ago-2025 [L] <https://www.ecuavisa.com/ecuador/la-educacion-particular-en-ecuador-que-enfrenta-una-crisis-economica-recibe-cada-vez-menos-alumnos-20250805-0029.html> |
| Pensión menor a USD 200 | Concentra el 75 % de la "morosidad crítica" (los de más de USD 300, el 11 %) | La Nación, 30-ago-2025 [L] |
| Atrasos | Hasta 3–4 meses ("hasta ahí lo permite el Ministerio", según un entrevistado; no es una norma) | El Universo y El Diario [L/S] |
| Retiros de estudiantes por razones económicas | Casi el 50 % | El Universo / Mattilda [L] |
| Mora de cartera de consumo (sistema financiero) | 5.41 % en dic-2025; microcrédito 9.58 % | Red de Finanzas Rurales (RFD), análisis anual 2025 [L] <https://rfd.org.ec/wp-content/uploads/2026/03/Analisis-anual-del-sistema-financiero-ecuatoriano-2025.pdf> |
| Tasa máxima del BCE, segmento educativo | 9.50 % (educativo social 7.50 %) | BCE, tasas vigentes [S] |
| Desempleo | 8.2 % en sep-2025 | INEC ENEMDU [S] |

### Informe original de Mattilda (2025), sección Ecuador [L]
Es un informe de proveedor: hay que leerlo como estudio de mercado, no como evidencia independiente.
Las cifras se extrajeron con un modelo de extracción sobre el PDF de 63 páginas; revisar las tablas
a mano antes de citarlas.
<https://ciec.edu.co/wp-content/uploads/2025/05/PANORAMA-FINANCIERO-DE-LAS-INSTITUCIONES-EDUCATIVAS-EN-LATINOAMERICA-mattilda.pdf>

| Dato (Ecuador, 173 colegios encuestados) | Cifra |
|---|---|
| Mora al cierre del ciclo escolar | **6.1 %** (México 5.4 %, Colombia 6 %) |
| Colegios que cierran el mes con más de 5 % de cartera vencida | 64 % (y 16 % supera el 20 %) |
| Colegios de menos de 200 alumnos con cartera mensual mayor al 10 % | **52 %** (en los de más de 800 alumnos, 32 %) |
| Pensión menor a USD 200 con problemas de cobranza | 74 % (en pensiones mayores a USD 500, 15 %) |
| Medio de pago de las pensiones | **84 % transferencia bancaria**, 8 % efectivo, 5 % en línea, 3 % tarjeta |
| Herramientas de cobranza | 52 % usa descuento por pronto pago o suspensión de servicios (transporte); 6 % cobro prejurídico o jurídico |
| Menos de 3 métodos de pago | Mora y carga operativa 40–50 % más altas (afirmación regional del proveedor) |

**Implicaciones:**
- Que el 84 % pague por transferencia **respalda la premisa de EduMatch**: el cuello de botella es
  conciliar transferencias.
- Que la mora sea mayor en colegios chicos y de pensión baja coincide con nuestro dataset, que es
  más pesimista que el promedio.
- Para el plan de negocio, ofrecer más métodos de pago es una palanca con indicio de efecto, pero
  no está verificada de forma independiente.

### Casos concretos (tesis y artículos ecuatorianos, cifras agregadas) [L]
| Institución | Cifras |
|---|---|
| U.E. Fiscomisional, Cuenca (tesis UAzuay 2022, 1.153 estudiantes) | **32.6 % de estudiantes con deuda**. Período medio de cobro de 29–45 días. Causas: inestabilidad económica 49 %, horarios bancarios 24 %, desorganización 10 % <https://dspace.uazuay.edu.ec/bitstream/datos/11651/1/17180.pdf> |
| 10 U.E. particulares de Loja (RECIAMUC 2024) | En 8 de 10 paga ~70 % (**~30 % en mora**). Incobrables de 1–3 % al año. Causas: educación financiera 41 %, ingresos 24 %. El 80 % aplica pagos prorrateados y el **30 % retiene documentos, una práctica prohibida** <https://reciamuc.com/index.php/RECIAMUC/article/download/1238/1954/2420> |
| U.E. Particular, Guayaquil (tesis UTB 2021, régimen Costa) | El saldo impago crece durante el año lectivo y **llega al máximo en noviembre–diciembre** <https://dspace.utb.edu.ec/bitstreams/9b9e42a5-796a-493f-9adb-35fc2c1fcdae/download> |
| U.E. Particular, Santo Domingo (Betancourt 2024) | Cartera vencida del 0.6 % de la facturación, que sube a 4.9 % en 2023-24. Cita un rango general del 7 al 60 % <https://dialnet.unirioja.es/descarga/articulo/10457892.pdf> |

Las prácticas que proponen las tesis coinciden con las del modelo: SMS 3, 5 y 10 días antes,
llamada 2 días después, convenios y descuento por pronto pago. Ninguna midió su efecto.

**No existen microdatos públicos de mora escolar** en Ecuador ni en Latinoamérica: no se encontró
nada en Kaggle, Zenodo, UCI, datos abiertos del Mineduc ni en repositorios universitarios. Las
tesis de la UG, UCSG, ULVR y UTB tienen tablas agregadas de un solo colegio (ver sección 5). Además,
las reglas del hackathon prohíben usar datos personales reales. Por eso **los datos externos se usan
solo como calibración agregada**, nunca para entrenar.

### Cómo se compara nuestro dataset con estas cifras
| | Dataset oficial (sintético) | Referencia Ecuador |
|---|---|---|
| Familias que pagan tarde o no pagan en un mes | 16 % | ~10 % |
| Pensiones que no se cobran en el mes | 7.4 % | ~5–6 % |

El dataset es **más pesimista** que el promedio nacional. Es coherente con una pensión de USD 185,
del tramo "menor a USD 200", que concentra la mora. Para llevar el modelo a un colegio real con
otra tasa se agregó `train.recalibrar(params, filas, tasa_objetivo)`. Ajusta el intercepto para que
el riesgo medio coincida con la tasa conocida del colegio, sin cambiar el orden de las familias.

## 2. Efectividad de los recordatorios: supuesto del ROI

El simulador asumía que el 30 % de los contactos evita el no pago. Verificamos los estudios
**leyendo el texto completo** [L] (NBER, IZA/Ruhr, OECD-OPSI):

| Estudio | Diseño | Intervención y momento | Resultado | Como "no pagos evitados" |
|---|---|---|---|---|
| Cadena & Schoar (2011), NBER w17020 | RCT de campo, Uganda, 1.121 microcréditos | SMS **3 días antes** del vencimiento | Pago perfecto +~9 pp (control 33.8 %); efecto similar a un reembolso en efectivo | **~13–14 %** (el análogo más cercano) |
| Bursztyn, Fiorin, Gottlieb & Kanz (2019), JPE / NBER w21611 | RCT de campo, Indonesia, 12.104 clientes | SMS con apelación moral, después del vencimiento | Morosidad −4.4 pp (control 66 %) | ~7 % |
| Karlan, Morten & Zinman (2016), *Behavioral Science & Policy* | RCT de campo, Filipinas | SMS de recordatorio | Solo funcionó **con el nombre del oficial de crédito** [solo abstract] | — |
| Gillitzer & Sinning (2020), JEBO | RCT natural, ATO Australia, 4.787 deudas | Carta 12–27 días **después** del vencimiento | Pago +23–25 pp (control 53 %); el momento solo adelanta el pago | No comparable (carta oficial, deuda vencida) |
| SERNAC Chile (2023), OECD-OPSI | Experimento online, N=2.963 | SMS hipotético 1 día antes | Distintos contenidos frente a un recordatorio simple: +0.6 a +3.3 pp | — |
| **DellaVigna & Linos (2022), *Econometrica*** | Meta-análisis: 126 RCT de Nudge Units (23.6 M personas) vs 26 de revistas | Nudges en general; "recordatorios" y "deudas" | Revistas +8.7 pp (+33.5 %); **a escala +1.4 pp (+8.1 %)**. Recordatorios a escala +2.6 pp; deudas +2.4 pp. El sesgo de publicación explica toda la brecha | ~10–17 % con mora base del 15–25 % |

**Decisión:** el rango anterior (5–25 %, central 15 %) era optimista, porque coincidía con el mejor
estudio académico y no con la evidencia a escala. Queda así:
- **3 % pesimista**
- **9 % central** (`EFECTIVIDAD_CENTRAL`)
- **15 % optimista**, para un contacto personalizado con el nombre de una persona del colegio
  (Karlan et al.)

No existe ningún RCT sobre recordatorios de pensiones escolares en Latinoamérica: todos los
estudios son de crédito o impuestos.

**Recomendaciones para el mensaje** (que n8n o el backend redacten con el LLM):
- mencionar la consecuencia concreta, sin amenazas;
- firmar con el nombre de una persona del colegio;
- enviarlo 1–3 días antes del vencimiento;
- evitar mensajes genéricos.

**Medir el efecto real:** se agregó `riesgo.en_grupo_control(rep)`, que asigna de forma aleatoria
y estable al 20 % de las familias a no recibir contacto preventivo durante el piloto. Así se mide la
efectividad real. Quien pida ayuda o un plan nunca queda sin atención.

### Costos de contacto en Ecuador y calendario
| Canal | Costo por contacto | Fuente |
|---|---|---|
| WhatsApp Business, categoría "utility" (región Rest of Latin America) | USD 0.0113 por mensaje, desde oct-2026 | Meta, vía tarifarios de proveedores [S] |
| SMS masivo | ~USD 0.03–0.05 + IVA del 15 % | BulkGate y proveedores locales [S] |
| Llamada de colecturía (10 min) | ~USD 0.45 | SBU 2026 de USD 482 (Extra.ec [S]) + cargas ≈ USD 2.7/h (estimación) |

Con cualquiera de los tres canales, **conviene contactar a todas las familias en amarillo y rojo**
(49 por mes): el beneficio esperado por familia supera largamente el costo
(`/capacidad-optima?canal=whatsapp`).

`fecha_contacto()` usa por defecto los feriados nacionales efectivos:
- 2026, según El Comercio (13-ene-2026) [L].
- 2027 hasta junio, según Primicias (06-nov-2026) [L].

Los feriados locales los agrega el backend.

### ¿Cuánto piloto hace falta para medir la efectividad?
Es un análisis de potencia de un A/B entre familias amarillo/rojo contactadas y el grupo de
control del 20 %. Supuestos: tasa de atraso esperada de 37.7 % entre las familias marcadas,
α = 0.05 y potencia del 80 %.

| Efecto real del contacto | Familia-mes necesarios | Colegio de 240 estudiantes (49 marcadas/mes) | Colegio de 1,500 estudiantes |
|---|---|---|---|
| 5 % | ~31,900 | inviable (más de 50 años) | ~105 meses |
| 9 % (central) | ~9,760 | inviable (~200 meses) | ~32 meses |
| 15 % | ~3,440 | ~71 meses | **~12 meses** |

**Conclusión:** un colegio pequeño no puede medir el efecto por sí solo en un año lectivo. Se
necesita un colegio grande (~1,500 estudiantes, la meta del README) o **juntar varios colegios en
la fase multi-colegio** con el mismo grupo de control. Mientras tanto se usa el rango de la
literatura (3–15 %) con análisis de sensibilidad, no un valor único. La simulación de la sección 7
lo confirma: con un efecto del 9 %, **5 colegios de 1,000 familias durante 10 meses** detectan el
efecto con 80 % de potencia, y un solo colegio no.

## 3. Alternativas de modelo probadas (literatura de *behavioral scoring*)

Validación walk-forward en el dataset oficial (408 familia-mes, dic-2025 y ene-2026):

| Modelo | AUC | Brier |
|---|---|---|
| **Actual** (Beta-Binomial k=2 + logística) | **0.747** | 0.119 |
| Solo Beta-Binomial con k = 1, 2, 4, 8 | 0.733 | 0.116–0.121 |
| Empirical Bayes (prior Beta estimado por máxima verosimilitud: α+β ≈ 3.4–3.8) | 0.733 | 0.117 |
| Cadena de Markov de primer orden (roll rate del estado del último mes) | 0.616 | 0.127 |
| Actual + tasa de meses vencidos | 0.749 | 0.118 |
| Gradient Boosting / Random Forest | 0.70–0.73 | — |
| Entrenado **solo** con 100k casos sintéticos externos (`validacion_externa.py`) | 0.743 | 0.121 |
| Mezcla 50/50 del actual con el externo | 0.754 | 0.116 |

**Lectura:**
- El prior fijo (k=2) es casi igual al que estiman los datos (k≈3.5).
- Las cadenas de Markov y los modelos complejos rinden peor.
- Todas las diferencias caen dentro del intervalo de confianza (±0.07), así que **se mantiene el
  modelo actual**.
- La validación externa muestra que **el enfoque generaliza**: un modelo que nunca vio el colegio
  rinde igual en él.

**Morosos primerizos:** ninguna variable de historial los detecta. Con la capacidad de pago
(ingresos y egresos) del CSV externo, el AUC solo sube de 0.52 a 0.55 entre las familias sin
atrasos previos. Las señales con evidencia para ellos son de comportamiento: pagar cada vez más
cerca del límite, abonos parciales y promesas incumplidas. Quedaron como reglas opcionales en
`riesgo.py`, para activarlas cuando el backend registre esos eventos.

## 4. Regulación ecuatoriana que acota las acciones del sistema

| Norma | Qué implica para el score | Fuente |
|---|---|---|
| Reglamento General a la LOEI, art. 140 num. 8 | Prohíbe conculcar el derecho a la educación por atraso en pensiones: no se puede impedir clases ni exámenes, ni retener documentos | El Comercio [S]; Lo Dijeron, 2023 [L] |
| Memorando MINEDUC-VGE-2022-00081-M (27-jul-2022) | Con más de 3 meses de mora acumulada, el colegio puede pedir al Distrito el traslado a una institución fiscal, **después** de agotar convenios de pago, y sin privar de clases mientras tanto | [L] <https://static.gescolar.ec/media/comil13/archivos/_documentos_upload_/y4e5l_05_mineduc-vge-2022-00081-m_lineamientos_cuando_no_pagan_pensiones.pdf> |
| Acuerdo MINEDUC-MINEDUC-2025-00030-A (5-ago-2025) | Fija costos de pensiones y matrículas. Deroga el Acuerdo 2021-00061-A, **no** el 0387-13. Una resolución distrital que lo aplica fija 10 pensiones y una matrícula de hasta el 75 % de la pensión. Permite descuentos por pronto pago y por hermanos (fuente secundaria). No se encontró nada sobre recargos por mora | [L] <https://www.primicias.ec/uploads/files/2026/08/14/MINEDUC-MINEDUC-2025-00030-A-COSTOS.pdf> |
| LOPDP (RO Suplemento 459, 26-may-2021), art. 4 | Un score de mora es "elaboración de perfiles": la ley incluye expresamente la "situación económica". Los datos sensibles son 12 categorías (etnia, salud, religión, orientación sexual, etc.). Los datos económicos **no** son sensibles, pero la salud y la discapacidad sí, y por eso la necesidad educativa no entra al modelo | [L] <https://www.finanzaspopulares.gob.ec/wp-content/uploads/2021/07/ley_organica_de_proteccion_de_datos_personales.pdf> |
| LOPDP, art. 20 | Derecho a no ser objeto de decisiones basadas "única o parcialmente" en procesos automatizados, incluida la elaboración de perfiles, cuando la decisión tiene efectos jurídicos. Es más estricto que el RGPD europeo | [L] mismo PDF |
| LOPDP, art. 21 | Los datos de niñas, niños y adolescentes solo pueden tratarse con autorización expresa del representante legal. Por eso el modelo trabaja por familia (representante) y no usa datos del estudiante | [L] mismo PDF |
| LOPDP, art. 42 | Evaluación de impacto obligatoria antes de perfilar con efectos jurídicos | [L] mismo PDF |
| Ley Orgánica de Defensa del Consumidor, art. 49 (reforma 2022) | Cobranza: máximo 1 contacto al día por canal, de lunes a viernes de 07h a 20h, sin contactar a terceros | advise.ec [S] |

**Cómo quedó en el código** (`riesgo.py`):
- Si una familia acumula 3 o más pensiones vencidas, recibe el factor `MORA_ACUMULADA`, la acción
  `CONVENIO_PAGO_Y_REVISION_HUMANA` y `revision_humana=True`. El score nunca decide traslados ni
  cobro judicial.
- `POLITICA_CONTACTO` documenta el horario, la frecuencia y los destinatarios permitidos que el
  backend debe respetar.
- No se recomiendan recargos ni intereses, porque no hay una tasa verificada (requiere revisión legal).
- El score es solo una sugerencia, con factores explicables para atender el derecho a explicación.
  No debe ser visible para los docentes.

**Pendiente de revisión legal:** disposiciones sobre mora del Acuerdo 2025-00030-A (que parece
tratar solo de costos), reglamento de la LOPDP, tasa de recargo permitida y sentencias de la Corte
Constitucional sobre retención de documentos.

**No se encontró ninguna fuente pública con la estacionalidad mensual de la mora escolar** (ni del
régimen Sierra ni del Costa). En el dataset oficial la tasa de meses malos fue 12.5 % en septiembre,
10.4 % en octubre, 14.6 % en noviembre, 15.0 % en diciembre y 12.9 % en enero: hay un pico en
noviembre y diciembre. No se agregó un efecto por mes: con un solo año lectivo no se puede separar
la estacionalidad del ruido.

## 5. Fuentes para el piloto (no usadas todavía)
- Datos abiertos del Mineduc (AMIE, registro de matrícula por institución): para dimensionar el
  mercado de colegios particulares por provincia. <https://www.datosabiertos.gob.ec/dataset/?organization=ministerio-de-educacion> [S]
- Series mensuales de la Superintendencia de Bancos y tasas del BCE: candidatas a variable macro
  mensual (estrés de los hogares) cuando haya varios años de historial. [S]
- Tesis con cifras agregadas de cartera vencida de colegios: UG (Liceo Cristiano de Guayaquil,
  2016) <http://repositorio.ug.edu.ec/handle/redug/13457>, UCSG, ULVR y UTB. [S]

## 6. Equidad (literatura)
- Avery et al., Fed FEDS 2010-58: hay impacto dispar cuando una variable predice porque actúa como
  proxy de un grupo, no por su relación con el pago. [S]
- Hurlin, Pérignon y Saurin, arXiv 2205.10200: tests de equidad para modelos de crédito. [S]
- Regla de los 4/5 (EEOC): la auditoría compara la tasa de contacto entre grupos (`regla_80` en
  `models/equidad.json`). Resultado: las familias con beca del 50 % quedan en 0.56, es decir,
  reciben más contactos y además tienen más falsas alarmas. Se vigila en el piloto; con 46 casos no
  es concluyente.
- Por el teorema de imposibilidad (Kleinberg et al., 2016), con tasas base distintas no se puede
  igualar a la vez la calibración y los errores entre grupos. Por eso se prioriza la calibración, que
  es lo que necesita la proyección de caja, y se monitorean los errores por grupo.

## 7. Experimentos con el simulador (`simulador.py`, `experimentos.py`)
El simulador genera colegios con el formato del dataset oficial. Tiene familias puntuales,
ocasionales y crónicas, persistencia de la mora, shocks económicos (que producen morosos
primerizos), hermanos y becas. Está calibrado a ~10 % de atraso mensual (Ecuador). **Son
supuestos, no evidencia:** sirven para responder "qué pasaría si". Resultados en
`src/scoring/models/experimentos.json`.

**Curva de aprendizaje** (AUC walk-forward, media de 5 colegios simulados; el "techo" usa la
probabilidad verdadera del simulador):

| Familias | 5 meses | 10 meses | Techo |
|---|---|---|---|
| 100 | 0.76 ± 0.07 | 0.84 ± 0.04 | ~0.89–0.92 |
| 204 | 0.79 ± 0.03 | 0.81 ± 0.02 | ~0.90 |
| 1,000 | 0.78 ± 0.03 | 0.81 ± 0.01 | ~0.88–0.90 |
| 2,000 | 0.79 ± 0.01 | 0.81 ± 0.01 | ~0.90 |

**Lectura:**
- Más familias **no suben el AUC**, pero **reducen la incertidumbre** (de ±0.07 a ±0.01).
- Más meses de historial suben ~0.02.
- La brecha restante con el techo (~0.09) viene de los shocks económicos, que no se ven en el
  historial. Solo la cierran las señales de comportamiento, no más datos del mismo tipo.

**Robustez de la elección de modelo:**

| Escenario | Actual | Solo Beta-Binomial | Gradient Boosting |
|---|---|---|---|
| 204 familias, 5 meses | 0.794 | 0.803 | 0.767 |
| 1,000 familias, 10 meses | 0.806 | 0.800 | 0.804 |

GBM solo empata cuando hay muchos datos. Se mantiene el modelo actual, que además es explicable.

**¿Dar más peso a los meses recientes?** Se probó un score bayesiano con decaimiento exponencial
(peso λ^antigüedad) en 1,000 familias con 10 meses de historial:

| λ | 1.0 (actual) | 0.85 | 0.7 | 0.5 |
|---|---|---|---|---|
| AUC | 0.806 | 0.805 | 0.806 | 0.800 |

No mejora: cuando un colegio acumule años de historial, el modelo actual sigue siendo adecuado.

**Regla `PAGO_AL_LIMITE`** (1,000 familias, 6 meses, solo familias sin atrasos previos):

| Escenario | Familias marcadas | Precisión | Primerizos capturados |
|---|---|---|---|
| Sin señal previa al shock | 66 | 18 % | 6.5 % |
| **Con señal** (pagan los días 8–10 antes del shock) | 103 | **33 %** | **18 %** |

Si en un colegio real los pagos se acercan al límite antes de un atraso, la regla sí sirve. En el
dataset oficial no pasó: 34 familias marcadas y ninguna morosa. Por eso sigue apagada hasta
validarla con datos del piloto.

**A/B del piloto** (20 simulaciones por fila, 10 meses, control del 20 %):

| Colegios × familias | Potencia con efecto real del 9 % | Potencia con efecto del 15 % |
|---|---|---|
| 1 × 204 | 45 % (y sobrestima el efecto: 14 %) | 60 % |
| 1 × 1,000 | 45 % | 45 % |
| **5 × 1,000** | **80 %** | 95 % |
| 10 × 1,000 | 90 % | 100 % |

**Conclusión para el plan de escalamiento (README, fase 3):** la efectividad real del contacto
solo se puede medir juntando ~5 colegios grandes con el mismo diseño de grupo de control. En un
solo colegio, el efecto medido no es confiable y tiende a salir exagerado.
