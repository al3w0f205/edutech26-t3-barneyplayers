import { useEffect, useState, type FormEvent } from 'react'
import {
  ACTIONS,
  actorLabel,
  ACTORS,
  audit,
  EMPTY_AUDIT_FILTERS,
  ENTITIES,
  type AuditEvent,
  type AuditFilters,
} from '../api/audit'
import { ApiError } from '../api/http'
import { MotionCard, RevealPanel } from '../components/motion'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading } from '../components/ui'
import { dateTime } from '../lib/format'
import { eventLabel } from '../lib/labels'
import { useSession } from '../session'
import './Auditoria.css'
import '../styles/trazabilidad.css'

const entityLabel = (entity: string) => ENTITIES[entity] ?? entity

/** Qué pasó, en palabras; si el backend trae un resumen propio (detector, extracto), se usa ese. */
function change(item: AuditEvent): string {
  if (item.action === 'detector_evaluated' || item.action === 'imported') return item.summary
  if (item.action === 'state_changed' || item.action === 'received') {
    return eventLabel(item.action, item.old_state, item.new_state)
  }
  return ACTIONS[item.action] ?? item.summary
}

export function Auditoria() {
  const { session } = useSession()
  const allowed = session?.role === 'DIRECCION' || session?.role === 'ADMIN'
  const [draft, setDraft] = useState<AuditFilters>(EMPTY_AUDIT_FILTERS)
  const [filters, setFilters] = useState<AuditFilters>(EMPTY_AUDIT_FILTERS)
  const [version, setVersion] = useState(0)
  const [items, setItems] = useState<AuditEvent[]>([])
  const [next, setNext] = useState<string | null>(null)
  const [error, setError] = useState<unknown>()
  const [loading, setLoading] = useState(false)
  const [more, setMore] = useState(false)
  const [exporting, setExporting] = useState<'csv' | 'xlsx'>()
  const [exportError, setExportError] = useState<unknown>()
  const [open, setOpen] = useState<AuditEvent>()

  useEffect(() => {
    if (!allowed || session?.mode === 'demo') return
    const controller = new AbortController()
    setLoading(true)
    setError(undefined)
    setOpen(undefined)
    audit
      .list(filters, null, controller.signal)
      .then(
        (page) => {
          if (controller.signal.aborted) return
          setItems(page.items)
          setNext(page.next_cursor)
        },
        (reason: unknown) => {
          if (controller.signal.aborted) return
          setItems([])
          setNext(null)
          setError(reason)
        },
      )
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [allowed, session?.mode, filters, version])

  async function loadMore() {
    if (!next) return
    setMore(true)
    try {
      const page = await audit.list(filters, next)
      setItems((current) => [...current, ...page.items])
      setNext(page.next_cursor)
    } catch (reason) {
      setError(reason)
    } finally {
      setMore(false)
    }
  }

  async function download(format: 'csv' | 'xlsx') {
    setExporting(format)
    setExportError(undefined)
    try {
      await audit.download(filters, format)
    } catch (reason) {
      setExportError(reason)
    } finally {
      setExporting(undefined)
    }
  }

  function apply(event: FormEvent) {
    event.preventDefault()
    setFilters({ ...draft })
  }

  function reset() {
    setDraft(EMPTY_AUDIT_FILTERS)
    setFilters(EMPTY_AUDIT_FILTERS)
    setVersion((value) => value + 1)
  }

  const pending = error instanceof ApiError && error.status === 404
  const tooLarge = exportError instanceof ApiError && exportError.code === 'AUDIT_EXPORT_TOO_LARGE'

  if (!allowed) {
    return (
      <Shell title="Bitácora del colegio">
        <section className="card">
          <p className="empty">Tu rol no tiene acceso a la bitácora. Es para Dirección y Administración.</p>
        </section>
      </Shell>
    )
  }

  return (
    <Shell title="Bitácora del colegio">
      <div className="page-head">
        <div>
          <h2>Registro de cambios</h2>
          <p className="muted">Cuándo cambió cada caso, qué cambió y quién lo hizo.</p>
        </div>
        <div className="audit-actions">
          <button type="button" className="button button-secondary" disabled={!items.length || exporting !== undefined} onClick={() => void download('csv')}>
            {exporting === 'csv' ? 'Descargando' : 'Descargar CSV'}
          </button>
          <button type="button" className="button button-secondary" disabled={!items.length || exporting !== undefined} onClick={() => void download('xlsx')}>
            {exporting === 'xlsx' ? 'Descargando' : 'Descargar Excel'}
          </button>
        </div>
      </div>
      {tooLarge && (
        <p className="note note-error" role="alert">
          Son más de 5000 eventos. Acota las fechas antes de descargar.
        </p>
      )}
      {exportError !== undefined && !tooLarge && <ErrorNote error={exportError} />}

      <MotionCard className="card audit-filters" ariaLabel="Filtros de la bitácora">
        <h3 className="card-title">Filtrar eventos</h3>
        <form onSubmit={apply}>
          <div className="audit-filter-grid">
            <label className="field">
              Qué
              <select value={draft.entity} onChange={(e) => setDraft({ ...draft, entity: e.target.value })}>
                <option value="">Todo</option>
                {Object.entries(ENTITIES).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Acción
              <select value={draft.action} onChange={(e) => setDraft({ ...draft, action: e.target.value })}>
                <option value="">Todas</option>
                {Object.entries(ACTIONS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Quién
              <select value={draft.actor} onChange={(e) => setDraft({ ...draft, actor: e.target.value })}>
                <option value="">Todos</option>
                {Object.entries(ACTORS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Desde
              <input type="date" value={draft.from} max={draft.to || undefined} onChange={(e) => setDraft({ ...draft, from: e.target.value })} />
            </label>
            <label className="field">
              Hasta
              <input type="date" value={draft.to} min={draft.from || undefined} onChange={(e) => setDraft({ ...draft, to: e.target.value })} />
            </label>
          </div>
          <div className="audit-actions">
            <button className="button" disabled={loading}>
              Aplicar filtros
            </button>
            <button type="button" className="button button-secondary" onClick={reset}>
              Limpiar
            </button>
          </div>
        </form>
      </MotionCard>

      {session?.mode === 'demo' && <p className="note">La bitácora usa el backend real. Inicia sesión con una cuenta de Dirección o Administración.</p>}
      {loading && <Loading />}
      {pending && (
        <p className="note" role="status">
          El servidor todavía no tiene la bitácora publicada. La línea de vida de cada comprobante se puede consultar en Revisión.
        </p>
      )}
      {error !== undefined && !pending && <ErrorNote error={error} retry={() => setVersion((value) => value + 1)} />}

      {open && <Timeline event={open} onClose={() => setOpen(undefined)} />}

      {!loading && error === undefined && session?.mode !== 'demo' && (
        <MotionCard delay={0.06}>
          <h3 className="card-title">
            Eventos {items.length > 0 && `(${items.length}${next ? ' cargados' : ''})`}
          </h3>
          {items.length === 0 ? (
            <p className="empty">No hay eventos para estos filtros.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Fecha y hora</th>
                    <th>Qué</th>
                    <th>Cambio</th>
                    <th>Quién</th>
                    <th>
                      <span className="sr-only">Acción</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.id} className={open?.id === item.id ? 'audit-open' : undefined}>
                      <td className="nowrap">{dateTime(item.at)}</td>
                      <td>{entityLabel(item.entity)}</td>
                      <td>{change(item)}</td>
                      <td>{actorLabel(item.actor)}</td>
                      <td className="num">
                        {(item.entity === 'receipt' || item.entity === 'payment') && (
                          <button type="button" className="button button-secondary" aria-expanded={open?.id === item.id} onClick={() => setOpen(open?.id === item.id ? undefined : item)}>
                            Ver línea de vida
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {next && (
            <div className="audit-pagination">
              <button type="button" className="button button-secondary" disabled={more} onClick={() => void loadMore()}>
                {more ? 'Cargando' : 'Cargar más'}
              </button>
            </div>
          )}
        </MotionCard>
      )}
    </Shell>
  )
}

/** Historia completa de un comprobante o pago, en orden cronológico. */
function Timeline({ event, onClose }: { event: AuditEvent; onClose: () => void }) {
  const [items, setItems] = useState<AuditEvent[]>()
  const [error, setError] = useState<unknown>()

  useEffect(() => {
    const controller = new AbortController()
    setItems(undefined)
    setError(undefined)
    audit.timeline(event.entity, event.entity_id, controller.signal).then(
      (page) => !controller.signal.aborted && setItems(page.items),
      (reason: unknown) => !controller.signal.aborted && setError(reason),
    )
    return () => controller.abort()
  }, [event])

  return (
    <RevealPanel open>
      <section className="card" aria-label={`Línea de vida del ${entityLabel(event.entity).toLowerCase()}`}>
        <div className="audit-timeline-head">
          <h3 className="card-title">Línea de vida del {entityLabel(event.entity).toLowerCase()}</h3>
          <button type="button" className="button button-secondary" onClick={onClose}>
            Cerrar
          </button>
        </div>
        {error !== undefined && <ErrorNote error={error} />}
        {!items && error === undefined && <Loading />}
        {items && (
          <ol className="lifeline">
            {items.map((item) => (
              <li key={item.id} className={item.new_state === 'NEEDS_REVIEW' ? 'is-attention' : item.new_state === 'MATCHED' ? 'is-done' : undefined}>
                <span className="lifeline-what">
                  {change(item)}
                  {item.entity !== event.entity && ` (${entityLabel(item.entity).toLowerCase()})`}
                </span>
                <span className="lifeline-when">
                  <time dateTime={item.at}>{dateTime(item.at)}</time>, {actorLabel(item.actor)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </RevealPanel>
  )
}
