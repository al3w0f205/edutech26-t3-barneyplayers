import { describe, expect, it } from 'vitest'
import { auditQuery, EMPTY_AUDIT_FILTERS } from './audit'

describe('bitácora del colegio', () => {
  it('envía filtros, fechas del colegio y cursor sin campos vacíos', () => {
    const params = new URLSearchParams(auditQuery({
      ...EMPTY_AUDIT_FILTERS, entity: 'receipt', actor: ' sistema ',
      from: '2026-01-01', to: '2026-01-28',
    }, 'cursor|1'))
    expect(Object.fromEntries(params)).toEqual({
      limit: '25', entity: 'receipt', actor: 'sistema',
      desde: '2026-01-01T00:00:00-05:00',
      hasta: '2026-01-28T23:59:59-05:00', cursor: 'cursor|1',
    })
  })
})
