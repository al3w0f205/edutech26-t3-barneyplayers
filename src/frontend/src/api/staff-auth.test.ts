import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from './http'
import { googleStartUrl, loadSession, startStaffLogin, verifyStaffCodes } from './staff-auth'

function fakeFetch() {
  const fetch = vi.fn<typeof globalThis.fetch>()
  vi.stubGlobal('fetch', fetch)
  vi.stubGlobal('sessionStorage', { getItem: () => 'legacy-token' })
  return fetch
}

afterEach(() => vi.unstubAllGlobals())

describe('staff authentication contract', () => {
  it('starts Google through the same origin and encodes the school', () => {
    expect(googleStartUrl('school&x=other')).toBe('/api/v1/auth/google/start?school_id=school%26x%3Dother')
  })

  it('handles an MFA challenge without sending a legacy Bearer token', async () => {
    const fetch = fakeFetch()
    fetch.mockResolvedValueOnce(Response.json({ status: 'mfa_required' }, { status: 202 }))
    expect(await startStaffLogin('teacher@example.test', 'password')).toEqual({ status: 'mfa_required' })
    expect(fetch).toHaveBeenCalledWith('/api/v1/auth/session', expect.objectContaining({
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'X-CSRF-Protection': '1', 'Content-Type': 'application/json' },
    }))
  })

  it('sends codes as strings and preserves the server retry interval', async () => {
    const fetch = fakeFetch()
    fetch.mockResolvedValueOnce(Response.json({ code: 'RATE_LIMITED' }, {
      status: 429,
      headers: { 'Retry-After': '56' },
    }))
    await expect(verifyStaffCodes('001234', '00012345')).rejects.toEqual(
      expect.objectContaining({ code: 'RATE_LIMITED', retryAfter: 56 } satisfies Partial<ApiError>),
    )
    expect(fetch).toHaveBeenCalledWith('/api/v1/auth/mfa/verify', expect.objectContaining({
      body: JSON.stringify({ app_code: '001234', email_code: '00012345' }),
    }))
  })

  it('restores only the profile returned by the API', async () => {
    const fetch = fakeFetch()
    fetch.mockResolvedValueOnce(Response.json({ role: 'DIRECCION', family_id: null }))
    expect(await loadSession()).toEqual({ mode: 'live', role: 'DIRECCION', familyId: null })
    expect(fetch).toHaveBeenCalledWith('/api/v1/me', expect.objectContaining({ credentials: 'same-origin' }))
  })
})
