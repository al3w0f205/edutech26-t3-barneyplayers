# ML · Scoring de mora (EduMatch, capa 2)

Rama: `beltranfuego` · Responsable: Arthur Beltrán (`@beltranfuego`) · Código: `src/scoring/`

## Qué hace
Para cada familia (`REP-###`) predice el mes siguiente:
- `prob_mora`: probabilidad de pagar tarde o no pagar. Define el semáforo y la prioridad de contacto.
- `prob_no_pago`: probabilidad de dejar la pensión vencida. Se usa en la proyección de caja.
- Los factores que explican el score, con códigos estables. También una meta para bajar de nivel
  ("si paga a tiempo este mes, su score baja de 82 a 75"), la confianza y la acción sugerida.
- La proyección de recaudo del mes y de febrero a junio, el ROI de los contactos y la capacidad óptima.
- La auditoría de equidad por género, necesidad educativa y beca. Estos datos se usan **solo** para
  auditar: nunca entran al modelo.

No usa LLM. Son dos regresiones logísticas sobre un score bayesiano, exportadas a JSON y evaluadas
con Python puro (`riesgo.py`), que el backend puede copiar a `app/domain`.

Documentos:
- [`src/scoring/MODEL_CARD.md`](../../src/scoring/MODEL_CARD.md): ficha del modelo (métricas, límites, equidad).
- [`src/scoring/README.md`](../../src/scoring/README.md): detalle técnico e integración.
- [`investigacion.md`](investigacion.md): investigación de soporte (Ecuador, tesis, regulación, literatura verificada, simulaciones).
- [`pitch.md`](pitch.md): números y respuestas para el pitch.
- [`pedidos-al-equipo.md`](pedidos-al-equipo.md): **qué tiene que hacer cada persona del equipo**
  para que todo funcione, y cómo integrar esta rama en `main`.
- [`panel-rector.md`](panel-rector.md): contrato estable de `/panel-rector` para el frontend, con
  interfaz TypeScript y ejemplo real.

## Mapa de archivos (`src/scoring/`)
| Archivo | Qué hace | ¿Puro? (copiable a `app/domain`) |
|---|---|---|
| `features.py` | Features por familia y mes, sin fuga temporal | — |
| `train.py` | Entrena los modelos de atraso y no pago, validación walk-forward, exporta `models/modelo_mora.json`; `recalibrar()` ajusta el modelo a la tasa de un colegio real | — |
| `riesgo.py` | Scorer: probabilidad, semáforo, factores con código, confianza, contrafactual, fecha de contacto (feriados), plantilla de mensaje, grupo de control, `como_risk_assessment` | ✅ |
| `prescripcion.py` | Mejor acción por valor esperado, planes de pago asequibles, plan según el patrón de pago, riesgo de retiro | ✅ |
| `comprobantes.py` | Detector de comprobantes sospechosos (score 0–100 con códigos de razón) | ✅ |
| `forense.py` | Señales de imagen: SHA-256, dHash, metadatos, ELA (Pillow) | — |
| `predict.py` | Evaluación en lote de todas las familias, acción por familia, proyección del mes, retiro del colegio | — |
| `proyeccion.py` | Proyección feb–jun (Monte Carlo), ROI, capacidad óptima por canal, simulador de políticas | — |
| `panel.py` | Datos del panel del rector (secciones A–F), con caché | — |
| `chatbot.py` | Herramientas del chatbot por perfil: padre, colecturía (guion de llamada) y dirección | — |
| `equidad.py` | Auditoría por género, NEE y beca, regla de los 4/5 | — |
| `monitoreo.py` | Monitoreo mensual con datos reales: alerta si el AUC baja de 0.65 o la calibración se desvía más de 5 puntos | — |
| `validacion_externa.py` | Entrena solo con el CSV sintético de 100k casos y evalúa en el colegio (AUC 0.743) | — |
| `simulador.py` | Colegios sintéticos calibrados con cifras de Ecuador | — |
| `experimentos.py` | Curva de aprendizaje, robustez de modelos, señal previa y A/B del piloto | — |
| `comprobantes_sinteticos.py` | Set de comprobantes legítimos y alterados para medir el detector | — |
| `demo.py` | Demo en vivo: llega el pago de REP-131 y el riesgo se recalcula | — |
| `politica_planes.py` | ¿Qué pasa si ofrecemos planes de pago al X % con más riesgo? Más la sensibilidad por aceptación | — |
| `simular.py` | Comando para correr simulaciones a mano, con resultados en `models/simulaciones/` (JSON y CSV) | — |
| `api_simulaciones.py` | Router de `/simular-planes` | — |
| `api.py` | API FastAPI (puerto 8000) | — |

