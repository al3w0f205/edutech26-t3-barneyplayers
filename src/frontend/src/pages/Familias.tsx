import { useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  cobranza,
  findFamily,
  type Overview,
  type PlanProposal,
  type RecommendedAction,
} from '../api/cobranza'
import { Shell } from '../components/Shell'
import { DemoOnlyNote, LevelChip } from '../components/cobranza'
import { ErrorNote, Loading } from '../components/ui'
import { dateTime, money } from '../lib/format'
import { uuid } from '../lib/id'
import { CONTACT_KINDS, PLAN_SOURCES, PLAN_STATES, SERVICES } from '../lib/labelsCobranza'
import { useSession } from '../session'

interface Loaded {
  overview: Overview
  action?: RecommendedAction
  plan?: PlanProposal
}

export function Familias() {
  const { session } = useSession()
  const [params, setParams] = useSearchParams()
  const [code, setCode] = useState(params.get('codigo') ?? '')
  const [data, setData] = useState<Loaded>()
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<string>()
  const key = useRef(uuid())

  if (session?.mode === 'demo') {
    return (
      <Shell title="Familias">
        <DemoOnlyNote />
      </Shell>
    )
  }

  async function load(familyCode: string) {
    setBusy(true)
    setError(undefined)
    setNotice(undefined)
    try {
      const family = await findFamily(familyCode)
      if (!family) throw new Error('FAMILY_NOT_FOUND')
      const overview = await cobranza.overview(family.id)
      const [action, plan] = await Promise.all([
        cobranza.recommendedAction(family.id).catch(() => undefined),
        Number(overview.overdue_usd) > 0 ? cobranza.recommendedPlan(family.id).catch(() => undefined) : undefined,
      ])
      setData({ overview, action, plan })
      setParams({ codigo: overview.family_code })
    } catch (reason) {
      setError(reason)
      setData(undefined)
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (code.trim()) void load(code)
  }

  async function suggest() {
    if (!data) return
    setBusy(true)
    try {
      const result = await cobranza.suggestPlan(data.overview.family_id, key.current)
      key.current = uuid()
      setNotice(
        result.created
          ? 'Plan guardado como sugerido. Apruébalo en Planes de pago para ofrecerlo a la familia.'
          : 'La familia no tiene deuda vencida o ya tiene un plan abierto.',
      )
      await load(data.overview.family_code)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  async function block(service: string) {
    if (!data) return
    setBusy(true)
    try {
      await cobranza.block(data.overview.family_id, service, 'Mora registrada por colecturía')
      setNotice(`${SERVICES[service]} suspendido. Se reactiva solo cuando la familia quede al día.`)
      await load(data.overview.family_code)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  async function accessCode() {
    if (!data) return
    try {
      const { token } = await cobranza.guardianLink(data.overview.family_code)
      setNotice(`Código de acceso de un solo uso para ${data.overview.family_code}: ${token}`)
    } catch (reason) {
      setError(reason)
    }
  }

  const canAct = session?.role === 'COLECTURIA' || session?.role === 'ADMIN'
  const o = data?.overview

  return (
    <Shell title="Familias">
      <section className="card">
        <form className="card-body input-group input-group-end" onSubmit={submit}>
          <label className="field grow">
            Código de la familia
            <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="REP-013" />
          </label>
          <button className="button" disabled={busy}>
            {busy ? 'Buscando' : 'Ver ficha'}
          </button>
        </form>
      </section>

      {busy && !o && <Loading />}
      {error !== undefined && <ErrorNote error={error} />}
      {notice && (
        <p className="note note-done" role="status">
          {notice}
        </p>
      )}

      {o && (
        <>
          <section className="metrics">
            <div className="metric">
              <span className="muted">Saldo pendiente</span>
              <strong>{money(o.balance_usd)}</strong>
            </div>
            <div className={`metric ${Number(o.overdue_usd) > 0 ? 'metric-highlight' : ''}`}>
              <span className="muted">Vencido al {o.as_of}</span>
              <strong>{money(o.overdue_usd)}</strong>
            </div>
            <div className="metric">
              <span className="muted">Riesgo de mora</span>
              <strong>{o.risk ? <LevelChip level={o.risk.traffic_light} score={o.risk.score} /> : 'Sin calcular'}</strong>
            </div>
            <div className="metric">
              <span className="muted">Estudiantes</span>
              <strong>{o.students.map((s) => s.code).join(', ')}</strong>
            </div>
          </section>

          <div className="split">
            <section className="card">
              <h2 className="card-title">Cargos pendientes</h2>
              {o.open_charges.length === 0 ? (
                <p className="empty">Al día.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Periodo</th>
                        <th>Vence</th>
                        <th className="num">Saldo</th>
                      </tr>
                    </thead>
                    <tbody>
                      {o.open_charges.map((c) => (
                        <tr key={c.id}>
                          <td>
                            {c.period} {c.overdue && <span className="chip chip-attention">Vencido</span>}
                          </td>
                          <td>{c.due_date}</td>
                          <td className="num">{money(c.balance_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="card">
              <h2 className="card-title">Qué recomienda el modelo</h2>
              <div className="card-body stack">
                {!data.action && <p className="muted">El servicio de scoring no respondió.</p>}
                {data.action && (
                  <>
                    <p>
                      <LevelChip level={data.action.nivel} score={data.action.score} />{' '}
                      {data.action.en_grupo_control && <span className="chip chip-neutral">Grupo de control</span>}
                    </p>
                    {data.action.factores && data.action.factores.length > 0 && (
                      <ul className="history">
                        {data.action.factores.map((f) => (
                          <li key={f.code}>{f.texto}</li>
                        ))}
                      </ul>
                    )}
                    {data.action.fecha_contacto && (
                      <p className="muted">Fecha sugerida de contacto: {data.action.fecha_contacto}</p>
                    )}
                    {data.action.borrador_mensaje && (
                      <blockquote className="note">{data.action.borrador_mensaje}</blockquote>
                    )}
                  </>
                )}
              </div>
            </section>
          </div>

          {data.plan && data.plan.installments.length > 0 && (
            <section className="card">
              <h2 className="card-title">
                Plan según su forma de pagar <span className="chip chip-outline">{PLAN_SOURCES[data.plan.source]}</span>
              </h2>
              <div className="card-body stack">
                {data.plan.rationale.descripcion && <p>{data.plan.rationale.descripcion}</p>}
                {data.plan.rationale.justificacion && <p className="muted">{data.plan.rationale.justificacion}</p>}
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Fecha</th>
                        <th className="num">Cuota</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.plan.installments.map((p) => (
                        <tr key={p.due_date}>
                          <td>{p.due_date}</td>
                          <td className="num">{money(p.amount_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="muted">
                  Los montos salen del saldo vencido real ({money(data.plan.overdue_usd)}); el modelo solo propone
                  cuántas cuotas y en qué fechas. Colecturía aprueba antes de ofrecerlo.
                </p>
                {canAct && (
                  <button type="button" className="button fit" disabled={busy} onClick={suggest}>
                    Guardar como plan sugerido
                  </button>
                )}
              </div>
            </section>
          )}

          <div className="split">
            <section className="card">
              <h2 className="card-title">Planes y servicios</h2>
              <div className="card-body stack">
                {o.plans.length === 0 && <p className="muted">Sin planes.</p>}
                {o.plans.map((p) => (
                  <p key={p.id}>
                    {PLAN_STATES[p.state] ?? p.state} · {money(p.total)}{' '}
                    <span className="chip chip-outline">{PLAN_SOURCES[p.source] ?? p.source}</span>
                  </p>
                ))}
                {o.service_blocks.map((b, i) => (
                  <p key={`${b.service}-${i}`}>
                    {SERVICES[b.service] ?? b.service}:{' '}
                    <span className={`chip ${b.state === 'BLOCKED' ? 'chip-attention' : 'chip-done'}`}>
                      {b.state === 'BLOCKED' ? 'Suspendido' : 'Reactivado'}
                    </span>
                  </p>
                ))}
                {canAct && Number(o.overdue_usd) > 0 && (
                  <div className="input-group">
                    {Object.entries(SERVICES).map(([value, label]) => (
                      <button key={value} type="button" className="button button-secondary" disabled={busy} onClick={() => block(value)}>
                        Suspender {label.toLowerCase()}
                      </button>
                    ))}
                  </div>
                )}
                <p className="muted">Nunca se suspenden aula virtual, notas, clases ni documentos (Reglamento LOEI).</p>
              </div>
            </section>

            <section className="card">
              <h2 className="card-title">Contactos y acceso</h2>
              <div className="card-body stack">
                {o.contacts.length === 0 && <p className="muted">Sin contactos de cobranza.</p>}
                {o.contacts.map((c) => (
                  <p key={c.created_at}>
                    {CONTACT_KINDS[c.kind] ?? c.kind} · {c.period} · <span className="muted">{dateTime(c.created_at)}</span>
                  </p>
                ))}
                {canAct && (
                  <button type="button" className="button button-secondary fit" onClick={accessCode}>
                    Generar código de acceso del representante
                  </button>
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </Shell>
  )
}
