# Orbit Flow API Contract

> **Status:** Implemented in `backend/` (FastAPI + SQLAlchemy + Alembic). The React frontend (`frontend/src/context/OrbitContext.jsx`) syncs with this API via `VITE_API_BASE_URL` and falls back to browser `localStorage` (`orbitflow_state_v1`) when offline.

## Conventions

- **Base URL:** `${VITE_API_BASE_URL}` (default `http://localhost:8000/api/v1`)
- **Content type:** `application/json`
- **Timestamps:** ISO-8601 UTC strings (e.g. `2026-12-02T12:00:00Z`); date-only fields (`dueDate`) use `YYYY-MM-DD`.
- **Naming:** Python schemas use `snake_case` internally and serialize/validate as `camelCase` at the JSON boundary.
- **Errors:** Standard FastAPI JSON responses (`400`, `401`, `403`, `404`, `409`, `422`, `429`, `500`) with `{ "detail": "<message>" }`. Validation errors (`422`) also include `errors: [{ "field", "message" }]`.
- **Authorization:** All resource routes require `Authorization: Bearer <accessToken>` (`401` when missing/invalid). Data is isolated to workspaces the authenticated user belongs to (`403` for cross-workspace access). Per-workspace roles (`Owner`, `Admin`, `Member`) enforce:
  - **Workspace:** `Owner`/`Admin`/`Member` view; `Owner`/`Admin` edit & manage workspace members; `Owner` only deletes workspace (owner cannot be removed or demoted).
  - **Project:** `Owner`/`Admin`/`Member` view; `Owner`/`Admin` create, edit, delete.
  - **Task & Comment:** `Owner`/`Admin`/`Member` view, create, edit, move & comment; `Owner`/`Admin` delete tasks.

---

## Health

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service readiness check (`{ "status": "ok" }`, available at both `/health` and `/api/v1/health`) |

---

## Authentication

**User shape (`UserResponse`):** `{ id, email, fullName, isActive, memberId, createdAt, updatedAt }`  
**Auth bundle (`AuthResponse`):** `{ accessToken, tokenType: "bearer", expiresIn, user }`

- **Access token TTL:** Short-lived (`15` minutes default via `ACCESS_TOKEN_EXPIRE_MINUTES`).
- **Refresh token cookie:** `/auth/login` and `/auth/refresh` set an `HttpOnly` cookie (`orbitflow_refresh_token`, `Path=/api/v1/auth`, `SameSite=lax`, `Secure=true` in production). `/auth/refresh` and `/auth/logout` read the refresh token exclusively from the `HttpOnly` cookie (never exposed in or accepted via JSON bodies), enforce CSRF validation (trusted `Origin` in `CORS_ORIGINS` plus `X-Requested-With: XMLHttpRequest`), and use row-locked DB transactions (`SELECT ... FOR UPDATE`).
- **Rate limiting:** `/auth/login`, `/auth/register`, and `/auth/refresh` enforce per-IP sliding-window rate limits (`429 Too Many Requests` + `Retry-After` header; swap to Redis-backed store in multi-instance production).

| Method | Path | Body / Headers | Response |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | `{ fullName, email, password }` (password ≥ 8 chars) | `201 RegisterResponse` (`409` duplicate email, `429` rate limit) |
| `POST` | `/auth/login` | `{ email, password }` | `200 AuthResponse` + sets `HttpOnly` refresh cookie (`401` invalid creds, `403` inactive/unverified, `429` rate limit) |
| `POST` | `/auth/refresh` | `HttpOnly` cookie only (rotates refresh token) | `200 AuthResponse` + sets rotated `HttpOnly` cookie (`401` invalid/revoked/expired, `429` rate limit) |
| `POST` | `/auth/logout` | `HttpOnly` cookie only (revokes & clears cookie) | `200 { detail }` |
| `GET` | `/auth/me` | `Authorization: Bearer <accessToken>` | `200 UserResponse` |

---

## Workspaces

**Resource shape (`WorkspaceResponse`):**
```json
{
  "id": "ws-product",
  "ownerId": "m-ts",
  "name": "Product Team",
  "description": "Core web app design, frontend delivery, and sprint planning.",
  "themeId": "product",
  "memberIds": ["m-ts", "m-rs"],
  "createdAt": "2026-11-02T10:00:00Z"
}
```
Allowed `themeId` values: `product`, `ai`, `hackathon`, `research`, `placement`, `personal`.  
Per-workspace role values (`WorkspaceMemberResponse.role`): `Owner`, `Admin`, `Member`.