## Cómo se ejecuta
```bash
pip install -r src/scoring/requirements-dev.txt
python -m src.scoring.train          # entrena y genera models/modelo_mora.json + metricas.json
python -m src.scoring.equidad        # auditoría → models/equidad.json
python -m src.scoring.demo           # demo en vivo: llega el pago de REP-131 y se recalcula
python -m src.scoring.experimentos   # simulaciones: curva de aprendizaje, robustez, A/B del piloto
pytest src/scoring && ruff check src/scoring && mypy --strict src/scoring/riesgo.py
uvicorn src.scoring.api:app --port 8000
```
Docker (lo usa infra con el perfil `scoring`): `docker build -f src/scoring/Dockerfile .`.
Escucha en `0.0.0.0:8000`. Caddy lo publica en `/scoring/*` (solo GET) y recorta el prefijo
`/scoring`. El backend lo llama por la red interna con `SCORING_URL=http://scoring:8000`.

No necesita variables de entorno ni base de datos: lee el CSV oficial de
`data/dataset-ficticio-colegio/` o el historial que le envía el backend en `POST /recalcular`.

## De predecir a decidir (capa prescriptiva)
- **Mejor acción por familia** (`prescripcion.mejor_accion`). Compara el valor esperado de cada
  opción: sin acción, recordatorio por WhatsApp, llamada personal o descuento por pronto pago. El
  valor es el dinero que se evita perder menos el costo de la acción. Si hay deuda, calcula el
  **plan de pago** más corto en que la cuota extra no supera una pensión, con su probabilidad de
  cumplirse. Todo es determinista con `Decimal` y siempre lo aprueba colecturía.
- **Riesgo de retiro** (`prescripcion.riesgo_retiro`, `/retiro`): un indicador heurístico de
  familias que podrían no terminar el año o no re-matricularse, con las pensiones en juego. Se
  apoya en que ~50 % de los retiros son por razones económicas (Mattilda 2025). **No está
  validado**, porque no hay datos de retiros: sirve para acompañar a la familia, nunca para sancionar.
- **¿Qué pasa si...?** (`/simular-politica`): resto del año sin acción frente a una política de
  cobranza, con Monte Carlo pareado. Resultado en el dataset de febrero a junio:

| Política | Neto para el colegio |
|---|---|
| WhatsApp a todas las familias | **+USD 1,704** |
| WhatsApp a amarillo y rojo | +USD 959 |
| Llamada solo a los rojos | +USD 395 |
| Descuento general de 3 % por pronto pago | **−USD 23**: lo cobran también los que igual iban a pagar |

- **Chatbot** (`chatbot.py`, `/chatbot/herramientas`, `/chatbot/ejecutar`): herramientas de solo
  lectura en formato de *function calling* para el LLM del backend, separadas por perfil.
  - **El representante nunca ve su semáforo, su score ni su riesgo de retiro.** Ve su pensión, la
    fecha límite, su deuda y los planes que puede solicitar.
  - **Colecturía y dirección** ven el detalle.
  - El perfil lo pone el backend desde la sesión, nunca el usuario.

## Plan de pagos según cómo paga la familia
`prescripcion.plan_recomendado` lee el **patrón de pago** y propone un calendario concreto, con
fechas y montos en `Decimal`. El total del mes no cambia: solo cambia cómo y cuándo se paga.

| Patrón | Familias | Plan |
|---|---|---|
| Atraso fijo (paga siempre cerca del mismo día, después del 10) | 7 | Pensión en dos partes: día 10 y día de su ingreso |
| Alternado (un mes sí, otro no) | 3 | Pagos quincenales (días 10 y 25) |
| Acumula pensiones vencidas | 8 | Regularización: pensión más cuotas, con cuota extra ≤ una pensión |
| Deterioro reciente | 5 | Regularización o pagos quincenales, más contacto |
| Puntual / ocasional | 181 | Pago normal con recordatorio |

El **chatbot del padre** (`mi_estado_de_pago`) usa esto para responder con:
- su mes;
- las opciones A/B/C comparadas ("4 cuotas de USD 92.50, al día en mayo");
- el pago en dos partes con fechas;
- consejos según su caso;
- cuánto apartar para la matrícula del próximo año (≤ 75 % de la pensión);
- botones de siguiente paso.

Nunca menciona su riesgo. **Colecturía** recibe un `guion_llamada` con los datos, qué ofrecer, cómo
responder objeciones y qué no decir (LOEI, LODC, LOPDP).

