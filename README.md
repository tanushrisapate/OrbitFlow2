# Orbit Flow

### Plan. Track. Collaborate.

Orbit Flow is a full-stack workspace and project management application designed to help individuals and teams organize projects, manage tasks, collaborate with members, and monitor progress from a centralized dashboard.

It provides workspace-based organization, project tracking, a drag-and-drop Kanban board, team collaboration, role-based access control, and analytics through a modern React interface backed by a FastAPI REST API and PostgreSQL database.

---

## Overview

Managing multiple projects and team responsibilities across different tools can make it difficult to track progress and maintain visibility.

Orbit Flow brings these workflows together in one place.

Users can create workspaces, organize projects, assign tasks, collaborate through comments, monitor team activity, and track progress through analytics.

The application follows a layered backend architecture with separate API, service, repository, and database responsibilities. It also implements authentication and workspace-level authorization to keep user data isolated.

## Features

### 1. Workspace Management
- Create, edit, and delete workspaces.
- Organize projects within individual workspaces.
- Switch between accessible workspaces.
- Manage workspace members.
- Assign workspace-specific roles.
- Restrict workspace access based on membership.

### 2. Project Management
- Create, update, and delete projects.
- Associate projects with workspaces.
- Assign project-specific members and roles (`Owner`, `Admin`, `Member`, `Viewer`).
- Track project status and progress.
- Filter projects by workspace and status.
- Restrict project visibility and actions by workspace and project membership.

### 3. Task Management
- Create, edit, and delete tasks.
- Organize tasks using a Kanban board.
- Drag and drop tasks across workflow stages.
- Switch between Kanban and list views.
- Set task priority and deadlines.
- Assign tasks to workspace members.
- Filter and search tasks.
- Add comments to tasks.

**Kanban workflow:**
- To Do
- In Progress
- Review
- Done

### 4. Authentication and Security
- User registration with mandatory email verification (unverified accounts are restricted from protected endpoints).
- Single-use SHA-256 hashed verification tokens (`24` hour default expiry) and anti-enumeration resend flow.
- Forgot password and reset password flow with `20` minute single-use hashed tokens and full refresh-session revocation.
- Password hashing using Argon2id.
- JWT-based access authentication with short-lived access tokens and HttpOnly refresh-token rotation + replay detection.
- Configurable email provider abstraction (`local` development file outbox or production `resend` HTTPS API via official Resend Python SDK).
- Auth endpoint sliding-window rate limiting across registration, verification, login, refresh, and password recovery.

### 5. Role-Based Access Control (RBAC)

Orbit Flow enforces two independent authorization layers on the backend:

#### Workspace Roles (`WorkspaceMember`)

| Permission | Owner | Admin | Member |
|---|:---:|:---:|:---:|
| View workspace | Yes | Yes | Yes |
| Edit workspace | Yes | Yes | No |
| Delete workspace | Yes | No | No |
| Manage workspace members | Yes | Yes | No |
| Create projects | Yes | Yes | No |

#### Project-Level Roles (`ProjectMember`)

Each workspace member can hold a different role per project (`Owner`, `Admin`, `Member`, or `Viewer`), independently of their role in other projects. Workspace membership is required before project access is granted.

| Permission | Owner | Admin | Member | Viewer |
|---|:---:|:---:|:---:|:---:|
| View project, tasks, comments, analytics | Yes | Yes | Yes | Yes |
| Create and update tasks | Yes | Yes | Yes | No |
| Add task comments | Yes | Yes | Yes | No |
| Edit project and manage project members/roles | Yes | Yes | No | No |
| Delete tasks | Yes | Yes | No | No |
| Delete project | Yes | No | No | No |

Permissions are enforced by the backend (`AuthorizationService`), not just by hiding frontend controls.

### 6. Dashboard and Analytics
- Overview of projects and tasks.
- Task completion statistics.
- Pending and overdue task tracking.
- Task status distribution.
- Project and workspace filtering.
- Interactive progress charts.

### 7. Team Collaboration
- Workspace member directory.
- Member invitations and role management.
- Task assignment.
- Task comments.
- Activity tracking across application operations.
- Notifications and profile settings.

### 8. Activity and Settings
- Track workspace and project activity.
- View recent task and collaboration events.
- Access notifications.
- Configure user preferences.
- Switch default task view.
- Reset demo data.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19 |
| Build Tool | Vite 8 |
| Language | JavaScript |
| Styling | Custom CSS |
| Icons | Font Awesome |
| Backend | Python, FastAPI |
| API Validation | Pydantic |
| ORM | SQLAlchemy |
| Database | PostgreSQL |
| Database Migrations | Alembic |
| Authentication | JWT |
| Password Hashing | Argon2id |
| Testing | Pytest |
| End-to-End Testing | Playwright |
| Frontend Linting | Oxlint |
| API Communication | REST API, JSON |

