import { describe, expect, it } from 'vitest'
import { actorLabel, auditQuery, EMPTY_AUDIT_FILTERS } from './audit'

describe('bitácora del colegio', () => {
  it('usa los nombres del backend y omite filtros vacíos', () => {
    const params = new URLSearchParams(
      auditQuery({ ...EMPTY_AUDIT_FILTERS, entity: 'receipt', actor: ' system ', from: '2026-01-01' }),
    )
    expect(Object.fromEntries(params)).toEqual({ limit: '50', entity: 'receipt', actor: 'system', desde: '2026-01-01' })
  })

  it('continúa con el cursor que devolvió el backend', () => {
    const params = new URLSearchParams(auditQuery({ ...EMPTY_AUDIT_FILTERS, to: '2026-01-31' }, 'abc=='))
    expect(params.get('hasta')).toBe('2026-01-31')
    expect(params.get('cursor')).toBe('abc==')
  })

  it('traduce el actor sin perder valores desconocidos', () => {
    expect(actorLabel('COLECTURIA')).toBe('Colecturía')
    expect(actorLabel('Sistema')).toBe('Sistema')
    expect(actorLabel('Usuario')).toBe('Usuario')
  })
})
