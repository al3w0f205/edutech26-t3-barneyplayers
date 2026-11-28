import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { request } from '../api/http'
import { ErrorNote, Logo } from '../components/ui'

/** Canjea el código de un solo uso: activa una invitación o restablece la contraseña. */
export function Acceso() {
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<unknown>()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      await request('/auth/staff-access', { method: 'POST', json: { token: code.trim(), password } })
      setDone(true)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mobile">
      <header>
        <Logo subtitle="Acceso institucional" />
      </header>
      <main className="stack">
        <h1>Activar o recuperar acceso</h1>
        {done ? (
          <p className="note note-done" role="status">
            Contraseña guardada. Ya puedes iniciar sesión.
          </p>
        ) : (
          <form className="card card-body stack" onSubmit={submit}>
            <label className="field">
              Código de un solo uso
              <input required minLength={43} maxLength={128} autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} />
              <small>Pídelo a la administración del colegio. Vence en 30 minutos.</small>
            </label>
            <label className="field">
              Contraseña nueva
              <input type="password" required minLength={15} maxLength={128} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
              <small>Mínimo 15 caracteres.</small>
            </label>
            {error !== undefined && <ErrorNote error={error} />}
            <button className="button" disabled={busy}>
              {busy ? 'Guardando' : 'Guardar contraseña'}
            </button>
          </form>
        )}
        <Link to="/login">Volver a iniciar sesión</Link>
      </main>
    </div>
  )
}