---

## Architecture

Orbit Flow follows a layered backend architecture that separates HTTP handling, business logic, data access, and database persistence.

### System Architecture

```mermaid
flowchart TD
    U[User / Browser]
    F[React 19 + Vite Frontend]
    API[FastAPI REST API]
    AUTH[Authentication & Authorization]
    S[Service Layer]
    R[Repository Layer]
    DB[(PostgreSQL Database)]

    U --> F
    F <-->|HTTP / JSON| API
    API --> AUTH
    AUTH --> S
    S --> R
    R --> DB
    DB --> R
    R --> S
    S --> API
    API --> F
```

### Backend Request Flow

```text
API Router
    |
    v
Dependencies
(Authentication / Authorization)
    |
    v
Service Layer
(Business Logic)
    |
    v
Repository Layer
(Database Operations)
    |
    v
SQLAlchemy ORM
    |
    v
PostgreSQL
```

**Architecture principles:**
- Separation of concerns.
- Dependency injection.
- Repository pattern.
- Centralized exception handling.
- Pydantic request and response validation.
- Workspace-scoped authorization.
- Database schema management through Alembic.

---

## Database Design

PostgreSQL is used as the persistent data store.

The application includes the following core entities:

| Entity | Responsibility |
|---|---|
| User | Authentication identity, email verification status (`is_verified`, `verified_at`), and account info |
| Member | Workspace and team participation profile |
| Workspace | Top-level organization of work |
| WorkspaceMember | Workspace membership and workspace role association |
| Project | Projects belonging to workspaces |
| ProjectMember | Per-project membership and project-specific role (`Owner`, `Admin`, `Member`, `Viewer`) |
| Task | Individual units of work |
| Comment | Discussions associated with tasks |
| Activity | Records of application activity |
| Notification | User-scoped notifications |
| UserSettings | Per-user preferences and profile sync |
| RefreshToken | Hashed refresh-token records and revocation state |
| EmailVerificationToken | Single-use SHA-256 hashed email verification tokens and expiry |
| PasswordResetToken | Single-use SHA-256 hashed password reset tokens and expiry |

### Important Relationships

- A workspace contains multiple projects.
- A project contains multiple tasks and per-project `ProjectMember` role assignments.
- A task can have multiple comments.
- Users have separate authentication identities (`User`) and team profiles (`Member`); invited `Member` records are only linked after email verification.
- Members can participate in multiple workspaces with independent workspace and project roles.
- `WorkspaceMember` connects members to workspaces and stores their workspace roles.
- A workspace has an owner.
- Notifications and settings are scoped per user.
- Refresh, verification, and password reset tokens are stored as SHA-256 hashes rather than raw token values.

Database changes are managed through version-controlled Alembic migrations.

---

## Project Structure

```text
OrbitFlow2/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── auth.py
│   │   │       ├── workspaces.py
│   │   │       ├── projects.py
│   │   │       ├── tasks.py
│   │   │       ├── members.py
│   │   │       ├── activities.py
│   │   │       ├── analytics.py
│   │   │       ├── notifications.py
│   │   │       └── settings.py
│   │   │
│   │   ├── core/
│   │   │   ├── dependencies.py
│   │   │   └── ...
│   │   │
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── ...
│   │   └── main.py
│   │
│   ├── alembic/
│   │   └── versions/
│   ├── tests/
│   ├── requirements.txt
│   ├── alembic.ini
│   └── .env.example
│
├── frontend/
│   ├── e2e/
│   │   └── orbitflow.spec.js
│   ├── src/
│   │   ├── api/
│   │   │   └── orbitApi.js
│   │   ├── components/
│   │   │   ├── AuthScreen.jsx
│   │   │   ├── AuthRecoveryScreens.jsx
│   │   │   └── ...
│   │   ├── context/
│   │   │   └── OrbitContext.jsx
│   │   ├── data/
│   │   ├── styles/
│   │   ├── views/
│   │   ├── App.jsx
│   │   └── main.jsx
│   │
│   ├── package.json
│   ├── playwright.config.js
│   ├── vite.config.js
│   └── .env.example
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── docs/
│   ├── api-contract.md
│   └── production-security.md
│
├── .gitignore
├── .env.example
└── README.md
```

*The tree above shows the major architectural areas; consult the repository for the exact current filenames and modules.*

---

## Getting Started

Follow these instructions to run Orbit Flow locally.

### Prerequisites

Install the following:

