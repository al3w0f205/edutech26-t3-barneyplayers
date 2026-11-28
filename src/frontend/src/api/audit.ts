import { ApiError, request, token } from './http'

export interface AuditFilters {
  entity: string
  entityId: string
  actor: string
  action: string
  from: string
  to: string
}

export interface AuditEvent {
  id: string
  cuando: string
  quien: string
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

export const EMPTY_AUDIT_FILTERS: AuditFilters = {
  entity: '', entityId: '', actor: '', action: '', from: '', to: '',
}

export function auditQuery(filters: AuditFilters, cursor?: string): string {
  const params = new URLSearchParams({ limit: '25' })
  const fields = {
    entity: filters.entity,
    entity_id: filters.entityId,
    actor: filters.actor,
    action: filters.action,
    desde: filters.from ? `${filters.from}T00:00:00-05:00` : '',
    hasta: filters.to ? `${filters.to}T23:59:59-05:00` : '',
  }
  for (const [name, value] of Object.entries(fields)) {
    if (value.trim()) params.set(name, value.trim())
  }
  if (cursor) params.set('cursor', cursor)
  return params.toString()
}

export const audit = {
  list: (filters: AuditFilters, cursor?: string, signal?: AbortSignal) =>
    request<AuditPage>(`/audit?${auditQuery(filters, cursor)}`, { signal }),
  async exportCsv(filters: AuditFilters): Promise<Blob> {
    const headers: Record<string, string> = {}
    const current = token.get()
    if (current) headers.Authorization = `Bearer ${current}`
    let response: Response
    try {
      response = await fetch(`/api/v1/audit/export?format=csv&${auditQuery(filters)}`, {
        credentials: 'same-origin', headers,
      })
    } catch {
      throw new ApiError('NETWORK_ERROR', 0)
    }
    if (!response.ok) throw new ApiError(`HTTP_${response.status}`, response.status)
    return response.blob()
  },
}
