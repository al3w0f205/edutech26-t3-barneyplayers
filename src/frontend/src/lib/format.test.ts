import { describe, expect, it } from 'vitest'
import { dateShort, money, monthName, sameAmount } from './format'
import { errorLabel, eventLabel, reasonLabel } from './labels'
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

describe('pronto pago', () => {
  it('formatea la fecha límite como dd/mm/aaaa', () => {
    expect(dateShort('2026-02-05')).toBe('05/02/2026')
  })
  it('compara montos en texto sin convertirlos a número', () => {
    expect(sameAmount('85.5', '85.50')).toBe(true)
    expect(sameAmount('85.50', '90.00')).toBe(false)
    expect(sameAmount(undefined, '1.00')).toBe(false)
  })
  it('nombra los eventos y razones nuevos en español', () => {
    expect(eventLabel('early_payment_applied')).toBe('Descuento por pronto pago aplicado')
    expect(eventLabel('early_payment_updated')).toBe('Política de pronto pago actualizada')
    expect(reasonLabel('EARLY_PAYMENT_CANDIDATE')).not.toBe('EARLY_PAYMENT_CANDIDATE')
    expect(errorLabel('EARLY_PAYMENT_NOT_ELIGIBLE')).toContain('pronto pago')
  })
})
