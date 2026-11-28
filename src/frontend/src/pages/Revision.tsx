import { useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { cobranza, type OpenCharge } from '../api/cobranza'
import type { Resolution, ReviewCase } from '../api/types'
import { Lifeline } from '../components/Lifeline'
import { MotionCard, RevealPanel } from '../components/motion'
import { ReceiptImage } from '../components/ReceiptImage'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading, StateChip } from '../components/ui'
import { capitalize, money, monthName, sameAmount } from '../lib/format'
import { uuid } from '../lib/id'
import { EARLY_PAYMENT_REASONS, PRIORITIES, RECEIPT_STATES, reasonLabel } from '../lib/labels'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

export function Revision() {
  const { queue } = useSession()
  const { id } = useParams()
  const index = Math.max(0, queue.cases.findIndex((c) => c.id === id))
  const current = queue.cases[index]
  const [done, setDone] = useState<string>()

  return (
    <Shell title="Cola de revisión">
      {done && (
        <p className="note note-done" role="status">
          Caso resuelto: quedó en {RECEIPT_STATES[done]?.label.toLowerCase() ?? done}.
        </p>
      )}
      {queue.loading && !current && <Loading />}
      {queue.error !== undefined && <ErrorNote error={queue.error} retry={queue.reload} />}
      {!queue.loading && queue.error === undefined && !current && (
        <section className="card">
          <p className="empty">
            No hay casos en revisión. <Link to="/extractos">Importa un extracto</Link>
          </p>
        </section>
      )}
      {current && (
        <Case
          key={current.id}
          item={current}
          position={index}
          cases={queue.cases}
          onResolved={(state) => {
            setDone(state)
            queue.reload()
          }}
        />
      )}
    </Shell>
  )
}

interface Props {
  item: ReviewCase
  position: number
  cases: ReviewCase[]
  onResolved: (state: string) => void
}

