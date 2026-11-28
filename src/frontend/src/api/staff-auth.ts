import { request } from './http'
import type { Role, Session } from './types'

const SCHOOL_ID = import.meta.env.VITE_SCHOOL_ID ?? '900cb965-4e11-55ba-8e09-07281583c7df'

export const GOOGLE_LOGIN_ENABLED = import.meta.env.VITE_GOOGLE_LOGIN_ENABLED === 'true'

export function googleStartUrl(school = SCHOOL_ID): string {
  return `/api/v1/auth/google/start?${new URLSearchParams({ school_id: school })}`
}

export async function loadSession(signal?: AbortSignal): Promise<Session> {
  const me = await request<{ role: Role; family_id: string | null }>('/me', { signal, quietAuth: true })
  return { mode: 'live', role: me.role, familyId: me.family_id }
}

export async function startStaffLogin(
  email: string, password: string,
): Promise<{ status: 'authenticated' | 'mfa_required' }> {
  return request('/auth/session', {
    method: 'POST',
    staffCookieOnly: true,
    json: { school_id: SCHOOL_ID, email, password },
  })
}

export async function verifyStaffCodes(appCode: string, emailCode: string): Promise<void> {
  await request('/auth/mfa/verify', {
    method: 'POST',
    staffCookieOnly: true,
    json: { app_code: appCode, email_code: emailCode },
  })
}
