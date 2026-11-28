import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { cobranza } from '../api/cobranza'
import { request } from '../api/http'
import type { ReceiptStatus } from '../api/types'
import { FamilyChat } from '../components/FamilyChat'
import { FamilyPlans } from '../components/FamilyPlans'
import { PaymentConfirmation } from '../components/PaymentConfirmation'
import { FilePicker } from '../components/FilePicker'
import { ErrorNote, Logo, StateChip } from '../components/ui'
import { capitalize, dateShort, money, monthName } from '../lib/format'
import { uuid } from '../lib/id'
import { useLoad } from '../lib/useLoad'
import { STAFF, useSession } from '../session'

const STEPS = ['Recibido', 'Leído', 'Comprobación en el banco', 'Aplicado']
const MAX_BYTES = 10 * 1024 * 1024

export function Enviar() {
  const { session, loginGuardian, logout } = useSession()
  const staff = session !== null && STAFF.includes(session.role)

  return (
    <div className="mobile">
      <header>
        <Logo subtitle="Portal de representantes" />
        {session?.mode === 'demo' && <span className="demo-flag">Datos simulados</span>}
      </header>
      <main className="stack">
        <h1>Enviar comprobante</h1>
        {session?.mode === 'live' && session.role === 'GUARDIAN' && session.familyId && (
          <EarlyPaymentOffer familyId={session.familyId} />
        )}
        {session ? <Upload staff={staff} /> : <Access onSubmit={loginGuardian} />}
        {session?.mode === 'live' && session.role === 'GUARDIAN' && session.familyId && (
          <FamilyPlans familyId={session.familyId} />
        )}
        {session?.mode === 'live' && session.role === 'GUARDIAN' && <FamilyChat />}
        <section className="card card-body">
          <h2>Qué pasa después</h2>
          <ol className="steps">
            {STEPS.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <p className="muted">Si algo no coincide, lo revisa una persona.</p>
        </section>
        {staff ? (
          <Link to="/">Volver al inicio</Link>
        ) : session ? (
          <button type="button" className="button button-secondary" onClick={logout}>
            Cerrar sesión
          </button>
        ) : (
          <Link to="/login">Soy del colegio</Link>
        )}
      </main>
    </div>
  )
}

/** Cargos con descuento por pronto pago vigente. Los montos los calcula el backend. */
function EarlyPaymentOffer({ familyId }: { familyId: string }) {
  const { data } = useLoad(() => cobranza.overview(familyId), [familyId])
  const offers = (data?.open_charges ?? []).filter((c) => c.early_payment?.eligible)
  // Un fallo al cargar la ficha no impide enviar el comprobante: simplemente no se muestra la oferta.
  if (offers.length === 0) return null
  return (
    <>
      {offers.map((charge) => {
        const quote = charge.early_payment!
        return (
          <section key={charge.id} className="card card-body stack early-offer" aria-label="Descuento por pronto pago">
            <span className="chip chip-attention chip-early">ProntoPago</span>
            <h2>
              Paga antes del {dateShort(quote.cutoff_date)} y ahorra {money(quote.discount_usd)}
            </h2>
            <p className="muted">
              {capitalize(charge.concept.toLowerCase())}, {monthName(charge.period)}. Descuento del {quote.discount_pct} %.
            </p>
            <dl className="early-figures">
              <div>
                <dt>Monto original</dt>
                <dd className="early-original">{money(charge.balance_usd)}</dd>
              </div>
              <div>
                <dt>Ahorras</dt>
                <dd className="early-saving">{money(quote.discount_usd)}</dd>
              </div>
              <div>
                <dt>Fecha límite</dt>
                <dd>{dateShort(quote.cutoff_date)}</dd>
              </div>
            </dl>
            <p>
              Monto exacto a transferir
              <br />
              <span className="early-amount">{money(quote.net_usd)}</span>
            </p>
            <p className="muted">
              Transfiere exactamente ese valor y envía el comprobante aquí. El descuento se confirma al conciliar tu pago con el banco.
            </p>
          </section>
        )
      })}
    </>
  )
}

function Access({ onSubmit }: { onSubmit: (code: string) => Promise<unknown> }) {
  const { enterDemo } = useSession()
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      await onSubmit(code.trim())
    } catch (reason) {
      setError(reason)
      setBusy(false)
    }
  }

  return (
    <form className="card card-body stack" onSubmit={submit}>
      <label className="field">
        Código de acceso
        <input required autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} />
      </label>
      <p className="muted">Pídelo a colecturía. Sirve una sola vez y vence en 15 minutos.</p>
      {error !== undefined && <ErrorNote error={error} />}
      <button className="button" disabled={busy}>
        Continuar
      </button>
      <button type="button" className="button button-secondary" onClick={enterDemo}>
        Probar con datos simulados
      </button>
    </form>
  )
}

