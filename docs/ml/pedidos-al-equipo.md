# ML · Lo que el resto del equipo necesita hacer para que todo funcione

Rama de ML: `beltranfuego` · Responsable: Arthur Beltrán (`@beltranfuego`) · Código: `src/scoring/`

Estado verificado contra `origin/main` (`ef6e125`) el 28-nov-2026. Este documento lista **qué ya
está hecho**, **cómo integrar la rama de ML** y **qué le toca a cada persona**.

## 1. Ya está hecho en `main` ✅ (gracias, equipo)
| Qué | Dónde |
|---|---|
| El backend consume el detector de comprobantes (`POST /comprobantes/evaluar`); si el score pasa de 30, va a revisión | `services/reconciliation.py` |
| El riesgo usa el historial conciliado (`POST /recalcular`, con `eventos` de promesas y abonos) | `services/ml.py`, `domain/ml_history.py` |
| Los planes de pago usan las fechas de cuotas de `POST /accion` | `domain/payment_plans.py` |
| El chatbot del representante usa `/chatbot/ejecutar` | `services/chat.py` |
| El panel del rector pasa por el proxy `/api/v1/reports/rector-panel` | `api/v1/reports.py` |
| Desbloqueo automático de servicios no académicos | `domain/service_blocks.py`, `api/v1/collections.py` |
| OCR publicado en n8n y frontend en `main` | `n8n/`, `src/frontend/` |

## 2. Integrar `beltranfuego` en `main` (lo hacemos juntos, después)
La rama trae, entre otras cosas:
- el **simulador de planes** (`/simular-planes`);
- el comando de **simulaciones manuales** (`python -m src.scoring.simular`);
- el **CI** del scoring (`.github/workflows/scoring.yml`);
- los **errores en `problem+json`**;
- la aceptación de **`fecha: null`** del OCR;
- el **panel más rápido**;
- el **contrato del panel** (`docs/ml/panel-rector.md`);
- el arreglo del **plan con deuda**.

Pasos:
```bash
git switch beltranfuego && git merge origin/main      # resolver conflictos, si los hay
python -m src.scoring.train && pytest src/scoring && ruff check src/scoring && mypy --config-file src/scoring/mypy.ini src/scoring
git switch main && git merge beltranfuego && git push
```
- **Conflictos esperados:** pocos. El código nuevo de ML está en archivos nuevos (`politica_planes.py`,
  `api_simulaciones.py`, `simular.py`, `tests/test_simulaciones.py`). En `api.py` solo se agregaron
  3 líneas, lejos de lo que cambió Emilio (`d04eff5`). `tests/test_scoring.py` puede chocar: hay que
  conservar **ambos** grupos de pruebas.
- **Compatibilidad con el backend verificada:**
  - `payment_plans.ml_plan_shape` busca `"de la deuda"` en `plan_recomendado.calendario`, y las cuotas
    mantienen ese texto.
  - Desde esta rama, una familia con atraso fijo o alternado **y** deuda trae las cuotas en el
    calendario, en vez de caer al cálculo de respaldo `CUOTAS_DEUDA`.
  - El contrato del panel solo **agrega** el escenario `planes_top20`: no se renombra ni se quita nada.

## 3. Backend (Miguel / Emilio)
| # | Pedido | Para qué | Detalle |
|---|---|---|---|
| B1 | **Proxy del simulador** para dirección: `GET /api/v1/reports/simular-planes?pct=&aceptacion=` → scoring `/simular-planes`, y `GET /api/v1/reports/simular-politica?cobertura=&canal=&descuento=` → scoring `/simular-politica` | Que el frontend tenga el simulador **interactivo** (el frontend solo habla con el backend) | Roles `DIRECCION` y `ADMIN`. **Timeouts:** `/simular-planes` responde en ~0.1 s; `/simular-politica` tarda ~4 s con 100 simulaciones, así que hay que usar `timeout≥10` o pasar `simulaciones=50` |
| B2 | **Bitácora de auditoría visible:** `GET /api/v1/audit` (filtros entidad, id, actor, acción, fechas; paginación) y `GET /api/v1/audit/{entity}/{id}` (línea de vida del caso) | Mostrar la "trazabilidad del 100 %" que promete el README | `audit_event` ya registra todo; falta leerlo. Mostrar la hora en `America/Guayaquil`, solo códigos (sin datos personales, regla 15) y exportar con `escape_formula` |
| B3 | **Parsers por banco con detección automática** en `app/bank_parsers/` | Importar extractos tal como los exporta cada banco | Hoy hay un solo `csv_parser.py`, que exige `banco, referencia, fecha, monto`. Hace falta un parser por banco (Pichincha, Guayaquil, Produbanco, Pacífico) y `detectar()` por la firma de la cabecera. Si no reconoce el formato: `EXTRACTO_FORMATO_DESCONOCIDO`. Si no hay formatos reales, usar plantillas sintéticas documentadas como supuestas |
| B4 | Documentar en `openapi.json` los proxies nuevos y `/reports/rector-panel` | Pedido #11 del frontend | Esquema en `docs/ml/panel-rector.md` |

## 4. Frontend (Yupa)
| # | Pedido | Datos (ya disponibles en `/reports/rector-panel`) |
|---|---|---|
| F1 | **"¿A quién podemos perder?"** en el panel de dirección | `scoring.c_riesgo_de_retiro`: 15 familias, 23 estudiantes, USD 59,801 en juego, top 10 con señales. Mostrar la `nota` ("preventivo, no sanción") |
| F2 | **Escenarios "¿qué hago?"** como tarjetas, en verde si `conviene` y en rojo si no | `scoring.d_que_hago.escenarios`, incluido el nuevo **`planes_top20`** (+USD 3,167, recomendado). El descuento del 3 % sale **negativo**: es el mensaje fuerte de la demo |
| F3 | **Simulador interactivo**, con controles para el % de familias y la aceptación (planes) y para canal y descuento (recordatorios) | Cuando exista el proxy B1 |
| F4 | **Pantalla de bitácora** y línea de vida de un comprobante | Cuando exista B2 |

Interfaz TypeScript y ejemplo real: `docs/ml/panel-rector.md`.

## 5. Producto y pitch (Felix)
| # | Pedido | Detalle |
|---|---|---|
| P1 | **`docs/pitch.pdf`** (estructura obligatoria del hackathon) | Hoy no existe en `main` |
| P2 | Números del ML para el pitch | `docs/ml/pitch.md`: 49 % de morosos en el 20 % de mayor riesgo, caja al 91 %, retiro, detector 16/16, planes +USD 3,167 |
| P3 | Validar en la entrevista los supuestos del simulador | Aceptación de planes (50 %), minutos de gestión por caso y efectividad de los recordatorios (3–15 %) |

## 6. Nosotros (ML)
- [ ] Completar en `PRIOR_WORK.md` el origen de `datos_mora_v6.csv` (quién lo generó y cómo).
- [ ] Integrar `beltranfuego` en `main` con el equipo (sección 2).
- [ ] Revisar con Felix los números finales de `docs/ml/pitch.md`.

## 7. Todos, antes de las 14:00
- Crear el tag `entrega` sobre `main` (`git tag entrega && git push origin main --tags`) y **no moverlo**.
- Llenar el formulario de entrega con la URL del repo, la demo y el `pitch.pdf`.
