import { request } from './http'

export interface FamilyMatch {
  id: string
  code: string
  guardian: string
  students: { code: string; name: string }[]
}

export interface ReceiptAnalysis {
  receipt: { id: string; family_id: string; state: string; student_codes: string[] }
  extraction: { bank?: string; reference?: string; date?: string; amount?: string; sender?: string }
  confidence: string | null
  fraud_score: number | null
  fraud_reasons: { code?: string; texto?: string }[]
  reasons: string[]
}

export const carga = {
  findFamilies: (query: string) =>
    request<FamilyMatch[]>(`/families/lookup?${new URLSearchParams({ q: query.trim() })}`),
  upload(familyId: string, studentCodes: string[], file: File, key: string) {
    const form = new FormData()
    form.set('file', file)
    form.set('family_id', familyId)
    form.set('student_codes', studentCodes.join(','))
    return request<{ id: string; state: string }>('/receipts', { method: 'POST', form, idempotencyKey: key })
  },
  analysis: (id: string) => request<ReceiptAnalysis>(`/receipts/${id}/analysis`),
  /** Relee con la IA un comprobante que quedó sin datos porque el OCR falló. */
  retryOcr: (id: string) => request<{ id: string; state: string }>(`/receipts/${id}/retry-ocr`, { method: 'POST' }),
}
