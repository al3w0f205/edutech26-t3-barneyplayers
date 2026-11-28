import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { bank, BANKS } from '../api/bank'
import { carga, type FamilyMatch, type ReceiptAnalysis } from '../api/carga'
import { FilePicker } from '../components/FilePicker'
import { Shell } from '../components/Shell'
import { DemoOnlyNote } from '../components/cobranza'
import { ErrorNote } from '../components/ui'
import { money } from '../lib/format'
import { uuid } from '../lib/id'
import { reasonLabel } from '../lib/labels'
import { useSession } from '../session'

/** Mismo corte que usa el backend: con más de 30 puntos, el comprobante va a revisión. */
const SUSPICIOUS_FROM = 31
const WAITING = ['RECEIVED', 'EXTRACTED']

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** Espera a que n8n lea el comprobante y el backend decida (sin tiempos fijos). */
async function waitForDecision(id: string, previous?: string): Promise<ReceiptAnalysis> {
  let last = await carga.analysis(id)
  for (let i = 0; i < 90 && (WAITING.includes(last.receipt.state) || last.receipt.state === previous); i++) {
    await sleep(1000)
    last = await carga.analysis(id)
  }
  return last
}

export function Cargar() {
  const { session, queue } = useSession()
  const [query, setQuery] = useState('')
  const [matches, setMatches] = useState<FamilyMatch[]>()
  const [family, setFamily] = useState<FamilyMatch>()
  const [students, setStudents] = useState<string[]>([])
  const [file, setFile] = useState<File>()
  const [analysis, setAnalysis] = useState<ReceiptAnalysis>()
  const [step, setStep] = useState<string>()
  const [error, setError] = useState<unknown>()
  const key = useRef(uuid())

  if (session?.mode === 'demo') {
    return (
      <Shell title="Cargar comprobante">
        <DemoOnlyNote />
      </Shell>
    )
  }

  async function search(event: FormEvent) {
    event.preventDefault()
    setError(undefined)
    setStep('Buscando')
    try {
      const found = await carga.findFamilies(query)
      setMatches(found)
      if (found.length === 1) choose(found[0])
    } catch (reason) {
      setError(reason)
    } finally {
      setStep(undefined)
    }
  }

  function choose(next: FamilyMatch) {
    setFamily(next)
    setStudents(next.students.length === 1 ? [next.students[0].code] : [])
    setAnalysis(undefined)
    key.current = uuid()
  }

  async function upload(event: FormEvent) {
    event.preventDefault()
    if (!family || !file || students.length === 0) return
    setError(undefined)
    setAnalysis(undefined)
    try {
      setStep('Subiendo el comprobante')
      const receipt = await carga.upload(family.id, students, file, key.current)
      setStep('La IA está leyendo el comprobante y el modelo revisa si es auténtico')
      setAnalysis(await waitForDecision(receipt.id))
      queue.reload()
    } catch (reason) {
      setError(reason)
    } finally {
      setStep(undefined)
    }
  }

  function restart() {
    setFamily(undefined)
    setMatches(undefined)
    setQuery('')
    setFile(undefined)
    setStudents([])
    setAnalysis(undefined)
    setError(undefined)
    key.current = uuid()
  }

  return (
    <Shell title="Cargar comprobante">
      <section className="card">
        <h2 className="card-title">1. ¿De qué familia es?</h2>
        <form className="card-body stack" onSubmit={search}>
          <p className="muted">
            El representante te envió el comprobante por WhatsApp o correo. Busca su familia por código (REP-205), por el
            código de un estudiante (EST-241) o por nombre.
          </p>
          <div className="button-row">
            <input
              aria-label="Familia, estudiante o nombre"
              required
              minLength={2}
              maxLength={40}
              value={query}
              placeholder="REP-205, EST-241 o Yupa"
              onChange={(e) => setQuery(e.target.value)}
            />
            <button className="button fit" disabled={step !== undefined}>
              Buscar
            </button>
          </div>
          {matches?.length === 0 && <p className="empty">No se encontró ninguna familia.</p>}
          {matches && matches.length > 1 && (
            <div className="button-row">
              {matches.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  className={m.id === family?.id ? 'button fit' : 'button button-secondary fit'}
                  onClick={() => choose(m)}
                >
                  {m.code} · {m.guardian}
                </button>
              ))}
            </div>
          )}
        </form>
      </section>

      {family && (
        <section className="card">
          <h2 className="card-title">
            2. Comprobante de {family.code} · {family.guardian}
          </h2>
          <form className="card-body stack" onSubmit={upload}>
            <fieldset className="stack" disabled={step !== undefined}>
              <legend>¿Qué estudiantes paga?</legend>
              {family.students.map((s) => (
                <label key={s.code} className="check">
                  <input
                    type="checkbox"
                    checked={students.includes(s.code)}
                    onChange={(e) =>
                      setStudents(
                        family.students.map((x) => x.code).filter((c) => (c === s.code ? e.target.checked : students.includes(c))),
                      )
                    }
                  />
                  {s.code} · {s.name}
                </label>
              ))}
              <label className="field">
                Imagen o PDF del comprobante
                <FilePicker
                  accept="image/png,image/jpeg,image/webp,application/pdf"
                  file={file}
                  action="Seleccionar archivo"
                  onChange={(next) => {
                    setFile(next)
                    setAnalysis(undefined)
                    key.current = uuid()
                  }}
                />
              </label>
            </fieldset>
            <button className="button fit" disabled={step !== undefined || !file || students.length === 0}>
              Cargar y verificar
            </button>
          </form>
        </section>
      )}

      {step && (
        <p className="note" role="status">
          {step}…
        </p>
      )}
      {error !== undefined && <ErrorNote error={error} />}
      {analysis && <Result analysis={analysis} onChange={setAnalysis} onRestart={restart} />}
    </Shell>
  )
}

