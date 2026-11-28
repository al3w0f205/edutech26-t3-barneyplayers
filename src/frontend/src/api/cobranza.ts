import { request } from './http'

/** Cobranza preventiva, planes por tendencia, servicios y chat (solo con sesión real). */

export interface FamilyRef {
  id: string
  code: string
}

export interface OpenCharge {
  id: string
  period: string
  concept: string
  due_date: string
  balance_usd: string
  overdue: boolean
  /** Descuento por pronto pago calculado por el backend. Montos y porcentaje como texto decimal. */
  early_payment?: EarlyPayment
}

export type EarlyPaymentReason =
  | 'ELIGIBLE'
  | 'DISABLED'
  | 'CONCEPT_EXCLUDED'
  | 'PARTIAL_CHARGE_NOT_ELIGIBLE'
  | 'HAS_OVERDUE_DEBT'
  | 'PAST_CUTOFF'
  | 'NOT_NEXT_CHARGE'
  | 'DISCOUNT_TOO_SMALL'

export interface EarlyPayment {
  eligible: boolean
  reason_code: EarlyPaymentReason | string
  discount_pct: string
  discount_usd: string
  net_usd: string
  /** "YYYY-MM-DD": último día para pagar con descuento. */
  cutoff_date: string
}

export interface RiskInfo {
  score: number
  traffic_light: 'VERDE' | 'AMARILLO' | 'ROJO'
  model_version: string
  reasons: { code?: string; texto?: string; source?: string }[]
  calculated_at: string
}

export interface Overview {
  family_id: string
  family_code: string
  as_of: string
  students: { id: string; code: string }[]
  balance_usd: string
  overdue_usd: string
  open_charges: OpenCharge[]
  risk: RiskInfo | null
  plans: { id: string; state: string; source: string; total: string }[]
  service_blocks: { service: string; state: string }[]
  contacts: { kind: string; period: string; created_at: string }[]
}

export interface PlanProposal {
  family_id: string
  family_code: string
  overdue_usd: string
  source: 'ML' | 'MANUAL' | 'NONE'
  installments: { due_date: string; amount_usd: string }[]
  rationale: Record<string, string>
}

export interface PlanView {
  id: string
  family_id: string
  family_code?: string | null
  state: string
  source: string
  total: string
  paid: string
  pending: string
  accepted_at: string | null
  rationale: Record<string, string>
  created_at: string
  installments: { due_date: string; amount: string; state: string }[]
}

export interface RecommendedAction {
  nivel: string
  score?: number
  factores?: { code: string; texto: string }[]
  fecha_contacto?: string | null
  borrador_mensaje?: string | null
  en_grupo_control?: boolean
  meta_para_bajar?: unknown
  mejor_accion?: { accion?: string; canal?: string; justificacion?: string; [key: string]: unknown }
  riesgo_retiro?: { nivel?: string; senales?: string[] }
}

export interface CollectionsResult {
  as_of: string
  window_days: number
  risk: { recomputed: number; with_ml: number }
  reminders_sent: number
  reminders: { family_code: string; period: string; level: string }[]
  reminders_skipped: Record<string, number>
  plans_suggested: number
  plans: { family_code: string; plan_id: string; state: string }[]
  services_unblocked: number
  dry_run: boolean
}

export interface Contact {
  id: string
  family_code: string | null
  kind: string
  channel: string
  period: string
  message: string
  created_at: string
}

export interface ChatReply {
  answer: string
  model: string
}

export async function findFamily(code: string): Promise<FamilyRef | undefined> {
  const wanted = code.trim().toUpperCase()
  const rows = await request<{ id: string; code: string }[]>(
    `/families?search=${encodeURIComponent(wanted)}&limit=20`,
  )
  return rows.find((row) => row.code === wanted) ?? rows[0]
}

export const cobranza = {
  overview: (familyId: string) => request<Overview>(`/families/${familyId}/overview`),
  recommendedAction: (familyId: string) =>
    request<RecommendedAction>(`/families/${familyId}/recommended-action`),
  recommendedPlan: (familyId: string) =>
    request<PlanProposal>(`/families/${familyId}/payment-plans/recommended`),
  suggestPlan: (familyId: string, key: string) =>
    request<{ created: boolean; reason?: string } & Partial<PlanView>>(
      `/families/${familyId}/payment-plans/suggest`,
      { method: 'POST', idempotencyKey: key },
    ),
  plans: (state: string) => request<PlanView[]>(`/payment-plans?state=${encodeURIComponent(state)}`),
  decide: (planId: string, approve: boolean, key: string) =>
    request<{ id: string; state: string }>(`/payment-plans/${planId}/${approve ? 'approve' : 'reject'}`, {
      method: 'POST',
      idempotencyKey: key,
    }),
  block: (familyId: string, service: string, reason: string) =>
    request<{ id: string; state: string }>(`/families/${familyId}/service-blocks`, {
      method: 'POST',
      json: { service, reason },
    }),
  run: (windowDays: number | null, dryRun: boolean) =>
    request<CollectionsResult>('/collections/run', {
      method: 'POST',
      json: { window_days: windowDays, dry_run: dryRun },
    }),
  contacts: (familyId?: string) =>
    request<Contact[]>(`/collections/contacts${familyId ? `?family_id=${familyId}` : ''}`),
  chat: (message: string, familyId?: string) =>
    request<ChatReply>('/chat', { method: 'POST', json: { message, family_id: familyId ?? null } }),
  guardianLink: (code: string) =>
    request<{ token: string }>('/auth/guardian-link', { method: 'POST', json: { guardian_code: code } }),
}
