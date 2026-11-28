import { useState } from 'react'
import { request } from '../api/http'
import { money } from '../lib/format'
import { uuid } from '../lib/id'
import { useLoad } from '../lib/useLoad'
import { ErrorNote, Loading } from './ui'

interface Plan {
  id: string
  state: string
  total: string
  paid: string
  pending: string
  accepted_at: string | null
  installments: { due_date: string; amount: string; pending: string }[]
}

/** Planes que colecturía ya aprobó: la familia los acepta y ve cuánto le falta. */
export function FamilyPlans({ familyId }: { familyId: string }) {
  const [version, setVersion] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const { data, error: loadError, loading } = useLoad(
    () => request<Plan[]>(`/families/${familyId}/payment-plans`),
    [familyId, version],
  )
  const plans = (data ?? []).filter((plan) => plan.state === 'APPROVED')

  async function accept(id: string) {
    setBusy(true)
    setError(undefined)
    try {
      await request(`/payment-plans/${id}/accept`, { method: 'POST', idempotencyKey: uuid() })
      setVersion((v) => v + 1)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Loading />
  if (loadError !== undefined) return <ErrorNote error={loadError} />
  return (
    <>
      {plans.map((plan) => (
        <section key={plan.id} className="card card-body stack" aria-label="Plan de pago">
          <h2>Plan de pago</h2>
          <p>
            Falta <strong>{money(plan.pending)}</strong> de {money(plan.total)}. Pagado: {money(plan.paid)}.
          </p>
          <ol className="steps">
            {plan.installments.map((part) => (
              <li key={part.due_date}>
                {part.due_date.split('-').reverse().join('/')}: {money(part.amount)}
                {part.pending !== part.amount && `, falta ${money(part.pending)}`}
              </li>
            ))}
          </ol>
          {plan.accepted_at ? (
            <p className="note" role="status">
              Aceptaste este plan.
            </p>
          ) : (
            <button type="button" className="button" disabled={busy} onClick={() => accept(plan.id)}>
              {busy ? 'Guardando' : 'Acepto este plan'}
            </button>
          )}
          {error !== undefined && <ErrorNote error={error} />}
        </section>
      ))}
    </>
  )
}