function Result({
  analysis,
  onChange,
  onRestart,
}: {
  analysis: ReceiptAnalysis
  onChange: (next: ReceiptAnalysis) => void
  onRestart: () => void
}) {
  const { queue } = useSession()
  const e = analysis.extraction
  const state = analysis.receipt.state
  const score = analysis.fraud_score
  const suspicious = score !== null && score >= SUSPICIOUS_FROM
  const [form, setForm] = useState({
    bank: BANKS.includes(e.bank ?? '') ? (e.bank as string) : BANKS[0],
    reference: e.reference ?? '',
    date: e.date ?? '',
    amount: e.amount ?? '',
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const key = useRef(uuid())

  // El OCR no devolvió nada (por ejemplo, Gemini saturado): se puede volver a leer.
  const unread = state === 'NEEDS_REVIEW' && Number(analysis.confidence ?? 0) === 0

  async function retry() {
    setBusy(true)
    setError(undefined)
    try {
      await carga.retryOcr(analysis.receipt.id)
      onChange(await waitForDecision(analysis.receipt.id))
      queue.reload()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      await bank.addMovement(
        { ...form, amount: form.amount.replace(',', '.'), student_code: analysis.receipt.student_codes[0] },
        key.current,
      )
      onChange(await waitForDecision(analysis.receipt.id, 'PENDING_STATEMENT'))
      queue.reload()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2 className="card-title">3. Resultado</h2>
      <div className="card-body stack">
        <div className="sim-grid">
          <div className="scenario">
            <span>Lo que leyó la IA</span>
            <small>Banco: {e.bank ?? 'no se leyó'}</small>
            <small>Referencia: {e.reference ?? 'no se leyó'}</small>
            <small>Fecha: {e.date ?? 'no se leyó'}</small>
            <small>Monto: {e.amount ? money(e.amount) : 'no se leyó'}</small>
            {e.sender && <small>Ordenante: {e.sender}</small>}
          </div>
          <div className={suspicious ? 'scenario' : 'scenario scenario-best'}>
            <span>¿Es auténtico? (modelo de ML)</span>
            <strong className={suspicious ? 'loss' : undefined}>
              {score === null ? 'Sin puntaje' : suspicious ? `Sospechoso · ${score}/100` : `Parece auténtico · ${score}/100`}
            </strong>
            {analysis.fraud_reasons.map((r, i) => (
              <small key={r.code ?? i}>{r.texto ?? r.code}</small>
            ))}
            {score !== null && analysis.fraud_reasons.length === 0 && <small>Sin señales de alteración.</small>}
          </div>
        </div>

        {state === 'MATCHED' && (
          <p className="note note-done" role="status">
            Pago verificado y aplicado al estado de cuenta. Al representante le llega el correo de confirmación.
          </p>
        )}

        {unread && (
          <div className="note" role="status">
            <p>La IA no pudo leer el comprobante (el servicio de lectura no respondió). Puedes volver a intentarlo.</p>
            {error !== undefined && <ErrorNote error={error} />}
            <button type="button" className="button fit" disabled={busy} onClick={retry}>
              {busy ? 'Leyendo' : 'Volver a leer con la IA'}
            </button>
          </div>
        )}

        {state === 'NEEDS_REVIEW' && !unread && (
          <div className="note" role="status">
            <p>
              Va a revisión: {analysis.reasons.map(reasonLabel).join(', ') || 'requiere una persona'}. Nada se aplica sin tu
              decisión.
            </p>
            <Link className="button fit" to={`/revision/${analysis.receipt.id}`}>
              Abrir el caso en la cola de revisión
            </Link>
          </div>
        )}

        {state === 'REJECTED' && <p className="note">El comprobante fue rechazado.</p>}

        {WAITING.includes(state) && (
          <p className="note">La lectura está tardando más de lo normal. Revisa el caso en la cola en unos minutos.</p>
        )}

        {state === 'PENDING_STATEMENT' && (
          <form className="stack" onSubmit={confirm}>
            <p className="note">
              El comprobante no muestra alteraciones. Antes de aplicar el pago, confirma que la transferencia está en la banca en
              línea del colegio: revisa o corrige los datos y confirma.
            </p>
            <fieldset className="sim-grid" disabled={busy}>
              <label className="field">
                Banco
                <select value={form.bank} onChange={(ev) => setForm({ ...form, bank: ev.target.value })}>
                  {BANKS.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Referencia
                <input required value={form.reference} onChange={(ev) => setForm({ ...form, reference: ev.target.value })} />
              </label>
              <label className="field">
                Fecha
                <input type="date" required value={form.date} onChange={(ev) => setForm({ ...form, date: ev.target.value })} />
              </label>
              <label className="field">
                Monto (USD)
                <input required inputMode="decimal" value={form.amount} onChange={(ev) => setForm({ ...form, amount: ev.target.value })} />
              </label>
            </fieldset>
            {error !== undefined && <ErrorNote error={error} />}
            <button className="button fit" disabled={busy}>
              {busy ? 'Aplicando' : 'Lo vi en la banca: confirmar pago'}
            </button>
          </form>
        )}

        <button type="button" className="button button-secondary fit" onClick={onRestart}>
          Cargar otro comprobante
        </button>
      </div>
    </section>
  )
}
