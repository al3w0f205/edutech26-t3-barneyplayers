import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { demo } from './api/demo'
import { ApiError, request, token } from './api/http'
import { live } from './api/live'
import { isStaffAuthReturn } from './api/login-navigation'
import { Loading } from './components/ui'
import type { DataSource, ReviewCase, Role, Session } from './api/types'

const SESSION_KEY = 'edumatch.session'

export function prepareStaffAuthReturn(path: string, search: string) {
  if (!isStaffAuthReturn(path, search)) return
  token.clear()
  sessionStorage.removeItem(SESSION_KEY)
}
// UUID público del colegio sintético (README, sección 9). Configurable al compilar.
export const SCHOOL_ID = import.meta.env.VITE_SCHOOL_ID ?? '900cb965-4e11-55ba-8e09-07281583c7df'
export const STAFF: Role[] = ['ADMIN', 'COLECTURIA', 'DIRECCION']

interface Queue {
  cases: ReviewCase[]
  loading: boolean
  error?: unknown
  reload: () => void
}

interface Value {
  session: Session | null
  source: DataSource
  queue: Queue
  /** Devuelve 'mfa' cuando faltan los dos códigos de verificación. */
  login: (email: string, password: string) => Promise<'ok' | 'mfa'>
  verifyMfa: (appCode: string, emailCode: string) => Promise<void>
  loginGuardian: (code: string) => Promise<Session>
  enterDemo: () => void
  logout: () => void
  logoutError: unknown
}

/** Revoca la cookie del personal en el servidor. */
const endCookieSession = () => request('/auth/logout', { method: 'POST' })

const Context = createContext<Value | null>(null)

function storedDemo(): Session | null {
  try {
    const previous = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null') as Session | null
    return previous?.mode === 'demo' ? previous : null
  } catch {
    return null
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(storedDemo)
  const source = session?.mode === 'demo' ? demo : live

  const save = useCallback((next: Session | null) => {
    if (next?.mode === 'demo') sessionStorage.setItem(SESSION_KEY, JSON.stringify(next))
    else sessionStorage.removeItem(SESSION_KEY)
    setSession(next)
  }, [])

  const expire = useCallback(() => {
    token.clear()
    save(null)
  }, [save])

  useEffect(() => {
    window.addEventListener('edumatch:expired', expire)
    return () => window.removeEventListener('edumatch:expired', expire)
  }, [expire])

  const [logoutError, setLogoutError] = useState<unknown>()
  const logout = useCallback(() => {
    setLogoutError(undefined)
    // Demostración y representantes no usan cookie.
    if (session?.mode !== 'live' || token.get()) return expire()
    // Si el servidor no revocó la cookie, la sesión sigue abierta: hay que decirlo.
    endCookieSession().then(expire, setLogoutError)
  }, [session, expire])

  const start = useCallback(async () => {
    const me = await request<{ role: Role; family_id: string | null }>('/me')
    const next: Session = { mode: 'live', role: me.role, familyId: me.family_id }
    save(next)
    return next
  }, [save])

  // Al cargar (también al volver de Google) se pregunta al servidor quién es.
  const [ready, setReady] = useState(() => storedDemo() !== null)
  useEffect(() => {
    if (ready) return
    const controller = new AbortController()
    request<{ role: Role; family_id: string | null }>('/me', {
      signal: controller.signal,
      quietAuth: true,
    }).then(
      (me) => {
        if (!controller.signal.aborted) save({ mode: 'live', role: me.role, familyId: me.family_id })
      },
      (error: unknown) => {
        if (!controller.signal.aborted && error instanceof ApiError && error.status === 401) expire()
      },
    ).finally(() => {
      if (!controller.signal.aborted) setReady(true)
    })
    return () => controller.abort()
  }, [ready, save, expire])

  const queue = useQueue(source, session !== null && STAFF.includes(session.role) && session.role !== 'DIRECCION')

  const value = useMemo<Value>(
    () => ({
      session,
      source,
      queue,
      async login(email, password) {
        token.clear()
        const result = await request<{ status: string }>('/auth/session', {
          method: 'POST',
          json: { school_id: SCHOOL_ID, email, password },
        })
        if (result.status === 'mfa_required') return 'mfa'
        await start()
        return 'ok'
      },
      async verifyMfa(appCode, emailCode) {
        token.clear()
        await request('/auth/mfa/verify', { method: 'POST', json: { app_code: appCode, email_code: emailCode } })
        await start()
      },
      async loginGuardian(code) {
        token.clear()
        // Una cookie de personal que quedara abierta no debe sobrevivir en este equipo.
        await endCookieSession()
        const result = await request<{ access_token: string }>('/auth/guardian-token', {
          method: 'POST',
          json: { token: code },
        })
        token.set(result.access_token)
        return start()
      },
      enterDemo() {
        token.clear()
        save({ mode: 'demo', role: 'COLECTURIA', familyId: null })
      },
      logout,
      logoutError,
    }),
    [session, source, queue, start, save, logout, logoutError],
  )

  return <Context.Provider value={value}>{ready ? children : <Loading />}</Context.Provider>
}

function useQueue(source: DataSource, enabled: boolean): Queue {
  const [state, setState] = useState<Omit<Queue, 'reload'>>({ cases: [], loading: enabled })
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    if (!enabled) {
      setState({ cases: [], loading: false })
      return
    }
    let active = true
    setState((s) => ({ ...s, loading: true, error: undefined }))
    source.reviewQueue().then(
      (cases) => active && setState({ cases, loading: false }),
      (error: unknown) => active && setState({ cases: [], loading: false, error }),
    )
    return () => {
      active = false
    }
  }, [source, enabled, version])

  return useMemo(() => ({ ...state, reload }), [state, reload])
}

export function useSession(): Value {
  const value = useContext(Context)
  if (!value) throw new Error('SessionProvider ausente')
  return value
}
