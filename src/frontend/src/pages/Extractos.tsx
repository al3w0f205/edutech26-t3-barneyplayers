import { useRef, useState, type FormEvent } from 'react'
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

  return (
    <Shell title="Extractos">
      {session?.role !== 'DIRECCION' && (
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
