export const STORAGE_KEY = 'orbitflow_state_v1'

export const WORKSPACE_THEMES = [
  { id: 'product', label: 'Emerald', icon: 'fa-solid fa-users', bg: '#e8f5e9', color: '#2d8044' },
  { id: 'ai', label: 'Forest', icon: 'fa-solid fa-flask', bg: '#eaf5e8', color: '#35864a' },
  { id: 'hackathon', label: 'Amber', icon: 'fa-solid fa-trophy', bg: '#fff6e1', color: '#d79a27' },
  { id: 'research', label: 'Violet', icon: 'fa-regular fa-clipboard', bg: '#f1eaff', color: '#7650cf' },
  { id: 'placement', label: 'Cobalt', icon: 'fa-solid fa-graduation-cap', bg: '#e9f0ff', color: '#325d9c' },
  { id: 'personal', label: 'Gold', icon: 'fa-regular fa-user', bg: '#fff7e6', color: '#cf9532' },
]

export const AVATAR_PALETTES = [
  { bg: '#dcebdc', color: '#285638' },
  { bg: '#e8eee5', color: '#285638' },
  { bg: '#f0e9df', color: '#6b4f2b' },
  { bg: '#e3ece9', color: '#1d4d42' },
  { bg: '#e9eef8', color: '#2e4d82' },
  { bg: '#f2e8f5', color: '#633d73' },
]

export const PROJECT_SYMBOLS = [
  { symbol: 'fa-solid fa-globe', variant: 'green', label: 'Web' },
  { symbol: 'fa-solid fa-mobile-screen-button', variant: 'yellow', label: 'Mobile' },
  { symbol: 'fa-solid fa-diagram-project', variant: 'green', label: 'Workflow' },
  { symbol: 'fa-solid fa-wand-magic-sparkles', variant: 'yellow', label: 'AI' },
  { symbol: 'fa-solid fa-dumbbell', variant: 'green', label: 'Health' },
  { symbol: 'fa-solid fa-rocket', variant: 'green', label: 'Launch' },
]

export const TASK_STATUSES = [
  { id: 'todo', label: 'To Do', columnClass: 'todo-column' },
  { id: 'in_progress', label: 'In Progress', columnClass: 'progress-column' },
  { id: 'review', label: 'Review', columnClass: 'review-column' },
  { id: 'done', label: 'Done', columnClass: 'done-column' },
]

export const PRIORITIES = [
  { id: 'high', label: 'High' },
  { id: 'medium', label: 'Medium' },
  { id: 'low', label: 'Low' },
]

