# TicketVault — Event Ticket Booking System (Incubyte TDD Kata)

A full-stack Event Ticket Booking System built following strict **Test-Driven Development (Red-Green-Refactor)**, layered clean architecture, concurrency-safe MySQL persistence, Redis-backed idempotency and rate limiting, and an accessible React + Tailwind CSS SPA.

---

## Architecture Overview

- **Backend (`backend/`):** Python 3.12 + FastAPI modular monolith separated into `domain/` (pure business rules with zero framework imports), `services/` (use cases), `repositories/` (SQLAlchemy 2.0 + atomic `UPDATE` / `SELECT ... FOR UPDATE`), `models/` (MySQL 8 InnoDB + UTC `DATETIME(6)` + `CHECK` constraints), `security/` (bcrypt + clock-aware HS256 JWT + Redis rate limiter), and `api/` (REST routers + unified error envelope).
- **Frontend (`frontend/`):** React 19 + Vite + Tailwind CSS v4 + React Router + TanStack Query + React Hook Form. Auth sessions live in memory + `sessionStorage` (never `localStorage`).
- **Single-Origin Production Packaging:** FastAPI serves `/api/*` and `/api/docs`, plus the built React bundle from `/` with client-side route fallback.
- **Lifecycle Documentation:** Full planning, architecture, coding standards, QA traceability, and deployment runbooks live in [`docs/`](docs/README.md).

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
- **Admin:** Configured via `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` in `.env`
- **Demo Customer:** `demo@example.com` / `DemoUser123!`

### 4. Frontend Dev Server (in a second terminal)
```bash
cd frontend
npm ci
npm run dev
```
- App URL: `http://127.0.0.1:5173` (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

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
- **Total Passed:** **120 / 120**
  - Unit tests: **87 passed** (domain rules, injected clock, fail-fast config, bcrypt/JWT security, service edge cases)
  - Integration tests: **11 passed** (Alembic `upgrade`/`downgrade`, DB `CHECK`/unique constraints, repositories, idempotent seed, 20-round barrier concurrency)
  - API tests: **22 passed** (health, auth, events CRUD/search, bookings/cancel/idempotency, rate limit, security headers, request IDs, 1,000-event performance benchmark)
- **Line + Branch Coverage:** **91.98%** (`1413` statements, target `85%`; `app/domain` at `100%`)
- **Concurrency (`TC-N01`):** 20 consecutive 10-user barrier runs against 5 seats → **0 oversells**
- **Performance (`TC-N05`):** `GET /api/events` p95 latency < **300 ms** across 1,000 seeded events
- **Lint & Format:** `ruff check .` and `ruff format --check .` passed (`73` files)

### Frontend (`cd frontend && npm run test:coverage`)
- **Total Passed:** **18 / 18** across 5 test files (Modal focus trap, AuthContext session/expiry, MSW user & admin flows, `axe-core` accessibility audits across all pages with **0 critical/serious violations**)
- **Line Coverage:** **84.02%** (target `75%`)
- **Lint, Format & Build:** `eslint .`, `prettier --check .`, and `vite build` passed
- **End-to-End (`npx playwright test`):** **2 / 2** full-stack journeys passed (`TC-E2E01`–`TC-E2E04`, `TC-F10` with `0` horizontal overflow at `360px` width)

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
