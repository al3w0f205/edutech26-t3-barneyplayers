import { request } from './http'

/** Política de descuento por pronto pago del colegio. El porcentaje llega como texto decimal. */
export interface EarlyPaymentSettings {
  enabled: boolean
  discount_pct: string
  days_before_due: number
  concepts: string[]
  require_no_overdue: boolean
  auto_reconcile: boolean
}

export const settings = {
  earlyPayment: () => request<EarlyPaymentSettings>('/settings/early-payment'),
  /** Solo Dirección y Administración. Cada envío lleva su propia Idempotency-Key. */
  saveEarlyPayment: (value: EarlyPaymentSettings, key: string) =>
    request<EarlyPaymentSettings>('/settings/early-payment', { method: 'PUT', json: value, idempotencyKey: key }),
}
