import { useRef, useState, type FormEvent } from 'react'
import { bank, BANKS, type StatementResult } from '../api/bank'
import type { ImportResult } from '../api/types'
import { FilePicker } from '../components/FilePicker'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading } from '../components/ui'
import { dateTime } from '../lib/format'
import { uuid } from '../lib/id'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

export function Extractos() {
  const { source, session, queue } = useSession()
  const [file, setFile] = useState<File>()
  const [result, setResult] = useState<ImportResult>()
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)
  const key = useRef(uuid())
  const list = useLoad(() => source.statements(), [source, version])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    setBusy(true)
    setError(undefined)
    setResult(undefined)
    try {
      setResult(await source.uploadStatement(file, key.current))
      key.current = uuid()
      setVersion((v) => v + 1)
      queue.reload()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  const canWrite = session?.role !== 'DIRECCION'
  const live = session?.mode === 'live'
  function refresh() {
    setVersion((v) => v + 1)
    queue.reload()
  }

  return (
    <Shell title="Extractos">
      {canWrite && live && <MovementForm onDone={refresh} />}
      {canWrite && live && <DemoStatements onDone={refresh} />}
      {canWrite && (
        <section className="card">
          <h2 className="card-title">Importar extracto bancario</h2>
          <form className="card-body stack" onSubmit={submit}>
            <label className="field">
              Archivo CSV del banco
              <FilePicker
                accept=".csv,text/csv"
                file={file}
                action="Seleccionar CSV"
                onChange={(next) => {
                  setFile(next)
                  key.current = uuid()
                }}
              />
            </label>
            {error !== undefined && <ErrorNote error={error} />}
            {result && (
              <p className="note note-done" role="status">
                Movimientos nuevos: {result.inserted}. Repetidos: {result.duplicates}. Filas con error: {result.invalid}.
              </p>
            )}
            <button className="button fit" disabled={busy || !file}>
              {busy ? 'Importando' : 'Importar extracto'}
            </button>
          </form>
        </section>
      )}
      <section className="card">
        <h2 className="card-title">Extractos importados</h2>
        {list.loading && <Loading />}
        {list.error !== undefined && <ErrorNote error={list.error} />}
        {list.data?.length === 0 && <p className="empty">No hay extractos importados.</p>}
        {list.data && list.data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Banco</th>
                  <th>Desde</th>
                  <th>Hasta</th>
                  <th>Importado</th>
                </tr>
              </thead>
              <tbody>
                {list.data.map((s) => (
                  <tr key={s.id}>
                    <td>{s.bank}</td>
                    <td>{s.dateFrom ?? 'Sin dato'}</td>
                    <td>{s.dateTo ?? 'Sin dato'}</td>
                    <td>{s.createdAt ? dateTime(s.createdAt) : 'Sin dato'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </Shell>
  )
}

function resultText(result: StatementResult) {
  const parts = [`Movimientos nuevos: ${result.inserted}`]
  if (result.duplicates_ignored) parts.push(`ya estaban: ${result.duplicates_ignored}`)
  parts.push(`comprobantes conciliados ahora: ${result.matched_now}`)
  return `${parts.join('. ')}.`
}

const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'America/Guayaquil' })
/** Fecha valor: una transferencia de fin de semana se acredita hasta 3 días después. */
const latestDate = () => new Date(Date.now() + 3 * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Guayaquil' })

/** Lo que antes era `demo_en_vivo --fase movimiento`: el movimiento real, copiado del banco. */
function MovementForm({ onDone }: { onDone: () => void }) {
  const empty = { bank: BANKS[0], reference: '', date: today(), amount: '', student_code: '' }
  const [form, setForm] = useState(empty)
  const [result, setResult] = useState<StatementResult>()
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const key = useRef(uuid())

  function change(next: Partial<typeof form>) {
    setForm({ ...form, ...next })
    key.current = uuid()
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    setResult(undefined)
    try {
      setResult(
        await bank.addMovement(
          {
            bank: form.bank,
            reference: form.reference.trim(),
            date: form.date,
            amount: form.amount.replace(',', '.'),
            student_code: form.student_code.trim().toUpperCase() || undefined,
          },
          key.current,
        ),
      )
      setForm(empty)
      key.current = uuid()
      onDone()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2 className="card-title">Registrar movimiento del banco</h2>
      <form className="card-body stack" onSubmit={submit}>
        <p className="muted">
          Copia la transferencia tal como aparece en la banca en línea del colegio. Los comprobantes que
          esperaban ese movimiento se concilian al guardarlo.
        </p>
        <fieldset className="sim-grid" disabled={busy}>
          <label className="field">
            Banco
            <select value={form.bank} onChange={(e) => change({ bank: e.target.value })}>
              {BANKS.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Referencia
            <input
              required
              maxLength={60}
              pattern="[0-9A-Za-z .\-/]+"
              value={form.reference}
              onChange={(e) => change({ reference: e.target.value })}
            />
          </label>
          <label className="field">
            Fecha
            <input type="date" required max={latestDate()} value={form.date} onChange={(e) => change({ date: e.target.value })} />
          </label>
          <label className="field">
            Monto (USD)
            <input
              required
              inputMode="decimal"
              pattern="[0-9]+([.,][0-9]{1,2})?"
              placeholder="0.00"
              value={form.amount}
              onChange={(e) => change({ amount: e.target.value })}
            />
          </label>
          <label className="field">
            Código del estudiante (opcional)
            <input
              maxLength={20}
              placeholder="EST-241"
              value={form.student_code}
              onChange={(e) => change({ student_code: e.target.value })}
            />
          </label>
        </fieldset>
        {error !== undefined && <ErrorNote error={error} />}
        {result && (
          <p className="note note-done" role="status">
            {resultText(result)}
          </p>
        )}
        <button className="button fit" disabled={busy}>
          {busy ? 'Guardando' : 'Guardar y cruzar'}
        </button>
      </form>
    </section>
  )
}

function DemoStatements({ onDone }: { onDone: () => void }) {
  const [result, setResult] = useState<string>()
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState<string>()

  async function load(day: 'dia1' | 'dia2') {
    setBusy(day)
    setError(undefined)
    setResult(undefined)
    try {
      setResult(resultText(await bank.loadDemo(day)))
      onDone()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(undefined)
    }
  }

  return (
    <section className="card">
      <h2 className="card-title">Extractos de la demo</h2>
      <div className="card-body stack">
        <p className="muted">Extractos sintéticos del colegio de prueba. Cargarlos dos veces no duplica movimientos.</p>
        <div className="button-row">
          <button type="button" className="button fit" disabled={busy !== undefined} onClick={() => load('dia1')}>
            {busy === 'dia1' ? 'Cargando' : 'Cargar extracto del día 1'}
          </button>
          <button type="button" className="button fit" disabled={busy !== undefined} onClick={() => load('dia2')}>
            {busy === 'dia2' ? 'Cargando' : 'Cargar extracto del día 2'}
          </button>
        </div>
        {error !== undefined && <ErrorNote error={error} />}
        {result && (
          <p className="note note-done" role="status">
            {result}
          </p>
        )}
      </div>
    </section>
  )
}
