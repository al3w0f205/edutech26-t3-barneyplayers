import { describe, expect, it } from 'vitest'
import { money, monthName } from './format'
import { errorLabel, reasonLabel } from './labels'
import { uuid } from './id'

describe('money', () => {
  it('agrupa miles sin perder centavos', () => {
    expect(money('40135.75')).toBe('$40,135.75')
    expect(money('100')).toBe('$100.00')
    expect(money('166.5')).toBe('$166.50')
    expect(money('12345678901234567.89')).toBe('$12,345,678,901,234,567.89')
  })
  it('no inventa valores ausentes', () => {
    expect(money(undefined)).toBe('Sin dato')
    expect(money('abc')).toBe('abc')
  })
})

describe('textos', () => {
  it('nombra meses y códigos', () => {
    expect(monthName('2026-01')).toBe('enero 2026')
    expect(reasonLabel('DUPLICATE_RECEIPT')).toBe('Posible duplicado')
    expect(reasonLabel('NUEVO')).toBe('NUEVO')
    expect(errorLabel('NUEVO')).toContain('NUEVO')
  })
  it('genera UUID v4', () => {
    expect(uuid()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
  })
})
