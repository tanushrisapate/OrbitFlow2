import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { orbitApi, setAccessToken, setAuthCallbacks } from '../api/orbitApi'
import { OrbitContext } from './OrbitContextInstance'
import { AUTH_VIEW_TO_PATH, PATH_TO_TAB, TAB_TO_PATH } from '../routes/routePaths'
import {
  AVATAR_PALETTES,
  TASK_STATUSES,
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
    projectMembersByProjectId: {},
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

const INIT_TIMEOUT_MS = 8000

function isSessionInvalidError(err) {
  return err?.status === 401 || err?.status === 403
}

async function executeSessionInit({
  signal,
  alreadyAuthenticated,
  apiConnectedRef,
  setIsBootstrapping,
  setApiError,
  setConnectionError,
  setAuthUser,
  setState,
  setAuthStatus,
}) {
  try {
    await orbitApi.health(signal, { timeoutMs: INIT_TIMEOUT_MS })
  } catch (err) {
    if (err?.name === 'AbortError' && !err?.isTimeout) return
    apiConnectedRef.current = false
    if (alreadyAuthenticated) {
      setApiError(
        err?.message ||
          'Unable to reach the server. Please check your connection and try again.',
      )
      return
    }
    setAccessToken(null)
    setAuthUser(null)
    setState(createEmptyApiState())
    setConnectionError(
      err?.message ||
        'Unable to reach the server. Please check your connection and try again.',
    )
    setAuthStatus('unavailable')
    return
  }

  apiConnectedRef.current = true
  setIsBootstrapping(true)
  try {
    const authData = await orbitApi.refresh({ timeoutMs: INIT_TIMEOUT_MS })
    const serverState = await orbitApi.fetchBootstrapState(signal)
    if (signal?.aborted) return
    setApiError('')
    setConnectionError('')
    setAuthUser(authData.user)
    setState(serverState)
    setAuthStatus('authenticated')
  } catch (err) {
    if (err?.name === 'AbortError' && !err?.isTimeout) return
    if (isSessionInvalidError(err)) {
      setAccessToken(null)
      setAuthUser(null)
      setState(createEmptyApiState())
      setConnectionError('')
      setAuthStatus('unauthenticated')
      return
    }
    if (alreadyAuthenticated) {
      setApiError(
        err?.message ||
          'Temporary server error while verifying your session. Please try again.',
      )
      return
    }
    setAuthUser(null)
    setState(createEmptyApiState())
    setConnectionError(
      err?.message ||
        'The server is temporarily unavailable. Please try again in a moment.',
    )
    setAuthStatus('unavailable')
  } finally {
    if (!signal?.aborted) {
      setIsBootstrapping(false)
    }
  }
}

function makeId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
}

