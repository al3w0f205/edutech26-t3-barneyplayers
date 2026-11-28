import { ApiError, request, token } from './http'

/** Contrato del backend: src/backend/app/api/v1/audit.py y docs/backend/bank-audit-and-collections.md. */
export interface AuditFilters {
  entity: string
  actor: string
  action: string
  from: string
  to: string
}

export interface AuditEvent {
  id: string
  /** Fecha y hora con zona de Guayaquil. */
  at: string
  /** Rol, "Sistema" o "Usuario". */
  actor: string
  entity: string
  entity_id: string
  action: string
  old_state: string | null
  new_state: string | null
  summary: string
}

export interface AuditPage {
  items: AuditEvent[]
  next_cursor: string | null
}

export const EMPTY_AUDIT_FILTERS: AuditFilters = { entity: '', actor: '', action: '', from: '', to: '' }

export const PAGE_SIZE = 50

export const ENTITIES: Record<string, string> = {
  receipt: 'Comprobante',
  payment: 'Pago',
  payment_plan: 'Plan de pago',
  risk_assessment: 'Evaluación de riesgo',
  bank_statement: 'Extracto',
  promise: 'Promesa de pago',
  service_block: 'Servicio',
  outbox_event: 'Aviso',
  family: 'Familia',
}

export const ACTIONS: Record<string, string> = {
  received: 'Recibido',
  state_changed: 'Cambio de estado',
  detector_evaluated: 'Revisado por el detector',
  imported: 'Importado',
  created: 'Creado',
  blocked: 'Servicio suspendido',
  unblocked: 'Servicio reactivado',
  retried: 'Reintento de aviso',
}

export const ACTORS: Record<string, string> = {
  system: 'Sistema',
  ADMIN: 'Administración',
  COLECTURIA: 'Colecturía',
  DIRECCION: 'Dirección',
}

/** Nombre visible del actor que devuelve el backend. */
export function actorLabel(actor: string): string {
  return ACTORS[actor] ?? actor
}

/** Solo envía los filtros con valor; el backend usa `desde` y `hasta` en hora de Guayaquil. */
export function auditQuery(filters: AuditFilters, cursor?: string | null): string {
  const params = new URLSearchParams({ limit: String(PAGE_SIZE) })
  const fields = {
    entity: filters.entity,
    actor: filters.actor,
    action: filters.action,
    desde: filters.from,
    hasta: filters.to,
  }
  for (const [name, value] of Object.entries(fields)) {
    if (value.trim()) params.set(name, value.trim())
  }
  if (cursor) params.set('cursor', cursor)
  return params.toString()
}

function exportQuery(filters: AuditFilters, format: 'csv' | 'xlsx'): string {
  const params = new URLSearchParams(auditQuery(filters))
  params.delete('limit')
  params.set('formato', format)
  return params.toString()
}

export const audit = {
  list: (filters: AuditFilters, cursor: string | null, signal?: AbortSignal) =>
    request<AuditPage>(`/audit?${auditQuery(filters, cursor)}`, { signal }),

  timeline: (entity: string, id: string, signal?: AbortSignal) =>
    request<AuditPage>(`/audit/${encodeURIComponent(entity)}/${encodeURIComponent(id)}`, { signal }),

  /** Descarga desde el backend (hasta 5000 filas, con fórmulas escapadas) y la guarda como archivo. */
  async download(filters: AuditFilters, format: 'csv' | 'xlsx'): Promise<void> {
    const headers: Record<string, string> = {}
    const current = token.get()
    if (current) headers.Authorization = `Bearer ${current}`
    let response: Response
    try {
      response = await fetch(`/api/v1/audit/export?${exportQuery(filters, format)}`, {
        credentials: 'same-origin',
        headers,
      })
    } catch {
      throw new ApiError('NETWORK_ERROR', 0)
    }
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as { code?: string } | null
      throw new ApiError(body?.code ?? `HTTP_${response.status}`, response.status)
    }
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = `bitacora.${format}`
    link.click()
    URL.revokeObjectURL(url)
  },
}
