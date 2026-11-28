export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly status: number,
    readonly retryAfter?: number,
  ) {
    super(code)
  }
}

const TOKEN_KEY = 'edumatch.token'

export const token = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (value: string) => sessionStorage.setItem(TOKEN_KEY, value),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

interface Options {
  method?: 'GET' | 'POST' | 'PUT'
  json?: unknown
  form?: FormData
  idempotencyKey?: string
  signal?: AbortSignal
  quietAuth?: boolean
}

/** Llama al backend con rutas relativas. El colegio sale del token, nunca del cliente. */
export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const current = token.get()
  if (current) headers.Authorization = `Bearer ${current}`
  if (options.idempotencyKey) headers['Idempotency-Key'] = options.idempotencyKey
  // El backend la exige en las escrituras hechas con la cookie de sesión.
  if (options.method === 'POST' || options.method === 'PUT') headers['X-CSRF-Protection'] = '1'
  if (options.json !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      method: options.method ?? 'GET',
      credentials: 'same-origin',
      signal: options.signal,
      headers,
      body: options.form ?? (options.json !== undefined ? JSON.stringify(options.json) : undefined),
    })
  } catch {
    throw new ApiError('NETWORK_ERROR', 0)
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    // Caddy responde UPSTREAM_UNAVAILABLE como application/json; el backend, como problem+json.
    const code = (body as { code?: string } | null)?.code ?? `HTTP_${response.status}`
    if (!options.quietAuth && (code === 'INVALID_TOKEN' || code === 'AUTH_REQUIRED')) {
      window.dispatchEvent(new Event('edumatch:expired'))
    }
    throw new ApiError(code, response.status, Number(response.headers.get('Retry-After')) || undefined)
  }
  if (body === null) throw new ApiError('UPSTREAM_UNAVAILABLE', response.status)
  return body as T
}