## Detector de comprobantes sospechosos
`comprobantes.py` es puro, para `app/domain`; `forense.py` calcula las señales de imagen con Pillow.
Da un score de 0–100 con códigos de razón, y `POST /comprobantes/evaluar` recibe los campos del OCR,
el contexto del backend y opcionalmente la imagen. Un comprobante nunca se concilia solo: el extracto
es la fuente de verdad, y si el extracto aún no cubre la fecha, el comprobante queda en
`ESPERAR_EXTRACTO` sin acusar a nadie.

Medición sobre un set sintético de 40 comprobantes (`comprobantes_sinteticos.py`). Son 24 legítimos
y 16 alterados: monto editado, editado con Photoshop, duplicado recortado, reenvío recomprimido,
referencia inventada, fecha imposible, fecha futura y formato de referencia inválido.

| Métrica | Resultado |
|---|---|
| Fraudes detectados | **16/16 (100 %)** |
| Falsas alarmas en legítimos | **0/24** |
| Legítimos conciliados automáticamente | 22/22 (los 2 pendientes esperan el extracto) |
| Fraudes conciliados por error | **0** |

**Hallazgos honestos:**
- **El hash perceptual de la imagen no sirve para comprobantes:** dos comprobantes *distintos* del
  mismo banco, monto y fecha quedan a distancia 0–4, y un reenvío recomprimido de la *misma* captura a
  5–30. Por eso está desactivado.
- **El ELA tampoco separa** en este set: legítimos hasta 3.8, editados entre 3.4 y 3.7. También está
  desactivado; se reportan como dato hasta calibrarlos con comprobantes reales.
- **Lo que detecta de verdad:**
  - cruce con el extracto (monto o fecha distinta, referencia inexistente);
  - referencia ya usada, que es como el `UNIQUE` del backend;
  - SHA-256 exacto;
  - consistencia de fecha, formato y monto;
  - metadatos de un editor de fotos.
- **Límite:** el set es pequeño y lo creamos nosotros. Mide ataques burdos, no falsificaciones
  profesionales. Por eso la decisión final siempre la da el extracto y, si hay duda, una persona.

## Calidad y contrato con el backend
- **CI** (`.github/workflows/scoring.yml`): en cada push que toca `src/scoring/` o `data/` corren
  los tests, `ruff`, `mypy --strict` en los 19 módulos y el build de Docker con chequeo de `/health`.
- **Errores** en `application/problem+json` con un `code` estable (AGENTS.md regla 13), por ejemplo
  `FAMILIA_NO_ENCONTRADA`, `VALIDACION_INVALIDA`, `PERFIL_NO_AUTORIZADO` o `PARAMETROS_INVALIDOS`.
- **Contrato probado** con los payloads exactos que envía el backend (`reconciliation.py`,
  `risk.py`, `reports.py`). Aceptamos `fecha: null` del OCR, que se marca `FECHA_IMPOSIBLE` y pasa
  a revisión.
- **El panel del rector** se precalcula al arrancar (~11 s) porque el backend usa un timeout de 5 s.
  Después responde al instante desde la caché.

## Simulaciones para correr a mano
```bash
python -m src.scoring.simular                      # todo (~50 s)
python -m src.scoring.simular planes               # planes al 10/20/30 % × aceptación 30/50/70 %
python -m src.scoring.simular planes --pct 0.25 --aceptacion 0.6
python -m src.scoring.simular recordatorios        # WhatsApp / SMS / llamada / descuentos
python -m src.scoring.simular combinado            # planes al 20 % + WhatsApp a todos
python -m src.scoring.simular colegios             # colegios simulados de 100 a 2.000 familias
python -m src.scoring.simular caja                 # caja feb–jun sin acción, con rango
```
Imprime tablas comparativas y guarda `src/scoring/models/simulaciones/<escenario>.json` y `.csv`.
Los resultados no se versionan, y las celdas se escapan contra la inyección de fórmulas.

**¿Qué pasa si ofrecemos planes al 20 % con más riesgo?** (`politica_planes.py`, `/simular-planes`)
- De las 41 familias de mayor riesgo, **37 reciben un plan**: 22 de regularización, 7 de pago
  dividido y 8 quincenales. Las otras 4 no lo necesitan.
- Con 50 % de aceptación se recuperan **USD 3,209 hasta junio** por USD 42 de gestión, es decir
  **+USD 3,167 netos**. Casi todo sale de la deuda vencida.
