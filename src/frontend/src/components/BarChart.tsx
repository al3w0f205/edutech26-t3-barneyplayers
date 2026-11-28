import type { MonthRow } from '../api/types'
import { money, monthName } from '../lib/format'

/** Barras por mes. El número solo fija la altura del dibujo; las cifras se muestran como texto. */
export function BarChart({ rows, collectedLabel }: { rows: MonthRow[]; collectedLabel: string }) {
  const max = Math.max(...rows.map((r) => Number(r.billed)), 1)
  const height = (value: string) => `${(Number(value) / max) * 100}%`
  const hasOnTime = rows.some((r) => r.onTime)
  const summary = rows
    .map((r) => `${monthName(r.month)}: ${collectedLabel.toLowerCase()} ${money(r.collected)} de ${money(r.billed)}`)
    .join('. ')
  return (
    <figure className="chart">
      <div className="chart-bars" role="img" aria-label={summary}>
        {rows.map((row) => (
          <div className="chart-group" key={row.month}>
            <div className="chart-pair">
              <span className="bar bar-main" style={{ height: height(row.collected) }} title={money(row.collected)} />
              {row.onTime && <span className="bar bar-alt" style={{ height: height(row.onTime) }} title={money(row.onTime)} />}
            </div>
            <span className="chart-label">{monthName(row.month).split(' ')[0]}</span>
          </div>
        ))}
      </div>
      <figcaption className="legend">
        <span>
          <i className="swatch bar-main" /> {collectedLabel}
        </span>
        {hasOnTime && (
          <span>
            <i className="swatch bar-alt" /> A tiempo
          </span>
        )}
      </figcaption>
    </figure>
  )
}
