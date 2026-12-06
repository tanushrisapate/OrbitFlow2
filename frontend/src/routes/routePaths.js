export const TAB_TO_PATH = {
  dashboard: '/dashboard',
  workspaces: '/workspaces',
  projects: '/projects',
  tasks: '/tasks',
  analytics: '/analytics',
  activity: '/activity',
  members: '/members',
  settings: '/settings',
}

export const PATH_TO_TAB = Object.fromEntries(
  Object.entries(TAB_TO_PATH).map(([tab, path]) => [path, tab]),
)

export const AUTH_VIEW_TO_PATH = {
  auth: '/login',
  login: '/login',
  register: '/register',
  'verify-email': '/verify-email',
  'resend-verification': '/resend-verification',
  'forgot-password': '/forgot-password',
  'reset-password': '/reset-password',
}

export function getSafeRedirectPath(fromLocation, fallback = '/dashboard') {
  if (!fromLocation) return fallback
  const raw =
    typeof fromLocation === 'string'
      ? fromLocation
      : `${fromLocation.pathname || ''}${fromLocation.search || ''}${fromLocation.hash || ''}`
  if (!raw.startsWith('/') || raw.startsWith('//')) {
    return fallback
  }
  const pathname = raw.split('?')[0].split('#')[0]
  if (pathname === '/' || pathname === '/login' || pathname === '/register') {
    return fallback
  }
  return raw
}
