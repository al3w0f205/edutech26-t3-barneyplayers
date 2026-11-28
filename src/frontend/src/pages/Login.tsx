import { motion } from 'motion/react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { ApiError } from '../api/http'
import { googleStartUrl } from '../api/login-navigation'
import BlurText from '../components/react-bits/BlurText'
import { ErrorNote, Icon, Logo } from '../components/ui'
import { SCHOOL_ID, useSession } from '../session'

function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62z" />
      <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.33-1.58-5.04-3.71H.96v2.33A9 9 0 0 0 9 18z" />
      <path fill="#FBBC05" d="M3.96 10.71a5.41 5.41 0 0 1 0-3.42V4.96H.96a9 9 0 0 0 0 8.08l3-2.33z" />
      <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58A9 9 0 0 0 .96 4.96l3 2.33C4.67 5.16 6.66 3.58 9 3.58z" />
    </svg>
  )
}

export function Login() {
  const { session, login, verifyMfa, enterDemo } = useSession()
  const [params, setParams] = useSearchParams()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [mfa, setMfa] = useState(params.get('mfa') === '1')
  const [appCode, setAppCode] = useState('')
  const [emailCode, setEmailCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(() => {
    // El backend vuelve con ?error=CODIGO; ?google=1 sin sesión significa que la cookie no llegó.
    const code = params.get('error') ?? (params.has('google') ? 'GOOGLE_LOGIN_FAILED' : null)
    return code ? new ApiError(code, 0) : undefined
  })

  const [blocked, setBlocked] = useState(false)
  useEffect(() => {
    const seconds = error instanceof ApiError ? error.retryAfter : undefined
    setBlocked(seconds !== undefined)
    if (seconds === undefined) return
    const timer = window.setTimeout(() => setBlocked(false), seconds * 1000)
    return () => window.clearTimeout(timer)
  }, [error])

  if (session && !mfa) return <Navigate to={session.role === 'GUARDIAN' ? '/enviar' : '/'} replace />

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(undefined)
    try {
      await action()
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      if (mfa) {
        await verifyMfa(appCode, emailCode)
        setMfa(false)
        return
      }
      if ((await login(email.trim(), password)) === 'mfa') {
        setPassword('')
        setMfa(true)
        setParams({ mfa: '1' }, { replace: true })
      }
    })
  }

  function restart() {
    setMfa(false)
    setAppCode('')
    setEmailCode('')
    setError(undefined)
    setParams({}, { replace: true })
  }

  return (
    <div className="login">
      <motion.main
        className="login-form"
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      >
        <header className="login-column login-brand">
          <Logo subtitle="Conciliación escolar inteligente" />
          <span className="muted">Colegio de demostración</span>
        </header>

        <div className="login-column login-body">
          <div>
            <h1>{mfa ? 'Verifica tu identidad' : 'Iniciar sesión'}</h1>
            <p className="muted">
              {mfa ? 'Escribe el código de tu app autenticadora y el que enviamos a tu correo.' : 'Para el personal de colecturía y dirección.'}
            </p>
          </div>

          {mfa ? (
            <form onSubmit={submit} className="stack">
              <label className="field">
                Código de la app (6 dígitos)
                <input required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={appCode} onChange={(e) => setAppCode(e.target.value)} />
              </label>
              <label className="field">
                Código del correo (8 dígitos)
                <input required inputMode="numeric" pattern="[0-9]{8}" maxLength={8} value={emailCode} onChange={(e) => setEmailCode(e.target.value)} />
              </label>
              {error !== undefined && <ErrorNote error={error} />}
              <button className="button" disabled={busy || blocked}>
                {busy ? 'Verificando' : 'Verificar'}
              </button>
              <button type="button" className="link-button fit" disabled={busy} onClick={restart}>
                Empezar de nuevo
              </button>
            </form>
          ) : (
            <>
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
                <button className="button" disabled={busy || blocked}>
                  {busy ? 'Entrando' : 'Iniciar sesión'}
                </button>
                <button type="button" className="button button-secondary" disabled={busy || blocked} onClick={() => window.location.assign(googleStartUrl(SCHOOL_ID))}>
                  <GoogleMark /> Continuar con Google
                </button>
                <Link className="login-link fit" to="/acceso">
                  Activar cuenta o recuperar contraseña
                </Link>
              </form>

              <div className="login-alt stack">
                <button type="button" className="button button-secondary" onClick={enterDemo}>
                  Ver demostración con datos simulados
                </button>
                <p>
                  ¿Eres representante? <Link to="/enviar">Envía tu comprobante</Link>
                </p>
              </div>
            </>
          )}
        </div>

        <p className="login-column muted">
          Acceso solo para cuentas del colegio. Los códigos de esta demostración no corresponden a personas reales.
        </p>
      </motion.main>

      <aside className="login-panel" aria-labelledby="login-claim">
        <div className="login-panel-inner">
          <div id="login-claim">
            <span className="sr-only">
              Cada transferencia se compara con el extracto del banco antes de aplicarse.
            </span>
            <BlurText
              text="Cada transferencia se compara con el extracto del banco antes de aplicarse."
              className="login-claim"
              animateBy="words"
              direction="bottom"
              delay={20}
              stepDuration={0.18}
              blur={4}
              distance={10}
              trigger="load"
            />
          </div>
          <motion.p
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, delay: 0.28, ease: [0.22, 1, 0.36, 1] }}
          >
            Lo que no coincide llega a colecturía con el motivo y los datos lado a lado.
          </motion.p>

          <motion.figure
            className="login-figure"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.38, delay: 0.38, ease: [0.22, 1, 0.36, 1] }}
          >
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
          </motion.figure>
        </div>
      </aside>
    </div>
  )
}
