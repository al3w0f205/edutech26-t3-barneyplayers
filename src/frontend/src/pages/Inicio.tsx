import { Link } from 'react-router-dom'
import { AnimatedMetricValue, MotionCard } from '../components/motion'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading, StateChip } from '../components/ui'
import { capitalize, money, monthName } from '../lib/format'
import { PRIORITIES, reasonLabel } from '../lib/labels'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

export function Inicio() {
  const { source, session, queue } = useSession()
  const { data, error, loading } = useLoad(() => source.dashboard(), [source, queue.cases.length])
  const pending = queue.cases.length

  return (
    <Shell title="Inicio">
      <div className="page-head">
        <p>{data && <strong>{capitalize(monthName(data.month))}</strong>}</p>
        {pending > 0 && (
          <Link className="button" to="/revision">
            Revisar {pending === 1 ? 'el caso' : `los ${pending} casos`}
          </Link>
        )}
      </div>
      {loading && <Loading />}
      {error !== undefined && <ErrorNote error={error} />}
      {data && (
        <>
          <MotionCard className="card metrics" ariaLabel="Resumen del mes" delay={0.02}>
            {data.metrics.map((metric) => (
              <div key={metric.label} className={metric.highlight ? 'metric metric-highlight' : 'metric'}>
                <h2>{metric.label}</h2>
                <strong>
                  <AnimatedMetricValue value={metric.value} />
                </strong>
                {metric.note && <span>{metric.note}</span>}
              </div>
            ))}
          </MotionCard>

          {session?.role !== 'DIRECCION' && (
            <MotionCard delay={0.07}>
              <h2 className="card-title">Esperan tu decisión</h2>
              {queue.error !== undefined && <ErrorNote error={queue.error} retry={queue.reload} />}
              {!queue.loading && queue.error === undefined && pending === 0 && (
                <p className="empty">No hay casos en revisión. Importa un extracto para conciliar nuevos pagos.</p>
              )}
              {pending > 0 && (
                <div className="table-wrap">
                  <table className="queue-table">
                    <thead>
                      <tr>
                        <th>Motivo</th>
                        <th>Códigos</th>
                        <th>Estado</th>
                        <th className="num">Monto</th>
                        <th>
                          <span className="sr-only">Acción</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {queue.cases.map((item) => (
                        <tr key={item.id}>
                          <td>
                            {reasonLabel(item.reasons[0] ?? item.state)}
                            {item.priority && PRIORITIES[item.priority] && <small>{PRIORITIES[item.priority]}</small>}
                          </td>
                          <td className="nowrap">{[item.familyCode, ...item.studentCodes].filter(Boolean).join(', ')}</td>
                          <td>
                            <StateChip state={item.state} />
                          </td>
                          <td className="num">{money(item.extraction.amount)}</td>
                          <td className="num">
                            <Link className="button button-secondary" to={`/revision/${item.id}`}>
                              Revisar
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </MotionCard>
          )}

          <MotionCard delay={0.12}>
            <h2 className="card-title">{data.familiesTitle}</h2>
            {data.families.length === 0 ? (
              <p className="empty">Todavía no hay evaluaciones de riesgo.</p>
            ) : (
              <ul className="families">
                {data.families.map((family) => (
                  <li key={family.familyCode}>
                    <h3>{family.familyCode}</h3>
                    {family.level && <span className="chip chip-outline">Nivel {family.level.toLowerCase()}</span>}
                    {family.amount && <strong>{money(family.amount)}</strong>}
                    <span>{family.detail}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="card-foot">El contacto con cada familia lo decide colecturía.</p>
          </MotionCard>
        </>
      )}
    </Shell>
  )
}
