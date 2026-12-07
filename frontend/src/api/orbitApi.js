export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'
).replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status, errors = [], { isTimeout = false } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errors = Array.isArray(errors) ? errors : []
    this.isTimeout = isTimeout
  }

  get isAuthError() {
    return this.status === 401
  }

  get isForbidden() {
    return this.status === 403
  }

  get isTransient() {
    return this.status === 0 || this.status >= 500
  }
}

let inMemoryAccessToken = null
let onAuthExpiredCallback = null
let onSessionUpdatedCallback = null
let activeRefreshPromise = null

export function setAccessToken(token) {
  inMemoryAccessToken = token || null
}

export function getAccessToken() {
  return inMemoryAccessToken
}

export function setAuthCallbacks({ onAuthExpired, onSessionUpdated } = {}) {
  onAuthExpiredCallback = onAuthExpired || null
  onSessionUpdatedCallback = onSessionUpdated || null
}

function buildQuery(params) {
  if (!params) return ''
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  })
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

async function parseErrorResponse(res) {
  let data = null
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    data = await res.json().catch(() => null)
  }
  const fallbackByStatus =
    res.status >= 500
      ? 'Server error. Please try again shortly.'
      : res.status === 403
        ? 'You do not have permission to perform this action.'
        : res.status === 404
          ? 'The requested resource was not found.'
          : `Request failed (${res.status})`
  const detail = (data && typeof data.detail === 'string' && data.detail) || fallbackByStatus
  const errors = data && Array.isArray(data.errors) ? data.errors : []
  return new ApiError(detail, res.status, errors)
}

async function rawFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  let body = options.body
  if (body !== undefined && typeof body !== 'string') {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  if (!options.skipAuth && inMemoryAccessToken && !headers.Authorization) {
    headers.Authorization = `Bearer ${inMemoryAccessToken}`
  }

  const timeoutMs = options.timeoutMs
  let fetchSignal = options.signal
  let timeoutController = null
  let timerId = null
  let timedOut = false
  let handleCallerAbort = null

  if (timeoutMs && timeoutMs > 0) {
    timeoutController = new AbortController()
    if (options.signal) {
      if (options.signal.aborted) {
        timeoutController.abort()
      } else {
        handleCallerAbort = () => timeoutController.abort()
        options.signal.addEventListener('abort', handleCallerAbort, { once: true })
      }
    }
    timerId = setTimeout(() => {
      timedOut = true
      timeoutController.abort()
    }, timeoutMs)
    fetchSignal = timeoutController.signal
  }

  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      method: options.method || 'GET',
      headers,
      body,
      signal: fetchSignal,
      credentials: 'include',
    })
  } catch (err) {
    if (timedOut) {
      throw new ApiError(
        'Request timed out while waiting for the server. Please try again.',
        0,
        [],
        { isTimeout: true },
      )
    }
    if (err?.name === 'AbortError') {
      throw err
    }
    throw new ApiError(
      'Network error: Unable to reach the server. Please check your connection and try again.',
      0,
    )
  } finally {
    if (timerId !== null) {
      clearTimeout(timerId)
    }
    if (options.signal && handleCallerAbort) {
      options.signal.removeEventListener('abort', handleCallerAbort)
    }
  }
}

async function refreshAccessSession(options = {}) {
  if (activeRefreshPromise) {
    return activeRefreshPromise
  }

  activeRefreshPromise = (async () => {
    const res = await rawFetch('/auth/refresh', {
      method: 'POST',
      skipAuth: true,
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
      },
      timeoutMs: options.timeoutMs,
    })
    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        setAccessToken(null)
      }
      throw await parseErrorResponse(res)
    }
    const authData = await res.json()
    setAccessToken(authData.accessToken)
    if (onSessionUpdatedCallback) {
      onSessionUpdatedCallback(authData)
    }
    return authData
  })().finally(() => {
    activeRefreshPromise = null
  })

  return activeRefreshPromise
}

async function request(path, options = {}) {
  const { retryOn401 = true, ...fetchOptions } = options
  let res = await rawFetch(path, fetchOptions)

  if (res.status === 401 && retryOn401 && !fetchOptions.skipAuth) {
    try {
      await refreshAccessSession({ timeoutMs: fetchOptions.timeoutMs })
      res = await rawFetch(path, fetchOptions)
    } catch (refreshErr) {
      if (refreshErr?.status === 401 || refreshErr?.status === 403) {
        setAccessToken(null)
        if (onAuthExpiredCallback) {
          onAuthExpiredCallback(refreshErr)
        }
      }
      throw refreshErr
    }
  }

  if (res.status === 204) {
    return null
  }

  if (!res.ok) {
    throw await parseErrorResponse(res)
  }

  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return res.json()
  }
  return null
}

