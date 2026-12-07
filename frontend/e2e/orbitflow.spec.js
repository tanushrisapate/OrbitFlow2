import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

const API_URL = process.env.PLAYWRIGHT_API_URL || 'http://localhost:8000/api/v1'
const THIS_DIR = path.dirname(fileURLToPath(import.meta.url))
const DEV_EMAIL_DIR = path.resolve(THIS_DIR, '../../backend/.dev_emails')

function uniqueEmail(prefix) {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}@example.com`
}

async function readLatestTokenForEmail(email, options = {}) {
  const { pathFragment = '', timeoutMs = 10_000 } =
    typeof options === 'number' ? { timeoutMs: options } : options
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (fs.existsSync(DEV_EMAIL_DIR)) {
      const entries = fs
        .readdirSync(DEV_EMAIL_DIR)
        .filter((f) => f.endsWith('.json'))
        .map((f) => {
          try {
            return JSON.parse(fs.readFileSync(path.join(DEV_EMAIL_DIR, f), 'utf-8'))
          } catch {
            return null
          }
        })
        .filter(Boolean)
        .sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')))
      for (const parsed of entries) {
        if (parsed.to?.toLowerCase() !== email.toLowerCase()) continue
        if (pathFragment && !parsed.textBody?.includes(pathFragment)) continue
        const match = parsed.textBody?.match(/token=([A-Za-z0-9_-]+)/)
        if (match) return match[1]
      }
    }
    await new Promise((r) => setTimeout(r, 200))
  }
  throw new Error(`Timed out waiting for dev email token for ${email}`)
}

async function openAuthFromLanding(page) {
  await page.goto('/', { waitUntil: 'domcontentloaded' })
  const cta = page.locator('.landing-nav-cta')
  await expect(cta).toBeVisible()
  await cta.click()
}

async function registerAndVerifyApi(request, fullName, email, password) {
  const reg = await request.post(`${API_URL}/auth/register`, {
    data: { fullName, email, password },
  })
  expect(reg.status()).toBe(201)
  const verifyToken = await readLatestTokenForEmail(email)
  const ver = await request.post(`${API_URL}/auth/verify-email`, {
    data: { token: verifyToken },
  })
  expect(ver.status()).toBe(200)
}

async function registerVerifyAndLoginApi(request, fullName, email, password) {
  await registerAndVerifyApi(request, fullName, email, password)
  const login = await request.post(`${API_URL}/auth/login`, {
    data: { email, password },
  })
  expect(login.status()).toBe(200)
  return login.json()
}

test.describe('OrbitFlow2 End-to-End Regression & Security', () => {
  test('registration, email verification, zero-workspace CRUD, delete confirm, and refresh persistence', async ({
    page,
    request,
  }) => {
    const email = uniqueEmail('e2e_owner')
    const password = 'StrongPassword123!'

    await openAuthFromLanding(page)
    await page.getByRole('tab', { name: 'Create Account' }).click()

    // Form validation check on empty submit
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByText('Full name must be at least 2 characters.')).toBeVisible()

    await page.locator('#auth-fullname').fill('E2E Owner')
    await page.locator('#auth-email').fill(email)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()

    // Unverified user sees verification instructions
    await expect(page.getByRole('heading', { name: 'Check your email' })).toBeVisible()
    const verifyToken = await readLatestTokenForEmail(email)

    // Visit /verify-email?token=... link from email
    await page.goto(`/verify-email?token=${verifyToken}`, { waitUntil: 'domcontentloaded' })
    await expect(page.locator('.auth-success')).toContainText(/Email verified successfully/i)
    await page.getByRole('button', { name: 'Continue to Sign In' }).click()

    // Sign in with verified credentials
    await page.locator('#auth-email').fill(email)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()

    // Zero-workspace state verified
    await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening), / })).toBeVisible()
    await page.getByRole('button', { name: 'Workspaces', exact: true }).click()
    await expect(page.getByText(/no workspaces yet/i)).toBeVisible()

    // Create first workspace
    await page.getByRole('button', { name: 'Create Workspace' }).first().click()
    await page.locator('#ws-name').fill('E2E Product Space')
    await page.locator('#ws-desc').fill('Playwright persistence verification')
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: 'E2E Product Space' })).toBeVisible()

    // Exercise Workspace Add Member email lookup UI (unknown email vs verified OrbitFlow user)
    const teammateEmail = uniqueEmail('e2e_teammate')
    await registerAndVerifyApi(request, 'Teammate E2E', teammateEmail, password)
    await page.getByRole('button', { name: 'Add Member' }).first().click()
    await expect(page.locator('#ws-add-member-email')).toBeVisible()
    const lookupForm = page.locator('form').filter({ has: page.locator('#ws-add-member-email') })
    await page.locator('#ws-add-member-email').fill('no_such_orbitflow_user@example.com')
    await lookupForm.getByRole('button', { name: 'Add Member' }).click()
    await expect(page.getByText(/No OrbitFlow account/i)).toBeVisible()

    await page.locator('#ws-add-member-email').fill(teammateEmail)
    await lookupForm.getByRole('button', { name: 'Add Member' }).click()
    await expect(page.getByText('Teammate E2E', { exact: true })).toBeVisible()
    await expect(page.getByText(/Default role: Member/i)).toBeVisible()
    await page.getByRole('button', { name: 'Confirm Add', exact: true }).click()
    await expect(page.getByText(/Default role: Member/i)).toHaveCount(0)
    await expect(page.getByText('Teammate E2E', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Close', exact: true }).click()

    // Create project in workspace
    await page.getByRole('button', { name: 'Projects', exact: true }).click()
    await page.getByRole('button', { name: /new project/i }).first().click()
    await page.locator('#proj-name').fill('E2E Launch Project')
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: 'E2E Launch Project' })).toBeVisible()

    // Create task and validate empty title guard
    await page.getByRole('button', { name: 'Tasks', exact: true }).click()
    await page.getByRole('button', { name: /new task/i }).first().click()
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByText('Task title is required.')).toBeVisible()

    await page.locator('#task-title').fill('Verify PostgreSQL Persistence')
    await page.locator('#task-desc').fill('Check persistence after page reload')
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: 'Verify PostgreSQL Persistence' })).toBeVisible()

    // Open Task Details, add comment, verify delete confirmation modal
    await page.getByRole('heading', { name: 'Verify PostgreSQL Persistence' }).click()
    await expect(page.getByRole('heading', { name: 'Task Details' })).toBeVisible()

    await page.getByPlaceholder('Write a comment...').fill('Persisted E2E comment')
    await page.getByRole('button', { name: 'Post' }).click()
    await expect(page.getByText('Persisted E2E comment')).toBeVisible()

    // Delete confirmation prompt appears and can be cancelled
    await page.getByRole('button', { name: 'Delete Task' }).click()
    await expect(page.getByText(/Are you sure you want to delete/i)).toBeVisible()
    await page.getByRole('button', { name: 'Cancel' }).last().click()

    // Change task status to Done and save
    await page.locator('#edit-task-status').selectOption('done')
    await page.getByRole('button', { name: 'Save Changes' }).click()

    // Refresh browser while on /tasks and verify URL & PostgreSQL data persist without returning to landing
    await expect(page).toHaveURL(/\/tasks$/)
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/tasks$/)
    await expect(page.getByRole('heading', { name: 'Tasks' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Verify PostgreSQL Persistence' })).toBeVisible()
    await page.getByRole('heading', { name: 'Verify PostgreSQL Persistence' }).click()
    await expect(page.getByText('Persisted E2E comment')).toBeVisible()
    await expect(page.locator('#edit-task-status')).toHaveValue('done')
  })

  test('forgot/reset password, project RBAC in UI, network error banner, and mobile viewport', async ({
    page,
    request,
  }) => {
    const ownerEmail = uniqueEmail('e2e_rbac_owner')
    const rahulEmail = uniqueEmail('e2e_rbac_rahul')
    const initialPassword = 'StrongPassword123!'
    const newPassword = 'UpdatedPassword456!'

    // Seed isolated RBAC scenario via live API
    const ownerAuth = await registerVerifyAndLoginApi(
      request,
      'RBAC Owner',
      ownerEmail,
      initialPassword,
    )
    const ownerHeaders = { Authorization: `Bearer ${ownerAuth.accessToken}` }

    await registerAndVerifyApi(request, 'Rahul E2E', rahulEmail, initialPassword)

    const outsiderEmail = uniqueEmail('e2e_outsider')
    await registerAndVerifyApi(request, 'Outsider E2E', outsiderEmail, initialPassword)

    const wsRes = await request.post(`${API_URL}/workspaces`, {
      headers: ownerHeaders,
      data: { name: 'RBAC Space', description: 'Per-project roles' },
    })
    const wsId = (await wsRes.json()).id
    const wsAddRes = await request.post(`${API_URL}/workspaces/${wsId}/members`, {
      headers: ownerHeaders,
      data: { email: rahulEmail },
    })
    expect(wsAddRes.status()).toBe(201)
    const rahulId = (await wsAddRes.json()).memberId

    const projARes = await request.post(`${API_URL}/projects`, {
      headers: ownerHeaders,
      data: { workspaceId: wsId, name: 'Project Alpha Admin' },
    })
    const projAId = (await projARes.json()).id
    const projBRes = await request.post(`${API_URL}/projects`, {
      headers: ownerHeaders,
      data: { workspaceId: wsId, name: 'Project Beta Member' },
    })
    const projBId = (await projBRes.json()).id
    const projPrivateRes = await request.post(`${API_URL}/projects`, {
      headers: ownerHeaders,
      data: { workspaceId: wsId, name: 'Project Gamma Private' },
    })
    expect(projPrivateRes.status()).toBe(201)

    await request.post(`${API_URL}/projects/${projAId}/members`, {
      headers: ownerHeaders,
      data: { memberId: rahulId, role: 'Admin' },
    })
    await request.post(`${API_URL}/projects/${projBId}/members`, {
      headers: ownerHeaders,
      data: { memberId: rahulId, role: 'Member' },
    })
    await request.post(`${API_URL}/tasks`, {
      headers: ownerHeaders,
      data: { projectId: projBId, title: 'Project Member Task', priority: 'high' },
    })

    // Forgot Password -> Reset Password flow in UI
    await openAuthFromLanding(page)
    await page.getByRole('button', { name: 'Forgot password?' }).click()
    await expect(page.getByRole('heading', { name: 'Forgot Password' })).toBeVisible()
    await page.locator('#forgot-email').fill(rahulEmail)
    await page.locator('form button[type="submit"]').click()
    await expect(page.locator('.auth-success')).toContainText(/If an account exists for that email/i)

    const resetToken = await readLatestTokenForEmail(rahulEmail)
    await page.goto(`/reset-password?token=${resetToken}`, { waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('heading', { name: 'Reset Password' })).toBeVisible()
    await page.locator('#reset-new-password').fill(newPassword)
    await page.locator('#reset-confirm-password').fill(newPassword)
    await page.locator('form button[type="submit"]').click()
    await expect(page.locator('.auth-success')).toContainText(/Password has been reset successfully/i)
    await page.getByRole('button', { name: 'Sign In with New Password' }).click()

    // Old password rejected; new password succeeds
    await page.locator('#auth-email').fill(rahulEmail)
    await page.locator('#auth-password').fill(initialPassword)
    await page.locator('form button[type="submit"]').click()
    await expect(page.locator('.auth-alert')).toBeVisible()

    await page.locator('#auth-password').fill(newPassword)
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening), Rahul E2E/ })).toBeVisible()
    // Dashboard & Analytics hide private Project Gamma Private from Rahul
    await expect(page.locator('.dashboard-project-card', { hasText: 'Project Alpha Admin' })).toBeVisible()
    await expect(page.getByText('Project Gamma Private')).toHaveCount(0)
    await page.getByRole('button', { name: 'Analytics', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Analytics' })).toBeVisible()
    await expect(page.getByRole('cell', { name: /Project Alpha Admin/ })).toBeVisible()
    await expect(page.getByText('Project Gamma Private')).toHaveCount(0)

    // Private project hidden on /projects; Alpha shows Admin and Beta shows Member
    await page.getByRole('button', { name: 'Projects', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Project Alpha Admin' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Project Beta Member' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Project Gamma Private' })).toHaveCount(0)

    // Verify Workspace Add Member email lookup UI & parent-workspace scoping on Project Alpha Admin
    await page.getByRole('button', { name: 'Members for Project Alpha Admin' }).click()
    const memberSelectText = await page.getByLabel('Select workspace member to add to project').textContent()
    expect(memberSelectText).not.toContain('Outsider E2E')
    await page.getByRole('button', { name: 'Close', exact: true }).click()

    // Normal Workspace Member (Rahul) CAN create a new project in RBAC Space and becomes Project Admin
    await page.getByRole('button', { name: /new project/i }).first().click()
    await expect(page.locator('#proj-ws')).toHaveValue(wsId)
    await page.locator('#proj-name').fill('Rahul Member Project')
    await page.getByRole('button', { name: 'Create Project', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Rahul Member Project' })).toBeVisible()
    await page.getByRole('button', { name: 'Members for Rahul Member Project' }).click()
    const memberProjDialog = page.getByRole('dialog', { name: 'Members • Rahul Member Project' })
    await expect(memberProjDialog.getByText('Rahul E2E', { exact: true })).toBeVisible()
    await expect(memberProjDialog.locator('.role-pill-sm.admin')).toHaveText('Admin')
    await page.getByRole('button', { name: 'Close', exact: true }).click()

    const ownerProjsRes = await request.get(`${API_URL}/projects`, { headers: ownerHeaders })
    expect(ownerProjsRes.status()).toBe(200)
    const ownerProjNames = (await ownerProjsRes.json()).map((p) => p.name)
    expect(ownerProjNames).not.toContain('Rahul Member Project')

    const wsMembersRes = await request.get(`${API_URL}/workspaces/${wsId}/members`, {
      headers: ownerHeaders,
    })
    const rahulWsEntry = (await wsMembersRes.json()).find((m) => m.memberId === rahulId)
    expect(rahulWsEntry?.role).toBe('Member')

    // Check Project Beta Member task detail permissions (Member cannot delete task)
    await page.getByRole('button', { name: 'Tasks', exact: true }).click()
    await page.getByRole('heading', { name: 'Project Member Task' }).click()
    await expect(page.getByText('Project Role: Member')).toBeVisible()
    await expect(page.getByText('Only Project Admins can delete')).toBeVisible()
    await page.getByRole('button', { name: 'Cancel', exact: true }).click()

    // Simulate network disconnect during task creation in Project Alpha
    await page.route(`${API_URL}/tasks`, (route) => {
      if (route.request().method() === 'POST') {
        return route.abort()
      }
      return route.continue()
    })
    await page.getByRole('button', { name: /new task/i }).first().click()
    await page.locator('#task-title').fill('Offline Failure Resilience Task')
    await page
      .getByRole('dialog', { name: 'Create New Task' })
      .getByRole('button', { name: 'Add Task', exact: true })
      .click()
    await expect(page.locator('.api-error-banner')).toBeVisible()
    await expect(page.locator('#task-title')).toBeVisible()
    await page.unroute(`${API_URL}/tasks`)
    await page.getByRole('button', { name: 'Cancel' }).click()

    // Mobile responsive layout check
    await page.setViewportSize({ width: 375, height: 812 })
    await expect(page.getByRole('heading', { name: 'Tasks' })).toBeVisible()
  })

  test('URL routing: unauthenticated redirects, post-login return, route refreshes, back/forward, recovery routes, and expired session', async ({
    page,
    request,
  }) => {
    const ownerEmail = uniqueEmail('e2e_router_owner')
    const outsiderEmail = uniqueEmail('e2e_router_outsider')
    const password = 'StrongPassword123!'

    const ownerAuth = await registerVerifyAndLoginApi(
      request,
      'Router Owner',
      ownerEmail,
      password,
    )
    const ownerHeaders = { Authorization: `Bearer ${ownerAuth.accessToken}` }

    const outsiderAuth = await registerVerifyAndLoginApi(
      request,
      'Router Outsider',
      outsiderEmail,
      password,
    )
    const outsiderHeaders = { Authorization: `Bearer ${outsiderAuth.accessToken}` }

    const wsRes = await request.post(`${API_URL}/workspaces`, {
      headers: ownerHeaders,
      data: { name: 'Router Workspace', description: 'URL persistence check' },
    })
    expect(wsRes.status()).toBe(201)
    const wsId = (await wsRes.json()).id

    const projRes = await request.post(`${API_URL}/projects`, {
      headers: ownerHeaders,
      data: { workspaceId: wsId, name: 'Router Project' },
    })
    expect(projRes.status()).toBe(201)
    const projId = (await projRes.json()).id

    const taskRes = await request.post(`${API_URL}/tasks`, {
      headers: ownerHeaders,
      data: { projectId: projId, title: 'Router Task', priority: 'high' },
    })
    expect(taskRes.status()).toBe(201)
    const taskId = (await taskRes.json()).id

    // Verify backend independently enforces resource-level authorization against ID tampering
    expect((await request.get(`${API_URL}/workspaces/${wsId}`, { headers: outsiderHeaders })).status()).toBe(403)
    expect((await request.get(`${API_URL}/projects/${projId}`, { headers: outsiderHeaders })).status()).toBe(403)
    expect((await request.get(`${API_URL}/tasks/${taskId}`, { headers: outsiderHeaders })).status()).toBe(403)

    // 1. Unauthenticated access to protected routes redirects to /login
    await page.goto('/workspaces', { waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible()

    for (const protectedPath of [
      '/dashboard',
      '/projects',
      '/tasks',
      '/analytics',
      '/activity',
      '/members',
      '/settings',
    ]) {
      await page.evaluate((nextPath) => {
        window.history.pushState({}, '', nextPath)
        window.dispatchEvent(new PopStateEvent('popstate'))
      }, protectedPath)
      await expect(page).toHaveURL(/\/login$/)
      await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible()
    }

    // 2. Unauthenticated visitor can navigate via router between /, /login, /register, and /resend-verification
    await page.getByRole('button', { name: /Home/ }).click()
    await expect(page).toHaveURL(/\/$/)
    await expect(page.locator('.landing-nav-cta')).toContainText('Sign In')
    await page.locator('.landing-nav-cta').click()
    await expect(page).toHaveURL(/\/login$/)

    await page.getByRole('tab', { name: 'Create Account' }).click()
    await expect(page).toHaveURL(/\/register$/)
    await page.getByRole('button', { name: 'Resend verification email' }).click()
    await expect(page).toHaveURL(/\/resend-verification$/)
    await expect(page.getByRole('heading', { name: 'Resend Verification Email' })).toBeVisible()

    // 3. Visiting /workspaces while unauthenticated redirects to /login, then login returns to /workspaces
    await page.evaluate(() => {
      window.history.pushState({}, '', '/workspaces')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page).toHaveURL(/\/login$/)
    await page.locator('#auth-email').fill(ownerEmail)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()

    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Workspaces' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Router Workspace' })).toBeVisible()

    // 4. Refreshing /workspaces stays on /workspaces
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Router Workspace' })).toBeVisible()

    // 5. Refreshing /dashboard stays on /dashboard, and opening / while authenticated redirects to /dashboard
    await page.getByRole('button', { name: 'Dashboard', exact: true }).click()
    await expect(page).toHaveURL(/\/dashboard$/)
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening), / })).toBeVisible()

    await page.evaluate(() => {
      window.history.pushState({}, '', '/')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening), / })).toBeVisible()

    // 6. Refreshing /projects and /tasks preserves route & query filters
    await page.getByRole('button', { name: 'Workspaces', exact: true }).click()
    await page.getByRole('heading', { name: 'Router Workspace' }).click()
    await expect(page).toHaveURL(new RegExp(`/projects\\?workspaceId=${wsId}$`))
    await expect(page.getByRole('heading', { name: 'Router Project' })).toBeVisible()
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(new RegExp(`/projects\\?workspaceId=${wsId}$`))
    await expect(page.getByRole('heading', { name: 'Router Project' })).toBeVisible()

    await page.getByRole('heading', { name: 'Router Project' }).click()
    await expect(page).toHaveURL(new RegExp(`/tasks\\?projectId=${projId}$`))
    await expect(page.getByRole('heading', { name: 'Router Task' })).toBeVisible()
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(new RegExp(`/tasks\\?projectId=${projId}$`))
    await expect(page.getByRole('heading', { name: 'Router Task' })).toBeVisible()

    // 7. Browser back and forward navigation across authenticated routes
    await page.getByRole('button', { name: 'Workspaces', exact: true }).click()
    await expect(page).toHaveURL(/\/workspaces$/)
    await page.getByRole('button', { name: 'Projects', exact: true }).click()
    await expect(page).toHaveURL(/\/projects$/)
    await page.getByRole('button', { name: 'Tasks', exact: true }).click()
    await expect(page).toHaveURL(/\/tasks$/)

    await page.goBack()
    await expect(page).toHaveURL(/\/projects$/)
    await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible()

    await page.goBack()
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Workspaces' })).toBeVisible()

    await page.goForward()
    await expect(page).toHaveURL(/\/projects$/)
    await expect(page.getByRole('heading', { name: 'Projects' })).toBeVisible()

    // 8. Expired/invalid refresh session clears auth state and redirects to /login
    await page.route(`${API_URL}/auth/refresh`, (route) =>
      route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Refresh token has expired.' }),
      }),
    )
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible()
    await page.unroute(`${API_URL}/auth/refresh`)
  })

  test('initApp session recovery: 401 redirects to login; 500, network failure, and timeout preserve route and recover on retry', async ({
    page,
    request,
  }) => {
    const email = uniqueEmail('e2e_recovery_owner')
    const password = 'StrongPassword123!'

    const auth = await registerVerifyAndLoginApi(request, 'Recovery Owner', email, password)
    const headers = { Authorization: `Bearer ${auth.accessToken}` }

    const wsRes = await request.post(`${API_URL}/workspaces`, {
      headers,
      data: { name: 'Recovery Space', description: 'Transient error resilience' },
    })
    expect(wsRes.status()).toBe(201)

    // Initial unauthenticated visit to /workspaces -> 401 on refresh -> /login -> login restores /workspaces
    await page.route(`${API_URL}/auth/refresh`, (route) =>
      route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Refresh token was not provided.' }),
      }),
    )
    await page.goto('/workspaces', { waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/login$/)
    await page.unroute(`${API_URL}/auth/refresh`)

    await page.locator('#auth-email').fill(email)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toBeVisible()

    // 1. 500 error on /auth/refresh during reload: preserves /workspaces, hides protected data, recovers on Retry
    let refreshMode = '500'
    await page.route(`${API_URL}/auth/refresh`, (route) => {
      if (refreshMode === '500') {
        return route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Internal Server Error' }),
        })
      }
      if (refreshMode === 'network') {
        return route.abort('failed')
      }
      if (refreshMode === 'timeout') {
        return route.abort('timedout')
      }
      if (refreshMode === '401') {
        return route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Refresh token has expired.' }),
        })
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(auth),
      })
    })

    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Connecting to Server' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toHaveCount(0)

    refreshMode = '200'
    await page.getByRole('button', { name: 'Retry Connection' }).click()
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toBeVisible()

    // 2. Network failure on /health during reload: preserves /workspaces, never falls back to offline demo, recovers on Retry
    await page.route(`${API_URL}/health`, (route) => route.abort('failed'))
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Connecting to Server' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toHaveCount(0)
    await page.unroute(`${API_URL}/health`)

    await page.getByRole('button', { name: 'Retry Connection' }).click()
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toBeVisible()

    // 3. Timeout on /auth/refresh during reload: preserves /workspaces, shows retry state, recovers on Retry
    refreshMode = 'timeout'
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Connecting to Server' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toHaveCount(0)

    refreshMode = '200'
    await page.getByRole('button', { name: 'Retry Connection' }).click()
    await expect(page).toHaveURL(/\/workspaces$/)
    await expect(page.getByRole('heading', { name: 'Recovery Space' })).toBeVisible()

    // 4. Mid-session 500 on /auth/refresh must NOT clear an already-authenticated session
    refreshMode = '500'
    let failAnalytics401Once = true
    await page.route(`${API_URL}/analytics/summary*`, (route) => {
      if (failAnalytics401Once) {
        failAnalytics401Once = false
        return route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Access token expired' }),
        })
      }
      return route.continue()
    })
    await page.getByRole('button', { name: 'Analytics', exact: true }).click()
    await expect(page).toHaveURL(/\/analytics$/)
    await expect(page.getByRole('heading', { name: 'Analytics' })).toBeVisible()
    await page.unroute(`${API_URL}/analytics/summary*`)

    // 5. 401 on /auth/refresh during reload clears session and redirects to /login without rendering protected content
    refreshMode = '401'
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page).toHaveURL(/\/login$/)
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Analytics' })).toHaveCount(0)
    await page.unroute(`${API_URL}/auth/refresh`)
  })

  test('registration auto-authenticates and redirects to dashboard when email verification is disabled', async ({
    page,
  }) => {
    const email = uniqueEmail('e2e_instant_reg')
    const password = 'StrongPassword123!'
    const nowIso = new Date().toISOString()
    const accessToken = 'e2e_instant_reg_access_token'
    const user = {
      id: 'usr_e2e_instant',
      email,
      fullName: 'Instant Tester',
      isActive: true,
      isVerified: true,
      verifiedAt: nowIso,
      memberId: 'm_e2e_instant',
      createdAt: nowIso,
      updatedAt: nowIso,
    }

    let loginRequested = false
    let verifyRequested = false
    const authorizedBootstrapPaths = []

    await page.route(`${API_URL}/**`, async (route) => {
      const req = route.request()
      const url = new URL(req.url())
      const apiPath = url.pathname.replace(/^\/api\/v1/, '')

      if (apiPath === '/health') {
        return route.continue()
      }
      if (apiPath === '/auth/refresh') {
        return route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Refresh token was not provided.' }),
        })
      }
      if (apiPath === '/auth/login') {
        loginRequested = true
        return route.abort()
      }
      if (apiPath === '/auth/verify-email') {
        verifyRequested = true
        return route.abort()
      }
      if (apiPath === '/auth/register' && req.method() === 'POST') {
        return route.fulfill({
          status: 201,
          contentType: 'application/json',
          body: JSON.stringify({
            detail: 'Registration successful. You are now signed in.',
            email,
            verificationRequired: false,
            accessToken,
            tokenType: 'bearer',
            expiresIn: 900,
            user,
          }),
        })
      }

      if (req.headers()['authorization'] !== `Bearer ${accessToken}`) {
        return route.fulfill({
          status: 401,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Missing or invalid access token.' }),
        })
      }

      authorizedBootstrapPaths.push(apiPath)
      if (apiPath === '/workspaces') {
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            {
              id: 'ws_e2e_a',
              ownerId: 'usr_e2e_instant',
              name: 'Alpha Space',
              description: '',
              themeId: 'product',
              memberIds: ['m_e2e_instant'],
              createdAt: nowIso,
            },
            {
              id: 'ws_e2e_b',
              ownerId: 'usr_e2e_instant',
              name: 'Beta Space',
              description: '',
              themeId: 'ai',
              memberIds: ['m_e2e_instant'],
              createdAt: nowIso,
            },
          ]),
        })
      }
      if (apiPath === '/activities') {
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            {
              id: 'act_e2e_a',
              type: 'create',
              actorId: 'm_e2e_instant',
              workspaceId: 'ws_e2e_a',
              projectId: null,
              taskId: null,
              message: 'created a new workspace',
              detail: 'Alpha Space Event',
              createdAt: nowIso,
            },
            {
              id: 'act_e2e_b',
              type: 'create',
              actorId: 'm_e2e_instant',
              workspaceId: 'ws_e2e_b',
              projectId: null,
              taskId: null,
              message: 'created a new workspace',
              detail: 'Beta Space Event',
              createdAt: nowIso,
            },
          ]),
        })
      }
      if (apiPath === '/dashboard/summary') {
        const wsParam = url.searchParams.get('workspaceId')
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            myTasks: 0,
            dueToday: 0,
            overdue: 0,
            upcoming: 0,
            accessibleProjectsCount: 0,
            accessibleWorkspacesCount: wsParam ? 1 : 2,
            referenceDate: nowIso.slice(0, 10),
          }),
        })
      }
      if (apiPath === '/dashboard/recent-activity') {
        const wsParam = url.searchParams.get('workspaceId')
        const items = [
          {
            id: 'act_e2e_a',
            type: 'create',
            actorId: 'm_e2e_instant',
            actorName: 'Instant Tester',
            actorInitials: 'IT',
            workspaceId: 'ws_e2e_a',
            projectId: null,
            projectName: null,
            taskId: null,
            message: 'created a new workspace',
            detail: 'Alpha Space Event',
            createdAt: nowIso,
          },
          {
            id: 'act_e2e_b',
            type: 'create',
            actorId: 'm_e2e_instant',
            actorName: 'Instant Tester',
            actorInitials: 'IT',
            workspaceId: 'ws_e2e_b',
            projectId: null,
            projectName: null,
            taskId: null,
            message: 'created a new workspace',
            detail: 'Beta Space Event',
            createdAt: nowIso,
          },
        ].filter((a) => !wsParam || a.workspaceId === wsParam)
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(items),
        })
      }
      if (apiPath === '/settings') {
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            theme: 'light',
            defaultView: 'dashboard',
            showToasts: true,
            compactCards: false,
            updatedAt: nowIso,
          }),
        })
      }

      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: '[]',
      })
    })

    await page.goto('/register', { waitUntil: 'domcontentloaded' })
    await page.locator('#auth-fullname').fill('Instant Tester')
    await page.locator('#auth-email').fill(email)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()

    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page.getByRole('heading', { name: /Good (morning|afternoon|evening), Instant Tester/ })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Check your email' })).toHaveCount(0)
    await expect(page.getByText('Alpha Space Event')).toBeVisible()
    await expect(page.getByText('Beta Space Event')).toBeVisible()

    // Dashboard Recent Activity must filter by selected workspace
    await page.getByLabel('Filter dashboard by workspace').selectOption('ws_e2e_a')
    await expect(page.getByText('Alpha Space Event')).toBeVisible()
    await expect(page.getByText('Beta Space Event')).toHaveCount(0)

    expect(loginRequested).toBe(false)
    expect(verifyRequested).toBe(false)
    expect(authorizedBootstrapPaths).toEqual(
      expect.arrayContaining([
        '/members',
        '/workspaces',
        '/projects',
        '/tasks',
        '/activities',
        '/notifications',
        '/settings',
      ]),
    )
    await page.unroute(`${API_URL}/**`)
  })

  test('Dashboard personal focus, Analytics charts/tables, custom ranges, empty states, and retry recovery', async ({
    page,
  }) => {
    const consoleErrors = []
    const pageErrors = []
    let allowSimulatedErrorLog = false
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        const text = msg.text()
        if (allowSimulatedErrorLog && text.includes('status of 500')) return
        consoleErrors.push(text)
      }
    })
    page.on('pageerror', (err) => {
      pageErrors.push(String(err))
    })

    const email = uniqueEmail('e2e_dash_analytics')
    const password = 'StrongPassword123!'

    await openAuthFromLanding(page)
    await page.getByRole('tab', { name: 'Create Account' }).click()
    await page.locator('#auth-fullname').fill('Analytics Lead')
    await page.locator('#auth-email').fill(email)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: 'Check your email' })).toBeVisible()

    const verifyToken = await readLatestTokenForEmail(email)
    await page.goto(`/verify-email?token=${verifyToken}`, { waitUntil: 'domcontentloaded' })
    await page.getByRole('button', { name: 'Continue to Sign In' }).click()
    await page.locator('#auth-email').fill(email)
    await page.locator('#auth-password').fill(password)
    await page.locator('form button[type="submit"]').click()

    await expect(
      page.getByRole('heading', { name: /Good (morning|afternoon|evening), Analytics Lead/ }),
    ).toBeVisible()
    // Reset errors accumulated from anonymous /auth/refresh rate-limiting triggered by prior E2E specs on 127.0.0.1
    consoleErrors.length = 0
    pageErrors.length = 0

    // Empty state on fresh account
    await expect(
      page.getByText("You're all caught up. No tasks need your attention right now."),
    ).toBeVisible()

    // Create Workspace -> Create Project & Tasks via Dashboard Quick Actions
    await page.getByRole('button', { name: 'View Workspaces', exact: true }).click()
    await page.getByRole('button', { name: 'Create Workspace' }).first().click()
    await page.locator('#ws-name').fill('Focus Space')
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: 'Focus Space' })).toBeVisible()

    await page.getByRole('button', { name: 'Dashboard', exact: true }).click()
    await page.getByRole('button', { name: 'Create Project', exact: true }).click()
    await page.locator('#dash-proj-name').fill('Focus Sprint')
    await page.getByRole('dialog', { name: 'Create Project' }).getByRole('button', { name: 'Create Project', exact: true }).click()
    await expect(page.locator('.dashboard-project-card', { hasText: 'Focus Sprint' })).toBeVisible()

    // Create a Due Today task assigned to self + Overdue task
    const myTasksPanel = page.getByRole('region', { name: 'My Tasks' })
    const todayStr = new Date().toISOString().slice(0, 10)
    const pastDate = new Date(Date.now() - 4 * 86400000).toISOString().slice(0, 10)
    await page.getByRole('button', { name: 'Create Task', exact: true }).click()
    await page.locator('#dash-task-title').fill('Today Priority Task')
    await page.locator('#dash-task-due').fill(todayStr)
    await page.getByRole('dialog', { name: 'Create Task' }).getByRole('button', { name: 'Add Task', exact: true }).click()
    await expect(myTasksPanel.getByText('Today Priority Task', { exact: true })).toBeVisible()

    await page.getByRole('button', { name: 'Create Task', exact: true }).click()
    await page.locator('#dash-task-title').fill('Overdue Audit Task')
    await page.locator('#dash-task-due').fill(pastDate)
    await page.getByRole('dialog', { name: 'Create Task' }).getByRole('button', { name: 'Add Task', exact: true }).click()
    await expect(myTasksPanel.getByText('Overdue Audit Task', { exact: true })).toBeVisible()

    // Filter My Tasks tabs (Today vs Overdue)
    await page.getByRole('tab', { name: 'Today', exact: true }).click()
    await expect(myTasksPanel.getByText('Today Priority Task', { exact: true })).toBeVisible()
    await expect(myTasksPanel.getByText('Overdue Audit Task', { exact: true })).toHaveCount(0)

    await page.getByRole('tab', { name: 'Overdue', exact: true }).click()
    await expect(myTasksPanel.getByText('Overdue Audit Task', { exact: true })).toBeVisible()
    await expect(myTasksPanel.getByText('Today Priority Task', { exact: true })).toHaveCount(0)

    // Click Overdue task row to open Task Details and mark Done so Analytics receives real completion timestamp
    await myTasksPanel.getByText('Overdue Audit Task', { exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Task Details' })).toBeVisible()
    await page.locator('#edit-task-status').selectOption('done')
    await page.getByRole('button', { name: 'Save Changes' }).click()
    await expect(page.getByRole('heading', { name: 'Task Details' })).toHaveCount(0)

    // Return to Dashboard and verify Due Today metric card deep-links to /tasks?assignee=me&due=today
    await page.getByRole('button', { name: 'Dashboard', exact: true }).click()
    await page.getByRole('region', { name: 'Personal productivity overview' }).locator('button', { hasText: 'Due Today' }).click()
    await expect(page).toHaveURL(/\/tasks\?assignee=me&due=today/)
    await expect(page.getByText('Filtered view: Assigned to me • Due Today')).toBeVisible()
    await expect(page.getByText('Today Priority Task', { exact: true })).toBeVisible()
    await expect(page.getByText('Overdue Audit Task', { exact: true })).toHaveCount(0)

    // Navigate to Analytics and verify live data, charts, tables, custom date range, and error recovery
    await page.getByRole('button', { name: 'Analytics', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Analytics', exact: true })).toBeVisible()
    await expect(page.getByRole('cell', { name: /Focus Sprint/ })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Completion Trend', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Task Distribution', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Project Performance', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Member Workload', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Overdue Analysis', exact: true })).toBeVisible()
    await expect(page.getByRole('img', { name: 'Completion trend chart' })).toBeVisible()
    await expect(page.getByRole('cell', { name: /Analytics Lead/ })).toBeVisible()

    // Sort Project Performance & filter Custom Date Range to an empty past window
    await page.getByLabel('Sort project performance').selectOption('most_tasks')
    await page.getByLabel('Select analytics period').selectOption('custom')
    await page.getByLabel('Start date').fill('2020-01-01')
    await page.getByLabel('End date').fill('2020-01-10')
    await expect(page.getByText('No overdue tasks in this scope')).toBeVisible()

    // Error & Retry state on Analytics
    let failOnce = true
    await page.route(`${API_URL}/analytics/summary*`, (route) => {
      if (failOnce) {
        failOnce = false
        return route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Simulated analytics error' }),
        })
      }
      return route.continue()
    })
    allowSimulatedErrorLog = true
    await page.getByLabel('Select analytics period').selectOption('month')
    await expect(page.getByRole('alert')).toContainText(/Simulated analytics error/i)
    allowSimulatedErrorLog = false
    await page.getByRole('button', { name: 'Retry', exact: true }).click()
    await expect(page.getByRole('img', { name: 'Completion trend chart' })).toBeVisible()
    await page.unroute(`${API_URL}/analytics/summary*`)

    // Mobile responsive Analytics audit at 375x812
    await page.setViewportSize({ width: 375, height: 812 })
    await expect(page.getByRole('heading', { name: 'Analytics', exact: true })).toBeVisible()
    await expect(page.getByRole('img', { name: 'Completion trend chart' })).toBeVisible()

    // Filters remain usable at 375px
    await page.getByLabel('Select analytics period').selectOption('week')
    await expect(page.getByRole('img', { name: 'Completion trend chart' })).toBeVisible()
    await page.getByLabel('Select analytics period').selectOption('month')
    await expect(page.getByRole('cell', { name: /Focus Sprint/ })).toBeVisible()

    const mobileMetrics = await page.evaluate(() => {
      const doc = document.documentElement
      const chart = document.querySelector('[aria-label="Completion trend chart"]')
      const chartRect = chart ? chart.getBoundingClientRect() : null
      const scrollContainers = Array.from(document.querySelectorAll('.analytics-table-scroll'))
      return {
        scrollWidth: doc.scrollWidth,
        clientWidth: doc.clientWidth,
        chartVisible: Boolean(chartRect && chartRect.width > 0 && chartRect.height > 0),
        chartRight: chartRect ? chartRect.right : 0,
        scrollContainerCount: scrollContainers.length,
        containersContained: scrollContainers.every((el) => {
          const rect = el.getBoundingClientRect()
          return rect.right <= doc.clientWidth + 1 && el.scrollWidth >= el.clientWidth
        }),
      }
    })
    expect(mobileMetrics.scrollWidth).toBeLessThanOrEqual(mobileMetrics.clientWidth)
    expect(mobileMetrics.chartVisible).toBe(true)
    expect(mobileMetrics.chartRight).toBeLessThanOrEqual(375)
    expect(mobileMetrics.scrollContainerCount).toBeGreaterThanOrEqual(2)
    expect(mobileMetrics.containersContained).toBe(true)

    // Sidebar navigation & controls continue to work on mobile
    await page.getByRole('button', { name: 'Dashboard', exact: true }).click()
    await expect(
      page.getByRole('heading', { name: /Good (morning|afternoon|evening), Analytics Lead/ }),
    ).toBeVisible()
    await page.getByRole('button', { name: 'Analytics', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Analytics', exact: true })).toBeVisible()

    expect(consoleErrors).toEqual([])
    expect(pageErrors).toEqual([])
  })
})
