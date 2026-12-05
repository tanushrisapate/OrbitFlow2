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

async function readLatestTokenForEmail(email, timeoutMs = 10_000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (fs.existsSync(DEV_EMAIL_DIR)) {
      const files = fs
        .readdirSync(DEV_EMAIL_DIR)
        .filter((f) => f.endsWith('.json'))
        .sort()
        .reverse()
      for (const file of files) {
        const raw = fs.readFileSync(path.join(DEV_EMAIL_DIR, file), 'utf-8')
        const parsed = JSON.parse(raw)
        if (parsed.to?.toLowerCase() === email.toLowerCase()) {
          const match = parsed.textBody?.match(/token=([A-Za-z0-9_-]+)/)
          if (match) return match[1]
        }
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

async function registerVerifyAndLoginApi(request, fullName, email, password) {
  const reg = await request.post(`${API_URL}/auth/register`, {
    data: { fullName, email, password },
  })
  expect(reg.status()).toBe(201)
  const verifyToken = await readLatestTokenForEmail(email)
  const ver = await request.post(`${API_URL}/auth/verify-email`, {
    data: { token: verifyToken },
  })
  expect(ver.status()).toBe(200)
  const login = await request.post(`${API_URL}/auth/login`, {
    data: { email, password },
  })
  expect(login.status()).toBe(200)
  return login.json()
}

test.describe('OrbitFlow2 End-to-End Regression & Security', () => {
  test('registration, email verification, zero-workspace CRUD, delete confirm, and refresh persistence', async ({
    page,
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
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()
    await page.getByRole('button', { name: 'Workspaces', exact: true }).click()
    await expect(page.getByText(/no workspaces yet/i)).toBeVisible()

    // Create first workspace
    await page.getByRole('button', { name: 'Create Workspace' }).first().click()
    await page.locator('#ws-name').fill('E2E Product Space')
    await page.locator('#ws-desc').fill('Playwright persistence verification')
    await page.locator('form button[type="submit"]').click()
    await expect(page.getByRole('heading', { name: 'E2E Product Space' })).toBeVisible()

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

    // Refresh browser and re-verify persisted PostgreSQL data
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page.locator('.landing-nav-cta')).toContainText('Open App')
    await page.locator('.landing-nav-cta').click()
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()
    await page.getByRole('button', { name: 'Tasks', exact: true }).click()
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

    const rahulAuth = await registerVerifyAndLoginApi(
      request,
      'Rahul E2E',
      rahulEmail,
      initialPassword,
    )
    const rahulId = rahulAuth.user.memberId

    const wsRes = await request.post(`${API_URL}/workspaces`, {
      headers: ownerHeaders,
      data: { name: 'RBAC Space', description: 'Per-project roles' },
    })
    const wsId = (await wsRes.json()).id
    await request.post(`${API_URL}/workspaces/${wsId}/members`, {
      headers: ownerHeaders,
      data: { memberId: rahulId, role: 'Member' },
    })

    const projARes = await request.post(`${API_URL}/projects`, {
      headers: ownerHeaders,
      data: { workspaceId: wsId, name: 'Project Alpha Admin' },
    })
    const projAId = (await projARes.json()).id
    const projBRes = await request.post(`${API_URL}/projects`, {
      headers: ownerHeaders,
      data: { workspaceId: wsId, name: 'Project Beta Viewer' },
    })
    const projBId = (await projBRes.json()).id

    await request.post(`${API_URL}/projects/${projAId}/members`, {
      headers: ownerHeaders,
      data: { memberId: rahulId, role: 'Admin' },
    })
    await request.post(`${API_URL}/projects/${projBId}/members`, {
      headers: ownerHeaders,
      data: { memberId: rahulId, role: 'Viewer' },
    })
    await request.post(`${API_URL}/tasks`, {
      headers: ownerHeaders,
      data: { projectId: projBId, title: 'Read Only Viewer Task', priority: 'high' },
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
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()

    // Check Project Beta Viewer read-only enforcement in UI
    await page.getByRole('button', { name: 'Tasks', exact: true }).click()
    await page.getByRole('heading', { name: 'Read Only Viewer Task' }).click()
    await expect(page.getByText(/Read-only access \(Viewer\)/i)).toBeVisible()
    await expect(page.getByText('Project Role: Viewer')).toBeVisible()
    await page.getByRole('button', { name: 'Close', exact: true }).click()

    // Simulate network disconnect during task creation in Project Alpha
    await page.route(`${API_URL}/tasks`, (route) => {
      if (route.request().method() === 'POST') {
        return route.abort()
      }
      return route.continue()
    })
    await page.getByRole('button', { name: /new task/i }).first().click()
    await page.locator('#task-title').fill('Offline Failure Resilience Task')
    await page.getByRole('button', { name: 'Add Task' }).click()
    await expect(page.locator('.api-error-banner')).toBeVisible()
    await expect(page.locator('#task-title')).toBeVisible()
    await page.unroute(`${API_URL}/tasks`)
    await page.getByRole('button', { name: 'Cancel' }).click()

    // Mobile responsive layout check
    await page.setViewportSize({ width: 375, height: 812 })
    await expect(page.getByRole('heading', { name: 'Tasks' })).toBeVisible()
  })
})