- Sensibilidad: de +USD 1,033 (10 % de familias, 30 % de aceptación) a +USD 5,527 (30 %, 70 %).
- **Supuestos explícitos** (validarlos en el piloto): aceptación del 50 %; sin plan se recupera el
  25 % de la deuda antes de junio; el plan evita el 9 % de los no pagos futuros; 25 minutos de
  gestión por oferta.
- Combinado con WhatsApp a todos: **~+USD 4,870** como techo optimista (puede haber solapamiento).
- **Cambio en el plan por patrón:** si la familia tiene deuda vencida, el plan **siempre** suma las
  cuotas para ponerse al día, también cuando su patrón es atraso fijo o alternado. Antes, una familia
  con atraso fijo y deuda recibía solo el pago dividido.

## Qué expone
| Método | Ruta | Para quién |
|---|---|---|
| GET | `/health` | infra |
| GET | `/scores?semaforo=rojo` · `/scores/{REP}` | panel, chatbot |
| GET | `/riesgo/top?n=25` | colecturía ("¿a quién llamo hoy?") |
| GET | `/proyeccion` · `/proyeccion/meses` | dirección |
| GET | `/roi` · `/capacidad-optima` | pitch / dirección |
| GET | `/equidad` | auditoría |
| GET | `/scores/{REP}/accion` | colecturía: mejor acción, plan, fecha de contacto, borrador de mensaje, riesgo de retiro |
| GET | `/panel-rector` | dirección: panel completo (secciones A–F) en una sola llamada |
| GET | `/simular-planes?pct=0.2&aceptacion=0.5` · `/simular-planes/sensibilidad` | dirección: ¿qué pasa si ofrecemos planes al X % con más riesgo? |
| POST | `/comprobantes/evaluar` · GET `/comprobantes/reporte` | backend: score del comprobante · medición del detector |
| GET | `/retiro` | dirección: familias en riesgo de retiro y pensiones en juego |
| GET | `/simular-politica?cobertura=AMARILLO,ROJO&canal=whatsapp&descuento=0` | dirección: ¿qué pasa si...? |
| GET | `/chatbot/herramientas` · POST `/chatbot/ejecutar` | backend: herramientas del chatbot por perfil |
| POST | `/recalcular` | backend, interno: historial conciliado → scores |
| POST | `/entrenar` | interno |

## Resultados clave
Validación walk-forward sobre el dataset oficial, en diciembre 2025 y enero 2026:

| Métrica | Resultado |
|---|---|
| Recall@top-20 % | **49 %**, contra 20 % al azar |
| AUC | **0.75** (IC95 0.68–0.81) |
| Calibración del no pago | 7.5 % predicho vs 7.4 % real |
| Validación externa (entrenado solo con 100k casos sintéticos, evaluado en el colegio) | AUC 0.743: el enfoque generaliza |
| Proyección febrero–junio | 91.4 % de cobro |
| ROI (25 contactos, efectividad del 9 %) | 2.2 veces más dinero evitado que contactar al azar (USD 83/mes; rango 28–138 con 3–15 %) |

## Integración con el backend (hecha en el PR #2 de `main`)
El backend ya consume el scoring:
- `POST /comprobantes/evaluar` al conciliar: si el score pasa de 30, el comprobante va a revisión.
- `GET /scores/{REP}` para el riesgo de cada familia (colegio de la demo).
- `GET /panel-rector` detrás de `/api/v1/reports/rector-panel`, solo para dirección.

Pendiente del lado del backend: conectar el chatbot de familias (PR #6) a `/chatbot/ejecutar`, para
ofrecer planes y consejos, y registrar promesas y abonos como `eventos`.

Detalle del contrato para quien integre de nuevo:
El backend envía el historial conciliado a `POST /recalcular`, o copia `riesgo.py` más
`modelo_mora.json` y llama a `evaluar()`. `riesgo.como_risk_assessment(ev)` devuelve el dict con
la forma exacta de la tabla `risk_assessment` de la rama `feat/backend` (`score`, `traffic_light`,
`model_version`, `features`, `reasons`), listo para insertar. Una `Promise` en estado incumplido
se pasa como `promesa_incumplida=True` en el `MesFamilia` de ese mes. Debe guardar `modelo_version` y
emitir `risk.alert` cuando `debe_alertar()` sea verdadero. También debe respetar `POLITICA_CONTACTO`
(LODC art. 49) y `revision_humana` (LOPDP art. 20). Los campos opcionales `promesa_incumplida`,
`abono_parcial` y `dia_pago_max` se llenan cuando el backend registre esos eventos.
