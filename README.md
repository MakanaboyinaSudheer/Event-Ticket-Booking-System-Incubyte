# TicketVault — Event Ticket Booking System (Incubyte TDD Kata)

A full-stack Event Ticket Booking System built following strict **Test-Driven Development (Red-Green-Refactor)**, layered clean architecture, concurrency-safe MySQL persistence, Redis-backed idempotency and rate limiting, and an accessible React + Tailwind CSS SPA.

- **GitHub Repository:** https://github.com/MakanaboyinaSudheer/Event-Ticket-Booking-System-Incubyte
- **Live Demo URL:** *Pending optional deployment (deployment blueprint ready in `render.yaml`)*

---

## Features

- **Authentication & Role-Based Access:** Registration and login with bcrypt password hashing and HS256 JWT tokens stored in `HttpOnly`, `SameSite=Lax` cookies (`Secure` in production) with double-submit `X-CSRF-Token` protection, `POST /api/auth/logout`, and `Authorization: Bearer` compatibility for API clients.
- **Event Discovery & Search:** Paginated upcoming events catalogue with search/filters by name, venue, category (`concert`, `conference`, `sports`, `theatre`), timezone-safe local-to-UTC inclusive date ranges, and validated price bounds.
- **Concurrency-Safe Ticket Booking:** Bounded ticket picker, live total calculation, optional `Idempotency-Key` replay protection coordinated across Redis and MySQL unique constraints, and atomic conditional SQL seat updates preventing overselling.
- **My Bookings & Cancellation:** Constant-query joined booking history (`GET /api/bookings/me`) with price-at-booking snapshots and pre-start cancellation that restores seats atomically.
- **Admin Studio:** Database-wide KPI summary (`GET /api/admin/dashboard/stats`), paginated event management, create/update/delete events (blocked if confirmed bookings exist), unique event codes, capacity floors, and add-seats support.
- **Hardening & Accessibility:** `X-Request-Id` structured logging, security headers, fail-closed production Redis auth rate limiting (`503 RATE_LIMITER_UNAVAILABLE`), production-safe seeding (`ENABLE_DEMO_SEED`), FastAPI `lifespan` resource cleanup, dark mode, focus-trapped modals, and responsive layout (`360px` to `1440px`).

---

## Technology Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PyJWT, bcrypt, PyMySQL, Redis
- **Frontend:** React 19, Vite, Tailwind CSS v4, React Router, TanStack Query, React Hook Form, Lucide Icons
- **Testing & QA:** pytest, pytest-cov, httpx, Ruff, mypy (`--strict`), Vitest, Testing Library, MSW, `axe-core`, Playwright, ESLint, Prettier
- **Infrastructure & Deployment:** Docker (`HEALTHCHECK` + non-root `appuser`), Docker Compose, GitHub Actions CI (Backend + Frontend + Docker image build), Render (`render.yaml`)

---

## Architecture Overview

```mermaid
flowchart LR
    SPA["React 19 SPA<br/>(HttpOnly Cookie + X-CSRF-Token)"] -->|Same-Origin HTTPS| API["FastAPI App (lifespan)<br/>Security Headers + X-Request-Id"]
    API --> Routers["API Layer<br/>auth / events / bookings / admin"]
    Routers --> Services["Service Layer<br/>EventService / BookingService / IdempotencyCoordinator"]
    Services --> Domain["Domain Layer<br/>Pure Rules (Zero Framework Imports)"]
    Services --> Repos["Repository Layer<br/>Atomic UPDATE / Joined Queries"]
    Repos --> MySQL[("MySQL 8 (InnoDB)<br/>UTC DATETIME(6) + CHECK Constraints")]
    API --> Redis[("Redis<br/>Fail-Closed Auth Rate Limit + Idempotency Cache")]
    Services --> Redis
```

