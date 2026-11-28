import { request } from './http'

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
  created_at: string
  entity: string
  entity_id: string
  action: string
  old_state: string | null
  new_state: string | null
  actor: string | null
}

export interface AuditPage {
  items: AuditEvent[]
  total: number
  page: number
  page_size: number
}

export const EMPTY_AUDIT_FILTERS: AuditFilters = {
  entity: '', entityId: '', actor: '', action: '', from: '', to: '',
}

/** Contrato solicitado al backend en docs/frontend/pedidos-al-equipo.md. */
export function auditQuery(filters: AuditFilters, page: number): string {
  const params = new URLSearchParams({ page: String(page), page_size: '25' })
  const fields = {
    entity: filters.entity,
    entity_id: filters.entityId,
    actor: filters.actor,
    action: filters.action,
    from: filters.from,
    to: filters.to,
  }
  for (const [name, value] of Object.entries(fields)) {
    if (value.trim()) params.set(name, value.trim())
  }
  return params.toString()
}

export const audit = {
  list: (filters: AuditFilters, page: number, signal?: AbortSignal) =>
    request<AuditPage>(`/audit?${auditQuery(filters, page)}`, { signal }),
}

function csvCell(value: string): string {
  const safe = /^[=+\-@]/.test(value) ? `'${value}` : value
  return `"${safe.replaceAll('"', '""')}"`
}

/** Exporta únicamente los registros visibles, sin consultar páginas no cargadas. */
export function auditPageCsv(items: AuditEvent[]): string {
  const columns = ['Fecha y hora', 'Entidad', 'ID', 'Acción', 'Estado anterior', 'Estado nuevo', 'Actor']
  const rows = items.map((event) => [
    event.created_at, event.entity, event.entity_id, event.action,
    event.old_state ?? '', event.new_state ?? '', event.actor ?? '',
  ])
  return '\uFEFF' + [columns, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n')
}
