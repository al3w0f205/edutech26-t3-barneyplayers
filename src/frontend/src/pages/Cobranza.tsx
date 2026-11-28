import { useState } from 'react'
import { Link } from 'react-router-dom'
import { cobranza, type CollectionsResult } from '../api/cobranza'
import { Shell } from '../components/Shell'
import { DemoOnlyNote, LevelChip } from '../components/cobranza'
import { ErrorNote, Loading } from '../components/ui'
import { dateTime } from '../lib/format'
import { CONTACT_KINDS } from '../lib/labelsCobranza'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

const SKIPPED: Record<string, string> = {
  verde: 'Riesgo bajo (aviso normal)',
  control: 'Grupo de control del piloto',
  politica: 'Contactadas hace poco',
  ya_enviado: 'Ya recibieron este aviso',
}

export function Cobranza() {
  const { session } = useSession()
  const [windowDays, setWindowDays] = useState(14)
  const [result, setResult] = useState<CollectionsResult>()
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)
  const contacts = useLoad(
    () => (session?.mode === 'demo' ? Promise.resolve([]) : cobranza.contacts()),
    [version, session?.mode],
  )

  if (session?.mode === 'demo') {
    return (
      <Shell title="Cobranza preventiva">
        <DemoOnlyNote />
      </Shell>
    )
  }

  async function run(dryRun: boolean) {
    setBusy(true)
    setError(undefined)
    try {
      setResult(await cobranza.run(windowDays, dryRun))
      setVersion((v) => v + 1)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Shell title="Cobranza preventiva">
      <section className="card">
        <h2 className="card-title">Antes de la mora, no después</h2>
        <div className="card-body stack">
          <p>
            Cada día el sistema recalcula el riesgo con los pagos conciliados, avisa a tiempo a las familias en riesgo
            medio o alto con una pensión por vencer y prepara un plan según su forma de pagar para las que ya cayeron
            en mora. Ningún plan se ofrece sin aprobación de colecturía.
          </p>
          {session?.role === 'ADMIN' && (
            <div className="input-group">
              <label className="field">
                Avisar pensiones que vencen en los próximos (días)
                <input
                  type="number"
                  min={0}
                  max={60}
                  value={windowDays}
                  onChange={(e) => setWindowDays(Number(e.target.value))}
                />
              </label>
              <button type="button" className="button button-secondary" disabled={busy} onClick={() => run(true)}>
                Simular
              </button>
              <button type="button" className="button" disabled={busy} onClick={() => run(false)}>
                {busy ? 'Ejecutando' : 'Ejecutar ahora'}
              </button>
            </div>
          )}
          {error !== undefined && <ErrorNote error={error} />}
        </div>
      </section>

      {result && (
        <>
          <section className="metrics">
            <div className="metric">
              <span className="muted">Familias evaluadas</span>
              <strong>{result.risk.recomputed || '—'}</strong>
            </div>
            <div className="metric metric-highlight">
              <span className="muted">Recordatorios preventivos</span>
              <strong>{result.reminders_sent}</strong>
            </div>
            <div className="metric">
              <span className="muted">Planes sugeridos</span>
              <strong>{result.plans_suggested}</strong>
            </div>
            <div className="metric">
              <span className="muted">Servicios reactivados</span>
              <strong>{result.services_unblocked}</strong>
            </div>
          </section>
          <div className="split">
            <section className="card">
              <h2 className="card-title">Avisados {result.dry_run && '(simulación)'}</h2>
              <ul className="card-body history">
                {result.reminders.map((r) => (
                  <li key={`${r.family_code}-${r.period}`}>
                    <Link to={`/familias?codigo=${r.family_code}`}>{r.family_code}</Link> · {r.period}{' '}
                    <LevelChip level={r.level} />
                  </li>
                ))}
                {result.reminders.length === 0 && <li className="muted">Nadie por avisar hoy.</li>}
              </ul>
              <ul className="card-foot history">
                {Object.entries(result.reminders_skipped)
                  .filter(([, n]) => n > 0)
                  .map(([k, n]) => (
                    <li key={k} className="muted">
                      {SKIPPED[k] ?? k}: {n}
                    </li>
                  ))}
              </ul>
            </section>
            <section className="card">
              <h2 className="card-title">Planes preparados</h2>
              <ul className="card-body history">
                {result.plans.map((p) => (
                  <li key={p.family_code}>
                    <Link to={`/familias?codigo=${p.family_code}`}>{p.family_code}</Link> · {p.state}
                  </li>
                ))}
                {result.plans.length === 0 && <li className="muted">Sin planes nuevos.</li>}
              </ul>
              <p className="card-foot">
                <Link to="/planes">Revisar y aprobar planes</Link>
              </p>
            </section>
          </div>
        </>
      )}

      <section className="card">
        <h2 className="card-title">Últimos contactos</h2>
        {contacts.loading && <Loading />}
        {contacts.error !== undefined && <ErrorNote error={contacts.error} />}
        {contacts.data?.length === 0 && <p className="empty">Todavía no se enviaron avisos.</p>}
        {contacts.data && contacts.data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Familia</th>
                  <th>Tipo</th>
                  <th>Mensaje</th>
                  <th>Enviado</th>
                </tr>
              </thead>
              <tbody>
                {contacts.data.slice(0, 50).map((c) => (
                  <tr key={c.id}>
                    <td>
                      <Link to={`/familias?codigo=${c.family_code ?? ''}`}>{c.family_code}</Link>
                    </td>
                    <td>{CONTACT_KINDS[c.kind] ?? c.kind}</td>
                    <td>{c.message}</td>
                    <td className="nowrap">{dateTime(c.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </Shell>
  )
}