- **Backend (`backend/`):** Python 3.12 + FastAPI modular monolith separated into `domain/` (pure business rules with zero framework imports), `services/` (use cases + `IdempotencyCoordinator`), `repositories/` (SQLAlchemy 2.0 atomic `UPDATE`, `SELECT ... FOR UPDATE`, joined reads, and SQL aggregates), `models/` (MySQL 8 InnoDB + UTC `DATETIME(6)` + `CHECK` constraints), `security/` (bcrypt + clock-aware HS256 JWT + Redis rate limiter), and `api/` (REST routers + unified error envelope).
- **Frontend (`frontend/`):** React 19 + Vite + Tailwind CSS v4 + React Router + TanStack Query + React Hook Form. Auth state relies on backend-issued `HttpOnly` cookies (restored via `GET /api/auth/me`) plus `X-CSRF-Token`, with reusable `ConfirmModal`, `Pagination`, and timezone-safe `dateRangeToUtcBounds`.
- **Single-Origin Production Packaging:** FastAPI serves `/api/*` and `/api/docs`, plus the built React bundle from `/` with client-side route fallback.
- **Lifecycle Documentation:** Full planning, architecture (including ER diagram), coding standards, QA traceability, and deployment runbooks live in [`docs/`](docs/README.md).

---

## Local Setup & Running

### Prerequisites
- Python `3.12+`
- Node.js `20+` (verified on `v26.4.0`)
- Docker Desktop (for MySQL 8 and Redis)

### 1. Configure Environment
```bash
cp .env.example .env
# Update MYSQL_ROOT_PASSWORD, MYSQL_PASSWORD, DATABASE_URL, TEST_DATABASE_URL, JWT_SECRET, and SEED_ADMIN_*
```

### 2. Start MySQL 8 and Redis
```bash
docker compose up -d db redis
```

### 3. Backend Setup, Migrations, and Seed Data
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```
- API Docs (Swagger UI): `http://127.0.0.1:8000/api/docs`
- Health Check: `http://127.0.0.1:8000/api/health`

**Seeded Accounts (`python -m app.seed`):**
- **Admin:** Configured via `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD` in `.env` (in `APP_ENV=production`, password must be at least 12 non-placeholder characters and existing admin passwords are preserved on re-seed)
- **Demo Customer & Sample Events:** Seeded automatically in `development`/`test`; skipped in `production` unless `ENABLE_DEMO_SEED=true` is explicitly set

