import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { orbitApi, setAccessToken, setAuthCallbacks } from '../api/orbitApi'
import { OrbitContext } from './OrbitContextInstance'
import {
  AVATAR_PALETTES,
  STORAGE_KEY,
  TASK_STATUSES,
  createInitialData,
  getInitials,
  getOffsetIsoDate,
  isTaskOverdue,
} from '../data/initialData'

function createEmptyApiState() {
  return {
    members: [],
    workspaces: [],
    workspaceMembersByWsId: {},
    projects: [],
    tasks: [],
    activities: [],
    notifications: [],
    settings: {
      userName: '',
      userEmail: '',
      userRole: 'Member',
      defaultView: 'kanban',
      showToasts: true,
      compactCards: false,
    },
  }
}

function loadOfflineState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...createInitialData(), workspaceMembersByWsId: {} }
    const parsed = JSON.parse(raw)
    if (!parsed || !Array.isArray(parsed.tasks) || !Array.isArray(parsed.projects)) {
      return { ...createInitialData(), workspaceMembersByWsId: {} }
    }
    return {
      ...createInitialData(),
      ...parsed,
      workspaceMembersByWsId: parsed.workspaceMembersByWsId || {},
    }
  } catch {
    return { ...createInitialData(), workspaceMembersByWsId: {} }
  }
}

function makeId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
}