function Upload({ staff }: { staff: boolean }) {
  const { session, source, queue } = useSession()
  const [familyCode, setFamilyCode] = useState('')
  const [students, setStudents] = useState('')
  const [file, setFile] = useState<File>()
  const [sent, setSent] = useState<ReceiptStatus>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const [problem, setProblem] = useState('')
  const [consent, setConsent] = useState(false)
  const key = useRef(uuid())
  const changed = () => {
    key.current = uuid()
    setProblem('')
  }

  async function familyId(): Promise<string | null> {
    if (!staff) return session?.familyId ?? null
    if (session?.mode === 'demo') return familyCode
    const found = await request<{ id: string; code: string }[]>(`/families?search=${encodeURIComponent(familyCode)}`)
    return found.find((f) => f.code === familyCode)?.id ?? null
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    if (file.size > MAX_BYTES) {
      setProblem('El archivo supera los 10 MB.')
      return
    }
    setBusy(true)
    setError(undefined)
    try {
      const family = await familyId()
      if (!family) {
        setProblem('No se encontró ese código de representante.')
        return
      }
      setSent(await source.uploadReceipt(family, students.trim().toUpperCase(), file, key.current))
      queue.reload()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  async function refresh() {
    if (!sent) return
    try {
      setSent(await source.receipt(sent.id))
    } catch (reason) {
      setError(reason)
    }
  }

  if (sent) {
    return (
      <section className="card card-body stack" role="status">
        <h2>{sent.state === 'MATCHED' ? 'Tu pago se aplicó' : 'Comprobante enviado'}</h2>
        <StateChip state={sent.state} />
        {sent.state === 'MATCHED' && <PaymentConfirmation receiptId={sent.id} />}
        {error !== undefined && <ErrorNote error={error} />}
        <button type="button" className="button" onClick={() => void refresh()}>
          Actualizar estado
        </button>
        <button
          type="button"
          className="button button-secondary"
          onClick={() => {
            setSent(undefined)
            setFile(undefined)
            changed()
          }}
        >
          Enviar otro
        </button>
      </section>
    )
  }

  return (
    <form className="card card-body stack" onSubmit={submit}>
      {staff && (
        <label className="field">
          Código de representante
          <input required pattern="[Rr][Ee][Pp]-\d{3}" placeholder="REP-000" value={familyCode} onChange={(e) => { setFamilyCode(e.target.value.toUpperCase()); changed() }} />
        </label>
      )}
      <label className="field">
        Código de estudiante
        <input required placeholder="EST-000" value={students} onChange={(e) => { setStudents(e.target.value); changed() }} />
        <small>Si son varios, sepáralos con coma.</small>
      </label>
      <label className="field">
        Foto o PDF del comprobante
        <FilePicker accept="image/png,image/jpeg,application/pdf" file={file} action="Elegir archivo" onChange={(next) => { setFile(next); changed() }} />
        <small>Máximo 10 MB.</small>
      </label>
      <label className="check">
        <input type="checkbox" required checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>
          {staff
            ? 'La familia autorizó usar los datos de este comprobante para registrar su pago.'
            : 'Autorizo usar los datos de este comprobante para registrar mi pago.'}
        </span>
      </label>
      <p className="muted">La imagen se elimina a los 30 días de resuelto el comprobante.</p>
      {problem && (
        <p className="note note-error" role="alert">
          {problem}
        </p>
      )}
      {error !== undefined && <ErrorNote error={error} />}
      <button className="button" disabled={busy}>
        {busy ? 'Enviando' : 'Enviar comprobante'}
      </button>
    </form>
  )
}
