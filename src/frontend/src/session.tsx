import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { demo } from './api/demo'
import { request, token } from './api/http'
import { live } from './api/live'
import type { DataSource, ReviewCase, Role, Session } from './api/types'

const SESSION_KEY = 'edumatch.session'
// UUID público del colegio sintético (README, sección 9). Configurable al compilar.
const SCHOOL_ID = import.meta.env.VITE_SCHOOL_ID ?? '900cb965-4e11-55ba-8e09-07281583c7df'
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
  login: (email: string, password: string) => Promise<Session>
  loginGuardian: (code: string) => Promise<Session>
  enterDemo: () => void
  logout: () => void
}

const Context = createContext<Value | null>(null)

function stored(): Session | null {
  try {
    return JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null') as Session | null
  } catch {
    return null
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(stored)
  const source = session?.mode === 'demo' ? demo : live

  const save = useCallback((next: Session | null) => {
    if (next) sessionStorage.setItem(SESSION_KEY, JSON.stringify(next))
    else sessionStorage.removeItem(SESSION_KEY)
    setSession(next)
  }, [])

  const logout = useCallback(() => {
    token.clear()
    save(null)
  }, [save])

  useEffect(() => {
    window.addEventListener('edumatch:expired', logout)
    return () => window.removeEventListener('edumatch:expired', logout)
  }, [logout])

  const start = useCallback(
    async (accessToken: string) => {
      token.set(accessToken)
      const me = await request<{ role: Role; family_id: string | null }>('/me')
      const next: Session = { mode: 'live', role: me.role, familyId: me.family_id }
      save(next)
      return next
    },
    [save],
  )

  const queue = useQueue(source, session !== null && STAFF.includes(session.role) && session.role !== 'DIRECCION')

  const value = useMemo<Value>(
    () => ({
      session,
      source,
      queue,
      async login(email, password) {
        token.clear()
        const result = await request<{ access_token: string }>('/auth/login', {
          method: 'POST',
          json: { school_id: SCHOOL_ID, email, password },
        })
        return start(result.access_token)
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
    [session, source, queue, start, save, logout],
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
