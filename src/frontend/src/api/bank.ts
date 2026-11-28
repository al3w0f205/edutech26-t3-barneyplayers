import { request } from './http'

/** Mismos nombres que OCR_BANK_NAMES en n8n: el cruce compara el banco texto a texto. */
export const BANKS = [
  'Banco Pichincha',
  'Produbanco',
  'Banco Guayaquil',
  'Banco del Pacifico',
  'Banco Internacional',
  'Banco Bolivariano',
  'Banco del Austro',
  'Banco de Loja',
  'Banco General Rumiñahui',
  'Banco Solidario',
  'Cooperativa JEP',
  'Banco Diners Club',
]

export interface BankMovement {
  bank: string
  reference: string
  date: string
  amount: string
  description?: string
  student_code?: string
}

export interface StatementResult {
  inserted: number
  duplicates_ignored: number
  matched_now: number
}

export const bank = {
  /** Un movimiento copiado de la banca en línea del colegio; cruza los comprobantes pendientes. */
  addMovement: (movement: BankMovement, key: string) =>
    request<StatementResult>('/statements/movement', { method: 'POST', json: movement, idempotencyKey: key }),
  /** Extractos sintéticos del día 1 y 2 (solo el colegio de la demo). */
  loadDemo: (day: 'dia1' | 'dia2') => request<StatementResult>(`/statements/demo/${day}`, { method: 'POST' }),
}
