import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorNote, Icon, Logo } from '../components/ui'
import { useSession } from '../session'

export function Login() {
  const { login, enterDemo } = useSession()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [help, setHelp] = useState(false)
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
        <header className="login-column login-brand">
          <Logo />
          <span className="muted">Colegio de demostración</span>
        </header>

        <div className="login-column login-body">
          <div>
            <h1>Iniciar sesión</h1>
            <p className="muted">Para el personal de colecturía y dirección.</p>
          </div>

          <form onSubmit={submit} className="stack">
            <label className="field">
              Correo institucional
              <input type="email" name="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="nombre@colegio.edu.ec" />
            </label>
            <div className="field">
              <label htmlFor="password">Contraseña</label>
              <div className="password">
                <input id="password" name="password" type={show ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
                <button type="button" aria-controls="password" aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'} onClick={() => setShow(!show)}>
                  {show ? 'Ocultar' : 'Mostrar'}
                </button>
              </div>
            </div>
            {error !== undefined && <ErrorNote error={error} />}
            <button className="button" disabled={busy}>
              {busy ? 'Entrando' : 'Iniciar sesión'}
            </button>
            <button type="button" className="link-button fit" aria-expanded={help} onClick={() => setHelp(!help)}>
              ¿Olvidaste tu contraseña?
            </button>
            {help && (
              <p className="note" role="status">
                Todavía no se puede recuperar desde aquí. Pide ayuda a la administración del colegio.
              </p>
            )}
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
        </div>

        <p className="login-column muted">
          Acceso solo para cuentas del colegio. Los códigos de esta demostración no corresponden a personas reales.
        </p>
      </main>

      <aside className="login-panel" aria-labelledby="login-claim">
        <div className="login-panel-inner">
          <h2 id="login-claim" className="login-claim">
            Cada transferencia se compara con el extracto del banco antes de aplicarse.
          </h2>
          <p>Lo que no coincide llega a colecturía con el motivo y los datos lado a lado.</p>

          <figure className="login-figure">
            <figcaption>
              <span>Datos simulados, enero 2026</span>
              <strong>22 de 24 movimientos se conciliaron sin intervención</strong>
            </figcaption>
            <div className="ratio" role="img" aria-label="22 de 24 movimientos conciliados, 2 esperan decisión">
              <span style={{ flex: 22 }} />
              <span style={{ flex: 2 }} />
            </div>
            <ul>
              <li>
                <Icon name="check" size={14} /> Conciliados: 22
              </li>
              <li className="waiting">
                <Icon name="pause" size={14} /> Esperan una persona: 2
              </li>
            </ul>
          </figure>
        </div>
      </aside>
    </div>
  )
}
