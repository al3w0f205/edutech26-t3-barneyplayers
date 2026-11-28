/**
 * Modo demostración: datos derivados de los CSV sintéticos (scripts/generar_datos_demo.py).
 * No concilia ni calcula: las decisiones solo cambian lo que se muestra en esta sesión.
 */
import data from '../data/demo.json'
import { ApiError } from './http'
import type { DataSource, ReviewCase, Statement } from './types'

const decided = new Map<string, string>()
const receipts = new Map<string, string>()

const open = (): ReviewCase[] => (data.cases as ReviewCase[]).filter((c) => !decided.has(c.id))

const statementList: Statement[] = [
  {
    id: 'demo-extracto-dia1',
    bank: 'Varios bancos (Extracto día 1 · 46 mov.)',
    dateFrom: '2026-01-01',
    dateTo: '2026-01-27',
    createdAt: '2026-01-27T18:00:00-05:00',
  },
  {
    id: 'demo-extracto-dia2',
    bank: 'Varios bancos (Extracto día 2 · 4 mov.)',
    dateFrom: '2026-01-24',
    dateTo: '2026-01-28',
    createdAt: '2026-01-28T10:30:00-05:00',
  },
]

export const demo: DataSource = {
  async dashboard() {
    return {
      month: data.month,
      metrics: [
        {
          label: 'Esperan decisión',
          value: String(open().length),
          note: 'Casos en la cola de revisión',
          highlight: true,
        },
        { label: 'Movimientos del banco', value: String(data.movementCount), note: 'En los dos extractos' },
        { label: 'Pensiones vencidas', value: String(data.overdueCount), note: 'Del mes' },
        { label: 'Saldo vencido del mes', value: data.overdue },
      ],
      familiesTitle: 'Familias con pensiones vencidas',
      families: data.families.map((f) => ({
        familyCode: f.familyCode,
        detail: `${f.overdueCount} pensiones vencidas, ${f.students.join(' y ')}`,
        amount: f.overdue,
      })),
      statements: statementList,
    }
  },

  async reviewQueue() {
    return open()
  },

  async reviewDetail(id) {
    const found = open().find((c) => c.id === id)
    if (!found) throw new ApiError('INVALID_STATE_TRANSITION', 409)
    return found
  },

  async resolve(id, resolution) {
    const state = { APPROVE: 'MATCHED', REJECT: 'REJECTED', REQUEST_RESUBMIT: 'RECEIVED' }[resolution.action]
    decided.set(id, state)
    return state
  },

  async statements() {
    return statementList
  },

  async uploadStatement() {
    // Sin servidor no se procesa el archivo: no se muestran cifras que no existen.
    throw new ApiError('DEMO_NO_UPLOAD', 0)
  },

  async uploadReceipt(_familyId, _codes, _file, key) {
    receipts.set(key, 'RECEIVED')
    return { id: key, state: 'RECEIVED' }
  },

  async receipt(id) {
    return { id, state: receipts.get(id) ?? 'RECEIVED' }
  },

  async report() {
    return {
      month: data.month,
      metrics: [
        { label: 'Cobrado en el mes', value: data.collected },
        { label: 'Facturado en el mes', value: data.billed },
        { label: 'Saldo vencido del mes', value: data.overdue },
        { label: 'Pensiones vencidas', value: String(data.overdueCount) },
      ],
      series: {
        title: 'Cobrado por mes',
        collectedLabel: 'Cobrado',
        note: 'A tiempo: pagado hasta el día 10.',
        rows: data.months,
      },
    }
  },
}
