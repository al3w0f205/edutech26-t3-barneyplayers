import { motion } from 'motion/react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError } from '../api/http'
import { GOOGLE_LOGIN_ENABLED } from '../api/staff-auth'
import BlurText from '../components/react-bits/BlurText'
import { ErrorNote, Loading, Logo } from '../components/ui'
import { useSession } from '../session'

export function Login() {
  const { login, loginGoogle, verifyMfa, session, restoring, enterDemo } = useSession()
  const navigate = useNavigate()
  const [query, setQuery] = useSearchParams()
  const [needsMfa, setNeedsMfa] = useState(query.get('mfa') === '1')
  const [appCode, setAppCode] = useState('')
  const [emailCode, setEmailCode] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const [retryUntil, setRetryUntil] = useState(0)

  useEffect(() => {
    if (!restoring && query.get('google') === '1' && session?.mode === 'live') {
      navigate('/', { replace: true })
    }
  }, [navigate, query, restoring, session])

  useEffect(() => {
    if (!retryUntil) return
    const timeout = window.setTimeout(() => setRetryUntil(0), Math.max(0, retryUntil - Date.now()))
    return () => window.clearTimeout(timeout)
  }, [retryUntil])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      if (needsMfa) {
        await verifyMfa(appCode, emailCode)
        navigate('/', { replace: true })
      } else if (await login(email.trim(), password) === 'mfa_required') {
        setPassword('')
        setNeedsMfa(true)
        setQuery({ mfa: '1' }, { replace: true })
      } else {
        navigate('/', { replace: true })
      }
    } catch (reason) {
      setError(reason)
      if (reason instanceof ApiError && reason.status === 429 && reason.retryAfter) {
        setRetryUntil(Date.now() + reason.retryAfter * 1000)
      }
    } finally {
      setBusy(false)
    }
  }

  function restart() {
    setNeedsMfa(false)
    setAppCode('')
    setEmailCode('')
    setError(undefined)
    setQuery({}, { replace: true })
  }

  const disabled = busy || restoring || retryUntil > 0

  return (
    <div className="login">
      <motion.main
        className="login-form"
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      >
        <Logo subtitle="Conciliación escolar inteligente" />
        <div>
          <h1>{needsMfa ? 'Verifica tu acceso' : 'Iniciar sesión'}</h1>
          {needsMfa && <p className="muted">Introduce el código de tu app autenticadora y el que enviamos a tu correo institucional.</p>}
        </div>
        {restoring && query.get('google') === '1' && <Loading />}
        {!restoring && query.get('google') === '1' && !session &&
          <ErrorNote error={new ApiError('GOOGLE_LOGIN_FAILED', 401)} />}
        {query.has('google_error') &&
          <ErrorNote error={new ApiError(query.get('google_error') ?? 'GOOGLE_LOGIN_FAILED', 401)} />}
        {needsMfa ? (
          <form onSubmit={submit} className="stack">
            <label className="field">
              Código de la app autenticadora
              <input autoFocus type="text" inputMode="numeric" autoComplete="off" required
                pattern="[0-9]{6}" maxLength={6} value={appCode}
                onChange={(event) => setAppCode(event.target.value.replace(/\D/g, ''))} />
            </label>
            <label className="field">
              Código del correo institucional
              <input type="text" inputMode="numeric" autoComplete="one-time-code" required
                pattern="[0-9]{8}" maxLength={8} value={emailCode}
                onChange={(event) => setEmailCode(event.target.value.replace(/\D/g, ''))} />
            </label>
            {error !== undefined && <ErrorNote error={error} />}
            <button className="button" disabled={disabled || appCode.length !== 6 || emailCode.length !== 8}>
              {busy ? 'Verificando' : 'Verificar códigos'}
            </button>
            <button type="button" className="button button-secondary" disabled={busy} onClick={restart}>
              Volver al inicio de sesión
            </button>
          </form>
        ) : (
          <>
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
              <button className="button" disabled={disabled}>
                {busy ? 'Entrando' : 'Iniciar sesión'}
              </button>
            </form>
            {GOOGLE_LOGIN_ENABLED && (
              <button type="button" className="button button-secondary" disabled={disabled} onClick={loginGoogle}>
                Continuar con Google
              </button>
            )}
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || restoring}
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
          </>
        )}
      </motion.main>
      <aside className="login-panel">
        <BlurText
          text="Cada transferencia se compara con el extracto del banco antes de aplicarse."
          className="login-claim"
          animateBy="words"
          direction="bottom"
          delay={45}
          stepDuration={0.28}
          blur={6}
          distance={14}
          trigger="load"
        />
        <motion.p
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: 0.35, ease: [0.22, 1, 0.36, 1] }}
        >
          Los casos dudosos los decide una persona.
        </motion.p>
      </aside>
    </div>
  )
}