export const orbitApi = {
  health: (signal, options = {}) =>
    request('/health', { ...options, signal, skipAuth: true, retryOn401: false }),

  // --- Auth ---
  register: async (payload) => {
    const data = await request('/auth/register', {
      method: 'POST',
      body: payload,
      skipAuth: true,
      retryOn401: false,
    })
    if (data?.verificationRequired === false && data?.accessToken) {
      setAccessToken(data.accessToken)
    }
    return data
  },

  verifyEmail: (token) =>
    request('/auth/verify-email', {
      method: 'POST',
      body: { token },
      skipAuth: true,
      retryOn401: false,
    }),

  resendVerification: (email) =>
    request('/auth/resend-verification', {
      method: 'POST',
      body: { email },
      skipAuth: true,
      retryOn401: false,
    }),

  forgotPassword: (email) =>
    request('/auth/forgot-password', {
      method: 'POST',
      body: { email },
      skipAuth: true,
      retryOn401: false,
    }),

  resetPassword: ({ token, newPassword }) =>
    request('/auth/reset-password', {
      method: 'POST',
      body: { token, newPassword },
      skipAuth: true,
      retryOn401: false,
    }),

  login: async (payload) => {
    const data = await request('/auth/login', {
      method: 'POST',
      body: payload,
      skipAuth: true,
      retryOn401: false,
    })
    setAccessToken(data.accessToken)
    return data
  },

  refresh: (options = {}) => refreshAccessSession(options),

  logout: async () => {
    try {
      await request('/auth/logout', {
        method: 'POST',
        skipAuth: true,
        retryOn401: false,
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
        },
      })
    } finally {
      setAccessToken(null)
    }
  },

  me: (signal) => request('/auth/me', { signal }),

  // --- Workspaces & Workspace Members ---
  getWorkspaces: (params, signal) =>
    request(`/workspaces${buildQuery(params)}`, { signal }),
  createWorkspace: (payload) =>
    request('/workspaces', { method: 'POST', body: payload }),
  updateWorkspace: (id, updates) =>
    request(`/workspaces/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: updates,
    }),
  deleteWorkspace: (id) =>
    request(`/workspaces/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  getWorkspaceMembers: (workspaceId, signal) =>
    request(`/workspaces/${encodeURIComponent(workspaceId)}/members`, { signal }),
  lookupWorkspaceMember: (workspaceId, email) =>
    request(`/workspaces/${encodeURIComponent(workspaceId)}/members/lookup`, {
      method: 'POST',
      body: { email },
    }),
  addWorkspaceMember: (workspaceId, payload) =>
    request(`/workspaces/${encodeURIComponent(workspaceId)}/members`, {
      method: 'POST',
      body: payload,
    }),
  updateWorkspaceMemberRole: (workspaceId, memberId, payload) =>
    request(
      `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(memberId)}`,
      { method: 'PATCH', body: payload },
    ),
  removeWorkspaceMember: (workspaceId, memberId) =>
    request(
      `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(memberId)}`,
      { method: 'DELETE' },
    ),

  // --- Projects & Project Members ---
  getProjects: (params, signal) =>
    request(`/projects${buildQuery(params)}`, { signal }),
  createProject: (payload) =>
    request('/projects', { method: 'POST', body: payload }),
  updateProject: (id, updates) =>
    request(`/projects/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: updates,
    }),
  deleteProject: (id) =>
    request(`/projects/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getProjectMembers: (projectId, signal) =>
    request(`/projects/${encodeURIComponent(projectId)}/members`, { signal }),
  inviteProjectMember: (projectId, payload) =>
    request(`/projects/${encodeURIComponent(projectId)}/members`, {
      method: 'POST',
      body: payload,
    }),
  updateProjectMemberRole: (projectId, memberId, payload) =>
    request(
      `/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(memberId)}`,
      { method: 'PATCH', body: payload },
    ),
  removeProjectMember: (projectId, memberId) =>
    request(
      `/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(memberId)}`,
      { method: 'DELETE' },
    ),

  // --- Tasks & Comments ---
  getTasks: (params, signal) =>
    request(`/tasks${buildQuery(params)}`, { signal }),
  createTask: (payload) =>
    request('/tasks', { method: 'POST', body: payload }),
  updateTask: (id, updates) =>
    request(`/tasks/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: updates,
    }),
  deleteTask: (id) =>
    request(`/tasks/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getTaskComments: (taskId, signal) =>
    request(`/tasks/${encodeURIComponent(taskId)}/comments`, { signal }),
  addTaskComment: (taskId, payload) =>
    request(`/tasks/${encodeURIComponent(taskId)}/comments`, {
      method: 'POST',
      body: payload,
    }),

  // --- Members ---
  getMembers: (params, signal) =>
    request(`/members${buildQuery(params)}`, { signal }),
  createMember: (payload) =>
    request('/members', { method: 'POST', body: payload }),
  updateMember: (id, updates) =>
    request(`/members/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: updates,
    }),
  deleteMember: (id) =>
    request(`/members/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // --- Feed, Dashboard, Analytics, Notifications & Settings ---
  getActivities: (params, signal) =>
    request(`/activities${buildQuery(params)}`, { signal }),
  getDashboardSummary: (params, signal) =>
    request(`/dashboard/summary${buildQuery(params)}`, { signal }),
  getDashboardMyTasks: (params, signal) =>
    request(`/dashboard/my-tasks${buildQuery(params)}`, { signal }),
  getDashboardMyProjects: (params, signal) =>
    request(`/dashboard/my-projects${buildQuery(params)}`, { signal }),
  getDashboardRecentActivity: (params, signal) =>
    request(`/dashboard/recent-activity${buildQuery(params)}`, { signal }),
  getAnalyticsSummary: (params, signal) =>
    request(`/analytics/summary${buildQuery(params)}`, { signal }),
  getAnalyticsCompletionTrend: (params, signal) =>
    request(`/analytics/completion-trend${buildQuery(params)}`, { signal }),
  getAnalyticsTaskDistribution: (params, signal) =>
    request(`/analytics/task-distribution${buildQuery(params)}`, { signal }),
  getAnalyticsProjectPerformance: (params, signal) =>
    request(`/analytics/project-performance${buildQuery(params)}`, { signal }),
  getAnalyticsMemberWorkload: (params, signal) =>
    request(`/analytics/member-workload${buildQuery(params)}`, { signal }),
  getAnalyticsOverdueAnalysis: (params, signal) =>
    request(`/analytics/overdue-analysis${buildQuery(params)}`, { signal }),
  getNotifications: (signal) => request('/notifications', { signal }),
  markNotificationRead: (id) =>
    request(`/notifications/${encodeURIComponent(id)}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () =>
    request('/notifications/read-all', { method: 'POST' }),

  getSettings: (signal) => request('/settings', { signal }),
  updateSettings: (updates) =>
    request('/settings', { method: 'PATCH', body: updates }),
  resetDemo: () => request('/settings/reset-demo', { method: 'POST' }),

  async fetchBootstrapState(signal) {
    const [members, workspaces, projects, tasks, activities, notifications, settings] =
      await Promise.all([
        this.getMembers(null, signal),
        this.getWorkspaces(null, signal),
        this.getProjects(null, signal),
        this.getTasks(null, signal),
        this.getActivities(null, signal),
        this.getNotifications(signal),
        this.getSettings(signal),
      ])

    const [workspaceMemberEntries, projectMemberEntries] = await Promise.all([
      Promise.all(
        workspaces.map(async (ws) => {
          try {
            const list = await this.getWorkspaceMembers(ws.id, signal)
            return [ws.id, list]
          } catch {
            return [ws.id, []]
          }
        }),
      ),
      Promise.all(
        projects.map(async (proj) => {
          try {
            const list = await this.getProjectMembers(proj.id, signal)
            return [proj.id, list]
          } catch {
            return [proj.id, []]
          }
        }),
      ),
    ])

    return {
      members,
      workspaces,
      workspaceMembersByWsId: Object.fromEntries(workspaceMemberEntries),
      projects,
      projectMembersByProjectId: Object.fromEntries(projectMemberEntries),
      tasks,
      activities,
      notifications,
      settings,
    }
  },
}
