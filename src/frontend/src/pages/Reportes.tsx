import { BarChart } from '../components/BarChart'
import { AnimatedMetricValue, MotionCard } from '../components/motion'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading } from '../components/ui'
import { capitalize, money, monthName } from '../lib/format'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

export function Reportes() {
  const { source } = useSession()
  const { data, error, loading } = useLoad(() => source.report(), [source])

  return (
    <Shell title="Reportes">
      {loading && <Loading />}
      {error !== undefined && <ErrorNote error={error} />}
      {data && (
        <>
          <div className="page-head">
            <p>
              <strong>{capitalize(monthName(data.month))}</strong>
            </p>
          </div>
          <MotionCard className="card metrics" ariaLabel="Cifras del mes" delay={0.02}>
            {data.metrics.map((metric) => (
              <div key={metric.label} className="metric">
                <h2>{metric.label}</h2>
                <strong>
                  <AnimatedMetricValue value={metric.value} />
                </strong>
                {metric.note && <span>{capitalize(metric.note)}</span>}
              </div>
            ))}
          </MotionCard>
          {data.series && (
            <section className="card">
              <h2 className="card-title">{data.series.title}</h2>
              <BarChart rows={data.series.rows} collectedLabel={data.series.collectedLabel} />
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Mes</th>
                      <th className="num">Facturado</th>
                      <th className="num">{data.series.collectedLabel}</th>
                      {data.series.rows.some((r) => r.onTime) && <th className="num">A tiempo</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {data.series.rows.map((row) => (
                      <tr key={row.month}>
                        <th scope="row">{capitalize(monthName(row.month))}</th>
                        <td className="num">{money(row.billed)}</td>
                        <td className="num">{money(row.collected)}</td>
                        {row.onTime && <td className="num">{money(row.onTime)}</td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="card-foot">{data.series.note}</p>
            </section>
          )}
          {data.aging && (
            <section className="card">
              <h2 className="card-title">Antigüedad de la mora</h2>
              <div className="table-wrap">
                <table>
                  <tbody>
                    {data.aging.map((bucket) => (
                      <tr key={bucket.label}>
                        <th scope="row">{bucket.label}</th>
                        <td className="num">{money(bucket.amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </Shell>
  )
}