export function OrbitProvider({ children }) {
  const [state, setState] = useState(createEmptyApiState)
  const [apiMode, setApiMode] = useState('api') // 'api' | 'offline'
  const [authStatus, setAuthStatus] = useState('checking') // 'checking' | 'authenticated' | 'unauthenticated' | 'offline'
  const [authUser, setAuthUser] = useState(null)
  const [authPromptTab, setAuthPromptTab] = useState('login')
  const apiConnectedRef = useRef(false)
  const [activeTab, setActiveTab] = useState('dashboard')
  const [showLanding, setShowLanding] = useState(true)
  const [selectedWorkspaceFilter, setSelectedWorkspaceFilter] = useState('all')
  const [selectedProjectFilter, setSelectedProjectFilter] = useState('all')
  const [toasts, setToasts] = useState([])

  const pushToast = useCallback(
    (message, variant = 'success') => {
      if (variant !== 'error' && state.settings.showToasts === false) return
      const id = makeId('toast')
      setToasts((prev) => [...prev.slice(-2), { id, message, variant }])
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id))
      }, 3200)
    },
    [state.settings.showToasts],
  )

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const resetClientSessionState = useCallback(() => {
    setAccessToken(null)
    setAuthUser(null)
    setAuthStatus('unauthenticated')
    setState(createEmptyApiState())
    setActiveTab('dashboard')
    setSelectedWorkspaceFilter('all')
    setSelectedProjectFilter('all')
  }, [])

  const hydrateAuthenticatedSession = useCallback(async (user) => {
    const serverState = await orbitApi.fetchBootstrapState()
    apiConnectedRef.current = true
    setApiMode('api')
    setAuthUser(user)
    setState(serverState)
    setAuthStatus('authenticated')
    return serverState
  }, [])

  useEffect(() => {
    setAuthCallbacks({
      onSessionUpdated: (authData) => {
        if (authData?.user) {
          setAuthUser(authData.user)
          setAuthStatus('authenticated')
        }
      },
      onAuthExpired: () => {
        resetClientSessionState()
      },
    })
    return () => setAuthCallbacks({})
  }, [resetClientSessionState])

  useEffect(() => {
    const controller = new AbortController()

    async function initApp() {
      try {
        await orbitApi.health(controller.signal)
      } catch (err) {
        if (err?.name === 'AbortError') return
        apiConnectedRef.current = false
        setApiMode('offline')
        setAuthStatus('offline')
        setAuthUser(null)
        setState(loadOfflineState())
        return
      }

      apiConnectedRef.current = true
      setApiMode('api')
      try {
        const authData = await orbitApi.refresh()
        const serverState = await orbitApi.fetchBootstrapState(controller.signal)
        setAuthUser(authData.user)
        setState(serverState)
        setAuthStatus('authenticated')
      } catch (err) {
        if (err?.name === 'AbortError') return
        setAccessToken(null)
        setAuthUser(null)
        setState(createEmptyApiState())
        setAuthStatus('unauthenticated')
      }
    }

    initApp()
    return () => {
      controller.abort()
    }
  }, [])

  useEffect(() => {
    if (apiMode !== 'offline') return
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
    } catch {
      // ignore storage quota errors
    }
  }, [apiMode, state])

  const syncActivities = useCallback(async () => {
    if (!apiConnectedRef.current) return
    try {
      const activities = await orbitApi.getActivities()
      setState((prev) => ({ ...prev, activities }))
    } catch {
      // non-fatal background sync
    }
  }, [])

  const refreshWorkspaceMembers = useCallback(async (workspaceId) => {
    if (!apiConnectedRef.current) return []
    try {
      const list = await orbitApi.getWorkspaceMembers(workspaceId)
      setState((prev) => ({
        ...prev,
        workspaceMembersByWsId: {
          ...prev.workspaceMembersByWsId,
          [workspaceId]: list,
        },
      }))
      return list
    } catch {
      return []
    }
  }, [])

  // --- Auth actions ---
  const loginUser = useCallback(
    async ({ email, password }) => {
      const authData = await orbitApi.login({ email, password })
      await hydrateAuthenticatedSession(authData.user)
      setShowLanding(false)
      pushToast(`Welcome back, ${authData.user.fullName}`)
      return authData.user
    },
    [hydrateAuthenticatedSession, pushToast],
  )

  const registerUser = useCallback(
    async ({ fullName, email, password }) => {
      const authData = await orbitApi.register({ fullName, email, password })
      await hydrateAuthenticatedSession(authData.user)
      setShowLanding(false)
      pushToast(`Signed in as ${authData.user.fullName}`)
      return authData.user
    },
    [hydrateAuthenticatedSession, pushToast],
  )

  const logoutUser = useCallback(async () => {
    try {
      if (apiConnectedRef.current) {
        await orbitApi.logout()
      }
    } catch {
      // clear local auth state regardless
    } finally {
      if (apiConnectedRef.current) {
        resetClientSessionState()
      } else {
        setShowLanding(true)
      }
      pushToast('Signed out', 'info')
    }
  }, [pushToast, resetClientSessionState])

  const currentUserMember = useMemo(() => {
    if (authUser) {
      const linked = state.members.find((m) => m.id === authUser.memberId)
      if (linked) return linked
      return {
        id: authUser.memberId || authUser.id,
        name: authUser.fullName,
        initials: getInitials(authUser.fullName),
        email: authUser.email,
        role: 'Member',
        paletteIndex: 0,
      }
    }
    return (
      state.members.find((m) => m.id === 'm-ts') ||
      state.members[0] || {
        id: 'm-ts',
        name: state.settings.userName || 'Orbit User',
        initials: getInitials(state.settings.userName || 'Orbit User'),
        email: state.settings.userEmail || '',
        role: 'Admin',
        paletteIndex: 0,
      }
    )
  }, [authUser, state.members, state.settings])

  // --- Authorization / RBAC helpers ---
  const getWorkspaceRole = useCallback(
    (workspaceId) => {
      if (!workspaceId) return null
      if (apiMode === 'offline') return 'Owner'
      const ws = state.workspaces.find((w) => w.id === workspaceId)
      if (!ws) return null
      if (ws.ownerId && ws.ownerId === currentUserMember.id) return 'Owner'
      const roster = state.workspaceMembersByWsId?.[workspaceId] || []
      const entry = roster.find((m) => m.memberId === currentUserMember.id)
      return entry?.role || null
    },
    [apiMode, currentUserMember.id, state.workspaceMembersByWsId, state.workspaces],
  )

  const canManageWorkspace = useCallback(
    (workspaceId) => {
      const role = getWorkspaceRole(workspaceId)
      return role === 'Owner' || role === 'Admin'
    },
    [getWorkspaceRole],
  )

  const canDeleteWorkspace = useCallback(
    (workspaceId) => getWorkspaceRole(workspaceId) === 'Owner',
    [getWorkspaceRole],
  )

  const canManageAnyWorkspace = useMemo(
    () =>
      apiMode === 'offline' ||
      state.workspaces.some((ws) => canManageWorkspace(ws.id)),
    [apiMode, canManageWorkspace, state.workspaces],
  )

  const projectByIdMap = useMemo(
    () => Object.fromEntries(state.projects.map((p) => [p.id, p])),
    [state.projects],
  )

  const canDeleteTask = useCallback(
    (task) => {
      if (!task) return false
      if (apiMode === 'offline') return true
      const project = projectByIdMap[task.projectId]
      return project ? canManageWorkspace(project.workspaceId) : false
    },
    [apiMode, canManageWorkspace, projectByIdMap],
  )

  const isAnyWorkspaceOwner = useCallback(
    (memberId) => {
      if (apiMode === 'offline') return memberId === 'm-ts'
      return state.workspaces.some((ws) => ws.ownerId === memberId)
    },
    [apiMode, state.workspaces],
  )

  const canManageTeamMember = useCallback(
    (memberId) => {
      if (apiMode === 'offline') return true
      return state.workspaces.some(
        (ws) => canManageWorkspace(ws.id) && (ws.memberIds || []).includes(memberId),
      )
    },
    [apiMode, canManageWorkspace, state.workspaces],
  )

  const prependActivity = (activities, activity) => [
    {
      id: makeId('act'),
      createdAt: new Date().toISOString(),
      ...activity,
    },
    ...activities,
  ]

  // --- Navigation helpers ---
  const enterApp = useCallback((tab = 'dashboard', options = {}) => {
    if (options.authTab) {
      setAuthPromptTab(options.authTab)
    }
    setActiveTab(tab)
    setShowLanding(false)
  }, [])

  const openWorkspaceProjects = useCallback((workspaceId) => {
    setSelectedWorkspaceFilter(workspaceId)
    setActiveTab('projects')
    setShowLanding(false)
  }, [])

  const openProjectTasks = useCallback((projectId) => {
    setSelectedProjectFilter(projectId)
    setActiveTab('tasks')
    setShowLanding(false)
  }, [])

  // --- Workspace actions ---
  const addWorkspace = useCallback(
    (payload) => {
      const cleanName = payload.name?.trim()
      if (!cleanName) return null

      if (apiConnectedRef.current) {
        orbitApi
          .createWorkspace({
            name: cleanName,
            description: payload.description?.trim() || '',
            themeId: payload.themeId || 'product',
            memberIds: payload.memberIds || [],
          })
          .then((created) => {
            setState((prev) => ({ ...prev, workspaces: [created, ...prev.workspaces] }))
            refreshWorkspaceMembers(created.id)
            syncActivities()
            pushToast(`Workspace "${created.name}" created`)
          })
          .catch((err) => pushToast(err.message || 'Failed to create workspace', 'error'))
        return null
      }

      const id = makeId('ws')
      const newWorkspace = {
        id,
        ownerId: currentUserMember.id,
        name: cleanName,
        description: payload.description?.trim() || 'Team collaboration workspace.',
        themeId: payload.themeId || 'product',
        memberIds: payload.memberIds?.length ? payload.memberIds : [currentUserMember.id],
        createdAt: new Date().toISOString(),
      }
      setState((prev) => ({
        ...prev,
        workspaces: [newWorkspace, ...prev.workspaces],
        activities: prependActivity(prev.activities, {
          type: 'create',
          actorId: currentUserMember.id,
          projectId: null,
          taskId: null,
          message: 'created a new workspace',
          detail: newWorkspace.name,
        }),
      }))
      pushToast(`Workspace "${newWorkspace.name}" created`)
      return id
    },
    [currentUserMember.id, pushToast, refreshWorkspaceMembers, syncActivities],
  )

  const updateWorkspace = useCallback(
    (id, updates) => {
      if (updates.name !== undefined && !updates.name.trim()) return
      const cleanUpdates = {
        ...updates,
        ...(updates.name !== undefined ? { name: updates.name.trim() } : {}),
        ...(updates.description !== undefined ? { description: updates.description.trim() } : {}),
      }

      if (apiConnectedRef.current) {
        orbitApi
          .updateWorkspace(id, cleanUpdates)
          .then((updated) => {
            setState((prev) => ({
              ...prev,
              workspaces: prev.workspaces.map((ws) => (ws.id === id ? updated : ws)),
            }))
            refreshWorkspaceMembers(id)
            pushToast('Workspace updated')
          })
          .catch((err) => pushToast(err.message || 'Failed to update workspace', 'error'))
        return
      }

      setState((prev) => ({
        ...prev,
        workspaces: prev.workspaces.map((ws) => (ws.id === id ? { ...ws, ...cleanUpdates } : ws)),
      }))
      pushToast('Workspace updated')
    },
    [pushToast, refreshWorkspaceMembers],
  )

  const deleteWorkspace = useCallback(
    (id) => {
      const removedFromSelectedProject =
        selectedProjectFilter !== 'all' &&
        state.projects.some((p) => p.id === selectedProjectFilter && p.workspaceId === id)

      const applyLocalDelete = () => {
        setState((prev) => {
          const target = prev.workspaces.find((w) => w.id === id)
          const removedProjectIds = new Set(
            prev.projects.filter((p) => p.workspaceId === id).map((p) => p.id),
          )
          const nextMap = { ...prev.workspaceMembersByWsId }
          delete nextMap[id]
          return {
            ...prev,
            workspaces: prev.workspaces.filter((w) => w.id !== id),
            workspaceMembersByWsId: nextMap,
            projects: prev.projects.filter((p) => p.workspaceId !== id),
            tasks: prev.tasks.filter((t) => !removedProjectIds.has(t.projectId)),
            notifications: prev.notifications.filter(
              (n) => !n.projectId || n.projectId === 'all' || !removedProjectIds.has(n.projectId),
            ),
            activities: target
              ? prependActivity(prev.activities, {
                  type: 'update',
                  actorId: currentUserMember.id,
                  projectId: null,
                  taskId: null,
                  message: 'removed workspace',
                  detail: target.name,
                })
              : prev.activities,
          }
        })
        if (selectedWorkspaceFilter === id) {
          setSelectedWorkspaceFilter('all')
        }
        if (removedFromSelectedProject) {
          setSelectedProjectFilter('all')
        }
      }

      if (apiConnectedRef.current) {
        orbitApi
          .deleteWorkspace(id)
          .then(() => {
            applyLocalDelete()
            syncActivities()
            pushToast('Workspace deleted', 'info')
          })
          .catch((err) => pushToast(err.message || 'Failed to delete workspace', 'error'))
        return
      }

      applyLocalDelete()
      pushToast('Workspace deleted', 'info')
    },
    [
      currentUserMember.id,
      pushToast,
      selectedProjectFilter,
      selectedWorkspaceFilter,
      state.projects,
      syncActivities,
    ],
  )

  const inviteWorkspaceMember = useCallback(
    async (workspaceId, { memberId, role = 'Member' }) => {
      if (apiConnectedRef.current) {
        try {
          const added = await orbitApi.inviteWorkspaceMember(workspaceId, { memberId, role })
          setState((prev) => ({
            ...prev,
            workspaces: prev.workspaces.map((ws) =>
              ws.id === workspaceId && !ws.memberIds.includes(memberId)
                ? { ...ws, memberIds: [...ws.memberIds, memberId] }
                : ws,
            ),
            workspaceMembersByWsId: {
              ...prev.workspaceMembersByWsId,
              [workspaceId]: [
                ...(prev.workspaceMembersByWsId?.[workspaceId] || []).filter(
                  (m) => m.memberId !== memberId,
                ),
                added,
              ],
            },
          }))
          syncActivities()
          pushToast(`Added ${added.name} as ${added.role}`)
          return added
        } catch (err) {
          pushToast(err.message || 'Failed to invite workspace member', 'error')
          throw err
        }
      }
      return null
    },
    [pushToast, syncActivities],
  )

  const updateWorkspaceMemberRole = useCallback(
    async (workspaceId, memberId, role) => {
      if (apiConnectedRef.current) {
        try {
          const updated = await orbitApi.updateWorkspaceMemberRole(workspaceId, memberId, { role })
          setState((prev) => ({
            ...prev,
            workspaceMembersByWsId: {
              ...prev.workspaceMembersByWsId,
              [workspaceId]: (prev.workspaceMembersByWsId?.[workspaceId] || []).map((m) =>
                m.memberId === memberId ? updated : m,
              ),
            },
          }))
          pushToast(`${updated.name} is now ${updated.role}`)
          return updated
        } catch (err) {
          pushToast(err.message || 'Failed to update workspace role', 'error')
          throw err
        }
      }
      return null
    },
    [pushToast],
  )

  const removeWorkspaceMember = useCallback(
    async (workspaceId, memberId) => {
      if (apiConnectedRef.current) {
        try {
          await orbitApi.removeWorkspaceMember(workspaceId, memberId)
          setState((prev) => ({
            ...prev,
            workspaces: prev.workspaces.map((ws) =>
              ws.id === workspaceId
                ? { ...ws, memberIds: ws.memberIds.filter((id) => id !== memberId) }
                : ws,
            ),
            workspaceMembersByWsId: {
              ...prev.workspaceMembersByWsId,
              [workspaceId]: (prev.workspaceMembersByWsId?.[workspaceId] || []).filter(
                (m) => m.memberId !== memberId,
              ),
            },
          }))
          syncActivities()
          pushToast('Member removed from workspace', 'info')
        } catch (err) {
          pushToast(err.message || 'Failed to remove workspace member', 'error')
          throw err
        }
      }
    },
    [pushToast, syncActivities],
  )

  // --- Project actions ---
  const addProject = useCallback(
    (payload) => {
      const cleanName = payload.name?.trim()
      if (!cleanName) return null
      const resolvedWorkspaceId = payload.workspaceId || state.workspaces[0]?.id || ''

      if (apiConnectedRef.current) {
        orbitApi
          .createProject({
            workspaceId: resolvedWorkspaceId,
            name: cleanName,
            description: payload.description?.trim() || '',
            dueDate: payload.dueDate === undefined ? getOffsetIsoDate(14) : payload.dueDate,
            symbol: payload.symbol || 'fa-solid fa-folder-open',
            variant: payload.variant || 'green',
            memberIds: payload.memberIds || [],
          })
          .then((created) => {
            setState((prev) => ({ ...prev, projects: [created, ...prev.projects] }))
            syncActivities()
            pushToast(`Project "${created.name}" created`)
          })
          .catch((err) => pushToast(err.message || 'Failed to create project', 'error'))
        return null
      }

      const id = makeId('proj')
      const newProject = {
        id,
        workspaceId: resolvedWorkspaceId,
        name: cleanName,
        description: payload.description?.trim() || 'Project plan and milestones.',
        dueDate: payload.dueDate === undefined ? getOffsetIsoDate(14) : payload.dueDate,
        symbol: payload.symbol || 'fa-solid fa-folder-open',
        variant: payload.variant || 'green',
        memberIds: payload.memberIds?.length ? payload.memberIds : [currentUserMember.id],
        createdAt: new Date().toISOString(),
      }
      setState((prev) => ({
        ...prev,
        projects: [newProject, ...prev.projects],
        activities: prependActivity(prev.activities, {
          type: 'create',
          actorId: currentUserMember.id,
          projectId: id,
          taskId: null,
          message: 'created a new project',
          detail: newProject.name,
        }),
      }))
      pushToast(`Project "${newProject.name}" created`)
      return id
    },
    [currentUserMember.id, pushToast, state.workspaces, syncActivities],
  )

  const updateProject = useCallback(
    (id, updates) => {
      if (updates.name !== undefined && !updates.name.trim()) return
      const cleanUpdates = {
        ...updates,
        ...(updates.name !== undefined ? { name: updates.name.trim() } : {}),
        ...(updates.description !== undefined ? { description: updates.description.trim() } : {}),
      }

      if (apiConnectedRef.current) {
        orbitApi
          .updateProject(id, cleanUpdates)
          .then((updated) => {
            setState((prev) => ({
              ...prev,
              projects: prev.projects.map((p) => (p.id === id ? updated : p)),
            }))
            pushToast('Project updated')
          })
          .catch((err) => pushToast(err.message || 'Failed to update project', 'error'))
        return
      }

      setState((prev) => ({
        ...prev,
        projects: prev.projects.map((p) => (p.id === id ? { ...p, ...cleanUpdates } : p)),
      }))
      pushToast('Project updated')
    },
    [pushToast],
  )

  const deleteProject = useCallback(
    (id) => {
      const applyLocalDelete = () => {
        setState((prev) => {
          const target = prev.projects.find((p) => p.id === id)
          return {
            ...prev,
            projects: prev.projects.filter((p) => p.id !== id),
            tasks: prev.tasks.filter((t) => t.projectId !== id),
            notifications: prev.notifications.filter(
              (n) => !n.projectId || n.projectId === 'all' || n.projectId !== id,
            ),
            activities: target
              ? prependActivity(prev.activities, {
                  type: 'update',
                  actorId: currentUserMember.id,
                  projectId: null,
                  taskId: null,
                  message: 'deleted project',
                  detail: target.name,
                })
              : prev.activities,
          }
        })
        if (selectedProjectFilter === id) {
          setSelectedProjectFilter('all')
        }
      }

      if (apiConnectedRef.current) {
        orbitApi
          .deleteProject(id)
          .then(() => {
            applyLocalDelete()
            syncActivities()
            pushToast('Project deleted', 'info')
          })
          .catch((err) => pushToast(err.message || 'Failed to delete project', 'error'))
        return
      }

      applyLocalDelete()
      pushToast('Project deleted', 'info')
    },
    [currentUserMember.id, pushToast, selectedProjectFilter, syncActivities],
  )

  // --- Task actions ---
  const addTask = useCallback(
    (payload) => {
      const cleanTitle = payload.title?.trim()
      if (!cleanTitle) return null
      const resolvedProjectId = payload.projectId || state.projects[0]?.id || ''
      const status = payload.status || 'todo'

      if (apiConnectedRef.current) {
        orbitApi
          .createTask({
            projectId: resolvedProjectId,
            title: cleanTitle,
            description: payload.description?.trim() || '',
            status,
            priority: payload.priority || 'medium',
            dueDate: payload.dueDate === undefined ? getOffsetIsoDate(7) : payload.dueDate,
            assigneeId: payload.assigneeId || currentUserMember.id,
          })
          .then((created) => {
            setState((prev) => ({ ...prev, tasks: [created, ...prev.tasks] }))
            syncActivities()
            pushToast(`Task "${created.title}" added`)
          })
          .catch((err) => pushToast(err.message || 'Failed to create task', 'error'))
        return null
      }

      const id = makeId('task')
      const newTask = {
        id,
        projectId: resolvedProjectId,
        title: cleanTitle,
        description: payload.description?.trim() || '',
        status,
        priority: payload.priority || 'medium',
        dueDate: payload.dueDate === undefined ? getOffsetIsoDate(7) : payload.dueDate,
        assigneeId: payload.assigneeId || currentUserMember.id,
        createdAt: new Date().toISOString(),
        completedAt: status === 'done' ? new Date().toISOString() : null,
        comments: [],
      }
      setState((prev) => ({
        ...prev,
        tasks: [newTask, ...prev.tasks],
        activities: prependActivity(prev.activities, {
          type: 'create',
          actorId: currentUserMember.id,
          projectId: newTask.projectId,
          taskId: id,
          message: 'created a new task',
          detail: newTask.title,
        }),
      }))
      pushToast(`Task "${newTask.title}" added`)
      return id
    },
    [currentUserMember.id, pushToast, state.projects, syncActivities],
  )

  const moveTask = useCallback(
    (taskId, newStatus) => {
      const currentTask = state.tasks.find((t) => t.id === taskId)
      if (!currentTask || currentTask.status === newStatus) return
      const statusMeta = TASK_STATUSES.find((s) => s.id === newStatus)
      const previousStatus = currentTask.status
      const previousCompletedAt = currentTask.completedAt

      setState((prev) => {
        const existing = prev.tasks.find((t) => t.id === taskId)
        if (!existing || existing.status === newStatus) return prev
        const isComplete = newStatus === 'done'
        return {
          ...prev,
          tasks: prev.tasks.map((t) =>
            t.id === taskId
              ? {
                  ...t,
                  status: newStatus,
                  completedAt: isComplete ? new Date().toISOString() : null,
                }
              : t,
          ),
          activities: prependActivity(prev.activities, {
            type: isComplete ? 'complete' : 'status',
            actorId: currentUserMember.id,
            projectId: existing.projectId,
            taskId: existing.id,
            message: isComplete
              ? 'completed a task'
              : `updated task status to ${statusMeta?.label || newStatus}`,
            detail: existing.title,
          }),
        }
      })

      if (apiConnectedRef.current) {
        orbitApi
          .updateTask(taskId, { status: newStatus })
          .then((updated) => {
            setState((prev) => ({
              ...prev,
              tasks: prev.tasks.map((t) => (t.id === taskId ? updated : t)),
            }))
            syncActivities()
            pushToast(`Moved to ${statusMeta?.label || newStatus}`)
          })
          .catch((err) => {
            setState((prev) => ({
              ...prev,
              tasks: prev.tasks.map((t) =>
                t.id === taskId
                  ? { ...t, status: previousStatus, completedAt: previousCompletedAt }
                  : t,
              ),
            }))
            pushToast(err.message || 'Failed to update task status', 'error')
          })
        return
      }

      pushToast(`Moved to ${statusMeta?.label || newStatus}`)
    },
    [currentUserMember.id, pushToast, state.tasks, syncActivities],
  )

  const updateTask = useCallback(
    (taskId, updates) => {
      if (updates.title !== undefined && !updates.title.trim()) return
      const cleanUpdates = {
        ...updates,
        ...(updates.title !== undefined ? { title: updates.title.trim() } : {}),
        ...(updates.description !== undefined ? { description: updates.description.trim() } : {}),
      }

      if (apiConnectedRef.current) {
        orbitApi
          .updateTask(taskId, cleanUpdates)
          .then((updated) => {
            setState((prev) => ({
              ...prev,
              tasks: prev.tasks.map((t) => (t.id === taskId ? updated : t)),
            }))
            if (cleanUpdates.status !== undefined) syncActivities()
            pushToast('Task updated')
          })
          .catch((err) => pushToast(err.message || 'Failed to update task', 'error'))
        return
      }

      setState((prev) => {
        const existing = prev.tasks.find((t) => t.id === taskId)
        if (!existing) return prev
        const statusChanged =
          cleanUpdates.status !== undefined && cleanUpdates.status !== existing.status
        const nextStatus = cleanUpdates.status ?? existing.status
        const statusMeta = TASK_STATUSES.find((s) => s.id === nextStatus)
        const isComplete = nextStatus === 'done'
        const completedAt =
          nextStatus === 'done'
            ? existing.completedAt || new Date().toISOString()
            : cleanUpdates.status !== undefined
              ? null
              : existing.completedAt

        return {
          ...prev,
          tasks: prev.tasks.map((t) =>
            t.id === taskId ? { ...t, ...cleanUpdates, completedAt } : t,
          ),
          activities: statusChanged
            ? prependActivity(prev.activities, {
                type: isComplete ? 'complete' : 'status',
                actorId: currentUserMember.id,
                projectId: cleanUpdates.projectId ?? existing.projectId,
                taskId: existing.id,
                message: isComplete
                  ? 'completed a task'
                  : `updated task status to ${statusMeta?.label || nextStatus}`,
                detail: cleanUpdates.title ?? existing.title,
              })
            : prev.activities,
        }
      })
      pushToast('Task updated')
    },
    [currentUserMember.id, pushToast, syncActivities],
  )

  const deleteTask = useCallback(
    (taskId) => {
      const applyLocalDelete = () => {
        setState((prev) => {
          const target = prev.tasks.find((t) => t.id === taskId)
          return {
            ...prev,
            tasks: prev.tasks.filter((t) => t.id !== taskId),
            activities: target
              ? prependActivity(prev.activities, {
                  type: 'update',
                  actorId: currentUserMember.id,
                  projectId: target.projectId,
                  taskId: null,
                  message: 'deleted a task',
                  detail: target.title,
                })
              : prev.activities,
          }
        })
      }

      if (apiConnectedRef.current) {
        orbitApi
          .deleteTask(taskId)
          .then(() => {
            applyLocalDelete()
            syncActivities()
            pushToast('Task deleted', 'info')
          })
          .catch((err) => pushToast(err.message || 'Failed to delete task', 'error'))
        return
      }

      applyLocalDelete()
      pushToast('Task deleted', 'info')
    },
    [currentUserMember.id, pushToast, syncActivities],
  )

  const addTaskComment = useCallback(
    (taskId, text) => {
      const clean = text.trim()
      if (!clean) return

      if (apiConnectedRef.current) {
        orbitApi
          .addTaskComment(taskId, { text: clean, authorId: currentUserMember.id })
          .then((newComment) => {
            setState((prev) => ({
              ...prev,
              tasks: prev.tasks.map((t) =>
                t.id === taskId ? { ...t, comments: [...(t.comments || []), newComment] } : t,
              ),
            }))
            syncActivities()
            pushToast('Comment posted')
          })
          .catch((err) => pushToast(err.message || 'Failed to post comment', 'error'))
        return
      }

      setState((prev) => {
        const target = prev.tasks.find((t) => t.id === taskId)
        if (!target) return prev
        const newComment = {
          id: makeId('c'),
          authorId: currentUserMember.id,
          text: clean,
          createdAt: new Date().toISOString(),
        }
        return {
          ...prev,
          tasks: prev.tasks.map((t) =>
            t.id === taskId ? { ...t, comments: [...(t.comments || []), newComment] } : t,
          ),
          activities: prependActivity(prev.activities, {
            type: 'comment',
            actorId: currentUserMember.id,
            projectId: target.projectId,
            taskId: target.id,
            message: 'commented on a task',
            commentText: clean,
            detail: target.title,
          }),
        }
      })
      pushToast('Comment posted')
    },
    [currentUserMember.id, pushToast, syncActivities],
  )

  // --- Member actions ---
  const addMember = useCallback(
    (payload) => {
      const name = payload.name.trim()
      const email = payload.email.trim()
      if (!name || !email) return null

      if (apiConnectedRef.current) {
        orbitApi
          .createMember({
            name,
            email,
            role: payload.role || 'Member',
            workspaceIds: payload.workspaceIds || [],
          })
          .then((created) => {
            setState((prev) => ({
              ...prev,
              members: [...prev.members, created],
              workspaces: payload.workspaceIds?.length
                ? prev.workspaces.map((ws) =>
                    payload.workspaceIds.includes(ws.id)
                      ? { ...ws, memberIds: [...ws.memberIds, created.id] }
                      : ws,
                  )
                : prev.workspaces,
            }))
            ;(payload.workspaceIds || []).forEach((wsId) => refreshWorkspaceMembers(wsId))
            syncActivities()
            pushToast(`${created.name} added to team`)
          })
          .catch((err) => pushToast(err.message || 'Failed to add member', 'error'))
        return null
      }

      const id = makeId('m')
      const newMember = {
        id,
        name,
        initials: getInitials(name),
        email,
        role: payload.role || 'Member',
        paletteIndex: Math.floor(Math.random() * AVATAR_PALETTES.length),
      }
      setState((prev) => ({
        ...prev,
        members: [...prev.members, newMember],
        workspaces: payload.workspaceIds?.length
          ? prev.workspaces.map((ws) =>
              payload.workspaceIds.includes(ws.id)
                ? { ...ws, memberIds: [...ws.memberIds, id] }
                : ws,
            )
          : prev.workspaces,
        activities: prependActivity(prev.activities, {
          type: 'member',
          actorId: currentUserMember.id,
          projectId: null,
          taskId: null,
          message: `added ${name} as ${newMember.role}`,
          detail: newMember.email,
        }),
      }))
      pushToast(`${name} added to team`)
      return id
    },
    [currentUserMember.id, pushToast, refreshWorkspaceMembers, syncActivities],
  )

  const updateMember = useCallback(
    (memberId, updates) => {
      if (apiConnectedRef.current) {
        orbitApi
          .updateMember(memberId, updates)
          .then((updated) => {
            setState((prev) => ({
              ...prev,
              members: prev.members.map((m) => (m.id === memberId ? updated : m)),
            }))
            pushToast('Member updated')
          })
          .catch((err) => pushToast(err.message || 'Failed to update member', 'error'))
        return
      }

      setState((prev) => ({
        ...prev,
        members: prev.members.map((m) =>
          m.id === memberId
            ? {
                ...m,
                ...updates,
                initials: updates.name ? getInitials(updates.name) : m.initials,
              }
            : m,
        ),
      }))
      pushToast('Member updated')
    },
    [pushToast],
  )

  const removeMember = useCallback(
    (memberId) => {
      if (isAnyWorkspaceOwner(memberId)) {
        pushToast('Cannot remove a workspace owner', 'info')
        return
      }

      const applyLocalRemove = () => {
        setState((prev) => {
          const target = prev.members.find((m) => m.id === memberId)
          const nextMap = Object.fromEntries(
            Object.entries(prev.workspaceMembersByWsId || {}).map(([wsId, list]) => [
              wsId,
              list.filter((wm) => wm.memberId !== memberId),
            ]),
          )
          return {
            ...prev,
            members: prev.members.filter((m) => m.id !== memberId),
            workspaceMembersByWsId: nextMap,
            workspaces: prev.workspaces.map((ws) => ({
              ...ws,
              memberIds: ws.memberIds.filter((id) => id !== memberId),
            })),
            projects: prev.projects.map((p) => ({
              ...p,
              memberIds: p.memberIds.filter((id) => id !== memberId),
            })),
            tasks: prev.tasks.map((t) =>
              t.assigneeId === memberId ? { ...t, assigneeId: currentUserMember.id } : t,
            ),
            activities: target
              ? prependActivity(prev.activities, {
                  type: 'member',
                  actorId: currentUserMember.id,
                  projectId: null,
                  taskId: null,
                  message: 'removed team member',
                  detail: target.name,
                })
              : prev.activities,
          }
        })
      }

      if (apiConnectedRef.current) {
        orbitApi
          .deleteMember(memberId)
          .then(() => {
            applyLocalRemove()
            syncActivities()
            pushToast('Member removed', 'info')
          })
          .catch((err) => pushToast(err.message || 'Failed to remove member', 'error'))
        return
      }

      applyLocalRemove()
      pushToast('Member removed', 'info')
    },
    [currentUserMember.id, isAnyWorkspaceOwner, pushToast, syncActivities],
  )

  // --- Notification & Settings actions ---
  const markAllNotificationsRead = useCallback(() => {
    if (apiConnectedRef.current) {
      orbitApi
        .markAllNotificationsRead()
        .then((notifications) => setState((prev) => ({ ...prev, notifications })))
        .catch(() => {})
      return
    }
    setState((prev) => ({
      ...prev,
      notifications: prev.notifications.map((n) => ({ ...n, read: true })),
    }))
  }, [])

  const markNotificationRead = useCallback((id) => {
    if (apiConnectedRef.current) {
      orbitApi
        .markNotificationRead(id)
        .then((updated) =>
          setState((prev) => ({
            ...prev,
            notifications: prev.notifications.map((n) => (n.id === id ? updated : n)),
          })),
        )
        .catch(() => {})
      return
    }
    setState((prev) => ({
      ...prev,
      notifications: prev.notifications.map((n) => (n.id === id ? { ...n, read: true } : n)),
    }))
  }, [])

  const updateSettings = useCallback(
    (updates) => {
      if (apiConnectedRef.current) {
        orbitApi
          .updateSettings(updates)
          .then((nextSettings) => {
            setState((prev) => {
              const targetId = currentUserMember.id === 'm-ts' ? 'm-ts' : null
              const nextMembers =
                targetId && (updates.userName || updates.userEmail)
                  ? prev.members.map((m) =>
                      m.id === targetId
                        ? {
                            ...m,
                            name: nextSettings.userName,
                            initials: getInitials(nextSettings.userName),
                            email: nextSettings.userEmail,
                          }
                        : m,
                    )
                  : prev.members
              return {
                ...prev,
                settings: nextSettings,
                members: nextMembers,
              }
            })
            pushToast('Settings saved')
          })
          .catch((err) => pushToast(err.message || 'Failed to save settings', 'error'))
        return
      }

      setState((prev) => {
        const nextSettings = { ...prev.settings, ...updates }
        const nextMembers =
          updates.userName || updates.userEmail
            ? prev.members.map((m) =>
                m.id === currentUserMember.id
                  ? {
                      ...m,
                      name: nextSettings.userName,
                      initials: getInitials(nextSettings.userName),
                      email: nextSettings.userEmail,
                    }
                  : m,
              )
            : prev.members
        return {
          ...prev,
          settings: nextSettings,
          members: nextMembers,
        }
      })
      pushToast('Settings saved')
    },
    [currentUserMember.id, pushToast],
  )

  const resetDemoData = useCallback(() => {
    if (apiConnectedRef.current) {
      orbitApi
        .resetDemo()
        .then(() => {
          resetClientSessionState()
          pushToast('Demo data restored. Please sign in again.', 'info')
        })
        .catch((err) => pushToast(err.message || 'Failed to reset demo data', 'error'))
      return
    }

    const fresh = createInitialData()
    setState({ ...fresh, workspaceMembersByWsId: {} })
    setSelectedWorkspaceFilter('all')
    setSelectedProjectFilter('all')
    pushToast('Demo data restored to defaults')
  }, [pushToast, resetClientSessionState])

  // --- Computed statistics ---
  const stats = useMemo(() => {
    const total = state.tasks.length
    const completed = state.tasks.filter((t) => t.status === 'done').length
    const inProgress = state.tasks.filter(
      (t) => t.status === 'in_progress' || t.status === 'review',
    ).length
    const todo = state.tasks.filter((t) => t.status === 'todo').length
    const pending = total - completed
    const overdue = state.tasks.filter(isTaskOverdue).length
    const completionRate = total > 0 ? Math.round((completed / total) * 100) : 0
    return { total, completed, inProgress, todo, pending, overdue, completionRate }
  }, [state.tasks])

  const value = {
    state,
    apiMode,
    authStatus,
    authUser,
    authPromptTab,
    setAuthPromptTab,
    loginUser,
    registerUser,
    logoutUser,
    stats,
    currentUserMember,
    getWorkspaceRole,
    canManageWorkspace,
    canDeleteWorkspace,
    canManageAnyWorkspace,
    canDeleteTask,
    isAnyWorkspaceOwner,
    canManageTeamMember,
    refreshWorkspaceMembers,
    inviteWorkspaceMember,
    updateWorkspaceMemberRole,
    removeWorkspaceMember,
    activeTab,
    setActiveTab,
    showLanding,
    setShowLanding,
    enterApp,
    selectedWorkspaceFilter,
    setSelectedWorkspaceFilter,
    selectedProjectFilter,
    setSelectedProjectFilter,
    openWorkspaceProjects,
    openProjectTasks,
    addWorkspace,
    updateWorkspace,
    deleteWorkspace,
    addProject,
    updateProject,
    deleteProject,
    addTask,
    moveTask,
    updateTask,
    deleteTask,
    addTaskComment,
    addMember,
    updateMember,
    removeMember,
    markAllNotificationsRead,
    markNotificationRead,
    updateSettings,
    resetDemoData,
    toasts,
    pushToast,
    dismissToast,
  }

  return <OrbitContext.Provider value={value}>{children}</OrbitContext.Provider>
}
