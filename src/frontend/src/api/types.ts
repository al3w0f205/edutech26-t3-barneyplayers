/** Modelo de pantalla. Cada fuente (backend o demostración) lo llena con lo que realmente tiene. */

export type Role = 'ADMIN' | 'COLECTURIA' | 'DIRECCION' | 'GUARDIAN'

export interface Session {
  mode: 'live' | 'demo'
  role: Role
  familyId: string | null
}

export interface Movement {
  id: string
  bank: string
  reference: string
  date: string
  amount: string
  sender?: string | null
}

export interface Charge {
  id: string
  studentCode: string
  period: string
  balance: string
}

export interface HistoryEvent {
  action: string
  oldState?: string | null
  newState: string | null
  at: string
}

/** Prioridad de la cola calculada por el backend (puntaje del detector y antigüedad). */
export type Priority = 'HIGH' | 'ELEVATED' | 'STANDARD'

export interface Detector {
  score?: number
  /** El scoring envía objetos con código y texto; versiones anteriores, solo códigos. */
  reasons?: (string | { code: string; texto?: string })[]
  error?: string
}

/** Pago confirmado: GET /receipts/{id}/confirmation. Montos como texto decimal. */
export interface Confirmation {
  paymentDate: string
  paid: string
  balance: string
  overdueBalance: string
  allocations: { concept: string; period: string; amount: string }[]
}

export interface ReviewCase {
  id: string
  /** Solo con backend: permite consultar la ficha de la familia (pronto pago). */
  familyId?: string
  familyCode: string | null
  studentCodes: string[]
  state: string
  reasons: string[]
  extraction: Partial<Omit<Movement, 'id'>>
  candidates: Movement[]
  charges: Charge[]
  history: HistoryEvent[]
  priority?: Priority
  reviewSince?: string
  detector?: Detector | null
  /** Confianza de la lectura automática (0 a 1, como texto) y modelo que la hizo. */
  ocr?: { confidence?: string; model?: string }
}

export interface Metric {
  label: string
  value: string
  note?: string
  highlight?: boolean
}

export interface FamilyRow {
  familyCode: string
  detail: string
  amount?: string
  level?: string
}

export interface Statement {
  id: string
  bank: string
  dateFrom: string | null
  dateTo: string | null
  createdAt: string | null
}

export interface Dashboard {
  month: string
  metrics: Metric[]
  familiesTitle: string
  families: FamilyRow[]
  statements: Statement[]
}

export interface MonthRow {
  month: string
  billed: string
  /** Cobrado (histórico) o recaudo esperado (proyección). */
  collected: string
  onTime?: string
}

export interface Report {
  month: string
  metrics: Metric[]
  series?: { title: string; collectedLabel: string; note: string; rows: MonthRow[] }
  aging?: { label: string; amount: string }[]
}

export interface ImportResult {
  inserted: number
  duplicates: number
  invalid: number
}

export type Resolution =
  | {
      action: 'APPROVE'
      movementId: string
      allocations: Record<string, string>
      /** Cargos a los que colecturía aplica el descuento por pronto pago (el backend lo recalcula). */
      applyEarlyPaymentChargeIds?: string[]
    }
  | { action: 'REJECT'; reason: string }
  | { action: 'REQUEST_RESUBMIT' }

export interface ReceiptStatus {
  id: string
  state: string
}

export interface DataSource {
  dashboard(): Promise<Dashboard>
  reviewQueue(): Promise<ReviewCase[]>
  reviewDetail(id: string): Promise<ReviewCase>
  resolve(id: string, resolution: Resolution, key: string): Promise<string>
  statements(): Promise<Statement[]>
  uploadStatement(file: File, key: string): Promise<ImportResult>
  uploadReceipt(familyId: string, studentCodes: string, file: File, key: string): Promise<ReceiptStatus>
  receipt(id: string): Promise<ReceiptStatus>
  /** Solo con backend: el modo demostración no concilia pagos. */
  confirmation?(id: string): Promise<Confirmation>
  report(): Promise<Report>
}
