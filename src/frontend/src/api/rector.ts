import { request } from './http'

/** Contrato en docs/ml/panel-rector.md. Los montos llegan como texto decimal. */
export interface Scenario {
  usd_recuperados: string
  costo_usd: string
  beneficio_neto_usd: string
  conviene: boolean
}

export interface CashMonth {
  mes: string
  facturacion_usd: string
  recaudo_a_tiempo_usd: string
  recaudo_a_tiempo_rango90_usd: [string, string]
  no_cobrado_usd: string
}

export interface RectorPanel {
  mes_objetivo: string
  a_como_estamos: {
    facturacion_mes_usd: string
    recaudo_a_tiempo_esperado_usd: string
    pct_recaudo_a_tiempo: number
    pct_cobrado_en_el_mes: number
    familias_por_semaforo: Record<string, number>
  }
  b_cierre_del_anio: { meses: CashMonth[]; supuestos: string }
  c_riesgo_de_retiro: {
    familias: number
    estudiantes: number
    usd_en_juego: string
    top: { representante_codigo: string; nivel: string; senales: string[]; valor_en_juego_usd: string }[]
    nota: string
  }
  d_que_hago: { escenarios: Record<string, Scenario>; recomendado: string }
  f_confianza: { limites: string[] }
}

export interface Policy {
  levels: string[]
  channel: 'whatsapp' | 'sms' | 'llamada'
  discount: number
  effectiveness: number
}

export interface Simulation {
  usd_recuperados: string
  costo_usd: string
  beneficio_neto_usd: string
  nota: string
}

export interface PlanSimulation {
  familias_ofrecidas: number
  familias_candidatas: number
  sin_plan_necesario: number
  aceptan_esperadas: number
  planes_por_tipo: Record<string, number>
  deuda_vencida_en_juego_usd: string
  usd_recuperados: string
  de_deuda_vencida_usd: string
  de_no_pagos_futuros_evitados_usd: string
  costo_usd: string
  beneficio_neto_usd: string
  conviene: boolean
  supuestos: { nota: string }
}

export const rector = {
  panel: async () => (await request<{ scoring: RectorPanel | null }>('/reports/rector-panel')).scoring,
  simulate: (policy: Policy) =>
    request<Simulation>(
      `/reports/policy-simulation?${new URLSearchParams({
        cobertura: policy.levels.join(','),
        canal: policy.channel,
        descuento: String(policy.discount / 100),
        efectividad: String(policy.effectiveness / 100),
      })}`,
    ),
  /** `share` y `acceptance` en porcentaje (20 = 20 %). */
  simulatePlans: (share: number, acceptance: number) =>
    request<PlanSimulation>(
      `/reports/plan-simulation?${new URLSearchParams({
        pct: String(share / 100),
        aceptacion: String(acceptance / 100),
      })}`,
    ),
}
