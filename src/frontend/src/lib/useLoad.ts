import { useEffect, useState } from 'react'

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true })
  useEffect(() => {
    let active = true
    setState({ loading: true })
    load().then(
      (data) => active && setState({ data, loading: false }),
      (error: unknown) => active && setState({ error, loading: false }),
    )
    return () => {
      active = false
    }
    // `load` cambia en cada render; las dependencias reales llegan en `deps`.
  }, deps)
  return state
}
