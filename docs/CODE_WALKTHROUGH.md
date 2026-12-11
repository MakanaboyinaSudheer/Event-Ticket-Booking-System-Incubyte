# Event Ticket Booking System (`TicketVault`) — Code Walkthrough

This guide walks through how the Event Ticket Booking System is structured, how its features work end to end, and how to run and test it locally. It is written for developers who want to understand and explain every layer clearly.

---

## 1. Overall Application Architecture

The project is a **single-origin modular monolith**:

- In production (and inside Docker / Playwright E2E), **FastAPI** serves both the REST API under `/api/*` and the compiled React SPA under `/`.
- During local UI development, Vite (`http://127.0.0.1:5173`) serves the React app and proxies `/api/*` requests to FastAPI (`http://127.0.0.1:8000`).
- **MySQL 8 (InnoDB)** stores permanent records (`users`, `events`, `bookings`) using row-level locks, `CHECK` constraints, and foreign keys.
- **Redis** stores short-lived data: per-IP authentication rate-limit counters (`65s` TTL) and booking `Idempotency-Key` snapshots (`24h` TTL).

```
Browser (React 19 SPA)
   │  HttpOnly cookie (access_token) + X-CSRF-Token header
   ▼
FastAPI Application (backend/app/main.py)
   ├─ Middleware: X-Request-Id, Security Headers, Content-Security-Policy
   ├─ HTTP Layer (app/api/): routes, Pydantic validation, auth dependencies
   ├─ Service Layer (app/services/): business workflows & DB transactions
   ├─ Domain Layer (app/domain/): pure Python rules (zero framework imports)
   ├─ Repository Layer (app/repositories/): SQLAlchemy 2.0 queries & atomic UPDATEs
   └─ Static Files (/): built React dist bundle
         │                              │
         ▼                              ▼
   MySQL 8 (InnoDB)                  Redis
  System of record         Rate limits & idempotency
```

The dependency direction is strictly inward: **API -> Services -> Domain <- Repositories**. Because `domain/` imports no web, ORM, or cache libraries, every business rule can be unit-tested in milliseconds.

---

## 2. Backend Folder Structure (`backend/`)

```
backend/
├── app/
│   ├── main.py              # FastAPI factory (create_app), lifespan cleanup, security headers, SPA fallback
│   ├── config.py            # Fails fast if required env vars or prod secrets are missing/weak
│   ├── seed.py              # Idempotent admin + optional demo user & sample events setup
│   ├── api/
│   │   ├── dependencies.py  # DB session, Redis, Settings, Clock, Bearer/Cookie JWT + CSRF verification
│   │   ├── auth.py          # /api/auth/register, /login, /logout, /me, /admin-check
│   │   ├── events.py        # /api/events public list/search/detail + admin CRUD
│   │   ├── bookings.py      # /api/events/{id}/book, /add-seats, /bookings/me, /bookings/{id}/cancel
│   │   ├── admin.py         # /api/admin/dashboard/stats
│   │   └── errors.py        # Translates DomainError & validation failures into unified {"error": ...} JSON
│   ├── domain/
│   │   ├── records.py       # Pure entities & enums (UserRole, EventCategory, UserRecord, EventRecord, DashboardStats)
│   │   ├── bookings.py      # Ticket quantity validation, price calculation, cancellation rules
│   │   ├── seats.py         # Immutable SeatInventory enforcing 0 <= seats_available <= total_seats
│   │   ├── events.py        # Event start-time bookable guard & deletion guard
│   │   ├── clock.py         # Clock protocol + SystemClock (makes time deterministic in tests)
│   │   └── errors.py        # Typed domain exceptions (SeatsInsufficientError, EventStartedError, etc.)
│   ├── models/              # SQLAlchemy 2.0 ORM tables + UTCDateTime converter for MySQL DATETIME(6)
│   ├── repositories/        # SQL queries, JOINs, SQL aggregations, and conditional UPDATEs
│   ├── schemas/             # Pydantic request & response contracts
│   ├── security/
│   │   ├── passwords.py     # bcrypt hashing & verification
│   │   ├── tokens.py        # Clock-aware HS256 JWT encode/decode
│   │   └── rate_limit.py    # Redis fixed-window limiter with fail-closed prod policy
│   └── services/            # AuthService, EventService, BookingService, IdempotencyCoordinator
├── migrations/              # Alembic schema migrations
└── tests/                   # unit/, integration/, api/, e2e_server.py
```

---

## 3. Frontend Folder Structure (`frontend/src/`)

