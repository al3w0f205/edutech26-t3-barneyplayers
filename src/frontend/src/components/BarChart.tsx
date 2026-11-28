import { motion } from 'motion/react'
import type { MonthRow } from '../api/types'
import { money, monthName } from '../lib/format'

const EASE = [0.22, 1, 0.36, 1] as const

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
        {rows.map((row, idx) => (
          <div className="chart-group" key={row.month}>
            <div className="chart-pair">
              <motion.span
                className="bar bar-main"
                style={{ height: height(row.collected) }}
                title={money(row.collected)}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: 1 }}
                transition={{ duration: 0.42, delay: idx * 0.05, ease: EASE }}
              />
              {row.onTime && (
                <motion.span
                  className="bar bar-alt"
                  style={{ height: height(row.onTime) }}
                  title={money(row.onTime)}
                  initial={{ scaleY: 0 }}
                  animate={{ scaleY: 1 }}
                  transition={{ duration: 0.42, delay: idx * 0.05 + 0.06, ease: EASE }}
                />
              )}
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
