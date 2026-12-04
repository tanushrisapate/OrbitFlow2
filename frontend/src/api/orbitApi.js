const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'
).replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  let body = options.body
  if (body !== undefined && typeof body !== 'string') {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    body,
  })

  if (res.status === 204) {
    return null
  }

  let data = null
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    data = await res.json().catch(() => null)
  }

  if (!res.ok) {
    const detail =
      (data && typeof data.detail === 'string' && data.detail) ||
      `Request failed (${res.status})`
    throw new ApiError(detail, res.status)
  }

  return data
}

export const orbitApi = {
  health: () => request('/health'),

  getWorkspaces: (signal) => request('/workspaces', { signal }),
  createWorkspace: (payload) => request('/workspaces', { method: 'POST', body: payload }),
  updateWorkspace: (id, updates) =>
    request(`/workspaces/${encodeURIComponent(id)}`, { method: 'PATCH', body: updates }),
  deleteWorkspace: (id) =>
    request(`/workspaces/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  getProjects: (signal) => request('/projects', { signal }),
  createProject: (payload) => request('/projects', { method: 'POST', body: payload }),
  updateProject: (id, updates) =>
    request(`/projects/${encodeURIComponent(id)}`, { method: 'PATCH', body: updates }),
  deleteProject: (id) =>
    request(`/projects/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  getTasks: (signal) => request('/tasks', { signal }),
  createTask: (payload) => request('/tasks', { method: 'POST', body: payload }),
  updateTask: (id, updates) =>
    request(`/tasks/${encodeURIComponent(id)}`, { method: 'PATCH', body: updates }),
  deleteTask: (id) =>
    request(`/tasks/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  addTaskComment: (taskId, payload) =>
    request(`/tasks/${encodeURIComponent(taskId)}/comments`, { method: 'POST', body: payload }),

  getMembers: (signal) => request('/members', { signal }),
  createMember: (payload) => request('/members', { method: 'POST', body: payload }),
  updateMember: (id, updates) =>
    request(`/members/${encodeURIComponent(id)}`, { method: 'PATCH', body: updates }),
  deleteMember: (id) =>
    request(`/members/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  getActivities: (signal) => request('/activities', { signal }),
  getNotifications: (signal) => request('/notifications', { signal }),
  markNotificationRead: (id) =>
    request(`/notifications/${encodeURIComponent(id)}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () => request('/notifications/read-all', { method: 'POST' }),

  getSettings: (signal) => request('/settings', { signal }),
  updateSettings: (updates) => request('/settings', { method: 'PATCH', body: updates }),
  resetDemo: () => request('/settings/reset-demo', { method: 'POST' }),

  async fetchBootstrapState(signal) {
    const [members, workspaces, projects, tasks, activities, notifications, settings] =
      await Promise.all([
        this.getMembers(signal),
        this.getWorkspaces(signal),
        this.getProjects(signal),
        this.getTasks(signal),
        this.getActivities(signal),
        this.getNotifications(signal),
        this.getSettings(signal),
      ])
    return { members, workspaces, projects, tasks, activities, notifications, settings }
  },
}
