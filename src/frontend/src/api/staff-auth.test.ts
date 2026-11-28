import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, request } from './http'

// Casos tomados de feat/frontend-staff-login, adaptados a `request`.
function fakeFetch() {
  const fetch = vi.fn<typeof globalThis.fetch>()
  vi.stubGlobal('fetch', fetch)
  vi.stubGlobal('sessionStorage', { getItem: () => null })
  vi.stubGlobal('window', { dispatchEvent: vi.fn() })
  return fetch
}

afterEach(() => vi.unstubAllGlobals())

describe('contrato de acceso del personal', () => {
  it('envía la protección CSRF y entiende el reto de MFA', async () => {
    const fetch = fakeFetch()
    fetch.mockResolvedValueOnce(Response.json({ status: 'mfa_required' }, { status: 202 }))
    expect(await request('/auth/session', { method: 'POST', json: {} })).toEqual({ status: 'mfa_required' })
    expect(fetch).toHaveBeenCalledWith(
      '/api/v1/auth/session',
      expect.objectContaining({ headers: { 'X-CSRF-Protection': '1', 'Content-Type': 'application/json' } }),
    )
  })

  it('conserva la espera que indica el servidor', async () => {
    const fetch = fakeFetch()
    fetch.mockResolvedValueOnce(
      Response.json({ code: 'RATE_LIMITED' }, { status: 429, headers: { 'Retry-After': '56' } }),
    )
    await expect(request('/auth/mfa/verify', { method: 'POST', json: {} })).rejects.toEqual(
      expect.objectContaining({ code: 'RATE_LIMITED', retryAfter: 56 } satisfies Partial<ApiError>),
    )
  })
})
