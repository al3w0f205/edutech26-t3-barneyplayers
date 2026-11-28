import { monthName } from '../lib/format'
import { RECEIPT_STATES } from '../lib/labels'
import { request, token } from './http'
import type { Confirmation, DataSource, Detector, Metric, Movement, Priority, ReviewCase, Statement } from './types'

interface ReceiptDto {
  id: string
  family_id: string
  state: string
  student_codes: string[]
}

interface DetailDto {
  receipt: ReceiptDto
  extraction: Partial<Record<'bank' | 'reference' | 'date' | 'amount' | 'sender' | 'confidence' | 'model', string | null>>
  detector?: Detector | null
  reasons: string[]
  candidate_movements: Movement[]
}

interface WorklistDto extends ReceiptDto {
  priority: Priority
  review_since: string
  detector_score: number | null
}

interface ConfirmationDto {
  payment_date: string
  paid_usd: string
  balance_usd: string
  overdue_balance_usd: string
  allocations: { concept: string; period: string; amount_usd: string }[]
}

interface SummaryDto {
  month: string
  revenue_usd: string
  overdue_usd: string
  families_current_pct: string
  receipt_states: Record<string, number>
  auto_matched_pct: string
}

interface StatementDto {
  id: string
  bank: string
  date_from: string | null
  date_to: string | null
  created_at: string
}

interface ChargeDto {
  id: string
  student_id: string
  period: string
  balance: string
}

interface RectorDto {
  scoring: {
    mes_objetivo?: string
    a_como_estamos?: {
      pct_cobrado_en_el_mes: number
      familias_por_semaforo: Record<string, number>
    }
    b_cierre_del_anio?: {
      supuestos?: string
      meses: { mes: string; facturacion_usd: string; recaudo_a_tiempo_usd: string }[]
    }
  } | null
}

const RISK_LEVELS: Record<string, string> = { ROJO: 'alto', AMARILLO: 'medio', VERDE: 'bajo' }

const idName = (list: { id: string; code: string }[]) => new Map(list.map((i) => [i.id, i.code]))

/** Un fallo secundario (por ejemplo, por rol) no debe tumbar toda la pantalla. */
async function optional<T>(promise: Promise<T>): Promise<T | undefined> {
  try {
    return await promise
  } catch {
    return undefined
  }
}

type FamilyDto = { id: string; code: string }

/** El listado devuelve 100 como máximo: se pide por prefijo para cubrir todo el colegio. */
let familyCache: { token: string | null; list: Promise<FamilyDto[]> } | undefined
function families(): Promise<FamilyDto[]> {
  if (familyCache?.token !== token.get()) {
    const list = Promise.all(
      ['REP-0', 'REP-1', 'REP-2'].map((prefix) => request<FamilyDto[]>(`/families?search=${prefix}&limit=100`)),
    ).then((pages) => pages.flat())
    list.catch(() => (familyCache = undefined))
    familyCache = { token: token.get(), list }
  }
  return familyCache.list
}

async function detail(id: string, familyCodes: Map<string, string>): Promise<ReviewCase> {
  const data = await request<DetailDto>(`/review-queue/${id}`)
  const familyId = data.receipt.family_id
  const [students, charges, history] = await Promise.all([
    optional(request<{ id: string; code: string }[]>(`/families/${familyId}/students`)),
    optional(request<ChargeDto[]>(`/families/${familyId}/charges`)),
    optional(request<{ action: string; old_state: string | null; new_state: string | null; at: string }[]>(`/receipts/${id}/history`)),
  ])
  const studentCodes = idName(students ?? [])
  return {
    id,
    familyId,
    familyCode: familyCodes.get(familyId) ?? null,
    studentCodes: data.receipt.student_codes,
    state: data.receipt.state,
    reasons: data.reasons,
    extraction: {
      bank: data.extraction.bank ?? undefined,
      reference: data.extraction.reference ?? undefined,
      date: data.extraction.date ?? undefined,
      amount: data.extraction.amount ?? undefined,
      sender: data.extraction.sender ?? undefined,
    },
    candidates: data.candidate_movements,
    charges: (charges ?? []).map((c) => ({
      id: c.id,
      studentCode: studentCodes.get(c.student_id) ?? 'Estudiante',
      period: c.period,
      balance: c.balance,
    })),
    history: (history ?? []).map((e) => ({ action: e.action, oldState: e.old_state, newState: e.new_state, at: e.at })),
    detector: data.detector ?? null,
    ocr: { confidence: data.extraction.confidence ?? undefined, model: data.extraction.model ?? undefined },
  }
}

/** La cola priorizada solo la ven colecturía y administración; si no responde se usa la cola simple. */
async function queueOrder(): Promise<WorklistDto[] | undefined> {
  return optional(request<WorklistDto[]>('/review-queue/worklist?limit=50'))
}

const statements = async (): Promise<Statement[]> =>
  (await request<StatementDto[]>('/statements')).map((s) => ({
    id: s.id,
    bank: s.bank,
    dateFrom: s.date_from,
    dateTo: s.date_to,
    createdAt: s.created_at,
  }))

function summaryMetrics(summary: SummaryDto): Metric[] {
  const states = Object.entries(summary.receipt_states)
  const total = states.reduce((sum, [, count]) => sum + count, 0)
  return [
    {
      label: 'Esperan decisión',
      value: String(summary.receipt_states.NEEDS_REVIEW ?? 0),
      note: 'Casos en la cola de revisión',
      highlight: true,
    },
    {
      label: RECEIPT_STATES.MATCHED!.label + 's',
      value: String(summary.receipt_states.MATCHED ?? 0),
      note: `De ${total} comprobantes`,
    },
    {
      label: 'Pendientes de extracto',
      value: String(summary.receipt_states.PENDING_STATEMENT ?? 0),
      note: 'Esperan el movimiento del banco',
    },
    { label: 'Saldo vencido', value: summary.overdue_usd, note: 'Todo el colegio, a la fecha de hoy' },
  ]
}