### 4. Frontend Dev Server (in a second terminal)
```bash
cd frontend
npm ci
npm run dev
```
- App URL: `http://127.0.0.1:5173` (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

### 5. Docker Production Build (Single-Origin Container)
```bash
docker build -t ticket-booking-app .
docker run --rm -p 8000:8000 --env-file .env ticket-booking-app
```
The multi-stage [Dockerfile](Dockerfile) builds the React SPA, bundles it into `/app/static`, runs `alembic upgrade head`, and serves both `/api/*` and the SPA from FastAPI.

### 6. Deployment (Render)
1. Provision a MySQL 8 database and Redis instance.
2. Create a Render Web Service from [render.yaml](render.yaml).
3. Set `DATABASE_URL`, `REDIS_URL`, `SEED_ADMIN_EMAIL`, and `SEED_ADMIN_PASSWORD` in the Render dashboard (`JWT_SECRET` is auto-generated by Render).
4. After the first deploy succeeds, run `python -m app.seed` once in the Render shell and verify `/api/health` returns `{"status":"ok","database":"ok"}`.
See [`docs/05-deployment-maintenance-and-handover.md`](docs/05-deployment-maintenance-and-handover.md) for the full deployment and rollback runbook.

---

## Application Screenshots

| Desktop Catalogue (1440px) | Tablet Catalogue (768px) | Mobile Catalogue (360px) |
|---|---|---|
| ![Desktop Events](docs/screenshots/events-desktop.png) | ![Tablet Events](docs/screenshots/events-tablet.png) | ![Mobile Events](docs/screenshots/events-mobile.png) |

| My Bookings | Admin Studio |
|---|---|
| ![My Bookings](docs/screenshots/my-bookings.png) | ![Admin Studio](docs/screenshots/admin-studio.png) |

---

## Test Report

All checks were executed locally against real **MySQL 8** (`tickets_test`), **Redis**, and **Chrome** (Playwright) after final edits.

### Backend (`cd backend && python -m pytest --cov --cov-report=term-missing`)
- **Total Passed:** **130 / 130** (unit, integration, and API tests including config/seed hardening, HttpOnly cookie + CSRF protection, Redis fail-closed rate limiting, `GET /api/admin/dashboard/stats`, constant-query `GET /api/bookings/me`, `IdempotencyCoordinator`, FastAPI `lifespan`, and 1,000-event latency benchmark)
- **Line + Branch Coverage:** **91.73%** (`1572` statements, `278` branches, target `85%`; `app/domain/*` and `app/api/admin.py` / `auth.py` / `bookings.py` at `100%`)
- **Concurrency (`TC-N01`):** 20 consecutive 10-user barrier runs against 5 seats → **0 oversells**
- **Query & Latency Measurements (`tickets_test`):**
  - `GET /api/bookings/me` (10 distinct events): **3 SQL queries** (down from **13** prior to N+1 join elimination)
  - `GET /api/admin/dashboard/stats`: **3 SQL queries** across the full database
  - `GET /api/events` (1,000 events): **10.58 ms** min, **11.89 ms** median, **14.69 ms** p95 (target `< 300 ms`)
- **Lint & Format:** `ruff check .` and `ruff format --check .` passed (`78` files)

### Frontend (`cd frontend && npm run test:coverage`)
- **Total Passed:** **23 / 23** across 6 test files (date/timezone utilities, Modal focus trap, AuthContext cookie/CSRF flows, MSW user & admin flows, and `axe-core` accessibility audits with **0 critical/serious violations**)
- **Line Coverage:** **86.49%** (target `75%`)
- **Lint, Format & Build:** `eslint .`, `prettier --check .`, and `vite build` (`dist/assets/index-*.js` at `387.37 kB`) passed
- **End-to-End (`npx playwright test`):** **2 / 2** full-stack journeys passed (`TC-E2E01`–`TC-E2E04`, `TC-F10` with **0** horizontal overflow at `1440px`, `1024px`, `768px`, `375px`, and `360px`, plus full-page reload cookie persistence and logout)
- **GitHub Actions CI:** Configured for `backend` (lint/format/mypy/pytest), `frontend` (lint/format/test/build), and `docker` production image build verification

---

## My AI Usage

### AI Tools Used
- **Claude Code (Claude Haiku 5.5):** Initial repository scaffolding, lifecycle documentation baseline (`docs/`), and phase P0/P1 domain TDD setup.
- **Antigravity (Gemini):** End-to-end TDD implementation of Phases P2–P8 (persistence, migrations, repositories, auth, events API, bookings/concurrency/idempotency, React + Tailwind SPA, hardening middleware, `axe-core` & Playwright E2E tests, Docker/Render packaging, and CI debugging).

### How AI Was Used
- Wrote failing tests first (Red), implemented minimal code to pass (Green), and refactored while preserving strict layer boundaries (`domain` free of framework imports).
- Brainstormed edge cases such as atomic conditional seat updates (`ADR-004`), Redis idempotency fallback to MySQL unique constraints, and clock-aware JWT verification (`ADR-009`).
- Diagnosed real integration failures caught by tests and CI:
  1. **MySQL Foreign-Key Index Drop Error (`1553`):** `alembic downgrade base` failed when explicitly dropping `ix_bookings_event_status` before `drop_table("bookings")` because MySQL InnoDB requires an index backing the FK; fixed by dropping tables cleanly in reverse dependency order.
  2. **Alembic Silencing App Loggers:** `fileConfig()` in `migrations/env.py` defaulted to `disable_existing_loggers=True`, muting `app.request` logs during test runs; fixed with `disable_existing_loggers=False`.
  3. **Windows Application Control & SQLAlchemy 2.1:** SQLAlchemy `2.1.10` introduced mandatory Cython `.pyd` imports blocked locally by Windows policy; pinned `sqlalchemy>=2.0.30,<2.1` matching `ADR-002`.
  4. **`mypy --strict` CI Errors:** Fixed `EllipsisType` comparison overlap in `app/config.py` using a typed `_UNSET` sentinel, explicit `as` re-exports in `app/models/`, and `CursorResult[Any]` casts for `rowcount` in `EventRepository`.
  5. **Playwright Strict-Mode & Clock-Advance Collisions:** Refined `getByText("Cancelled", { exact: true })` to disambiguate the badge from toast notifications, and tuned test clock advancement in `test_bookings.py` so event start passed within the 60-minute JWT TTL.

### Reflection
AI accelerated boilerplate generation, test matrix expansion, and frontend UI assembly, while **TDD + real MySQL/Redis/Playwright execution + strict CI (`ruff`, `mypy`)** acted as the verification safety net that immediately surfaced subtle database, logging, typing, and UI edge cases. Every line of code and test was reviewed and executed directly before committing.

Raw unedited AI session transcripts are stored in [`prompts/`](prompts/README.md).