```
frontend/src/
├── main.jsx                 # React StrictMode mount + global Tailwind CSS import
├── App.jsx                  # React Query client, BrowserRouter, AuthProvider, ToastProvider
├── AppRoutes.jsx            # Page routes wrapped with ProtectedRoute & AdminRoute guards
├── api/
│   ├── client.js            # Shared fetch wrapper (credentials: "include", X-CSRF-Token, 401 session hook)
│   ├── auth.js              # /api/auth/me, /logout, login & register mutations
│   ├── events.js            # Event queries, search/list endpoint selection, admin stats & mutations
│   └── bookings.js          # My Bookings query, booking mutation, optimistic cancel mutation
├── auth/
│   ├── AuthContext.jsx      # Holds current user, restores cookie session via /api/auth/me on mount
│   └── RouteGuards.jsx      # Redirects unauthenticated users to /login and non-admins to /
├── components/              # Button, Input, Card, Badge, Modal (focus trap), ConfirmModal, Pagination, Navbar, BookingModal, Skeleton, EmptyState, ToastContext
├── pages/                   # EventsPage, EventDetailPage, LoginPage, RegisterPage, MyBookingsPage, AdminDashboardPage, AdminEventFormPage
└── utils/format.js          # Money formatting ($XX.XX from cents), local-to-UTC date bounds, availability badge states
```

---

## 4. How User Registration and Login Work

1. **Registration (`POST /api/auth/register`):**
   - `RegisterRequest` validates `name` (`>= 1` non-space character), `email` format (stripped & lowercased via `_normalize_and_validate_email`), and `password` (`>= 8` chars).
   - `AuthService.register()` hashes the password with a fresh bcrypt salt (`hash_password`), forces `role = UserRole.USER` (never trusting any client-supplied role), and persists the user. Duplicate emails catch `DuplicateEmailError` and return a `400 VALIDATION_ERROR` mentioning `email`.
2. **Login (`POST /api/auth/login`):**
   - `AuthService.login()` looks up the user by lowercased email.
   - If the email does not exist, it still calls `verify_password(password, _DUMMY_BCRYPT_HASH)` so response timing cannot reveal which emails are registered.
   - If verification succeeds, `create_access_token()` builds an HS256 JWT containing `sub` (user ID), `role`, `iat`, and `exp` (`60` minutes by default using the injected `Clock`), signs it with `settings.jwt_secret`, and returns the user + token.

---

## 5. How Authentication Cookies and CSRF Work

To protect browser sessions against XSS token theft **and** cross-site request forgery (CSRF):

1. On `POST /api/auth/login`, the backend sets **two** cookies on path `/`:
   - `access_token`: `HttpOnly=True`, `SameSite="lax"`, `Secure=True` in `production` (JavaScript cannot read it; the browser attaches it automatically on same-site requests).
   - `csrf_token`: random `secrets.token_urlsafe(32)`, `HttpOnly=False`, `SameSite="lax"`, `Secure=True` in `production` (JavaScript can read it).
   - The JSON body also returns `access_token` so non-browser API clients and curl tests can use `Authorization: Bearer <token>`.
2. On page load (`AuthContext.jsx`), the SPA never touches `localStorage` or `sessionStorage`. Instead, it sends `GET /api/auth/me` with `credentials: "include"`. If the `access_token` cookie is valid, the session restores cleanly across full browser reloads.
3. On any unsafe HTTP method (`POST`, `PUT`, `PATCH`, `DELETE`) in `frontend/src/api/client.js`, `apiRequest` reads `csrf_token` from `document.cookie` and copies it into the `X-CSRF-Token` request header.
4. In `backend/app/api/dependencies.py` (`get_current_user` & `verify_csrf_if_cookie_session`), whenever a state-changing request authenticates via cookie rather than an explicit `Authorization: Bearer` header, the backend verifies both `csrf_token` cookie and `X-CSRF-Token` header exist, are non-blank, and match using `hmac.compare_digest` (constant-time comparison). A cross-site attacker cannot read `csrf_token`, so forged cookie requests are rejected with `403 FORBIDDEN`.
5. `POST /api/auth/logout` enforces the same CSRF check for cookie sessions and deletes both `access_token` and `csrf_token` with matching `httponly`/`secure`/`samesite` flags.

---

## 6. How Events Are Created and Retrieved

- **Creating & Updating (`POST /api/events`, `PUT /api/events/{id}`):**
  - Protected by `AdminUserDep` (requires valid JWT + `role == "admin"`).
  - Write schemas require timezone-aware ISO datetimes (converted to UTC) and positive integer cents for `price_cents` (`CHECK (price_cents > 0)`).
  - Duplicate `event_code` raises `DuplicateEventCodeError` -> `409 EVENT_CODE_EXISTS`.
  - Updating `total_seats` runs through `SeatInventory.change_total()`, rejecting any new total below already-booked seats (`409 SEATS_BELOW_BOOKED`).
