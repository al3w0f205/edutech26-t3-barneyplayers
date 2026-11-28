import type { ReviewCase } from '../api/types'
import { dateTime } from '../lib/format'
import { eventLabel, reasonLabel } from '../lib/labels'
import '../styles/trazabilidad.css'

/** Bitácora del comprobante: cada transición registrada por el backend, en orden. */
export function Lifeline({ item }: { item: ReviewCase }) {
  const confidence = item.ocr?.confidence ? Math.round(Number(item.ocr.confidence) * 100) : undefined
  const score = item.detector?.score
  const facts = [
    confidence !== undefined && !Number.isNaN(confidence) && ['Confianza de la lectura', `${confidence} %`],
    score !== undefined && ['Puntaje del detector', `${score} de 100`],
    item.detector?.error && ['Detector', 'No respondió; pasó a revisión'],
    item.reviewSince && ['En revisión desde', dateTime(item.reviewSince)],
  ].filter(Boolean) as [string, string][]

  return (
    <section className="card">
      <h2 className="card-title">Línea de vida del caso</h2>
      {item.history.length === 0 ? (
        <p className="empty">El backend no devolvió eventos para este comprobante.</p>
      ) : (
        <ol className="lifeline">
          {item.history.map((event, i) => {
            const tone =
              event.newState === 'NEEDS_REVIEW' ? 'is-attention' : event.newState === 'MATCHED' ? 'is-done' : undefined
            return (
              <li key={`${event.at}-${i}`} className={tone}>
                <span className="lifeline-what">{eventLabel(event.action, event.oldState, event.newState)}</span>
                <time className="lifeline-when" dateTime={event.at}>
                  {dateTime(event.at)}
                </time>
              </li>
            )
          })}
        </ol>
      )}
      {facts.length > 0 && (
        <dl className="facts">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
      {item.detector?.reasons && item.detector.reasons.length > 0 && (
        <p className="card-foot">Señales del detector: {item.detector.reasons.map((r) => (typeof r === 'string' ? reasonLabel(r) : (r.texto ?? reasonLabel(r.code)))).join('; ')}.</p>
      )}
    </section>
  )
}
