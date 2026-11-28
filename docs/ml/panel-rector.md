# Contrato: panel del rector (`/panel-rector`)

Para el frontend (pedido #12 de `docs/frontend/pedidos-al-equipo.md`). El frontend lo consume a
través del backend en `GET /api/v1/reports/rector-panel`, donde la respuesta llega bajo la clave
`scoring` (es `null` si el colegio no es el de la demo: `SCORING_DEMO_SCHOOL_ID`).

## Garantía de estabilidad
- **Estos campos no cambian de nombre ni de tipo hasta la entrega.** Si hiciera falta algo nuevo, se
  **agrega** un campo; nunca se quita ni se renombra uno existente.
- Montos en USD como **texto** con 2 decimales (`"40135.75"`), para no perder precisión. Porcentajes
  como número (`80.6` = 80.6 %).
- El servicio precalcula el panel al arrancar (~11 s). Si el backend lo pide antes, puede responder
  503, y el frontend ya lo trata como opcional (`optional(...)`).

## Secciones
| Clave | Para la pantalla | Qué trae |
|---|---|---|
| `a_como_estamos` | Tarjetas superiores | Cobro del mes, familias por semáforo, riesgo medio y **benchmark de Ecuador** (6.1 %) |
| `b_cierre_del_anio` | Gráfico de caja feb–jun | Por mes: facturación, recaudo a tiempo **con rango del 90 %** (`recaudo_a_tiempo_rango90_usd`) y no cobrado |
| `c_riesgo_de_retiro` | **"¿A quién podemos perder?"** (pendiente del frontend) | Familias, estudiantes, USD en juego y top 10 con señales. Mostrar `nota`: es preventivo, no sanción |
| `d_que_hago` | **Simulador de escenarios** (pendiente del frontend) | 4 escenarios precalculados con recuperado, costo, neto y `conviene`, más el `recomendado` |
| `e_esta_semana` | Lista "contactar esta semana" | Prioridad, familia, nivel, acción sugerida, por qué y si requiere revisión humana |
| `f_confianza` | Pie de la pantalla | Métricas del modelo, alertas de equidad y límites legales |

Sugerencia para `d_que_hago`: mostrar los 4 escenarios como tarjetas con
`beneficio_neto_usd`, en verde si `conviene` y en rojo si no. El descuento del 3 % sale **negativo**,
y ese es el mensaje fuerte de la demo: "EduMatch evita una mala decisión".

Nombres de escenarios: `whatsapp_amarillo_rojo`, `whatsapp_todos`, `llamada_rojos`,
`descuento_3pct_amarillo_rojo` y **`planes_top20`** (agregado: ofrecer planes de pago al 20 % con más
riesgo). En `planes_top20`, `politica.canal` es `"plan_de_pagos"` y trae además `aceptacion` y
`familias_ofrecidas`. Son campos **agregados**: los existentes no cambian. Hoy es el escenario
recomendado (+USD 3,167), porque también recupera deuda vencida.

## Interfaz TypeScript (para `src/frontend/src/api/live.ts`)
```ts
interface Escenario {
  politica: { cobertura: string[]; canal: string; descuento: number; efecto: number; costo_contacto: number }
  usd_recuperados: string
  costo_usd: string
  beneficio_neto_usd: string
  conviene: boolean
}

interface PanelRector {
  mes_objetivo: string
  a_como_estamos: {
    facturacion_mes_usd: string
    recaudo_a_tiempo_esperado_usd: string
    pct_recaudo_a_tiempo: number
    pct_cobrado_en_el_mes: number
    familias_por_semaforo: Record<'verde' | 'amarillo' | 'rojo', number>
    riesgo_atraso_medio_pct: number
    benchmark_ecuador: { mora_cierre_ciclo_pct: number; padres_que_no_pagan_a_tiempo_pct: number; fuente: string }
    conciliacion_automatica_pct: number | null
  }
  b_cierre_del_anio: {
    meses: {
      mes: string
      facturacion_usd: string
      recaudo_a_tiempo_usd: string
      recaudo_a_tiempo_rango90_usd: [string, string]
      no_cobrado_usd: string
      no_cobrado_rango90_usd: [string, string]
      pct_cobrado: number
    }[]
    total: { facturacion_usd: string; no_cobrado_usd: string; pct_cobrado: number }
    supuestos: string
  }
  c_riesgo_de_retiro: {
    familias: number
    estudiantes: number
    usd_en_juego: string
    top: {
      representante_codigo: string
      nivel: 'BAJO' | 'MEDIO' | 'ALTO'
      puntos: number
      senales: string[]
      hijos: number
      valor_en_juego_usd: string
      validado: boolean
    }[]
    nota: string
  }
  d_que_hago: { escenarios: Record<string, Escenario>; recomendado: string; nota: string }
  e_esta_semana: {
    contactar: {
      prioridad: number
      representante_codigo: string
      nivel: 'VERDE' | 'AMARILLO' | 'ROJO'
      accion_sugerida: string
      por_que: string
      revision_humana: boolean
    }[]
  }
  f_confianza: {
    modelo_version: string
    recall_top20: number
    auc: number
    auc_ic95: [number, number]
    calibracion_no_pago: { prob_media: number; tasa_real: number } | null
    alertas_equidad: string[]
    limites: string[]
  }
}
```

## Ejemplo real (listas recortadas a 2 elementos)
```json
{
  "mes_objetivo": "2026-02",
  "a_como_estamos": {
    "facturacion_mes_usd": "40135.75",
    "recaudo_a_tiempo_esperado_usd": "32333.18",
    "pct_recaudo_a_tiempo": 80.6,
    "pct_cobrado_en_el_mes": 91.4,
    "familias_por_semaforo": {
      "verde": 155,
      "amarillo": 28,
      "rojo": 21
    },
    "riesgo_atraso_medio_pct": 17.2,
    "benchmark_ecuador": {
      "mora_cierre_ciclo_pct": 6.1,
      "padres_que_no_pagan_a_tiempo_pct": 10.0,
      "fuente": "Mattilda 2025 / El Universo 31-jul-2025"
    },
    "conciliacion_automatica_pct": null
  },
  "b_cierre_del_anio": {
    "meses": [
      {
        "mes": "2026-02",
        "facturacion_usd": "40135.75",
        "recaudo_a_tiempo_usd": "32331.06",
        "recaudo_a_tiempo_rango90_usd": [
          "30321.50",
          "34206.50"
        ],
        "no_cobrado_usd": "3343.88",
        "no_cobrado_rango90_usd": [
          "2099.75",
          "4967.25"
        ],
        "pct_cobrado": 91.7
      },
      {
        "mes": "2026-03",
        "facturacion_usd": "40135.75",
        "recaudo_a_tiempo_usd": "32365.60",
        "recaudo_a_tiempo_rango90_usd": [
          "30969.00",
          "33993.75"
        ],
        "no_cobrado_usd": "3475.38",
        "no_cobrado_rango90_usd": [
          "2210.75",
          "4782.25"
        ],
        "pct_cobrado": 91.3
      }
    ],
    "total": {
      "facturacion_usd": "200678.75",
      "no_cobrado_usd": "17464.32",
      "pct_cobrado": 91.3
    },
    "supuestos": "60 simulaciones Monte Carlo; pensiones constantes; sin intervención de colecturía (escenario base). El riesgo de cada familia se recalcula mes a mes."
  },
  "c_riesgo_de_retiro": {
    "familias": 15,
    "estudiantes": 23,
    "usd_en_juego": "59801.25",
    "top": [
      {
        "representante_codigo": "REP-078",
        "nivel": "ALTO",
        "puntos": 6,
        "senales": [
          "3 pensiones vencidas (umbral del Memorando VGE-2022-00081-M)",
          "los dos últimos meses no pagó a tiempo",
          "probabilidad de no pago 20%"
        ],
        "hijos": 1,
        "valor_en_juego_usd": "1387.50",
        "validado": false
      },
      {
        "representante_codigo": "REP-102",
        "nivel": "ALTO",
        "puntos": 6,
        "senales": [
          "4 pensiones vencidas (umbral del Memorando VGE-2022-00081-M)",
          "los dos últimos meses no pagó a tiempo",
          "probabilidad de no pago 46%"
        ],
        "hijos": 2,
        "valor_en_juego_usd": "4856.25",
        "validado": false
      }
    ],
    "nota": "Indicador heurístico (sin datos de retiros para validar). Sirve para priorizar acompañamiento, nunca para sancionar."
  },
  "d_que_hago": {
    "escenarios": {
      "whatsapp_amarillo_rojo": {
        "politica": {
          "cobertura": [
            "AMARILLO",
            "ROJO"
          ],
          "efecto": 0.09,
          "costo_contacto": 0.0113,
          "descuento": 0.0,
          "canal": "whatsapp"
        },
        "usd_recuperados": "964.63",
        "costo_usd": "2.85",
        "beneficio_neto_usd": "961.78",
        "conviene": true
      },
      "whatsapp_todos": {
        "politica": {
          "cobertura": [
            "VERDE",
            "AMARILLO",
            "ROJO"
          ],
          "efecto": 0.09,
          "costo_contacto": 0.0113,
          "descuento": 0.0,
          "canal": "whatsapp"
        },
        "usd_recuperados": "1731.46",
        "costo_usd": "11.53",
        "beneficio_neto_usd": "1719.93",
        "conviene": true
      },
      "llamada_rojos": {
        "politica": {
          "cobertura": [
            "ROJO"
          ],
          "efecto": 0.09,
          "costo_contacto": 0.45,
          "descuento": 0.0,
          "canal": "llamada"
        },
        "usd_recuperados": "436.61",
        "costo_usd": "41.64",
        "beneficio_neto_usd": "394.97",
        "conviene": true
      },
      "descuento_3pct_amarillo_rojo": {
        "politica": {
          "cobertura": [
            "AMARILLO",
            "ROJO"
          ],
          "efecto": 0.12,
          "costo_contacto": 0.0113,
          "descuento": 0.03,
          "canal": "whatsapp"
        },
        "usd_recuperados": "1267.41",
        "costo_usd": "1262.79",
        "beneficio_neto_usd": "4.62",
        "conviene": true
      }
    },
    "recomendado": "whatsapp_todos",
    "nota": "Escenarios precalculados; el simulador interactivo está en /simular-politica."
  },
  "e_esta_semana": {
    "contactar": [
      {
        "prioridad": 1,
        "representante_codigo": "REP-097",
        "nivel": "ROJO",
        "accion_sugerida": "CONTACTO_COLECTURIA_Y_OFERTA_PLAN",
        "por_que": "Pagó después del día 10 en 3 de los últimos 5 meses; tiene 2 mes(es) con pensión vencida; el último mes no pagó a tiempo; 2 hermanos (USD 370.00/mes).",
        "revision_humana": false
      },
      {
        "prioridad": 2,
        "representante_codigo": "REP-131",
        "nivel": "ROJO",
        "accion_sugerida": "CONTACTO_COLECTURIA_Y_OFERTA_PLAN",
        "por_que": "Pagó después del día 10 en 4 de los últimos 5 meses; tiene 2 mes(es) con pensión vencida; el último mes no pagó a tiempo; 2 hermanos (USD 370.00/mes).",
        "revision_humana": false
      }
    ]
  },
  "f_confianza": {
    "modelo_version": "mora-2026-01-v2",
    "recall_top20": 0.492,
    "auc": 0.747,
    "auc_ic95": [
      0.675,
      0.813
    ],
    "calibracion_no_pago": {
      "prob_media": 0.075,
      "tasa_real": 0.074
    },
    "alertas_equidad": [
      "genero=X: sobrestima el riesgo en 103%",
      "genero=mixto: falsas alarmas 38%",
      "beca=beca_25: sobrestima el riesgo en 34%",
      "beca=beca_50: falsas alarmas 34%"
    ],
    "limites": [
      "Las decisiones sobre una familia siempre las toma una persona (LOPDP art. 20).",
      "Nunca se restringen clases, notas ni documentos por deuda (Reglamento LOEI).",
      "El riesgo de retiro es un indicador heurístico sin validar."
    ]
  }
}
```
