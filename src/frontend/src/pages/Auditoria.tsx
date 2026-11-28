import { useEffect, useState, type FormEvent } from 'react'
import { audit, auditPageCsv, EMPTY_AUDIT_FILTERS, type AuditFilters, type AuditPage } from '../api/audit'
import { ApiError } from '../api/http'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading } from '../components/ui'
import { dateTime } from '../lib/format'
import { eventLabel } from '../lib/labels'
import { useSession } from '../session'
import './Auditoria.css'

function downloadPage(data: AuditPage) {
  const blob = new Blob([auditPageCsv(data.items)], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `bitacora-pagina-${data.page}.csv`
  link.click()
  URL.revokeObjectURL(url)
}

export function Auditoria() {
  const { session } = useSession()
  const allowed = session?.role === 'DIRECCION' || session?.role === 'ADMIN'
  const [draft, setDraft] = useState<AuditFilters>(EMPTY_AUDIT_FILTERS)
  const [filters, setFilters] = useState<AuditFilters>(EMPTY_AUDIT_FILTERS)
  const [page, setPage] = useState(1)
  const [version, setVersion] = useState(0)
  const [data, setData] = useState<AuditPage>()
  const [error, setError] = useState<unknown>()
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!allowed || session?.mode === 'demo') return
    const controller = new AbortController()
    setLoading(true)
    setError(undefined)
    audit.list(filters, page, controller.signal).then(
      (result) => { if (!controller.signal.aborted) setData(result) },
      (reason: unknown) => { if (!controller.signal.aborted) { setData(undefined); setError(reason) } },
    ).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [allowed, session?.mode, filters, page, version])

  function apply(event: FormEvent) {
    event.preventDefault()
    setPage(1)
    setFilters({ ...draft })
  }

  function reset() {
    setDraft(EMPTY_AUDIT_FILTERS)
    setPage(1)
    setFilters(EMPTY_AUDIT_FILTERS)
    setVersion((value) => value + 1)
  }

  const pending = error instanceof ApiError && error.status === 404
  const count = data?.items.length ?? 0
  const first = (page - 1) * 25 + 1
  const last = (page - 1) * 25 + count

  return (
    <Shell title="Bitácora del colegio">
      {!allowed ? (
        <section className="card"><p className="empty">Esta sección es para Dirección y Administración.</p></section>
      ) : (
        <>
          <div className="page-head">
            <div>
              <h2>Registro de cambios</h2>
              <p className="muted">Consulta cuándo cambió un caso, qué cambió y quién lo hizo.</p>
            </div>
            <button type="button" className="button button-secondary" disabled={!data?.items.length} onClick={() => data && downloadPage(data)}>
              Exportar esta página
            </button>
          </div>

          <section className="card audit-filters" aria-label="Filtros de la bitácora">
            <h3 className="card-title">Filtrar eventos</h3>
            <form onSubmit={apply}>
              <div className="audit-filter-grid">
                <label className="field">Entidad
                  <input value={draft.entity} onChange={(e) => setDraft({ ...draft, entity: e.target.value })} placeholder="Ej. receipt" />
                </label>
                <label className="field">ID de entidad
                  <input value={draft.entityId} onChange={(e) => setDraft({ ...draft, entityId: e.target.value })} placeholder="Identificador del caso" />
                </label>
                <label className="field">Actor
                  <input value={draft.actor} onChange={(e) => setDraft({ ...draft, actor: e.target.value })} placeholder="Persona, rol o sistema" />
                </label>
                <label className="field">Acción
                  <input value={draft.action} onChange={(e) => setDraft({ ...draft, action: e.target.value })} placeholder="Ej. state_changed" />
                </label>
                <label className="field">Desde
                  <input type="date" value={draft.from} max={draft.to || undefined} onChange={(e) => setDraft({ ...draft, from: e.target.value })} />
                </label>
                <label className="field">Hasta
                  <input type="date" value={draft.to} min={draft.from || undefined} onChange={(e) => setDraft({ ...draft, to: e.target.value })} />
                </label>
              </div>
              <div className="audit-actions">
                <button className="button" disabled={loading}>Aplicar filtros</button>
                <button type="button" className="button button-secondary" onClick={reset}>Limpiar</button>
              </div>
            </form>
          </section>

          {session?.mode === 'demo' && <p className="note">La bitácora necesita una sesión de Dirección o Administración y datos del backend.</p>}
          {loading && <Loading />}
          {pending && <p className="note" role="status">La bitácora del colegio estará disponible cuando el backend publique <code>GET /api/v1/audit</code>. La línea de vida de cada comprobante ya se puede consultar en Revisión.</p>}
          {error !== undefined && !pending && <ErrorNote error={error} retry={() => setVersion((value) => value + 1)} />}

          {data && !loading && (
            <section className="card">
              <h3 className="card-title">Eventos {data.total > 0 ? `${first}–${last} de ${data.total}` : ''}</h3>
              {count === 0 ? <p className="empty">No hay eventos para estos filtros.</p> : (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Fecha y hora</th><th>Entidad</th><th>Cambio</th><th>Actor</th></tr></thead>
                    <tbody>
                      {data.items.map((item) => (
                        <tr key={item.id}>
                          <td>{dateTime(item.created_at)}</td>
                          <td><strong>{item.entity}</strong><small className="audit-id">{item.entity_id}</small></td>
                          <td>{eventLabel(item.action, item.old_state, item.new_state)}<small className="audit-id">{item.action}</small></td>
                          <td>{item.actor || 'Sin identificar'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="audit-pagination">
                <span>Página {page}</span>
                <button type="button" className="button button-secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Anterior</button>
                <button type="button" className="button button-secondary" disabled={last >= data.total} onClick={() => setPage(page + 1)}>Siguiente</button>
              </div>
            </section>
          )}
        </>
      )}
    </Shell>
  )
}
