# Orbit Flow

**Plan. Track. Collaborate.** Orbit Flow is a web app for managing workspaces, projects, tasks and team progress in one place.

> **Status: interactive frontend built (client-side persistence).** The React landing page and all core app screens are implemented and persist state in browser `localStorage`. The FastAPI backend, PostgreSQL database, and authentication are planned next (see [docs/api-contract.md](docs/api-contract.md)).

---

## Table of contents

- [Features](#features)
- [Current status](#current-status)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Available scripts](#available-scripts)
- [Planned architecture](#planned-architecture)
- [Data model](#data-model)
- [Roadmap](#roadmap)
- [Author](#author)

---

## Features

**Available in the frontend (persisted locally in `localStorage`):**

- **Landing page:** hero overview, interactive workspace/task preview, feature highlights, and quick navigation into the app.
- **Workspaces:** create, edit, delete, search, switch between grid/list views, and filter projects by workspace.
- **Projects:** create, edit, delete, filter by workspace/status, sort, and jump directly to project tasks.
- **Tasks & Kanban board:** drag-and-drop Kanban board (`To Do`, `In Progress`, `Review`, `Done`) plus list view, search, priority/project filters, task detail modal, and comments.
- **Members:** team directory with role filtering, member invite/edit/removal, and project/task counts.
- **Activity & notifications:** live activity timeline across workspaces, projects, tasks, comments, and members, plus top-bar notification popover.
- **Analytics & dashboard:** task completion stats, overdue tracking, status donut breakdown, and interactive trend charts.
- **Settings:** profile preferences, default task view (`kanban` / `list`), toast/compact card toggles, and demo data reset.

**Planned (backend & auth):**

- **Persistent REST API & database:** sync workspaces, projects, tasks, comments, activity, and analytics with FastAPI and PostgreSQL.
- **Authentication & authorization:** user sign-up/login and role-based workspace access.

## Current status

| Area | State | Notes |
| --- | --- | --- |
| Frontend project (React 19 and Vite 8) | Done | Configured with Oxlint and `OrbitContext` state management |
| Landing page (navbar, hero, live preview, features) | Done | Implemented in `frontend/src/components/LandingPage.jsx` |
| App shell & navigation (Sidebar, TopBar, Modal, Toasts) | Done | Notifications popover, profile menu, and toast alerts |
| Dashboard, Workspaces, Projects & Tasks (Kanban/List) | Done (client-side) | Full CRUD, drag-and-drop, comments, and `localStorage` persistence |
| Analytics, Activity, Members & Settings screens | Done (client-side) | Charts, filterable activity log, member management, demo reset |
| API contract & environment template | Drafted | `.env.example` and `docs/api-contract.md` |
| Backend API (FastAPI) | Not started | Planned under `backend/` |
| Database (PostgreSQL) | Not started | Planned with SQLAlchemy and Alembic |
| Authentication | Not started | Planned JWT / session auth |

## Tech stack

**In the repository now**

| Layer | Technology |
| --- | --- |
| UI library | React 19 |
| Build tool and dev server | Vite 8 |
| Linting | Oxlint |
| Styling & icons | Custom CSS (`orbitflow.css`), Poppins font, Font Awesome 6 |
| Client persistence | Browser `localStorage` (`orbitflow_state_v1`) |

**Planned**

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, Pydantic |
| Database access | SQLAlchemy, Alembic migrations |
| Database | PostgreSQL |
| Testing | Pytest, Postman |

## Project structure

```
OrbitFlow2/
├── .env.example                   # example frontend and planned backend env vars
├── README.md
├── docs/
│   └── api-contract.md            # draft REST API contract for the planned backend
└── frontend/
    ├── index.html                 # SPA HTML entry (loads Poppins & Font Awesome)
    ├── package.json               # dependencies and scripts
    ├── vite.config.js
    ├── .oxlintrc.json
    └── src/
        ├── main.jsx               # React entry point (imports styles/orbitflow.css)
        ├── App.jsx                # root shell switching landing page and app views
        ├── components/            # LandingPage, Sidebar, TopBar, Modal, ToastContainer
        ├── context/               # OrbitContext, OrbitContextInstance, useOrbit
        ├── data/
        │   └── initialData.js     # seed data, themes, statuses, date/format helpers
        ├── styles/
        │   └── orbitflow.css      # active stylesheet for landing page and app shell
        ├── css/                   # legacy per-page stylesheets (not imported by Vite)
        └── views/                 # Dashboard, Workspaces, Projects, Tasks, Analytics,
                                   # Activity, Members, Settings views
```

A `backend/` folder will be added when the API work starts.

## Getting started

### Prerequisites

- [Node.js](https://nodejs.org/) (current LTS) and npm
- Git

### Run the frontend

```bash
git clone https://github.com/tanushrisapate/OrbitFlow2.git
cd OrbitFlow2/frontend
npm install
npm run dev
```

Vite prints a local address (usually `http://localhost:5173`). Open it in your browser.

## Available scripts

Run these from the `frontend/` folder.

| Command | What it does |
| --- | --- |
| `npm run dev` | Starts the development server with hot reload |
| `npm run build` | Creates a production build |
| `npm run preview` | Serves the production build locally |
| `npm run lint` | Checks the code with Oxlint |

## Planned architecture

```
Browser (React)  ──HTTP / JSON──▶  FastAPI  ──SQLAlchemy──▶  PostgreSQL
```

The frontend sends JSON requests to the API. FastAPI validates them with Pydantic, saves data through SQLAlchemy, and returns JSON. Schema changes are tracked with Alembic migrations.

## Data model

| Entity | Purpose | Relationship |
| --- | --- | --- |
| Workspace | Top-level container for a team's work | Has many projects |
| Project | A body of work inside a workspace | Belongs to one workspace; has many tasks |
| Task | A unit of work with priority, deadline and status | Belongs to one project; assigned to one member; has many comments |
| Member | A person in a workspace | Many-to-many with workspaces; can have many tasks |
| Comment | A discussion note on a task | Belongs to one task and one member |
| Activity | A record of a change or event | Linked to a project or task |

## Roadmap

- [x] Create the frontend project with React and Vite
- [x] Finish the landing page and interactive preview
- [x] Build workspace, project, task, member, activity, analytics, and settings screens (client-side state)
- [x] Draft environment template (`.env.example`) and API contract (`docs/api-contract.md`)
- [ ] Backend setup, models and migrations
- [ ] CRUD API for workspaces, projects and tasks
- [ ] Comments and activity endpoints
- [ ] Analytics endpoints and server-backed dashboard
- [ ] Authentication

## Author

Tanushri Sapate

## License

To be decided.
