import { useEffect, useState } from 'react'
import type { Confirmation } from '../api/types'
import { capitalize, money, monthName } from '../lib/format'
import { useSession } from '../session'
import { ErrorNote } from './ui'
import '../styles/trazabilidad.css'

const CONCEPTS: Record<string, string> = { PENSION: 'Pensión' }

/** Lo que el representante necesita saber cuando su pago ya se aplicó. */
export function PaymentConfirmation({ receiptId }: { receiptId: string }) {
  const { source } = useSession()
  const [data, setData] = useState<Confirmation>()
  const [error, setError] = useState<unknown>()

  useEffect(() => {
    if (!source.confirmation) return
    let active = true
    source.confirmation(receiptId).then(
      (result) => active && setData(result),
      (reason: unknown) => active && setError(reason),
    )
    return () => {
      active = false
    }
  }, [source, receiptId])

  if (!source.confirmation) return null
  if (error !== undefined) return <ErrorNote error={error} />
  if (!data) return null

  return (
    <div className="confirmation stack">
      <dl>
        <dt>Pago registrado en el banco</dt>
        <dd>{data.paymentDate}</dd>
        <dt>Monto aplicado</dt>
        <dd>{money(data.paid)}</dd>
      </dl>
      <ul aria-label="Pensiones cubiertas">
        {data.allocations.map((a) => (
          <li key={`${a.concept}-${a.period}`}>
            <span>
              {CONCEPTS[a.concept] ?? a.concept} de {monthName(a.period)}
            </span>
            <strong>{money(a.amount)}</strong>
          </li>
        ))}
      </ul>
      <dl>
        <dt>Saldo pendiente</dt>
        <dd>{money(data.balance)}</dd>
        {data.overdueBalance !== '0.00' && (
          <>
            <dt>{capitalize('de ese saldo, vencido')}</dt>
            <dd>{money(data.overdueBalance)}</dd>
          </>
        )}
      </dl>
    </div>
  )
}
