import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import type { Confirmation } from '../api/types'
import { capitalize, money, monthName } from '../lib/format'
import { useSession } from '../session'
import { AnimatedMetricValue } from './motion'
import { ErrorNote } from './ui'

const EASE = [0.22, 1, 0.36, 1] as const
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
    <motion.div
      className="confirmation stack"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: EASE }}
    >
      <dl>
        <dt>Pago registrado en el banco</dt>
        <dd>{data.paymentDate}</dd>
        <dt>Monto aplicado</dt>
        <dd>
          <AnimatedMetricValue value={data.paid} />
        </dd>
      </dl>
      <ul aria-label="Pensiones cubiertas">
        {data.allocations.map((a, i) => (
          <motion.li
            key={`${a.concept}-${a.period}`}
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.22, delay: 0.18 + i * 0.07, ease: EASE }}
          >
            <span>
              {CONCEPTS[a.concept] ?? a.concept} de {monthName(a.period)}
            </span>
            <strong>{money(a.amount)}</strong>
          </motion.li>
        ))}
      </ul>
      <dl>
        <dt>Saldo pendiente</dt>
        <dd>
          <AnimatedMetricValue value={data.balance} />
        </dd>
        {data.overdueBalance !== '0.00' && (
          <>
            <dt>{capitalize('de ese saldo, vencido')}</dt>
            <dd>{money(data.overdueBalance)}</dd>
          </>
        )}
      </dl>
    </motion.div>
  )
}