export function getInitials(name) {
  const parts = String(name || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
  if (parts.length === 0) return 'OF'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
}

export function getOffsetIsoDate(daysOffset = 0) {
  const date = new Date()
  date.setHours(0, 0, 0, 0)
  date.setDate(date.getDate() + daysOffset)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function formatShortDate(isoDate) {
  if (!isoDate) return 'No date'
  const date = new Date(isoDate + 'T00:00:00')
  if (Number.isNaN(date.getTime())) return isoDate
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

export function isTaskOverdue(task) {
  if (!task.dueDate || task.status === 'done') return false
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const due = new Date(task.dueDate + 'T00:00:00')
  if (Number.isNaN(due.getTime())) return false
  return due < today
}

export function formatRelativeTime(isoTimestamp) {
  if (!isoTimestamp) return 'Just now'
  const date = new Date(isoTimestamp)
  if (Number.isNaN(date.getTime())) return isoTimestamp
  const diffMs = Date.now() - date.getTime()
  const diffMins = Math.floor(diffMs / 60000)
  if (diffMins < 1) return 'Just now'
  if (diffMins < 60) return `${diffMins}m ago`
  const diffHours = Math.floor(diffMins / 60)
  if (diffHours < 24) return `${diffHours}h ago`
  const diffDays = Math.floor(diffHours / 24)
  if (diffDays === 1) return 'Yesterday'
  if (diffDays < 7) return `${diffDays}d ago`
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

export function createInitialData() {
  const now = Date.now()
  const minsAgo = (m) => new Date(now - m * 60000).toISOString()
  const hoursAgo = (h) => new Date(now - h * 3600000).toISOString()
  const daysAgo = (d) => new Date(now - d * 86400000).toISOString()

  const members = [
    {
      id: 'm-ts',
      name: 'Tanushri Sapate',
      initials: 'TS',
      email: 'tanushri@orbitflow.com',
      role: 'Admin',
      paletteIndex: 0,
    },
    {
      id: 'm-rs',
      name: 'Riya Singh',
      initials: 'RS',
      email: 'riya@orbitflow.com',
      role: 'Member',
      paletteIndex: 1,
    },
    {
      id: 'm-aa',
      name: 'Aarav Anand',
      initials: 'AA',
      email: 'aarav@orbitflow.com',
      role: 'Member',
      paletteIndex: 2,
    },
    {
      id: 'm-nk',
      name: 'Neha Kulkarni',
      initials: 'NK',
      email: 'neha@orbitflow.com',
      role: 'Admin',
      paletteIndex: 3,
    },
    {
      id: 'm-ap',
      name: 'Aditya Patil',
      initials: 'AP',
      email: 'aditya@orbitflow.com',
      role: 'Member',
      paletteIndex: 4,
    },
    {
      id: 'm-ps',
      name: 'Priya Sharma',
      initials: 'PS',
      email: 'priya@orbitflow.com',
      role: 'Member',
      paletteIndex: 5,
    },
  ]

  const workspaces = [
    {
      id: 'ws-product',
      name: 'Product Team',
      description: 'Core web app design, frontend delivery, and sprint planning.',
      themeId: 'product',
      memberIds: ['m-ts', 'm-rs', 'm-aa', 'm-nk', 'm-ap', 'm-ps'],
      createdAt: daysAgo(30),
    },
    {
      id: 'ws-ai',
      name: 'AI Lab',
      description: 'Smart analytics, automation experiments, and model benchmarks.',
      themeId: 'ai',
      memberIds: ['m-ts', 'm-aa', 'm-nk', 'm-rs'],
      createdAt: daysAgo(24),
    },
    {
      id: 'ws-hackathon',
      name: 'Hackathon',
      description: 'Rapid prototypes, pitch decks, and weekend build sprints.',
      themeId: 'hackathon',
      memberIds: ['m-ts', 'm-nk', 'm-ps', 'm-ap'],
      createdAt: daysAgo(18),
    },
    {
      id: 'ws-research',
      name: 'Research',
      description: 'User interviews, usability studies, and workflow findings.',
      themeId: 'research',
      memberIds: ['m-rs', 'm-aa', 'm-ps'],
      createdAt: daysAgo(15),
    },
    {
      id: 'ws-placement',
      name: 'Placement Prep',
      description: 'DSA practice, mock interviews, and portfolio reviews.',
      themeId: 'placement',
      memberIds: ['m-ts', 'm-aa', 'm-nk', 'm-ap'],
      createdAt: daysAgo(12),
    },
    {
      id: 'ws-personal',
      name: 'Personal',
      description: 'Personal reading list, habit goals, and side projects.',
      themeId: 'personal',
      memberIds: ['m-ts'],
      createdAt: daysAgo(9),
    },
  ]

  const projects = [
    {
      id: 'proj-website',
      workspaceId: 'ws-product',
      name: 'Website Redesign',
      description: 'Revamp the marketing website and improve UX across landing and onboarding.',
      dueDate: getOffsetIsoDate(14),
      symbol: 'fa-solid fa-globe',
      variant: 'green',
      memberIds: ['m-aa', 'm-rs', 'm-ps', 'm-nk'],
      createdAt: daysAgo(14),
    },
    {
      id: 'proj-orbitflow',
      workspaceId: 'ws-product',
      name: 'Orbit Flow',
      description: 'Interactive workspace, task board, and real-time analytics frontend.',
      dueDate: getOffsetIsoDate(18),
      symbol: 'fa-solid fa-diagram-project',
      variant: 'green',
      memberIds: ['m-ts', 'm-nk', 'm-rs'],
      createdAt: daysAgo(11),
    },
    {
      id: 'proj-mobile',
      workspaceId: 'ws-product',
      name: 'Mobile App MVP',
      description: 'Build the first MVP for the mobile application with offline task sync.',
      dueDate: getOffsetIsoDate(24),
      symbol: 'fa-solid fa-mobile-screen-button',
      variant: 'yellow',
      memberIds: ['m-ps', 'm-rs', 'm-ap'],
      createdAt: daysAgo(10),
    },
    {
      id: 'proj-onboarding',
      workspaceId: 'ws-product',
      name: 'Team Onboarding',
      description: 'Improve onboarding checklists, guides, and starter templates.',
      dueDate: getOffsetIsoDate(8),
      symbol: 'fa-solid fa-rocket',
      variant: 'green',
      memberIds: ['m-aa', 'm-ps', 'm-rs'],
      createdAt: daysAgo(8),
    },
    {
      id: 'proj-aidash',
      workspaceId: 'ws-ai',
      name: 'AI Dashboard',
      description: 'Interactive telemetry charts and workload forecasting widgets.',
      dueDate: getOffsetIsoDate(20),
      symbol: 'fa-solid fa-wand-magic-sparkles',
      variant: 'yellow',
      memberIds: ['m-ts', 'm-aa', 'm-nk'],
      createdAt: daysAgo(6),
    },
    {
      id: 'proj-fitcheck',
      workspaceId: 'ws-hackathon',
      name: 'FitCheck',
      description: 'Weekend hackathon wellness & daily habit tracker prototype.',
      dueDate: getOffsetIsoDate(5),
      symbol: 'fa-solid fa-dumbbell',
      variant: 'green',
      memberIds: ['m-ts', 'm-ps', 'm-ap'],
      createdAt: daysAgo(5),
    },
  ]

  const tasks = [
    {
      id: 'task-1',
      projectId: 'proj-website',
      title: 'Design new homepage',
      description: 'Create responsive hero layout, value propositions, and feature highlight grid.',
      status: 'todo',
      priority: 'high',
      dueDate: getOffsetIsoDate(6),
      assigneeId: 'm-aa',
      createdAt: daysAgo(7),
      completedAt: null,
      comments: [
        {
          id: 'c-1',
          authorId: 'm-ts',
          text: 'Make sure the green CTA contrast passes accessibility checks.',
          createdAt: hoursAgo(18),
        },
      ],
    },
    {
      id: 'task-2',
      projectId: 'proj-website',
      title: 'Add pricing section',
      description: 'Compare Free, Team, and Enterprise tiers with monthly/annual toggle.',
      status: 'todo',
      priority: 'medium',
      dueDate: getOffsetIsoDate(8),
      assigneeId: 'm-rs',
      createdAt: daysAgo(6),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-3',
      projectId: 'proj-website',
      title: 'Create UI components',
      description: 'Standardize buttons, status badges, cards, and modal dialogs.',
      status: 'todo',
      priority: 'low',
      dueDate: getOffsetIsoDate(10),
      assigneeId: 'm-ps',
      createdAt: daysAgo(5),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-4',
      projectId: 'proj-website',
      title: 'Build navbar component',
      description: 'Implement sticky navigation with mobile drawer and quick Get Started button.',
      status: 'in_progress',
      priority: 'high',
      dueDate: getOffsetIsoDate(-6),
      assigneeId: 'm-nk',
      createdAt: daysAgo(8),
      completedAt: null,
      comments: [
        {
          id: 'c-2',
          authorId: 'm-aa',
          text: 'Looks good! Please also add the mobile menu.',
          createdAt: hoursAgo(4),
        },
      ],
    },
    {
      id: 'task-5',
      projectId: 'proj-website',
      title: 'Integrate API endpoints',
      description: 'Wire workspace and project data schemas for seamless state sync.',
      status: 'in_progress',
      priority: 'medium',
      dueDate: getOffsetIsoDate(11),
      assigneeId: 'm-aa',
      createdAt: daysAgo(5),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-6',
      projectId: 'proj-website',
      title: 'Update copy and content',
      description: 'Polish headlines and feature descriptions across the landing experience.',
      status: 'review',
      priority: 'medium',
      dueDate: getOffsetIsoDate(7),
      assigneeId: 'm-rs',
      createdAt: daysAgo(4),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-7',
      projectId: 'proj-website',
      title: 'Fix responsive layout',
      description: 'Verify breakpoints at 1100px and 700px across all cards and toolbars.',
      status: 'review',
      priority: 'low',
      dueDate: getOffsetIsoDate(9),
      assigneeId: 'm-ps',
      createdAt: daysAgo(4),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-8',
      projectId: 'proj-website',
      title: 'Set up project structure',
      description: 'Organize components, stylesheets, and state providers.',
      status: 'done',
      priority: 'low',
      dueDate: getOffsetIsoDate(-14),
      assigneeId: 'm-aa',
      createdAt: daysAgo(12),
      completedAt: daysAgo(3),
      comments: [],
    },
    {
      id: 'task-9',
      projectId: 'proj-website',
      title: 'Create initial wireframes',
      description: 'Sketch dashboard, kanban board, and member directory flows.',
      status: 'done',
      priority: 'medium',
      dueDate: getOffsetIsoDate(-12),
      assigneeId: 'm-nk',
      createdAt: daysAgo(11),
      completedAt: daysAgo(1),
      comments: [],
    },
    {
      id: 'task-10',
      projectId: 'proj-orbitflow',
      title: 'Interactive Kanban drag-and-drop',
      description: 'Allow dragging task cards between columns with live counter updates.',
      status: 'done',
      priority: 'high',
      dueDate: getOffsetIsoDate(-3),
      assigneeId: 'm-ts',
      createdAt: daysAgo(6),
      completedAt: daysAgo(0),
      comments: [],
    },
    {
      id: 'task-11',
      projectId: 'proj-orbitflow',
      title: 'Task comments & activity log',
      description: 'Record task moves and new comments straight into the Activity timeline.',
      status: 'in_progress',
      priority: 'high',
      dueDate: getOffsetIsoDate(2),
      assigneeId: 'm-nk',
      createdAt: daysAgo(4),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-12',
      projectId: 'proj-orbitflow',
      title: 'Workspace switcher & filtering',
      description: 'Click any workspace card to inspect its active projects and members.',
      status: 'todo',
      priority: 'medium',
      dueDate: getOffsetIsoDate(12),
      assigneeId: 'm-rs',
      createdAt: daysAgo(3),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-13',
      projectId: 'proj-mobile',
      title: 'Design bottom tab bar navigation',
      description: 'Create clean mobile navigation for Dashboard, Tasks, and Activity.',
      status: 'done',
      priority: 'medium',
      dueDate: getOffsetIsoDate(-8),
      assigneeId: 'm-ps',
      createdAt: daysAgo(9),
      completedAt: daysAgo(2),
      comments: [],
    },
    {
      id: 'task-14',
      projectId: 'proj-mobile',
      title: 'Offline task queue prototype',
      description: 'Persist pending updates locally and replay on reconnect.',
      status: 'in_progress',
      priority: 'high',
      dueDate: getOffsetIsoDate(-5),
      assigneeId: 'm-ap',
      createdAt: daysAgo(7),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-15',
      projectId: 'proj-mobile',
      title: 'Push notification preferences',
      description: 'Allow users to mute non-urgent task reminders.',
      status: 'todo',
      priority: 'low',
      dueDate: getOffsetIsoDate(16),
      assigneeId: 'm-rs',
      createdAt: daysAgo(3),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-16',
      projectId: 'proj-onboarding',
      title: 'Write quick-start checklist',
      description: '3-step guide for creating your first workspace, project, and task.',
      status: 'done',
      priority: 'low',
      dueDate: getOffsetIsoDate(-9),
      assigneeId: 'm-aa',
      createdAt: daysAgo(8),
      completedAt: daysAgo(4),
      comments: [],
    },
    {
      id: 'task-17',
      projectId: 'proj-onboarding',
      title: 'Record interactive walkthrough',
      description: 'Highlight keyboard shortcuts and kanban board workflows.',
      status: 'review',
      priority: 'medium',
      dueDate: getOffsetIsoDate(4),
      assigneeId: 'm-ps',
      createdAt: daysAgo(4),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-18',
      projectId: 'proj-aidash',
      title: 'Build weekly trend SVG chart',
      description: 'Plot weekly completed task counts with interactive hover tooltips.',
      status: 'done',
      priority: 'high',
      dueDate: getOffsetIsoDate(-3),
      assigneeId: 'm-ts',
      createdAt: daysAgo(5),
      completedAt: daysAgo(1),
      comments: [],
    },
    {
      id: 'task-19',
      projectId: 'proj-aidash',
      title: 'Smart deadline risk indicator',
      description: 'Highlight tasks approaching due dates within 48 hours.',
      status: 'todo',
      priority: 'high',
      dueDate: getOffsetIsoDate(10),
      assigneeId: 'm-nk',
      createdAt: daysAgo(2),
      completedAt: null,
      comments: [],
    },
    {
      id: 'task-20',
      projectId: 'proj-fitcheck',
      title: 'Daily streak card animation',
      description: 'Animate habit ring progress smoothly on check-in.',
      status: 'done',
      priority: 'medium',
      dueDate: getOffsetIsoDate(-4),
      assigneeId: 'm-ap',
      createdAt: daysAgo(5),
      completedAt: daysAgo(2),
      comments: [],
    },
    {
      id: 'task-21',
      projectId: 'proj-fitcheck',
      title: 'Prepare demo day pitch deck',
      description: 'Summarize user problem, live demo flow, and architecture.',
      status: 'in_progress',
      priority: 'high',
      dueDate: getOffsetIsoDate(1),
      assigneeId: 'm-ts',
      createdAt: daysAgo(2),
      completedAt: null,
      comments: [],
    },
  ]

  const activities = [
    {
      id: 'act-1',
      type: 'status',
      actorId: 'm-rs',
      projectId: 'proj-website',
      taskId: 'task-4',
      message: 'updated task status to In Progress',
      detail: 'Build navbar component',
      createdAt: minsAgo(42),
    },
    {
      id: 'act-2',
      type: 'comment',
      actorId: 'm-aa',
      projectId: 'proj-website',
      taskId: 'task-4',
      message: 'commented on a task',
      commentText: 'Looks good! Please also add the mobile menu.',
      detail: 'Build navbar component',
      createdAt: hoursAgo(4),
    },
    {
      id: 'act-3',
      type: 'create',
      actorId: 'm-nk',
      projectId: 'proj-website',
      taskId: 'task-3',
      message: 'created a new task',
      detail: 'Create UI components',
      createdAt: hoursAgo(6),
    },
    {
      id: 'act-4',
      type: 'complete',
      actorId: 'm-ts',
      projectId: 'proj-orbitflow',
      taskId: 'task-10',
      message: 'completed a task',
      detail: 'Interactive Kanban drag-and-drop',
      createdAt: hoursAgo(9),
    },
    {
      id: 'act-5',
      type: 'complete',
      actorId: 'm-nk',
      projectId: 'proj-website',
      taskId: 'task-9',
      message: 'completed a task',
      detail: 'Create initial wireframes',
      createdAt: daysAgo(1),
    },
    {
      id: 'act-6',
      type: 'update',
      actorId: 'm-aa',
      projectId: 'proj-website',
      taskId: null,
      message: 'updated project sprint milestone',
      detail: 'Website Redesign',
      createdAt: daysAgo(1),
    },
  ]

  const notifications = [
    {
      id: 'n-1',
      title: 'Aarav Anand commented on "Build navbar component"',
      time: '4h ago',
      read: false,
      targetTab: 'tasks',
      projectId: 'proj-website',
    },
    {
      id: 'n-2',
      title: '2 tasks are past their due date',
      time: 'Today',
      read: false,
      targetTab: 'tasks',
      projectId: 'all',
    },
    {
      id: 'n-3',
      title: 'Orbit Flow sprint progress reached 33%',
      time: 'Yesterday',
      read: true,
      targetTab: 'analytics',
      projectId: 'all',
    },
  ]

  const settings = {
    userName: 'Tanushri Sapate',
    userEmail: 'tanushri@orbitflow.com',
    userRole: 'Workspace Owner',
    defaultView: 'kanban',
    showToasts: true,
    compactCards: false,
  }

  return {
    members,
    workspaces,
    projects,
    tasks,
    activities,
    notifications,
    settings,
  }
}
