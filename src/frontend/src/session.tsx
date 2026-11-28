import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { demo } from './api/demo'
import { ApiError, request, token } from './api/http'
import { live } from './api/live'
import { googleStartUrl, loadSession, startStaffLogin, verifyStaffCodes } from './api/staff-auth'
import type { DataSource, ReviewCase, Role, Session } from './api/types'

const SESSION_KEY = 'edumatch.session'
export const STAFF: Role[] = ['ADMIN', 'COLECTURIA', 'DIRECCION']

interface Queue {
  cases: ReviewCase[]
  loading: boolean
  error?: unknown
  reload: () => void
}

interface Value {
  session: Session | null
  restoring: boolean
  logoutError: unknown
  source: DataSource
  queue: Queue
  login: (email: string, password: string) => Promise<'authenticated' | 'mfa_required'>
  loginGoogle: () => void
  verifyMfa: (appCode: string, emailCode: string) => Promise<void>
  loginGuardian: (code: string) => Promise<Session>
  enterDemo: () => void
  logout: () => void
}

const Context = createContext<Value | null>(null)

function storedDemo(): Session | null {
  try {
    const query = new URLSearchParams(window.location.search)
    if (query.has('google') || query.has('mfa')) {
      return null
    }
    const previous = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null') as Session | null
    return previous?.mode === 'demo' ? previous : null
  } catch {
    return null
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(storedDemo)
  const [restoring, setRestoring] = useState(() => !storedDemo())
  const [logoutError, setLogoutError] = useState<unknown>()
  const source = session?.mode === 'demo' ? demo : live

  const save = useCallback((next: Session | null) => {
    if (next?.mode === 'demo') sessionStorage.setItem(SESSION_KEY, JSON.stringify(next))
    else sessionStorage.removeItem(SESSION_KEY)
    setSession(next)
  }, [])

  const clear = useCallback(() => {
    token.clear()
    save(null)
  }, [save])

  const logout = useCallback(async () => {
    setLogoutError(undefined)
    try {
      if (session?.mode === 'live' && STAFF.includes(session.role)) {
        await request('/auth/logout', { method: 'POST', staffCookieOnly: true })
      }
      clear()
    } catch (error) {
      setLogoutError(error)
    }
  }, [clear, session])

  useEffect(() => {
    window.addEventListener('edumatch:expired', clear)
    return () => window.removeEventListener('edumatch:expired', clear)
  }, [clear])

  useEffect(() => {
    if (storedDemo()) return
    const controller = new AbortController()
    if (new URLSearchParams(window.location.search).has('google')) token.clear()
    loadSession(controller.signal).then(
      (next) => { if (!controller.signal.aborted) save(next) },
      (error: unknown) => {
        if (!controller.signal.aborted && error instanceof ApiError && error.status === 401) clear()
      },
    ).finally(() => { if (!controller.signal.aborted) setRestoring(false) })
    return () => controller.abort()
  }, [clear, save])

  const start = useCallback(
    async (accessToken: string) => {
      token.set(accessToken)
      const next = await loadSession()
      save(next)
      return next
    },
    [save],
  )

  const queue = useQueue(source, session !== null && STAFF.includes(session.role) && session.role !== 'DIRECCION')

  const value = useMemo<Value>(
    () => ({
      session,
      restoring,
      logoutError,
      source,
      queue,
      async login(email, password) {
        token.clear()
        const result = await startStaffLogin(email, password)
        if (result.status === 'authenticated') save(await loadSession())
        return result.status
      },
      loginGoogle() {
        clear()
        window.location.assign(googleStartUrl())
      },
      async verifyMfa(appCode, emailCode) {
        token.clear()
        await verifyStaffCodes(appCode, emailCode)
        save(await loadSession())
      },
      async loginGuardian(code) {
        token.clear()
        const result = await request<{ access_token: string }>('/auth/guardian-token', {
          method: 'POST',
          json: { token: code },
        })
        return start(result.access_token)
      },
      enterDemo() {
        token.clear()
        save({ mode: 'demo', role: 'COLECTURIA', familyId: null })
      },
      logout,
    }),
    [session, restoring, logoutError, source, queue, start, clear, save, logout],
  )

  return <Context.Provider value={value}>{children}</Context.Provider>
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