- Git
- Python 3.11 or a compatible version supported by the backend dependencies
- Node.js and npm
- PostgreSQL 17 or a compatible PostgreSQL version

### 1. Clone the Repository

```bash
git clone https://github.com/tanushrisapate/OrbitFlow2.git

cd OrbitFlow2
```

### 2. Backend Setup

Navigate to the backend directory:

```bash
cd backend
```

Create a Python virtual environment:

**Windows PowerShell:**

```powershell
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create your local backend environment file using the provided example:

```powershell
Copy-Item .env.example .env
```

Configure the database connection and authentication settings.

Example configuration:

```env
APP_ENV=development

DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/orbitflow

SECRET_KEY=YOUR_SECURE_RANDOM_SECRET

ACCESS_TOKEN_EXPIRE_MINUTES=15

REFRESH_TOKEN_EXPIRE_DAYS=7

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

FRONTEND_BASE_URL=http://localhost:5173

EMAIL_PROVIDER=local

EMAIL_FROM=no-reply@orbitflow.local

EMAIL_VERIFICATION_EXPIRE_HOURS=24

PASSWORD_RESET_EXPIRE_MINUTES=20
```

In development, `EMAIL_PROVIDER=local` writes verification and password-reset emails as JSON files to `backend/.dev_emails/` without logging tokens. In production (`APP_ENV=production`), `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, and `EMAIL_FROM` are required so transactional emails are sent over HTTPS via the Resend API.

Replace the example credentials and secret with your local values.

**Never commit `.env` files or production secrets to GitHub.**

Create the development database in PostgreSQL if it does not already exist:

```sql
CREATE DATABASE orbitflow;
```

### 4. Apply Database Migrations

From the backend directory:

```bash
alembic upgrade head
```

This applies all available database migrations.

### 5. Start the Backend

From the backend directory:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend API:

```text
http://localhost:8000
```

Interactive API documentation:

```text
http://localhost:8000/docs
```

Health check:

```text
http://localhost:8000/health
```

### 6. Frontend Setup

Open a second terminal:

```bash
cd OrbitFlow2/frontend
```

Install dependencies:

```bash
npm install
```

Create the frontend environment file:

```powershell
Copy-Item .env.example .env.local
```

Configure:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Start the frontend:

```bash
npm run dev
```

Open:

```text
http://localhost:5173
```

---

## Available Scripts

### Frontend

Run commands from the `frontend/` directory.

| Command | Description |
|---|---|
| `npm install` | Install dependencies |
| `npm run dev` | Start the Vite development server |
| `npm run build` | Generate the production build |
| `npm run preview` | Preview the production build |
| `npm run lint` | Run Oxlint |
| `npm run test:e2e` | Run Playwright end-to-end tests |

### Backend

Run commands from the `backend/` directory.

| Command | Description |
|---|---|
| `uvicorn app.main:app --reload` | Start FastAPI development server |
| `pytest -v` | Run backend tests |
| `alembic upgrade head` | Apply database migrations |
| `alembic current` | Show current migration |
| `alembic check` | Check for model and migration differences |
| `alembic revision --autogenerate -m "description"` | Generate a migration |

---

## API Overview

The REST API is versioned under:

```text
/api/v1
```

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register a new unverified account and send verification email |
| POST | `/auth/verify-email` | Verify account ownership using single-use verification token |
| POST | `/auth/resend-verification` | Resend email verification link (anti-enumeration response) |
| POST | `/auth/forgot-password` | Request a password reset email (anti-enumeration response) |
| POST | `/auth/reset-password` | Reset password with single-use token and revoke all sessions |
| POST | `/auth/login` | Authenticate a verified user |
| POST | `/auth/refresh` | Refresh the access token |
| POST | `/auth/logout` | Revoke the refresh session |
| GET | `/auth/me` | Get the authenticated user |

### Workspaces

| Method | Endpoint | Description |
|---|---|---|
| GET | `/workspaces` | List accessible workspaces |
| POST | `/workspaces` | Create a workspace |
| GET | `/workspaces/{workspaceId}` | Get workspace details |
| PATCH | `/workspaces/{workspaceId}` | Update workspace |
| DELETE | `/workspaces/{workspaceId}` | Delete workspace |
| GET | `/workspaces/{workspaceId}/members` | List workspace members |
| POST | `/workspaces/{workspaceId}/members` | Add a workspace member |
| PATCH | `/workspaces/{workspaceId}/members/{memberId}` | Update a member's role |
| DELETE | `/workspaces/{workspaceId}/members/{memberId}` | Remove a member |

### Other API Modules

