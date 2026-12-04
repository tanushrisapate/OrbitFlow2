# Orbit Flow Backend (FastAPI)

FastAPI + SQLAlchemy + Alembic REST API matching [docs/api-contract.md](../docs/api-contract.md).

## Setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

## Database Migrations (Alembic)

```bash
alembic upgrade head
```

## Run Development Server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`  
Base API URL: `http://localhost:8000/api/v1`

## Run Tests

```bash
pytest -v
```
