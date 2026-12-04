# Orbit Flow API Contract

> **Status:** Implemented in `backend/` (FastAPI + SQLAlchemy + Alembic). The React frontend (`frontend/src/context/OrbitContext.jsx`) syncs with this API via `VITE_API_BASE_URL` and falls back to browser `localStorage` (`orbitflow_state_v1`) when offline.

## Conventions

- **Base URL:** `${VITE_API_BASE_URL}` (default `http://localhost:8000/api/v1`)
- **Content type:** `application/json`
- **Timestamps:** ISO-8601 UTC strings (e.g. `2026-12-02T12:00:00Z`); date-only fields (`dueDate`) use `YYYY-MM-DD`.
- **Naming:** Python schemas use `snake_case` internally and serialize/validate as `camelCase` at the JSON boundary.
- **Errors:** Standard FastAPI JSON responses (`400`, `404`, `409`, `422`, `500`) with `{ "detail": "<message>" }`. Validation errors (`422`) also include `errors: [{ "field", "message" }]`.

---

## Health

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service readiness check (`{ "status": "ok" }`, available at both `/health` and `/api/v1/health`) |

---

## Workspaces

**Resource shape (`WorkspaceResponse`):**
```json
{
  "id": "ws-product",
  "name": "Product Team",
  "description": "Core web app design, frontend delivery, and sprint planning.",
  "themeId": "product",
  "memberIds": ["m-ts", "m-rs"],
  "createdAt": "2026-11-02T10:00:00Z"
}
```
Allowed `themeId` values: `product`, `ai`, `hackathon`, `research`, `placement`, `personal`.

| Method | Path | Body / Query | Response |
| --- | --- | --- | --- |
| `GET` | `/workspaces` | Optional `?q=&sortBy=recent\|name&sortOrder=asc\|desc` | `WorkspaceResponse[]` |
| `GET` | `/workspaces/{workspaceId}` | — | `200 WorkspaceResponse` |
| `POST` | `/workspaces` | `{ name, description?, themeId?, memberIds? }` | `201 WorkspaceResponse` |
| `PATCH` | `/workspaces/{workspaceId}` | Partial `{ name, description, themeId, memberIds }` | `200 WorkspaceResponse` |
| `DELETE` | `/workspaces/{workspaceId}` | Cascades to workspace projects, tasks, comments & project notifications | `204 No Content` |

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