| Method | Path | Body / Query | Response |
| --- | --- | --- | --- |
| `GET` | `/workspaces` | Optional `?q=&sortBy=recent\|name&sortOrder=asc\|desc` | `WorkspaceResponse[]` (scoped to caller's workspaces) |
| `GET` | `/workspaces/{workspaceId}` | — | `200 WorkspaceResponse` (`403` non-member) |
| `POST` | `/workspaces` | `{ name, description?, themeId?, memberIds? }` | `201 WorkspaceResponse` (caller becomes `Owner`) |
| `PATCH` | `/workspaces/{workspaceId}` | Partial `{ name, description, themeId, memberIds }` | `200 WorkspaceResponse` (`Owner`/`Admin` only) |
| `DELETE` | `/workspaces/{workspaceId}` | Cascades to workspace projects, tasks, comments & project notifications | `204 No Content` (`Owner` only) |
| `GET` | `/workspaces/{workspaceId}/members` | — | `200 WorkspaceMemberResponse[]` (`Owner`/`Admin`/`Member`) |
| `POST` | `/workspaces/{workspaceId}/members` | `{ memberId, role?: "Admin"\|"Member" }` | `201 WorkspaceMemberResponse` (`Owner`/`Admin` only) |
| `PATCH` | `/workspaces/{workspaceId}/members/{memberId}` | `{ role: "Admin"\|"Member" }` (owner protected) | `200 WorkspaceMemberResponse` (`Owner`/`Admin` only) |
| `DELETE` | `/workspaces/{workspaceId}/members/{memberId}` | Removes non-owner member from workspace | `204 No Content` (`Owner`/`Admin` only) |

---

## Projects

**Resource shape (`ProjectResponse`):**
```json
{
  "id": "proj-orbitflow",
  "workspaceId": "ws-product",
  "name": "Orbit Flow",
  "description": "Interactive workspace, task board, and real-time analytics frontend.",
  "dueDate": "2026-12-22",
  "symbol": "fa-solid fa-diagram-project",
  "variant": "green",
  "memberIds": ["m-ts", "m-nk"],
  "createdAt": "2026-11-21T10:00:00Z"
}
```
Allowed `variant` values: `green`, `yellow`.

| Method | Path | Body / Query | Response |
| --- | --- | --- | --- |
| `GET` | `/projects` | Optional `?workspaceId=&status=active\|completed&q=&sortBy=recent\|progress\|due\|name` | `ProjectResponse[]` |
| `GET` | `/projects/{projectId}` | — | `200 ProjectResponse` |
| `POST` | `/projects` | `{ workspaceId, name, description?, dueDate?, symbol?, variant?, memberIds? }` | `201 ProjectResponse` |
| `PATCH` | `/projects/{projectId}` | Partial project fields | `200 ProjectResponse` |
| `DELETE` | `/projects/{projectId}` | Cascades to project tasks, comments & project notifications | `204 No Content` |

---

## Tasks & Comments

**Resource shape (`TaskResponse`):**
```json
{
  "id": "task-10",
  "projectId": "proj-orbitflow",
  "title": "Interactive Kanban drag-and-drop",
  "description": "Allow dragging task cards between columns with live counter updates.",
  "status": "done",
  "priority": "high",
  "dueDate": "2026-12-01",
  "assigneeId": "m-ts",
  "createdAt": "2026-11-26T10:00:00Z",
  "completedAt": "2026-12-02T10:00:00Z",
  "comments": [
    {
      "id": "c-1",
      "authorId": "m-ts",
      "text": "Verified column counters.",
      "createdAt": "2026-12-02T11:00:00Z"
    }
  ]
}
```
Allowed `status`: `todo`, `in_progress`, `review`, `done`.  
Allowed `priority`: `high`, `medium`, `low`.

| Method | Path | Body / Query | Response |
| --- | --- | --- | --- |
| `GET` | `/tasks` | Optional `?projectId=&status=&priority=&assigneeId=&overdue=true\|false&q=&sortBy=recent\|dueDate\|priority\|title&sortOrder=asc\|desc` | `TaskResponse[]` |
| `GET` | `/tasks/{taskId}` | — | `200 TaskResponse` |
| `POST` | `/tasks` | `{ projectId, title, description?, status?, priority?, dueDate?, assigneeId? }` | `201 TaskResponse` |
| `PATCH` | `/tasks/{taskId}` | Partial `{ title, description, status, priority, dueDate, assigneeId, projectId }` | `200 TaskResponse` |
| `DELETE` | `/tasks/{taskId}` | Cascades to task comments | `204 No Content` |
| `GET` | `/tasks/{taskId}/comments` | — | `200 Comment[]` |
| `POST` | `/tasks/{taskId}/comments` | `{ text, authorId? }` | `201 Comment` |

---

## Members

**Resource shape:** `{ id, name, initials, email, role, paletteIndex }` where `role` is `"Admin"` or `"Member"`.

| Method | Path | Body / Query | Response |
| --- | --- | --- | --- |
| `GET` | `/members` | Optional `?role=&q=` | `Member[]` |
| `GET` | `/members/{memberId}` | — | `200 Member` |
| `POST` | `/members` | `{ name, email, role?, workspaceIds? }` | `201 Member` |
| `PATCH` | `/members/{memberId}` | Partial `{ name, email, role }` | `200 Member` |
| `DELETE` | `/members/{memberId}` | Reassigns tasks to workspace owner (`m-ts`); rejects removing owner (`400`) | `204 No Content` |

---

## Activity, Analytics & User Preferences

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/activities?projectId=&type=&q=` | Chronological activity feed (`create`, `update`, `status`, `complete`, `comment`, `member`) |
| `GET` | `/analytics/summary?period=week\|month\|year&projectId=` | Aggregated counts (`total`, `completed`, `inProgress`, `todo`, `pending`, `overdue`, `completionRate`) and `trend` series |
| `GET` | `/notifications` | Current user's notifications (`id`, `title`, `time`, `read`, `targetTab`, `projectId`) |
| `PATCH` | `/notifications/{notificationId}/read` | Mark single notification as read |
| `POST` | `/notifications/read-all` | Mark all notifications as read |
| `GET` | `/settings` | Fetch profile & UI preferences (`userName`, `userEmail`, `userRole`, `defaultView`, `showToasts`, `compactCards`) |
| `PATCH` | `/settings` | Update profile & UI preferences (syncs owner member profile) |
| `POST` | `/settings/reset-demo` | Reset database to initial seeded demo data |
