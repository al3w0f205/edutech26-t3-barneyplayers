export function isStaffAuthReturn(path: string, search: string): boolean {
  if (path !== '/login') return false
  const query = new URLSearchParams(search)
  return query.get('google') === '1' || query.get('mfa') === '1'
}

export function googleStartUrl(schoolId: string): string {
  return `/api/v1/auth/google/start?${new URLSearchParams({ school_id: schoolId })}`
}
