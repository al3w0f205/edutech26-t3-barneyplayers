import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorNote, Logo } from '../components/ui'
import { useSession } from '../session'

export function Login() {
  const { login, enterDemo } = useSession()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      const session = await login(email.trim(), password)
      navigate(session.role === 'GUARDIAN' ? '/enviar' : '/')
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <main className="login-form">
        <Logo />
        <div>
          <h1>Iniciar sesión</h1>
          <p className="muted">Colegio de demostración</p>
        </div>
        <form onSubmit={submit} className="stack">
          <label className="field">
            Correo institucional
            <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="nombre@colegio.edu.ec" />
          </label>
          <div className="field">
            <label htmlFor="password">Contraseña</label>
            <div className="input-group">
              <input id="password" type={show ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
              <button type="button" className="button button-secondary" aria-pressed={show} onClick={() => setShow(!show)}>
                {show ? 'Ocultar' : 'Mostrar'}
              </button>
            </div>
          </div>
          {error !== undefined && <ErrorNote error={error} />}
          <button className="button" disabled={busy}>
            {busy ? 'Entrando' : 'Iniciar sesión'}
          </button>
        </form>
        <button
          type="button"
          className="button button-secondary"
          onClick={() => {
            enterDemo()
            navigate('/')
          }}
        >
          Ver demostración con datos simulados
        </button>
        <p className="login-alt">
          ¿Eres representante? <Link to="/enviar">Envía tu comprobante</Link>
        </p>
      </main>
      <aside className="login-panel">
        <p className="login-claim">Cada transferencia se compara con el extracto del banco antes de aplicarse.</p>
        <p>Los casos dudosos los decide una persona.</p>
      </aside>
    </div>
  )
}
