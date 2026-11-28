import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { cobranza } from '../api/cobranza'
import { Shell } from '../components/Shell'
import { DemoOnlyNote } from '../components/cobranza'
import { ErrorNote, Loading } from '../components/ui'
import { dateTime, money } from '../lib/format'
import { uuid } from '../lib/id'
import { PLAN_SOURCES, PLAN_STATES } from '../lib/labelsCobranza'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

const TABS = ['SUGGESTED', 'ACCEPTED_BY_GUARDIAN', 'APPROVED', 'CANCELLED']

export function Planes() {
  const { session } = useSession()
  const [state, setState] = useState('SUGGESTED')
  const [version, setVersion] = useState(0)
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState<string>()
  const keys = useRef(new Map<string, string>())
  const list = useLoad(
    () => (session?.mode === 'demo' ? Promise.resolve([]) : cobranza.plans(state)),
    [state, version, session?.mode],
  )
  const canDecide = session?.role === 'COLECTURIA' || session?.role === 'ADMIN'

  if (session?.mode === 'demo') {
    return (
      <Shell title="Planes de pago">
        <DemoOnlyNote />
      </Shell>
    )
  }

  async function decide(planId: string, approve: boolean) {
    const id = `${planId}:${approve}`
    if (!keys.current.has(id)) keys.current.set(id, uuid())
    setBusy(planId)
    setError(undefined)
    try {
      await cobranza.decide(planId, approve, keys.current.get(id)!)
      setVersion((v) => v + 1)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(undefined)
    }
  }

  return (
    <Shell title="Planes de pago">
      <section className="card">
        <div className="card-body input-group" role="tablist">
          {TABS.map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={tab === state}
              className={`button ${tab === state ? '' : 'button-secondary'}`}
              onClick={() => setState(tab)}
            >
              {PLAN_STATES[tab]}
            </button>
          ))}
        </div>
        <p className="card-foot muted">
          Los planes sugeridos los prepara el sistema según cómo paga cada familia. Al aprobar uno, se le ofrece a la
          familia con su calendario; nada se cobra ni se aplica sin un pago real en el extracto.
        </p>
      </section>
      {error !== undefined && <ErrorNote error={error} />}
      {list.loading && <Loading />}
      {list.error !== undefined && <ErrorNote error={list.error} />}
      {list.data?.length === 0 && <p className="empty">No hay planes en este estado.</p>}
      {list.data?.map((plan) => (
        <section key={plan.id} className="card">
          <h2 className="card-title">
            <Link to={`/familias?codigo=${plan.family_code ?? ''}`}>{plan.family_code}</Link> · {money(plan.total)}{' '}
            <span className="chip chip-outline">{PLAN_SOURCES[plan.source] ?? plan.source}</span>
          </h2>
          <div className="card-body stack">
            <p>
              Falta {money(plan.pending)} de {money(plan.total)}.
              {plan.accepted_at && ' La familia lo aceptó.'}
            </p>
            {plan.rationale.descripcion && <p>{plan.rationale.descripcion}</p>}
            {plan.rationale.justificacion && <p className="muted">{plan.rationale.justificacion}</p>}
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Fecha</th>
                    <th className="num">Cuota</th>
                  </tr>
                </thead>
                <tbody>
                  {plan.installments.map((p) => (
                    <tr key={p.due_date}>
                      <td>{p.due_date}</td>
                      <td className="num">{money(p.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">Creado {dateTime(plan.created_at)}</p>
            {canDecide && (state === 'SUGGESTED' || state === 'ACCEPTED_BY_GUARDIAN') && (
              <div className="input-group">
                <button type="button" className="button" disabled={busy === plan.id} onClick={() => decide(plan.id, true)}>
                  {state === 'SUGGESTED' ? 'Aprobar y ofrecer a la familia' : 'Aprobar'}
                </button>
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={busy === plan.id}
                  onClick={() => decide(plan.id, false)}
                >
                  Rechazar
                </button>
              </div>
            )}
          </div>
        </section>
      ))}
    </Shell>
  )
}