| Module | Responsibility |
|---|---|
| `/projects` | Project management and per-project member/role assignment (`/projects/{projectId}/members`) |
| `/tasks` | Task management and comments |
| `/members` | Member directory and management |
| `/activities` | Activity tracking |
| `/analytics` | Dashboard and project analytics |
| `/notifications` | User-scoped notifications |
| `/settings` | User-scoped settings (plus development-only `/reset-demo`) |

For complete request schemas, response formats, and endpoint details, see [`docs/api-contract.md`](docs/api-contract.md).

---

## Testing

Orbit Flow uses Pytest for backend testing, Oxlint + Vite for frontend verification, and Playwright for browser end-to-end tests.

The automated test suites cover:

- Registration, mandatory email verification, invited `Member` isolation, and anti-enumeration resend flow.
- Forgot password and reset password single-use tokens, session revocation, and password rejection.
- Password hashing (Argon2id), JWT validation, HttpOnly refresh-token rotation, replay detection, and sliding-window rate limiting.
- Workspace-level and project-level RBAC (`Owner`, `Admin`, `Member`, `Viewer`) and cross-tenant IDOR isolation.
- Project, task, and comment CRUD, analytics, user-scoped notifications/settings, and zero-workspace onboarding.
- Production hardening config validation (Resend HTTPS config, `FRONTEND_BASE_URL`, `CORS_ORIGINS`, `SameSite=None; Secure` cookies).
- Alembic migration upgrades/downgrades and PostgreSQL persistence.

### Latest Verification

| Check | Result |
|---|---|
| Backend tests (`pytest -v` on PostgreSQL 17.9) | 55 passed |
| Backend tests (`pytest -v` on SQLite) | 55 passed |
| Alembic migrations (`upgrade` / `downgrade` / `check`, PostgreSQL 17.9 fresh & incremental from `33ad0be21921`) | Passed (`5bd33703fc6e (head)`) |
| Latest Alembic migration revisions | `8bc99d28ce4b` -> `45e1a1da9f8a` -> `5bd33703fc6e` |
| Frontend lint (`oxlint`) | 0 warnings, 0 errors |
| Frontend production build (`vite build`) | Passed |
| Playwright E2E suite (`npm run test:e2e`, Chromium) | 5 passed |
| GitHub Actions CI (`OrbitFlow2 CI`) | Passed on `8dd8ac8` (run `47778463421`) |
| Production Supabase Alembic revision | Verified at `5bd33703fc6e (head)` (`8bc99d28ce4b`, `45e1a1da9f8a`, `5bd33703fc6e`) |
| Production live verification | Login, logout, page loading, create, and delete operations tested successfully |

*These results reflect the latest verified local, GitHub Actions CI, and production Supabase migration and functional checks.*

---

## Security Considerations

Security is enforced at the backend level:

- Passwords are hashed using Argon2id.
- New accounts require email verification before signing in or accessing protected endpoints; invited `Member` records are linked only after verification.
- Email verification (`24h` default) and password reset (`20m` default) tokens are single-use, cryptographically random, stored only as SHA-256 hashes, and never logged or returned in API responses.
- Password reset revokes all active refresh sessions and clears cookies.
- Access tokens use short-lived JWT authentication; refresh tokens use HttpOnly cookies with rotation and replay detection.
- Workspace-level and project-level RBAC are enforced by centralized backend authorization services.
- Environment secrets are kept outside version control (`backend/.env`, `frontend/.env.local`, `backend/.dev_emails/`).

For production deployment configuration (required environment variables, Resend HTTPS email setup, least-privilege PostgreSQL roles, and backup/recovery guidance), see [`docs/production-security.md`](docs/production-security.md).

---

## Development Roadmap

| Phase | Description | Status |
|---|---|---|
| 1 | Backend architecture and repository pattern | Completed |
| 2 | PostgreSQL integration and migrations | Completed |
| 3 | Authentication and JWT sessions | Completed |
| 4 | Authorization and workspace/project RBAC | Completed |
| 5 | Frontend and backend integration | Completed |
| 6 | Email verification, password reset & security hardening | Completed |
| 7 | CI/CD & automated testing | Completed |
| 8 | Production deployment | Completed (Vercel + Render live; production Supabase verified at `5bd33703fc6e (head)`) |

---

## Future Improvements

Potential areas for further development:

- Real-time collaboration and notifications.
- File attachments for tasks and projects.
- Advanced analytics and reporting.

---

## Author

**Tanushri Sapate**

Computer Science Engineering Student

GitHub: [@tanushrisapate](https://github.com/tanushrisapate)

Project Repository: [OrbitFlow2](https://github.com/tanushrisapate/OrbitFlow2)

---

## License

No open-source license has been selected yet.