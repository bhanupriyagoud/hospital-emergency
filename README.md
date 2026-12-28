# MedCoord — Hospital Emergency Resource Coordination System

MedCoord is a full-stack emergency operations and hospital resource coordination platform built with **React + TypeScript + Vite**, **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, and **PostgreSQL 18**.

It supports staff authentication & RBAC, emergency patient intake with private medical document uploads, deterministic priority ordering, atomic multi-resource bundle allocation (beds + equipment + qualified staff), atomic inter-department patient transfers, live SSE real-time updates with reconnection/snapshot recovery, and a transactional outbox worker with `SELECT ... FOR UPDATE SKIP LOCKED`.

---

## Documentation Index

- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — System architecture diagram, database ERD, allocation/transfer/SSE/outbox workflows, fault injection, and reset safety.
- **[docs/API_REFERENCE.md](docs/API_REFERENCE.md)** — Complete `/api/v1` endpoint matrix with auth & RBAC permissions.
- **[docs/TEST_AND_LOAD_REPORT.md](docs/TEST_AND_LOAD_REPORT.md)** — Acceptance test matrix (`MED-01` through `MED-12`), live PostgreSQL 18 concurrency evidence, and 50-client / 1,000-request load test results.

---

## Technology Stack

- **Frontend:** React 19, TypeScript, Vite 8, `oxlint`, CSS custom design system (responsive teal-and-white clinical UI), native `EventSource` SSE client
- **Backend:** Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2.0, `psycopg` v3, Alembic, Argon2/bcrypt password hashing (via project security helper), Uvicorn
- **Database:** PostgreSQL 18 (live production/verification), SQLite in-memory (isolated unit tests only — concurrency tests always execute against live PostgreSQL 18)

---

## Installation & Setup

### 1. Prerequisites
- Python 3.12+ (verified on Python 3.14.3)
- Node.js 20+ (verified on Node v23.11.1)
- PostgreSQL 18 running locally

### 2. Environment Variables

Copy `backend/.env.example` to `backend/.env` and configure:

| Variable | Description | Default / Example |
| --- | --- | --- |
| `APP_ENV` | Runtime environment (`development`, `test`, `production`) | `development` |
| `POSTGRES_HOST` | PostgreSQL host | `localhost` |
| `POSTGRES_PORT` | PostgreSQL port | `5432` |
| `POSTGRES_DB` | Database name | `hospital_emergency` |
| `POSTGRES_USER` | Database user | `postgres` |
| `POSTGRES_PASSWORD` | Database password (**required**) | *(secret)* |
| `SECRET_KEY` | Session signing key | *(secret)* |
| `CORS_ORIGINS` | Allowed frontend origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `DB_POOL_SIZE` | SQLAlchemy pool size | `5` |
| `DB_MAX_OVERFLOW` | SQLAlchemy max overflow connections | `10` |
| `SESSION_COOKIE_NAME` | HttpOnly session cookie name | `medcoord_session` |
| `SESSION_COOKIE_SECURE` | Set `true` behind HTTPS in production | `false` |
| `OUTBOX_WORKER_ENABLED` | Enable background outbox delivery worker | `true` |
| `OUTBOX_POLL_INTERVAL_SECONDS` | Worker poll interval | `1.0` |
| `PRIVATE_UPLOAD_DIR` | Private medical document upload path | `backend/private_uploads/patient_documents` |
| `MAX_DOCUMENT_SIZE_MB` | Max upload size per document | `10` |
| `OPENAI_API_KEY` | Optional server-side key for AI Doctor Assistant | *(blank = deterministic fallback)* |

Frontend optional env (`frontend/.env.example`):
- `VITE_API_BASE_URL` (default `/api/v1` via Vite dev proxy)

### 3. Database Migrations (Alembic)

From `backend/`:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe current
```

Current schema head: **`0015_transactional_outbox`** (sequential migrations `0001` → `0015`).

### 4. Bootstrap First Administrator Account

Public `/register` intentionally excludes `administrator` and `patient`. Create the initial Hospital Administrator securely from `backend/`:

```powershell
.\.venv\Scripts\python.exe scripts\create_initial_admin.py
```

The command prompts securely for full name, email, and password, hashes the password, prevents duplicate initial admins, and sets `must_change_password = True` for first login.

### 5. Backend Startup

```powershell
Set-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

Health check: `GET http://127.0.0.1:8000/api/health`

### 6. Frontend Startup

```powershell
Set-Location frontend
npm install
npm run dev
```

App URL: `http://localhost:5173/` (opens `/login`).

---

## Deterministic Reset Command (Dev / Assessment Only)

Safely cleans **only** `is_synthetic_seed = True` rows (never touching genuine hospital records, `users`, or `auth_sessions`) and re-seeds deterministic fixtures idempotently:

```powershell
Set-Location backend

# Preview without deleting anything:
.\.venv\Scripts\python.exe scripts\reset_synthetic_data.py --dry-run

# Execute deterministic reset & re-seed:
.\.venv\Scripts\python.exe scripts\reset_synthetic_data.py --confirm
```

Refuses to run whenever `APP_ENV` is `production` or `prod`.

---

## Running Tests & Load Testing

```powershell
Set-Location backend

# Full unit & integration regression suite (72 tests)
.\.venv\Scripts\python.exe -m pytest -v `
  --ignore=tests/test_med_04_pg_concurrency.py `
  --ignore=tests/test_med_06_07_pg_concurrency.py `
  --ignore=tests/test_med_08_pg_concurrency.py `
  --ignore=tests/test_med_09_12_pg_concurrency.py

# Live PostgreSQL 18 concurrency & recovery suite (5 tests)
.\.venv\Scripts\python.exe -m pytest `
  tests/test_med_04_pg_concurrency.py `
  tests/test_med_06_07_pg_concurrency.py `
  tests/test_med_08_pg_concurrency.py `
  tests/test_med_09_12_pg_concurrency.py -v

# Reproducible 50-client / 1,000-request live load test (with running backend)
.\.venv\Scripts\python.exe scripts\load_test.py --clients 50 --requests 1000
```

Frontend checks:

```powershell
Set-Location frontend
npm run lint
npm run build
```

---

## Known Limitations & Deployment Considerations

- **Single-process SSE hub:** `RealTimeEventHub` fans out events in-process. Multi-replica deployments should back it with PostgreSQL `LISTEN/NOTIFY` or Redis Pub/Sub while reusing the existing `outbox_events` table.
- **At-least-once event delivery:** Transport delivery is **at-least-once**; downstream consumers achieve idempotent once-only business effects via `processed_events` (`uq_processed_event_consumer`).
- **HTTPS / Production cookies:** Set `SESSION_COOKIE_SECURE=true`, configure a strong `SECRET_KEY`, set `APP_ENV=production`, and put Uvicorn behind a reverse proxy with proxy buffering disabled (`X-Accel-Buffering: no`) for SSE.
- **Load-test connection pool:** Default SQLAlchemy pool (`DB_POOL_SIZE=5, DB_MAX_OVERFLOW=10`) queues bursts above 15 simultaneous DB checkouts; tune pool size alongside PostgreSQL `max_connections` for higher production concurrency.