- **Public Listing & Search (`GET /api/events`, `GET /api/events/search`):**
  - Only returns upcoming events (`starts_at > clock.now()`), ordered by `(starts_at ASC, id ASC)`.
  - `GET /api/events/search` supports optional filters: substring `name`, substring `venue`, exact `category`, inclusive UTC date bounds (`from`, `to`), and price range (`min_price`, `max_price` in cents).
  - On the frontend (`EventsPage.jsx`), local calendar dates (`YYYY-MM-DD`) are converted via `dateRangeToUtcBounds()` into local `00:00:00.000` -> UTC ISO and `23:59:59.999` -> UTC ISO before querying the API.

---

## 7. How Booking Works

1. The user picks `1..seats_available` tickets inside `BookingModal.jsx`, which keeps one UUID `Idempotency-Key` for retries of the same ticket count and generates a new key if the user edits the quantity.
2. `POST /api/events/{id}/book` validates `tickets` (`require_ticket_quantity` rejects booleans, floats, strings, and values `< 1` with `400 INVALID_TICKET_COUNT`).
3. If `Idempotency-Key` is provided, `IdempotencyCoordinator.check()` looks up `idempotency:book:{user_id}:{key}` in Redis first, falling back to `bookings(user_id, idempotency_key)` in MySQL if Redis misses or fails.
   - Same parameters -> returns the original booking cleanly.
   - Different `event_id` or `tickets` -> raises `409 IDEMPOTENCY_CONFLICT`.
4. `BookingService.book_tickets()` checks that the event exists (`404`), has not started (`400 EVENT_STARTED`), and has enough seats (`409 SEATS_INSUFFICIENT`), computes integer totals (`total_cents = price_cents * tickets`), executes an **atomic conditional SQL `UPDATE`**, inserts the `BookingModel`, commits, and caches the result in Redis for 24 hours.

---

## 8. How Seat Availability Is Maintained

Overselling is prevented at **three layers**:

1. **Application atomic SQL (`EventRepository.reserve_seats_atomic`):** Instead of reading `seats_available` in Python and writing `seats_available - tickets` later (which races under concurrency), MySQL executes:
   ```sql
   UPDATE events
      SET seats_available = seats_available - :tickets
    WHERE id = :event_id
      AND starts_at > :now
      AND seats_available >= :tickets;
   ```
   InnoDB locks the row during the `UPDATE`. If two concurrent requests race for the last seats, only one gets `rowcount == 1`; the second gets `rowcount == 0`, rolls back its transaction, re-reads the committed event row, and returns `409 SEATS_INSUFFICIENT` (or `400 EVENT_STARTED`).
2. **MySQL table constraints (`events`):** `seats_available` and `total_seats` are `INTEGER UNSIGNED`, plus `CHECK (seats_available <= total_seats)` and `CHECK (total_seats >= 0)`.
3. **Seat additions (`POST /api/events/{id}/add-seats`):** Adds `seats` to both `total_seats` and `seats_available` atomically and refreshes `get_by_id` with `populate_existing=True` so SQLAlchemy's identity map reflects the SQL update.

---

## 9. How Cancellation Works

1. The frontend displays **Cancel booking** only when `booking.status === "confirmed"` and `!isEventStarted(event.starts_at)`.
2. `POST /api/bookings/{id}/cancel` calls `BookingService.cancel_user_booking()`:
   - Locks the booking row with `SELECT ... FROM bookings WHERE id = :id FOR UPDATE` (`get_by_id_for_update`) so concurrent double-cancel requests serialize.
   - `cancel_booking()` in `domain/bookings.py` enforces in strict order:
     1. Ownership (`booking.user_id == requester_id`, else `403 FORBIDDEN`).
     2. Status (`CONFIRMED` only, else `409 ALREADY_CANCELLED`).
     3. Time (`event.starts_at > clock.now()`, else `400 EVENT_STARTED`).
   - Marks `status = "cancelled"` with `cancelled_at = clock.now()`.
   - Executes `EventRepository.release_seats_atomic()`, adding tickets back only while `seats_available + tickets <= total_seats`.
   - Commits once so booking status and seat count update together atomically.
3. On the frontend, `useCancelBookingMutation()` performs an optimistic status update in the React Query cache (`onMutate`), rolls back all cached pages (`onError`) if the API rejects, and invalidates bookings, events, and admin stats (`onSettled`).

---

## 10. How the Admin Dashboard Obtains Its Statistics