function Case({ item, position, cases, onResolved }: Props) {
  const navigate = useNavigate()
  const go = (offset: number) => {
    const next = cases[position + offset]
    if (next) navigate(`/revision/${next.id}`)
  }
  const title = item.reasons.map(reasonLabel).join('. ') || 'Caso en revisión'
  const movement = item.candidates[0]
  const rows = [
    ['Banco', item.extraction.bank, movement?.bank],
    ['Referencia', item.extraction.reference, movement?.reference],
    ['Fecha', item.extraction.date, movement?.date],
    ['Monto', item.extraction.amount && money(item.extraction.amount), movement && money(movement.amount)],
    ['Ordenante', item.extraction.sender, movement?.sender],
  ] as const

  return (
    <>
      <div className="page-head">
        <div>
          <p className="head-meta">
            <StateChip state={item.state} />
            {item.priority && PRIORITIES[item.priority] && <span className="chip chip-priority">{PRIORITIES[item.priority]}</span>}
            {item.reasons.includes('EARLY_PAYMENT_CANDIDATE') && <span className="chip chip-attention chip-early">ProntoPago</span>}
            {item.reasons.includes('EARLY_PAYMENT_APPLIED') && <span className="chip chip-done chip-early">ProntoPago aplicado</span>}
            <span>
              Caso {position + 1} de {cases.length}
            </span>
          </p>
          <h2 className="case-title">{title}</h2>
          <p className="muted">{[item.familyCode, ...item.studentCodes].filter(Boolean).join(', ')}</p>
        </div>
        <div className="head-nav">
          <button type="button" className="button button-secondary" disabled={position === 0} onClick={() => go(-1)}>
            Anterior
          </button>
          <button type="button" className="button button-secondary" disabled={position >= cases.length - 1} onClick={() => go(1)}>
            Siguiente caso
          </button>
        </div>
      </div>

      <div className="split">
        <div className="stack">
          <MotionCard>
            <h2 className="card-title">Comprobante enviado</h2>
            <div className="card-body">
              <ReceiptImage receiptId={item.id} />
            </div>
          </MotionCard>
          <MotionCard delay={0.06}>
            <h2 className="card-title">Comprobante y banco, campo por campo</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Campo</th>
                    <th>Comprobante</th>
                    <th>Extracto del banco</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(([label, read, bank]) => (
                    <tr key={label}>
                      <th scope="row">{label}</th>
                      <td>{read || 'Sin dato'}</td>
                      <td>{bank || 'Sin dato'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </MotionCard>
          <Lifeline item={item} delay={0.12} />
        </div>
        <Decision item={item} onResolved={onResolved} />
      </div>
    </>
  )
}

/**
 * Pronto pago: el movimiento coincide con el neto con descuento de un cargo.
 * Se toma de la ficha de la familia; los montos los calcula el backend y aquí solo se muestran.
 */
function useEarlyPaymentCharge(item: ReviewCase, movementAmount: string | undefined) {
  const candidate = item.reasons.includes('EARLY_PAYMENT_CANDIDATE') && !!item.familyId
  const { data, error, loading } = useLoad(
    () => (candidate && item.familyId ? cobranza.overview(item.familyId) : Promise.resolve(undefined)),
    [candidate, item.familyId],
  )
  const charges = data?.open_charges ?? []
  const eligible = charges.filter((c) => c.early_payment?.eligible)
  const charge: OpenCharge | undefined =
    eligible.find((c) => sameAmount(c.early_payment?.net_usd, movementAmount)) ?? eligible[0]
  // Sin cargo elegible se muestra el motivo del primer cargo con información de pronto pago.
  const blocked = charge ? undefined : charges.find((c) => c.early_payment && !c.early_payment.eligible)
  return { candidate, charge, blocked, error, loading: candidate && loading }
}

function EarlyPaymentBox({
  early,
  busy,
  onApprove,
}: {
  early: ReturnType<typeof useEarlyPaymentCharge>
  busy: boolean
  onApprove: (charge: OpenCharge) => void
}) {
  if (!early.candidate) return null
  const quote = early.charge?.early_payment
  return (
    <div className="early-box" aria-label="Pago con descuento por pronto pago">
      <p className="early-box-head">
        <span className="chip chip-attention chip-early">ProntoPago</span>
        <span>El monto pagado coincide con el neto con descuento.</span>
      </p>
      {early.loading && <Loading />}
      {early.error !== undefined && <ErrorNote error={early.error} />}
      {early.charge && quote && (
        <>
          <dl className="early-figures">
            <div>
              <dt>Monto original</dt>
              <dd className="early-original">{money(early.charge.balance_usd)}</dd>
            </div>
            <div>
              <dt>Descuento ({quote.discount_pct} %)</dt>
              <dd>-{money(quote.discount_usd)}</dd>
            </div>
            <div>
              <dt>Neto a aplicar</dt>
              <dd>
                <strong>{money(quote.net_usd)}</strong>
              </dd>
            </div>
          </dl>
          <p className="muted">
            {capitalize(early.charge.concept.toLowerCase())}, {monthName(early.charge.period)}.
          </p>
          <button type="button" className="button" disabled={busy} onClick={() => onApprove(early.charge!)}>
            Aprobar con descuento
          </button>
        </>
      )}
      {!early.loading && early.error === undefined && !early.charge && (
        <p className="muted">
          {early.blocked?.early_payment
            ? `El descuento ya no aplica: ${(EARLY_PAYMENT_REASONS[early.blocked.early_payment.reason_code] ?? early.blocked.early_payment.reason_code).toLowerCase()}.`
            : 'No hay un cargo con descuento vigente. Puedes aprobar el pago sin descuento.'}
        </p>
      )}
    </div>
  )
}

/** La persona decide; el backend valida montos, cargos y movimiento. */
function Decision({ item, onResolved }: { item: ReviewCase; onResolved: (state: string) => void }) {
  const { source } = useSession()
  const [panel, setPanel] = useState<'approve' | 'reject'>()
  const [movementId, setMovementId] = useState(item.candidates[0]?.id ?? '')
  const [allocations, setAllocations] = useState<Record<string, string>>({})
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  // Una clave por contenido: reintentar la misma decisión no la duplica.
  const keys = useMemo(() => new Map<string, string>(), [])
  const movement = item.candidates.find((m) => m.id === movementId)
  const early = useEarlyPaymentCharge(item, movement?.amount)

  async function send(resolution: Resolution) {
    const signature = JSON.stringify(resolution)
    const key = keys.get(signature) ?? uuid()
    keys.set(signature, key)
    setBusy(true)
    setError(undefined)
    try {
      onResolved(await source.resolve(item.id, resolution, key))
    } catch (reason_) {
      setError(reason_)
      setBusy(false)
    }
  }

  function approve(event: FormEvent) {
    event.preventDefault()
    const filled = Object.fromEntries(
      Object.entries(allocations)
        .map(([charge, amount]) => [charge, amount.trim().replace(',', '.')])
        .filter(([, amount]) => amount !== ''),
    )
    void send({ action: 'APPROVE', movementId, allocations: filled })
  }

  function approveWithDiscount(charge: OpenCharge) {
    const net = charge.early_payment?.net_usd
    if (!net || !movementId) return
    void send({
      action: 'APPROVE',
      movementId,
      allocations: { [charge.id]: net },
      applyEarlyPaymentChargeIds: [charge.id],
    })
  }

  return (
    <section className="card decision">
      <h2 className="card-title">¿Qué hacemos con este comprobante?</h2>
      {error !== undefined && <ErrorNote error={error} />}

      <EarlyPaymentBox early={early} busy={busy || !movementId} onApprove={approveWithDiscount} />

      <div className="option">
        <button type="button" className="button" aria-expanded={panel === 'approve'} disabled={busy || item.candidates.length === 0} onClick={() => setPanel(panel === 'approve' ? undefined : 'approve')}>
          Aprobar pago
        </button>
        <p>{item.candidates.length === 0 ? 'No hay un movimiento del banco para aplicar.' : 'Eliges a qué pensiones se aplica el movimiento.'}</p>
      </div>
      <RevealPanel open={panel === 'approve'}>
        <form className="stack panel" onSubmit={approve}>
          {item.candidates.length > 1 && (
            <label className="field">
              Movimiento del banco
              <select value={movementId} onChange={(e) => setMovementId(e.target.value)}>
                {item.candidates.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.reference}, {money(m.amount)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <p>
            Reparte <strong>{money(movement?.amount)}</strong> entre las pensiones pendientes.
          </p>
          {item.charges.length === 0 && <p className="muted">La familia no tiene pensiones pendientes.</p>}
          {item.charges.map((charge) => (
            <label key={charge.id} className="allocation">
              <span>
                {charge.studentCode}, {monthName(charge.period)}
                <small>Saldo {money(charge.balance)}</small>
              </span>
              <input inputMode="decimal" pattern="\d+([.,]\d{1,2})?" placeholder="0.00" value={allocations[charge.id] ?? ''} onChange={(e) => setAllocations({ ...allocations, [charge.id]: e.target.value })} />
            </label>
          ))}
          <button className="button" disabled={busy || !Object.values(allocations).some((v) => v.trim())}>
            Confirmar aprobación
          </button>
        </form>
      </RevealPanel>

      <div className="option">
        <button type="button" className="button button-secondary" disabled={busy} onClick={() => void send({ action: 'REQUEST_RESUBMIT' })}>
          Pedir nuevo envío
        </button>
        <p>Vuelve a recibido y se pide otro comprobante.</p>
      </div>

      <div className="option">
        <button type="button" className="button button-danger" aria-expanded={panel === 'reject'} disabled={busy} onClick={() => setPanel(panel === 'reject' ? undefined : 'reject')}>
          Rechazar comprobante
        </button>
        <p>No se aplica ningún monto.</p>
      </div>
      <RevealPanel open={panel === 'reject'}>
        <form
          className="stack panel"
          onSubmit={(event) => {
            event.preventDefault()
            void send({ action: 'REJECT', reason: reason.trim() })
          }}
        >
          <label className="field">
            Motivo del rechazo
            <textarea required maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <button className="button button-danger" disabled={busy || !reason.trim()}>
            Confirmar rechazo
          </button>
        </form>
      </RevealPanel>
      <p className="card-foot">Nada se aplica sin tu decisión. Queda en el historial.</p>
    </section>
  )
}