export const live: DataSource = {
  async dashboard() {
    const [summary, risk, list, familyList] = await Promise.all([
      request<SummaryDto>('/reports/summary'),
      optional(request<{ family_id: string; score: number; traffic_light: string }[]>('/risk/top?limit=4')),
      optional(statements()),
      optional(families()),
    ])
    const codes = idName(familyList ?? [])
    return {
      month: summary.month,
      metrics: summaryMetrics(summary),
      familiesTitle: 'Familias para contacto preventivo',
      families: (risk ?? []).map((r) => ({
        familyCode: codes.get(r.family_id) ?? r.family_id.slice(0, 8),
        detail: `Puntaje ${r.score} de 100`,
        level: RISK_LEVELS[r.traffic_light.toUpperCase()] ?? r.traffic_light.toLowerCase(),
      })),
      statements: list ?? [],
    }
  },

  async reviewQueue() {
    const [ordered, familyList] = await Promise.all([queueOrder(), optional(families())])
    const codes = idName(familyList ?? [])
    const list = ordered ?? (await request<ReceiptDto[]>('/review-queue?limit=50'))
    // La lista no trae monto ni datos del comprobante: se pide el detalle de cada caso.
    return Promise.all(
      list.map(async (receipt) => {
        const item = await detail(receipt.id, codes)
        const extra = ordered?.find((o) => o.id === receipt.id)
        return extra ? { ...item, priority: extra.priority, reviewSince: extra.review_since } : item
      }),
    )
  },

  async reviewDetail(id) {
    return detail(id, idName((await optional(families())) ?? []))
  },

  async resolve(id, resolution, key) {
    const body =
      resolution.action === 'APPROVE'
        ? {
            action: 'APPROVE',
            movement_id: resolution.movementId,
            allocations: resolution.allocations,
            ...(resolution.applyEarlyPaymentChargeIds?.length
              ? { apply_early_payment_charge_ids: resolution.applyEarlyPaymentChargeIds }
              : {}),
          }
        : resolution
    const result = await request<{ state: string }>(`/review-queue/${id}/resolve`, {
      method: 'POST',
      json: body,
      idempotencyKey: key,
    })
    return result.state
  },

  statements,

  async uploadStatement(file, key) {
    const form = new FormData()
    form.set('file', file)
    const result = await request<{ inserted: number; duplicates_ignored: number; invalid_rows: unknown }>(
      '/statements',
      { method: 'POST', form, idempotencyKey: key },
    )
    const invalid = result.invalid_rows
    return {
      inserted: result.inserted,
      duplicates: result.duplicates_ignored,
      invalid: Array.isArray(invalid) ? invalid.length : Number(invalid ?? 0),
    }
  },

  uploadReceipt(familyId, studentCodes, file, key) {
    const form = new FormData()
    form.set('file', file)
    form.set('family_id', familyId)
    form.set('student_codes', studentCodes)
    return request('/receipts', { method: 'POST', form, idempotencyKey: key })
  },

  receipt: (id) => request(`/receipts/${id}`),

  async confirmation(id): Promise<Confirmation> {
    const data = await request<ConfirmationDto>(`/receipts/${id}/confirmation`)
    return {
      paymentDate: data.payment_date,
      paid: data.paid_usd,
      balance: data.balance_usd,
      overdueBalance: data.overdue_balance_usd,
      allocations: data.allocations.map((a) => ({ concept: a.concept, period: a.period, amount: a.amount_usd })),
    }
  },


  async report() {
    const [summary, aging, rector] = await Promise.all([
      request<SummaryDto>('/reports/summary'),
      optional(request<Record<string, string>>('/reports/delinquency-aging')),
      optional(request<RectorDto>('/reports/rector-panel')),
    ])
    const projection = rector?.scoring?.b_cierre_del_anio
    const now = rector?.scoring?.a_como_estamos
    const target = rector?.scoring?.mes_objetivo
    const metrics: Metric[] = [
      { label: 'Saldo vencido', value: summary.overdue_usd, note: 'A la fecha de hoy' },
      { label: 'Conciliación automática', value: `${summary.auto_matched_pct} %`, note: 'Comprobantes recibidos' },
    ]
    if (now && target) {
      metrics.push({ label: 'Cobro esperado en el mes', value: `${now.pct_cobrado_en_el_mes} %`, note: monthName(target) })
    }
    // Sin pagos en el mes actual no se muestra un recaudo en cero como si fuera un resultado.
    if (Number(summary.revenue_usd) > 0) metrics.unshift({ label: 'Recaudado en el mes', value: summary.revenue_usd })
    return {
      month: summary.month,
      metrics,
      series: projection && {
        title: 'Proyección del resto del año',
        collectedLabel: 'Recaudo a tiempo esperado',
        note: projection.supuestos ?? 'Estimación del servicio de scoring.',
        rows: projection.meses.map((m) => ({
          month: m.mes,
          billed: m.facturacion_usd,
          collected: m.recaudo_a_tiempo_usd,
        })),
      },
      aging: aging && [
        { label: '1 a 30 días', amount: aging['0_30'] ?? '0.00' },
        { label: '31 a 60 días', amount: aging['31_60'] ?? '0.00' },
        { label: '61 a 90 días', amount: aging['61_90'] ?? '0.00' },
        { label: 'Más de 90 días', amount: aging.over_90 ?? '0.00' },
      ],
    }
  },
}
