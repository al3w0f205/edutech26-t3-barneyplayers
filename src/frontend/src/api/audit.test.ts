import { describe, expect, it } from 'vitest'
import { auditPageCsv, auditQuery, EMPTY_AUDIT_FILTERS } from './audit'

describe('bitácora del colegio', () => {
  it('envía filtros y página sin incluir campos vacíos', () => {
    const params = new URLSearchParams(auditQuery({
      ...EMPTY_AUDIT_FILTERS, entity: 'receipt', actor: ' sistema ', from: '2026-01-01',
    }, 2))
    expect(Object.fromEntries(params)).toEqual({
      page: '2', page_size: '25', entity: 'receipt', actor: 'sistema', from: '2026-01-01',
    })
  })

  it('escapa fórmulas y comillas al exportar la página', () => {
    const csv = auditPageCsv([{
      id: '1', created_at: '2026-01-28T16:05:00Z', entity: 'receipt', entity_id: 'abc',
      action: 'state_changed', old_state: null, new_state: 'MATCHED', actor: '=HYPERLINK("bad")',
    }])
    expect(csv).toContain('"\'=HYPERLINK(""bad"")"')
    expect(csv).toContain('"MATCHED"')
  })
})
