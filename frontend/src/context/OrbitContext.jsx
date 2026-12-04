import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { orbitApi } from '../api/orbitApi'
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

function loadPersistedState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return createInitialData()
    const parsed = JSON.parse(raw)
    if (!parsed || !Array.isArray(parsed.tasks) || !Array.isArray(parsed.projects)) {
      return createInitialData()
    }
    return {
      ...createInitialData(),
      ...parsed,
    }
  } catch {
    return createInitialData()
  }
}

function makeId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
}

export function OrbitProvider({ children }) {
  const [state, setState] = useState(loadPersistedState)
  const [apiMode, setApiMode] = useState('offline')
  const apiConnectedRef = useRef(false)
  const [activeTab, setActiveTab] = useState('dashboard')
  const [showLanding, setShowLanding] = useState(true)
  const [selectedWorkspaceFilter, setSelectedWorkspaceFilter] = useState('all')
  const [selectedProjectFilter, setSelectedProjectFilter] = useState('all')
  const [toasts, setToasts] = useState([])

  useEffect(() => {
    const controller = new AbortController()
    orbitApi
      .fetchBootstrapState(controller.signal)
      .then((serverState) => {
        apiConnectedRef.current = true
        setApiMode('api')
        setState(serverState)
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return
        apiConnectedRef.current = false
        setApiMode('offline')
      })
    return () => {
      controller.abort()
    }
  }, [])

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
    } catch {
      // ignore storage quota errors
    }
  }, [state])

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

  const syncActivities = useCallback(async () => {
    try {
      const activities = await orbitApi.getActivities()
      setState((prev) => ({ ...prev, activities }))
    } catch {
      // non-fatal background sync
    }
  }, [])

  const currentUserMember = useMemo(() => {
    return (
      state.members.find((m) => m.id === 'm-ts') ||
      state.members[0] || {
        id: 'm-ts',
        name: state.settings.userName,
        initials: getInitials(state.settings.userName),
        email: state.settings.userEmail,
        role: 'Admin',
        paletteIndex: 0,
      }
    )
  }, [state.members, state.settings])

  const prependActivity = (activities, activity) => [
    {
      id: makeId('act'),
      createdAt: new Date().toISOString(),
      ...activity,
    },
    ...activities,
  ]

  // --- Navigation helpers ---
  const enterApp = useCallback((tab = 'dashboard') => {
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
            syncActivities()
            pushToast(`Workspace "${created.name}" created`)
          })
          .catch((err) => pushToast(err.message || 'Failed to create workspace', 'error'))
        return null
      }

      const id = makeId('ws')
      const newWorkspace = {
        id,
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
    [currentUserMember.id, pushToast, syncActivities],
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
    [pushToast],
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
          return {
            ...prev,
            workspaces: prev.workspaces.filter((w) => w.id !== id),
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
    [currentUserMember.id, pushToast, syncActivities],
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
      if (memberId === 'm-ts') {
        pushToast('Cannot remove the workspace owner', 'info')
        return
      }

      const applyLocalRemove = () => {
        setState((prev) => {
          const target = prev.members.find((m) => m.id === memberId)
          return {
            ...prev,
            members: prev.members.filter((m) => m.id !== memberId),
            workspaces: prev.workspaces.map((ws) => ({
              ...ws,
              memberIds: ws.memberIds.filter((id) => id !== memberId),
            })),
            projects: prev.projects.map((p) => ({
              ...p,
              memberIds: p.memberIds.filter((id) => id !== memberId),
            })),
            tasks: prev.tasks.map((t) =>
              t.assigneeId === memberId ? { ...t, assigneeId: 'm-ts' } : t,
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
    [currentUserMember.id, pushToast, syncActivities],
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
              const nextMembers =
                updates.userName || updates.userEmail
                  ? prev.members.map((m) =>
                      m.id === 'm-ts'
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
                m.id === 'm-ts'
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
    [pushToast],
  )

  const resetDemoData = useCallback(() => {
    if (apiConnectedRef.current) {
      orbitApi
        .resetDemo()
        .then(() => orbitApi.fetchBootstrapState())
        .then((freshState) => {
          setState(freshState)
          setSelectedWorkspaceFilter('all')
          setSelectedProjectFilter('all')
          pushToast('Demo data restored to defaults')
        })
        .catch((err) => pushToast(err.message || 'Failed to reset demo data', 'error'))
      return
    }

    const fresh = createInitialData()
    setState(fresh)
    setSelectedWorkspaceFilter('all')
    setSelectedProjectFilter('all')
    pushToast('Demo data restored to defaults')
  }, [pushToast])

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
    stats,
    currentUserMember,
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