export function OrbitProvider({ children }) {
  const navigate = useNavigate()
  const location = useLocation()
  const cleanPath = location.pathname.replace(/\/+$/, '') || '/'
  const searchParams = useMemo(() => new URLSearchParams(location.search), [location.search])

  const [state, setState] = useState(createEmptyApiState)
  const [authStatus, setAuthStatus] = useState('checking') // 'checking' | 'authenticated' | 'unauthenticated' | 'unavailable'
  const [authUser, setAuthUser] = useState(null)
  const [authPromptTab, setAuthPromptTab] = useState('login')
  const [authViewEmail, setAuthViewEmail] = useState('')
  const [isBootstrapping, setIsBootstrapping] = useState(false)
  const [apiError, setApiError] = useState('')
  const [connectionError, setConnectionError] = useState('')
  const [sessionExpiredMessage, setSessionExpiredMessage] = useState('')
  const apiConnectedRef = useRef(false)
  const authStatusRef = useRef(authStatus)
  const retryControllerRef = useRef(null)
  const [workspaceFilterState, setWorkspaceFilterState] = useState('all')
  const [projectFilterState, setProjectFilterState] = useState('all')
  const [toasts, setToasts] = useState([])

  useEffect(() => {
    authStatusRef.current = authStatus
  }, [authStatus])

  const activeTab = PATH_TO_TAB[cleanPath] || 'dashboard'
  const selectedWorkspaceFilter =
    cleanPath === '/projects' ? searchParams.get('workspaceId') || 'all' : workspaceFilterState
  const selectedProjectFilter =
    cleanPath === '/tasks' ? searchParams.get('projectId') || 'all' : projectFilterState

  const setSelectedWorkspaceFilter = useCallback(
    (workspaceId) => {
      const nextVal = workspaceId || 'all'
      setWorkspaceFilterState(nextVal)
      if (cleanPath === '/projects') {
        const nextParams = new URLSearchParams(location.search)
        if (nextVal === 'all') {
          nextParams.delete('workspaceId')
        } else {
          nextParams.set('workspaceId', nextVal)
        }
        const qs = nextParams.toString()
        navigate(`/projects${qs ? `?${qs}` : ''}`)
      }
    },
    [cleanPath, location.search, navigate],
  )

  const setSelectedProjectFilter = useCallback(
    (projectId) => {
      const nextVal = projectId || 'all'
      setProjectFilterState(nextVal)
      if (cleanPath === '/tasks') {
        const nextParams = new URLSearchParams(location.search)
        if (nextVal === 'all') {
          nextParams.delete('projectId')
        } else {
          nextParams.set('projectId', nextVal)
        }
        const qs = nextParams.toString()
        navigate(`/tasks${qs ? `?${qs}` : ''}`)
      }
    },
    [cleanPath, location.search, navigate],
  )

  const clearApiError = useCallback(() => setApiError(''), [])
  const clearSessionExpiredMessage = useCallback(() => setSessionExpiredMessage(''), [])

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

  const handleMutationError = useCallback(
    (err, fallbackMessage) => {
      const msg = err?.message || fallbackMessage
      if (err?.status === 0) {
        setApiError(msg)
      }
      pushToast(msg, 'error')
      return msg
    },
    [pushToast],
  )

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const resetClientSessionState = useCallback(() => {
    setAccessToken(null)
    setAuthUser(null)
    setAuthStatus('unauthenticated')
    setIsBootstrapping(false)
    setApiError('')
    setConnectionError('')
    setState(createEmptyApiState())
    setWorkspaceFilterState('all')
    setProjectFilterState('all')
  }, [])

  const hydrateAuthenticatedSession = useCallback(async (user) => {
    setIsBootstrapping(true)
    try {
      const serverState = await orbitApi.fetchBootstrapState()
      apiConnectedRef.current = true
      setApiError('')
      setConnectionError('')
      setSessionExpiredMessage('')
      setAuthUser(user)
      setState(serverState)
      setAuthStatus('authenticated')
      return serverState
    } finally {
      setIsBootstrapping(false)
    }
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
        setSessionExpiredMessage('Your session has expired. Please sign in again.')
        resetClientSessionState()
        pushToast('Session expired. Please sign in again.', 'error')
      },
    })
    return () => setAuthCallbacks({})
  }, [pushToast, resetClientSessionState])

  const runSessionInit = useCallback(
    (signal) =>
      executeSessionInit({
        signal,
        alreadyAuthenticated: authStatusRef.current === 'authenticated',
        apiConnectedRef,
        setIsBootstrapping,
        setApiError,
        setConnectionError,
        setAuthUser,
        setState,
        setAuthStatus,
      }),
    [],
  )

  const retrySessionInit = useCallback(() => {
    if (retryControllerRef.current) {
      retryControllerRef.current.abort()
    }
    if (authStatusRef.current !== 'authenticated') {
      setAuthStatus('checking')
      setConnectionError('')
    }
    const controller = new AbortController()
    retryControllerRef.current = controller
    runSessionInit(controller.signal)
  }, [runSessionInit])

  useEffect(() => {
    const controller = new AbortController()
    const retryRef = retryControllerRef
    runSessionInit(controller.signal)
    return () => {
      controller.abort()
      if (retryRef.current) {
        retryRef.current.abort()
      }
    }
  }, [runSessionInit])

  const syncActivities = useCallback(async () => {
    if (!apiConnectedRef.current) return
    try {
      const activities = await orbitApi.getActivities()
      setState((prev) => ({ ...prev, activities }))
    } catch {
      // non-fatal background sync
    }
  }, [])

  const syncNotifications = useCallback(async () => {
    if (!apiConnectedRef.current) return
    try {
      const notifications = await orbitApi.getNotifications()
      setState((prev) => ({ ...prev, notifications }))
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

  const refreshProjectMembers = useCallback(async (projectId) => {
    if (!apiConnectedRef.current) return []
    try {
      const list = await orbitApi.getProjectMembers(projectId)
      setState((prev) => ({
        ...prev,
        projectMembersByProjectId: {
          ...prev.projectMembersByProjectId,
          [projectId]: list,
        },
      }))
      return list
    } catch {
      return []
    }
  }, [])

  const navigateAuthView = useCallback(
    (view, options = {}) => {
      const nextView = view || 'login'
      const targetPath = AUTH_VIEW_TO_PATH[nextView] || '/login'
      if (options.email !== undefined) {
        setAuthViewEmail(options.email || '')
      }
      if (options.authTab) {
        setAuthPromptTab(options.authTab)
      }
      navigate(targetPath, {
        state: {
          ...(options.state || {}),
          email: options.email !== undefined ? options.email : authViewEmail,
          token: options.token || '',
        },
      })
    },
    [authViewEmail, navigate],
  )

  // --- Auth actions ---
  const loginUser = useCallback(
    async ({ email, password }) => {
      const authData = await orbitApi.login({ email, password })
      await hydrateAuthenticatedSession(authData.user)
      pushToast(`Welcome back, ${authData.user.fullName}`)
      return authData.user
    },
    [hydrateAuthenticatedSession, pushToast],
  )

  const registerUser = useCallback(
    async ({ fullName, email, password }) => {
      const data = await orbitApi.register({ fullName, email, password })
      if (data?.verificationRequired === false && data?.accessToken && data?.user) {
        await hydrateAuthenticatedSession(data.user)
        pushToast(`Welcome to Orbit Flow, ${data.user.fullName}`)
        return data
      }
      pushToast(data.detail || 'Verification email sent', 'info')
      return data
    },
    [hydrateAuthenticatedSession, pushToast],
  )

  const verifyEmailToken = useCallback(
    async (token) => {
      const res = await orbitApi.verifyEmail(token)
      pushToast(res?.detail || 'Email verified successfully')
      return res
    },
    [pushToast],
  )

  const resendVerificationEmail = useCallback(
    async (email) => {
      const res = await orbitApi.resendVerification(email)
      pushToast(res?.detail || 'Verification email processed', 'info')
      return res
    },
    [pushToast],
  )

  const requestPasswordReset = useCallback(
    async (email) => {
      const res = await orbitApi.forgotPassword(email)
      pushToast(res?.detail || 'Password reset request sent', 'info')
      return res
    },
    [pushToast],
  )

  const confirmPasswordReset = useCallback(
    async ({ token, newPassword }) => {
      const res = await orbitApi.resetPassword({ token, newPassword })
      pushToast(res?.detail || 'Password reset successfully')
      return res
    },
    [pushToast],
  )

  const logoutUser = useCallback(async () => {
    try {
      if (apiConnectedRef.current) {
        await orbitApi.logout()
      }
    } catch {
      // clear local auth state regardless
    } finally {
      resetClientSessionState()
      navigate('/login', { replace: true })
      pushToast('Signed out', 'info')
    }
  }, [navigate, pushToast, resetClientSessionState])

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
      const ws = state.workspaces.find((w) => w.id === workspaceId)
      if (!ws) return null
      if (ws.ownerId && ws.ownerId === currentUserMember.id) return 'Owner'
      const roster = state.workspaceMembersByWsId?.[workspaceId] || []
      const entry = roster.find((m) => m.memberId === currentUserMember.id)
      return entry?.role || null
    },
    [currentUserMember.id, state.workspaceMembersByWsId, state.workspaces],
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
    () => state.workspaces.some((ws) => canManageWorkspace(ws.id)),
    [canManageWorkspace, state.workspaces],
  )

  const canCreateProjectInWorkspace = useCallback(
    (workspaceId) => Boolean(getWorkspaceRole(workspaceId)),
    [getWorkspaceRole],
  )

  const canCreateAnyProject = useMemo(
    () => state.workspaces.some((ws) => canCreateProjectInWorkspace(ws.id)),
    [canCreateProjectInWorkspace, state.workspaces],
  )

  const getProjectRole = useCallback(
    (projectId) => {
      if (!projectId) return null
      const roster = state.projectMembersByProjectId?.[projectId] || []
      const entry = roster.find((m) => m.memberId === currentUserMember.id)
      if (!entry?.role) return null
      return entry.role === 'Owner' ? 'Admin' : entry.role
    },
    [currentUserMember.id, state.projectMembersByProjectId],
  )

  const canManageProject = useCallback(
    (projectId) => {
      const role = getProjectRole(projectId)
      return role === 'Admin' || role === 'Owner'
    },
    [getProjectRole],
  )

  const canDeleteProject = useCallback(
    (projectId) => {
      const role = getProjectRole(projectId)
      return role === 'Admin' || role === 'Owner'
    },
    [getProjectRole],
  )

  const canEditTasksInProject = useCallback(
    (projectId) => {
      const role = getProjectRole(projectId)
      return role === 'Owner' || role === 'Admin' || role === 'Member'
    },
    [getProjectRole],
  )

  const canDeleteTasksInProject = useCallback(
    (projectId) => {
      const role = getProjectRole(projectId)
      return role === 'Owner' || role === 'Admin'
    },
    [getProjectRole],
  )

  const canDeleteTask = useCallback(
    (task) => {
      if (!task) return false
      return canDeleteTasksInProject(task.projectId)
    },
    [canDeleteTasksInProject],
  )

  const isAnyWorkspaceOwner = useCallback(
    (memberId) => state.workspaces.some((ws) => ws.ownerId === memberId),
    [state.workspaces],
  )

  const canManageTeamMember = useCallback(
    (memberId) => {
      const managedMatch = state.workspaces.some(
        (ws) => canManageWorkspace(ws.id) && (ws.memberIds || []).includes(memberId),
      )
      if (!managedMatch) return false
      return !state.workspaces.some(
        (ws) => (ws.memberIds || []).includes(memberId) && !canManageWorkspace(ws.id),
      )
    },
    [canManageWorkspace, state.workspaces],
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
  const setActiveTab = useCallback(
    (tab = 'dashboard') => {
      navigate(TAB_TO_PATH[tab] || '/dashboard')
    },
    [navigate],
  )

  const enterApp = useCallback(
    (tab = 'dashboard', options = {}) => {
      if (options.authTab) {
        setAuthPromptTab(options.authTab)
      }
      navigate(TAB_TO_PATH[tab] || '/dashboard')
    },
    [navigate],
  )

  const openWorkspaceProjects = useCallback(
    (workspaceId) => {
      const nextVal = workspaceId || 'all'
      setWorkspaceFilterState(nextVal)
      const qs = nextVal === 'all' ? '' : `?workspaceId=${encodeURIComponent(nextVal)}`
      navigate(`/projects${qs}`)
    },
    [navigate],
  )

  const openProjectTasks = useCallback(
    (projectId) => {
      const nextVal = projectId || 'all'
      setProjectFilterState(nextVal)
      const qs = nextVal === 'all' ? '' : `?projectId=${encodeURIComponent(nextVal)}`
      navigate(`/tasks${qs}`)
    },
    [navigate],
  )

  const openTasksWithFilter = useCallback(
    ({ projectId = 'all', assignee = 'all', due = 'all', taskId = null } = {}) => {
      const nextProj = projectId || 'all'
      setProjectFilterState(nextProj)
      const params = new URLSearchParams()
      if (nextProj !== 'all') params.set('projectId', nextProj)
      if (assignee && assignee !== 'all') params.set('assignee', assignee)
      if (due && due !== 'all') params.set('due', due)
      if (taskId) params.set('taskId', taskId)
      const qs = params.toString()
      navigate(`/tasks${qs ? `?${qs}` : ''}`)
    },
    [navigate],
  )

  // --- Workspace actions ---
  const addWorkspace = useCallback(
    async (payload) => {
      const cleanName = payload.name?.trim()
      if (!cleanName) return null

      const requestedMemberIds = Array.from(
        new Set(
          (payload.memberIds?.length ? payload.memberIds : [currentUserMember.id]).filter(
            Boolean,
          ),
        ),
      )

      if (apiConnectedRef.current) {
        try {
          const created = await orbitApi.createWorkspace({
            name: cleanName,
            description: payload.description?.trim() || '',
            themeId: payload.themeId || 'product',
            memberIds: requestedMemberIds,
          })
          const ownerMembership = {
            workspaceId: created.id,
            memberId: currentUserMember.id,
            role: 'Owner',
            name: currentUserMember.name,
            initials: currentUserMember.initials,
            email: currentUserMember.email,
            paletteIndex: currentUserMember.paletteIndex ?? 0,
          }
          setState((prev) => ({
            ...prev,
            workspaces: [created, ...prev.workspaces],
            workspaceMembersByWsId: {
              ...prev.workspaceMembersByWsId,
              [created.id]:
                prev.workspaceMembersByWsId?.[created.id]?.length > 0
                  ? prev.workspaceMembersByWsId[created.id]
                  : [ownerMembership],
            },
          }))
          await Promise.all([refreshWorkspaceMembers(created.id), syncActivities()])
          pushToast(`Workspace "${created.name}" created`)
          return created
        } catch (err) {
          pushToast(err.message || 'Failed to create workspace', 'error')
          throw err
        }
      }

      const id = makeId('ws')
      const newWorkspace = {
        id,
        ownerId: currentUserMember.id,
        name: cleanName,
        description: payload.description?.trim() || 'Team collaboration workspace.',
        themeId: payload.themeId || 'product',
        memberIds: requestedMemberIds,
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
      return newWorkspace
    },
    [
      currentUserMember.email,
      currentUserMember.id,
      currentUserMember.initials,
      currentUserMember.name,
      currentUserMember.paletteIndex,
      pushToast,
      refreshWorkspaceMembers,
      syncActivities,
    ],
  )

  const updateWorkspace = useCallback(
    async (id, updates) => {
      if (updates.name !== undefined && !updates.name.trim()) return null
      const cleanUpdates = {
        ...updates,
        ...(updates.name !== undefined ? { name: updates.name.trim() } : {}),
        ...(updates.description !== undefined ? { description: updates.description.trim() } : {}),
      }

      if (apiConnectedRef.current) {
        try {
          const updated = await orbitApi.updateWorkspace(id, cleanUpdates)
          setState((prev) => ({
            ...prev,
            workspaces: prev.workspaces.map((ws) => (ws.id === id ? updated : ws)),
          }))
          await refreshWorkspaceMembers(id)
          pushToast('Workspace updated')
          return updated
        } catch (err) {
          pushToast(err.message || 'Failed to update workspace', 'error')
          throw err
        }
      }

      setState((prev) => ({
        ...prev,
        workspaces: prev.workspaces.map((ws) => (ws.id === id ? { ...ws, ...cleanUpdates } : ws)),
      }))
      pushToast('Workspace updated')
      return null
    },
    [pushToast, refreshWorkspaceMembers],
  )

  const deleteWorkspace = useCallback(
    async (id) => {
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
        try {
          await orbitApi.deleteWorkspace(id)
          setApiError('')
          applyLocalDelete()
          syncActivities()
          pushToast('Workspace deleted', 'info')
          return true
        } catch (err) {
          handleMutationError(err, 'Failed to delete workspace')
          return false
        }
      }

      applyLocalDelete()
      pushToast('Workspace deleted', 'info')
      return true
    },
    [
      currentUserMember.id,
      handleMutationError,
      pushToast,
      selectedProjectFilter,
      selectedWorkspaceFilter,
      setSelectedProjectFilter,
      setSelectedWorkspaceFilter,
      state.projects,
      syncActivities,
    ],
  )

  const lookupWorkspaceMember = useCallback(async (workspaceId, email) => {
    return orbitApi.lookupWorkspaceMember(workspaceId, email)
  }, [])

  const addWorkspaceMember = useCallback(
    async (workspaceId, { email, memberId, role = 'Member' }) => {
      if (apiConnectedRef.current) {
        try {
          const added = await orbitApi.addWorkspaceMember(workspaceId, {
            ...(email ? { email } : {}),
            ...(memberId ? { memberId } : {}),
            role,
          })
          setState((prev) => {
            const existsInDirectory = prev.members.some((m) => m.id === added.memberId)
            const nextMembers = existsInDirectory
              ? prev.members
              : [
                  ...prev.members,
                  {
                    id: added.memberId,
                    name: added.name,
                    initials: added.initials,
                    email: added.email,
                    role: 'Member',
                    paletteIndex: added.paletteIndex ?? 0,
                  },
                ]
            return {
              ...prev,
              members: nextMembers,
              workspaces: prev.workspaces.map((ws) =>
                ws.id === workspaceId && !ws.memberIds.includes(added.memberId)
                  ? { ...ws, memberIds: [...ws.memberIds, added.memberId] }
                  : ws,
              ),
              workspaceMembersByWsId: {
                ...prev.workspaceMembersByWsId,
                [workspaceId]: [
                  ...(prev.workspaceMembersByWsId?.[workspaceId] || []).filter(
                    (m) => m.memberId !== added.memberId,
                  ),
                  added,
                ],
              },
            }
          })
          syncActivities()
          pushToast(`Added ${added.name} as ${added.role}`)
          return added
        } catch (err) {
          pushToast(err.message || 'Failed to add workspace member', 'error')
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
          setState((prev) => {
            const wsProjectIds = new Set(
              prev.projects.filter((p) => p.workspaceId === workspaceId).map((p) => p.id),
            )
            const nextProjMembers = { ...prev.projectMembersByProjectId }
            wsProjectIds.forEach((pid) => {
              if (nextProjMembers[pid]) {
                nextProjMembers[pid] = nextProjMembers[pid].filter((m) => m.memberId !== memberId)
              }
            })
            return {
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
              projects: prev.projects.map((p) =>
                wsProjectIds.has(p.id)
                  ? { ...p, memberIds: (p.memberIds || []).filter((id) => id !== memberId) }
                  : p,
              ),
              projectMembersByProjectId: nextProjMembers,
            }
          })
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
    async (payload) => {
      const cleanName = payload.name?.trim()
      if (!cleanName) return null
      const resolvedWorkspaceId = payload.workspaceId || state.workspaces[0]?.id || ''
      const requestedMemberIds = Array.from(
        new Set(
          (payload.memberIds?.length ? payload.memberIds : [currentUserMember.id]).filter(
            Boolean,
          ),
        ),
      )

      if (apiConnectedRef.current) {
        try {
          const created = await orbitApi.createProject({
            workspaceId: resolvedWorkspaceId,
            name: cleanName,
            description: payload.description?.trim() || '',
            dueDate: payload.dueDate === undefined ? getOffsetIsoDate(14) : payload.dueDate,
            symbol: payload.symbol || 'fa-solid fa-folder-open',
            variant: payload.variant || 'green',
            memberIds: requestedMemberIds,
          })
          const adminMembership = {
            id: makeId('pm'),
            projectId: created.id,
            memberId: currentUserMember.id,
            role: 'Admin',
            name: currentUserMember.name,
            initials: currentUserMember.initials,
            email: currentUserMember.email,
            paletteIndex: currentUserMember.paletteIndex ?? 0,
          }
          setState((prev) => ({
            ...prev,
            projects: [created, ...prev.projects],
            projectMembersByProjectId: {
              ...prev.projectMembersByProjectId,
              [created.id]:
                prev.projectMembersByProjectId?.[created.id]?.length > 0
                  ? prev.projectMembersByProjectId[created.id]
                  : [adminMembership],
            },
          }))
          await Promise.all([refreshProjectMembers(created.id), syncActivities()])
          pushToast(`Project "${created.name}" created`)
          return created
        } catch (err) {
          pushToast(err.message || 'Failed to create project', 'error')
          throw err
        }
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
        memberIds: requestedMemberIds,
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
      return newProject
    },
    [
      currentUserMember.email,
      currentUserMember.id,
      currentUserMember.initials,
      currentUserMember.name,
      currentUserMember.paletteIndex,
      pushToast,
      refreshProjectMembers,
      state.workspaces,
      syncActivities,
    ],
  )

  const updateProject = useCallback(
    async (id, updates) => {
      if (updates.name !== undefined && !updates.name.trim()) return null
      const cleanUpdates = {
        ...updates,
        ...(updates.name !== undefined ? { name: updates.name.trim() } : {}),
        ...(updates.description !== undefined ? { description: updates.description.trim() } : {}),
      }

      if (apiConnectedRef.current) {
        try {
          const updated = await orbitApi.updateProject(id, cleanUpdates)
          setState((prev) => ({
            ...prev,
            projects: prev.projects.map((p) => (p.id === id ? updated : p)),
          }))
          await refreshProjectMembers(id)
          pushToast('Project updated')
          return updated
        } catch (err) {
          pushToast(err.message || 'Failed to update project', 'error')
          throw err
        }
      }

      setState((prev) => ({
        ...prev,
        projects: prev.projects.map((p) => (p.id === id ? { ...p, ...cleanUpdates } : p)),
      }))
      pushToast('Project updated')
      return null
    },
    [pushToast, refreshProjectMembers],
  )

  const inviteProjectMember = useCallback(
    async (projectId, { memberId, role = 'Member' }) => {
      if (apiConnectedRef.current) {
        try {
          const added = await orbitApi.inviteProjectMember(projectId, { memberId, role })
          setState((prev) => ({
            ...prev,
            projects: prev.projects.map((p) =>
              p.id === projectId && !p.memberIds.includes(memberId)
                ? { ...p, memberIds: [...p.memberIds, memberId] }
                : p,
            ),
            projectMembersByProjectId: {
              ...prev.projectMembersByProjectId,
              [projectId]: [
                ...(prev.projectMembersByProjectId?.[projectId] || []).filter(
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
          pushToast(err.message || 'Failed to add project member', 'error')
          throw err
        }
      }
      return null
    },
    [pushToast, syncActivities],
  )

  const updateProjectMemberRole = useCallback(
    async (projectId, memberId, role) => {
      if (apiConnectedRef.current) {
        try {
          const updated = await orbitApi.updateProjectMemberRole(projectId, memberId, { role })
          setState((prev) => ({
            ...prev,
            projectMembersByProjectId: {
              ...prev.projectMembersByProjectId,
              [projectId]: (prev.projectMembersByProjectId?.[projectId] || []).map((m) =>
                m.memberId === memberId ? updated : m,
              ),
            },
          }))
          pushToast(`${updated.name} is now ${updated.role} in this project`)
          return updated
        } catch (err) {
          pushToast(err.message || 'Failed to update project role', 'error')
          throw err
        }
      }
      return null
    },
    [pushToast],
  )

  const removeProjectMember = useCallback(
    async (projectId, memberId) => {
      if (apiConnectedRef.current) {
        try {
          await orbitApi.removeProjectMember(projectId, memberId)
          setState((prev) => ({
            ...prev,
            projects: prev.projects.map((p) =>
              p.id === projectId
                ? { ...p, memberIds: p.memberIds.filter((id) => id !== memberId) }
                : p,
            ),
            projectMembersByProjectId: {
              ...prev.projectMembersByProjectId,
              [projectId]: (prev.projectMembersByProjectId?.[projectId] || []).filter(
                (m) => m.memberId !== memberId,
              ),
            },
          }))
          syncActivities()
          pushToast('Member removed from project', 'info')
        } catch (err) {
          pushToast(err.message || 'Failed to remove project member', 'error')
          throw err
        }
      }
    },
    [pushToast, syncActivities],
  )

  const deleteProject = useCallback(
    async (id) => {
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
        try {
          await orbitApi.deleteProject(id)
          setApiError('')
          applyLocalDelete()
          syncActivities()
          pushToast('Project deleted', 'info')
          return true
        } catch (err) {
          handleMutationError(err, 'Failed to delete project')
          return false
        }
      }

      applyLocalDelete()
      pushToast('Project deleted', 'info')
      return true
    },
    [
      currentUserMember.id,
      handleMutationError,
      pushToast,
      selectedProjectFilter,
      setSelectedProjectFilter,
      syncActivities,
    ],
  )

  // --- Task actions ---
  const addTask = useCallback(
    async (payload) => {
      const cleanTitle = payload.title?.trim()
      if (!cleanTitle) return null
      const resolvedProjectId = payload.projectId || state.projects[0]?.id || ''
      const status = payload.status || 'todo'

      if (apiConnectedRef.current) {
        try {
          const created = await orbitApi.createTask({
            projectId: resolvedProjectId,
            title: cleanTitle,
            description: payload.description?.trim() || '',
            status,
            priority: payload.priority || 'medium',
            dueDate: payload.dueDate === undefined ? getOffsetIsoDate(7) : payload.dueDate,
            assigneeId: payload.assigneeId || currentUserMember.id,
          })
          setApiError('')
          setState((prev) => ({ ...prev, tasks: [created, ...prev.tasks] }))
          syncActivities()
          syncNotifications()
          pushToast(`Task "${created.title}" added`)
          return created
        } catch (err) {
          handleMutationError(err, 'Failed to create task')
          return null
        }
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
    [
      currentUserMember.id,
      handleMutationError,
      pushToast,
      state.projects,
      syncActivities,
      syncNotifications,
    ],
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
            setApiError('')
            setState((prev) => ({
              ...prev,
              tasks: prev.tasks.map((t) => (t.id === taskId ? updated : t)),
            }))
            syncActivities()
            syncNotifications()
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
            handleMutationError(err, 'Failed to update task status')
          })
        return
      }

      pushToast(`Moved to ${statusMeta?.label || newStatus}`)
    },
    [
      currentUserMember.id,
      handleMutationError,
      pushToast,
      state.tasks,
      syncActivities,
      syncNotifications,
    ],
  )

  const updateTask = useCallback(
    async (taskId, updates) => {
      if (updates.title !== undefined && !updates.title.trim()) return null
      const cleanUpdates = {
        ...updates,
        ...(updates.title !== undefined ? { title: updates.title.trim() } : {}),
        ...(updates.description !== undefined ? { description: updates.description.trim() } : {}),
      }

      if (apiConnectedRef.current) {
        try {
          const updated = await orbitApi.updateTask(taskId, cleanUpdates)
          setApiError('')
          setState((prev) => ({
            ...prev,
            tasks: prev.tasks.map((t) => (t.id === taskId ? updated : t)),
          }))
          if (cleanUpdates.status !== undefined) syncActivities()
          if (cleanUpdates.status !== undefined || cleanUpdates.assigneeId !== undefined) {
            syncNotifications()
          }
          pushToast('Task updated')
          return updated
        } catch (err) {
          handleMutationError(err, 'Failed to update task')
          return null
        }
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
      return true
    },
    [currentUserMember.id, handleMutationError, pushToast, syncActivities, syncNotifications],
  )

  const deleteTask = useCallback(
    async (taskId) => {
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
        try {
          await orbitApi.deleteTask(taskId)
          setApiError('')
          applyLocalDelete()
          syncActivities()
          pushToast('Task deleted', 'info')
          return true
        } catch (err) {
          handleMutationError(err, 'Failed to delete task')
          return false
        }
      }

      applyLocalDelete()
      pushToast('Task deleted', 'info')
      return true
    },
    [currentUserMember.id, handleMutationError, pushToast, syncActivities],
  )

  const addTaskComment = useCallback(
    async (taskId, text) => {
      const clean = text.trim()
      if (!clean) return null

      if (apiConnectedRef.current) {
        try {
          const newComment = await orbitApi.addTaskComment(taskId, {
            text: clean,
          })
          setApiError('')
          setState((prev) => ({
            ...prev,
            tasks: prev.tasks.map((t) =>
              t.id === taskId ? { ...t, comments: [...(t.comments || []), newComment] } : t,
            ),
          }))
          syncActivities()
          syncNotifications()
          pushToast('Comment posted')
          return newComment
        } catch (err) {
          handleMutationError(err, 'Failed to post comment')
          return null
        }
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
      return true
    },
    [currentUserMember.id, handleMutationError, pushToast, syncActivities, syncNotifications],
  )

  // --- Member actions ---
  const addMember = useCallback(
    async (payload) => {
      const name = payload.name.trim()
      const email = payload.email.trim()
      if (!name || !email) return null

      if (apiConnectedRef.current) {
        try {
          const created = await orbitApi.createMember({
            name,
            email,
            role: payload.role || 'Member',
            workspaceIds: payload.workspaceIds || [],
          })
          setApiError('')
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
          return created
        } catch (err) {
          handleMutationError(err, 'Failed to add member')
          return null
        }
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
    [currentUserMember.id, handleMutationError, pushToast, refreshWorkspaceMembers, syncActivities],
  )

  const updateMember = useCallback(
    async (memberId, updates) => {
      if (apiConnectedRef.current) {
        try {
          const updated = await orbitApi.updateMember(memberId, updates)
          setApiError('')
          setState((prev) => ({
            ...prev,
            members: prev.members.map((m) => (m.id === memberId ? updated : m)),
          }))
          pushToast('Member updated')
          return updated
        } catch (err) {
          handleMutationError(err, 'Failed to update member')
          return null
        }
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
      return true
    },
    [handleMutationError, pushToast],
  )

  const removeMember = useCallback(
    async (memberId) => {
      if (isAnyWorkspaceOwner(memberId)) {
        pushToast('Cannot remove a workspace owner', 'info')
        return false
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
        try {
          await orbitApi.deleteMember(memberId)
          setApiError('')
          applyLocalRemove()
          syncActivities()
          pushToast('Member removed', 'info')
          return true
        } catch (err) {
          handleMutationError(err, 'Failed to remove member')
          return false
        }
      }

      applyLocalRemove()
      pushToast('Member removed', 'info')
      return true
    },
    [currentUserMember.id, handleMutationError, isAnyWorkspaceOwner, pushToast, syncActivities],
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
              const targetId = currentUserMember.id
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
            if (updates.userName || updates.userEmail) {
              setAuthUser((prev) =>
                prev
                  ? {
                      ...prev,
                      fullName: nextSettings.userName,
                      email: nextSettings.userEmail,
                    }
                  : prev,
              )
            }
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
    if (!apiConnectedRef.current) return
    orbitApi
      .resetDemo()
      .then(() => orbitApi.fetchBootstrapState())
      .then((serverState) => {
        setState(serverState)
        setSelectedWorkspaceFilter('all')
        setSelectedProjectFilter('all')
        pushToast('Demo data restored', 'info')
      })
      .catch((err) => pushToast(err.message || 'Failed to reset demo data', 'error'))
  }, [pushToast, setSelectedProjectFilter, setSelectedWorkspaceFilter])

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
    authStatus,
    authUser,
    authPromptTab,
    setAuthPromptTab,
    authViewEmail,
    setAuthViewEmail,
    navigateAuthView,
    verifyEmailToken,
    resendVerificationEmail,
    requestPasswordReset,
    confirmPasswordReset,
    isBootstrapping,
    apiError,
    clearApiError,
    connectionError,
    retrySessionInit,
    sessionExpiredMessage,
    clearSessionExpiredMessage,
    loginUser,
    registerUser,
    logoutUser,
    stats,
    currentUserMember,
    getWorkspaceRole,
    canManageWorkspace,
    canDeleteWorkspace,
    canManageAnyWorkspace,
    canCreateProjectInWorkspace,
    canCreateAnyProject,
    getProjectRole,
    canManageProject,
    canDeleteProject,
    canEditTasksInProject,
    canDeleteTasksInProject,
    canDeleteTask,
    isAnyWorkspaceOwner,
    canManageTeamMember,
    refreshWorkspaceMembers,
    lookupWorkspaceMember,
    addWorkspaceMember,
    updateWorkspaceMemberRole,
    removeWorkspaceMember,
    refreshProjectMembers,
    inviteProjectMember,
    updateProjectMemberRole,
    removeProjectMember,
    activeTab,
    setActiveTab,
    enterApp,
    selectedWorkspaceFilter,
    setSelectedWorkspaceFilter,
    selectedProjectFilter,
    setSelectedProjectFilter,
    openWorkspaceProjects,
    openProjectTasks,
    openTasksWithFilter,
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