Rather than fetching 100 events and summing in JavaScript (which breaks once more than 100 events exist and over-fetches rows), `AdminDashboardPage.jsx` calls `GET /api/admin/dashboard/stats` via `useDashboardStatsQuery()`:

- Requires `AdminUserDep` (`401` if unauthenticated, `403` for non-admin users).
- `EventRepository.get_dashboard_stats()` runs two lightweight SQL aggregate queries:
  1. `COUNT(id)`, `COALESCE(SUM(total_seats), 0)`, and `COALESCE(SUM(seats_available), 0)` across `events`.
  2. `COALESCE(SUM(tickets), 0)` across `bookings WHERE status = 'confirmed'`.
- Returns `{ total_events, total_capacity, total_booked, total_available }` in constant query count (`3` queries including user auth), while the admin events table itself paginates cleanly (`limit = 20`) using `<Pagination />`.

---

## 11. How MySQL and Redis Are Used

| Data / Responsibility | Store | Why |
|---|---|---|
| Users, Events, Bookings | **MySQL 8 (InnoDB)** | ACID transactions, `SELECT ... FOR UPDATE`, atomic conditional seat `UPDATE`, `CHECK` constraints, `ON DELETE RESTRICT` |
| `/api/bookings/me` event details | **MySQL JOIN** | `BookingRepository.list_by_user_with_events` joins `events` in a single query (`3` queries total for auth + count + page rows, eliminating N+1 lookups) |
| `/api/auth/*` rate limiting | **Redis** (`ratelimit:auth:{ip}:{minute}`) | Shared counter across processes with `65s` TTL; configured **fail-closed** (`503 RATE_LIMITER_UNAVAILABLE`) in production on Redis outage |
| `Idempotency-Key` fast cache | **Redis** (`idempotency:book:{user}:{key}`) | Fast `24h` replay cache; automatically falls back to MySQL's `UNIQUE (user_id, idempotency_key)` constraint if Redis is unavailable |

---

## 12. How the Frontend Communicates with the Backend

- All HTTP calls go through `apiRequest()` in [client.js](file:///f:/Projects/Event%20Ticket%20Booking%20System%20Incubyte/frontend/src/api/client.js):
  - Uses `credentials: "include"` on every call so the browser attaches `HttpOnly` cookies automatically on same-origin `/api/*` requests.
  - Copies `csrf_token` from `document.cookie` into `X-CSRF-Token` on `POST`/`PUT`/`PATCH`/`DELETE`.
  - Parses error responses into `ApiError({ status, code, message, details })`.
  - If an active authenticated session receives `401` (e.g., token expired while clicking around), `unauthorizedHandler()` clears client state, clears cached bookings, sets a friendly banner message, and redirects to `/login`.
- Server state (`events`, `event`, `bookings`, `admin/dashboard-stats`) is managed with **TanStack Query** (`staleTime: 15_000`) and kept synchronized via explicit cache invalidations on mutations.

---

## 13. How to Run the Application Locally

### Prerequisites
- Python `3.12+`
- Node.js `20+`
- Docker Desktop (for MySQL 8 and Redis)

### Steps
1. **Configure `.env`:**
   ```bash
   cp .env.example .env
   ```
   Ensure `DATABASE_URL`, `TEST_DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `SEED_ADMIN_EMAIL`, and `SEED_ADMIN_PASSWORD` are set.
2. **Start MySQL 8 and Redis:**
   ```bash
   docker compose up -d db redis
   ```
3. **Run migrations, seed data, and start FastAPI (`Terminal 1`):**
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
   API docs live at `http://127.0.0.1:8000/api/docs` and health check at `http://127.0.0.1:8000/api/health`.
4. **Start the Vite dev server (`Terminal 2`):**
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```
   Open `http://127.0.0.1:5173`.
5. **Production single-container run (optional):**
   ```bash
   docker build -t ticket-booking-app .
   docker run --rm -p 8000:8000 --env-file .env ticket-booking-app
   ```

---

## 14. How to Run the Tests

### Backend (`cd backend`)
```bash
ruff check .
ruff format --check .
mypy
pytest --cov --cov-report=term-missing
```
*(On Windows systems where `pytest.exe` or `mypy`'s C extension DLL is blocked by Application Control, run `.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing`.)*

### Frontend (`cd frontend`)
```bash
npm run lint
npm run format:check
npm run test:coverage
npm run build
```

### Full-Stack End-to-End & Accessibility (`cd frontend`)
```bash
npx playwright test
```
(`Accessibility.test.jsx` also runs automated `axe-core` WCAG audits inside Vitest.)
