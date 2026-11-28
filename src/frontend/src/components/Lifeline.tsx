import { motion } from 'motion/react'
import type { ReviewCase } from '../api/types'
import { dateTime } from '../lib/format'
import { eventLabel, reasonLabel } from '../lib/labels'
import { AnimatedMetricValue, MotionCard } from './motion'
import '../styles/trazabilidad.css'

const EASE = [0.22, 1, 0.36, 1] as const

/** Bitácora del comprobante: cada transición registrada por el backend, en orden. */
export function Lifeline({ item, delay = 0 }: { item: ReviewCase; delay?: number }) {
  const confidence = item.ocr?.confidence ? Math.round(Number(item.ocr.confidence) * 100) : undefined
  const score = item.detector?.score
  const facts = [
    confidence !== undefined && !Number.isNaN(confidence) && ['Confianza de la lectura', `${confidence} %`],
    score !== undefined && ['Puntaje del detector', String(score), ' de 100'],
    item.detector?.error && ['Detector', 'No respondió; pasó a revisión'],
    item.reviewSince && ['En revisión desde', dateTime(item.reviewSince)],
  ].filter(Boolean) as [string, string, string?][]

  return (
    <MotionCard delay={delay}>
      <h2 className="card-title">Línea de vida del caso</h2>
      {item.history.length === 0 ? (
        <p className="empty">El backend no devolvió eventos para este comprobante.</p>
      ) : (
        <ol className="lifeline">
          {item.history.map((event, i) => {
            const tone =
              event.newState === 'NEEDS_REVIEW' ? 'is-attention' : event.newState === 'MATCHED' ? 'is-done' : undefined
            return (
              <motion.li
                key={`${event.at}-${i}`}
                className={tone}
                initial={{ opacity: 0, x: -6 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.24, delay: delay + 0.08 + i * 0.07, ease: EASE }}
              >
                <span className="lifeline-what">{eventLabel(event.action, event.oldState, event.newState)}</span>
                <time className="lifeline-when" dateTime={event.at}>
                  {dateTime(event.at)}
                </time>
              </motion.li>
            )
          })}
        </ol>
      )}
      {facts.length > 0 && (
        <dl className="facts">
          {facts.map(([label, value, suffix]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                <AnimatedMetricValue value={value} />
                {suffix}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {item.detector?.reasons && item.detector.reasons.length > 0 && (
        <p className="card-foot">Señales del detector: {item.detector.reasons.map((r) => (typeof r === 'string' ? reasonLabel(r) : (r.texto ?? reasonLabel(r.code)))).join('; ')}.</p>
      )}
    </MotionCard>
  )
}
