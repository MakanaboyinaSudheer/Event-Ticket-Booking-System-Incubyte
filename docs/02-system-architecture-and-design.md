# 2. System Architecture and Technical Design

## 2.1 Architecture overview

The system is a modular monolith. One FastAPI service provides the REST API and serves the built React single-page application. It uses one MySQL database for persistence and Redis for rate limiting and idempotency keys. All requests come from one origin, so no cross-origin configuration is needed.

```
                 Browser (React SPA)
                        │  HTTPS
                        ▼
  ┌──────────────────────────────────────────────┐
  │  FastAPI application                         │
  │                                              │
  │  ┌────────────┐   ┌──────────────────────┐   │
  │  │ HTTP layer │──▶│ Service layer        │   │
  │  │ routers,   │   │ use cases            │   │
  │  │ schemas,   │   │ (book, cancel, ...)  │   │
  │  │ middleware │   └──────────┬───────────┘   │
  │  └────────────┘              │               │
  │                   ┌──────────▼───────────┐   │
  │                   │ Domain layer         │   │
  │                   │ pure business rules  │   │
  │                   │ (no framework code)  │   │
  │                   └──────────────────────┘   │
  │                   ┌──────────────────────┐   │
  │                   │ Repository layer     │   │
  │                   │ SQLAlchemy           │   │
  │                   └──────────┬───────────┘   │
  └──────────────────────────────┼───────────────┘
                                 │
            ┌────────────────────┼─────────────────┐
            ▼                                      ▼
       MySQL 8 (InnoDB)                       Redis
       system of record                       rate limits,
                                              idempotency keys
```

### Layer responsibilities

| Layer | Contains | Must not contain |
|---|---|---|
| HTTP | Routers, request and response schemas (Pydantic), auth dependencies, error mapping | Business rules, SQL |
| Service | Use cases that coordinate the domain and repositories, transaction boundaries | HTTP types, SQL strings |
| Domain | Entities, value objects, rule functions, typed errors | Any import from FastAPI, SQLAlchemy, or Redis |
| Repository | Queries and persistence, mapping rows to domain objects | Business decisions |
| Infrastructure | Configuration, logging, database session, Redis client | Business rules |

The dependency direction is one way: HTTP depends on services, services depend on domain and repository interfaces, and the domain depends on nothing. This keeps the rules testable without a database.

## 2.2 Technology stack

| Concern | Choice | Decision record |
|---|---|---|
| Backend language and framework | Python 3.12, FastAPI | ADR-001 |
| Validation | Pydantic v2 | ADR-001 |
| Database | MySQL 8 (InnoDB) | ADR-002 |
| ORM and migrations | SQLAlchemy 2.0, Alembic | ADR-002 |
| Cache and rate limits | Redis | ADR-005 |
| Auth | JWT (PyJWT), passwords with bcrypt (the `bcrypt` package used directly) | ADR-006 |
| Frontend | React, Vite, JavaScript (JSX), Tailwind CSS, React Router, TanStack Query, React Hook Form | ADR-007 |
| Testing | pytest, httpx, Vitest, Testing Library, MSW, optional Playwright | Document 4 |
| Local infrastructure | Docker Compose | Document 3 |
| CI | GitHub Actions | Document 3 |
| Hosting | Render (application), MySQL host pending (OD-01) | ADR-008 |

## 2.3 Architecture decision records

| ID | Decision | Alternatives considered | Reason | Consequence |
|---|---|---|---|---|
| ADR-001 | Python with FastAPI for the backend | Node/Express, NestJS, Rails | Matches the brief's options and the team's skills. FastAPI produces OpenAPI docs automatically. | Frontend uses JavaScript to avoid mixing two languages in one tool chain. |
| ADR-002 | MySQL 8 with InnoDB | PostgreSQL, SQLite, MongoDB | InnoDB provides row-level locking and transactions, which the seat rule needs. The brief names MySQL-family databases as examples of acceptable choices. | Hosting must be arranged separately from Render (OD-01). |
| ADR-003 | Money stored as integer cents | Decimal type, float | Avoids rounding errors in totals. | All API money values are integers in cents; the frontend formats them for display. |
| ADR-004 | Seat changes use a conditional `UPDATE` inside a transaction | Read-then-write with application locks, optimistic version column | A single atomic statement cannot oversell, even under concurrent requests. | Zero rows affected means the request was rejected, not retried silently. |
| ADR-005 | Redis for rate limits and idempotency keys | In-memory store, none | Rate limits must survive restarts and be shared across instances. | Redis is required locally. Production use depends on OD-02. |
| ADR-006 | JWT access tokens with a short lifetime | Server-side sessions | Stateless, matches the brief. | No token revocation before expiry. Mitigated by a short lifetime (section 2.7). |
| ADR-007 | React SPA served by the API | Separate frontend host with CORS | Single origin, simpler deployment, no CORS configuration. | The API and the UI share one deployment unit. |
| ADR-008 | Application hosted on Render | AWS, OCI, Heroku | Simple Git-based deploys and a `render.yaml` blueprint. | Free tier has cold starts. |
| ADR-009 | Injected clock for all time-based rules | Calling the system clock directly | Makes date rules deterministic in tests (NFR-06). | Every service that needs the time receives a `Clock` argument. |
| ADR-010 | Soft status on bookings, not deletion | Hard delete of cancelled bookings | Keeps history for reporting and audit. | Queries for active bookings filter on status. |

## 2.4 Data model

All tables use `BIGINT UNSIGNED` surrogate primary keys and UTC `DATETIME(6)` timestamps. Engine: InnoDB. Character set: `utf8mb4`.

### users

| Column | Type | Constraints |
|---|---|---|
| id | BIGINT UNSIGNED | PK, auto increment |
| name | VARCHAR(120) | NOT NULL |
| email | VARCHAR(254) | NOT NULL, UNIQUE, stored lower-cased |
| password_hash | VARCHAR(255) | NOT NULL |
| role | ENUM('user','admin') | NOT NULL, default 'user' |
| created_at | DATETIME(6) | NOT NULL |

### events

| Column | Type | Constraints |
|---|---|---|
| id | BIGINT UNSIGNED | PK, auto increment |
| event_code | VARCHAR(32) | NOT NULL, UNIQUE |
| name | VARCHAR(200) | NOT NULL |
| venue | VARCHAR(200) | NOT NULL |
| category | ENUM('concert','conference','sports','theatre') | NOT NULL |
| starts_at | DATETIME(6) | NOT NULL, indexed |
| price_cents | INT UNSIGNED | NOT NULL, `CHECK (price_cents > 0)` (BR-04: prices must be positive) |
| total_seats | INT UNSIGNED | NOT NULL, `CHECK (total_seats >= 0)` |
| seats_available | INT UNSIGNED | NOT NULL, `CHECK (seats_available <= total_seats)` |
| created_at | DATETIME(6) | NOT NULL |
| updated_at | DATETIME(6) | NOT NULL |

Indexes: `UNIQUE (event_code)`, `INDEX (starts_at)`, `INDEX (category, starts_at)`.

*Note:* `seats_available` cannot go negative because the column is unsigned and the conditional update in section 2.6 never subtracts more than is available. The unsigned type is a second line of defence.

### bookings

| Column | Type | Constraints |
|---|---|---|
| id | BIGINT UNSIGNED | PK, auto increment |
| user_id | BIGINT UNSIGNED | NOT NULL, FK to users.id |
| event_id | BIGINT UNSIGNED | NOT NULL, FK to events.id |
| tickets | INT UNSIGNED | NOT NULL, `CHECK (tickets >= 1)` |
| unit_price_cents | INT UNSIGNED | NOT NULL |
| total_cents | INT UNSIGNED | NOT NULL |
| status | ENUM('confirmed','cancelled') | NOT NULL |
| booked_at | DATETIME(6) | NOT NULL |
| cancelled_at | DATETIME(6) | NULL |
| idempotency_key | VARCHAR(64) | NULL, UNIQUE per user |

Indexes: `INDEX (user_id, booked_at)`, `INDEX (event_id, status)`.

### Relationships

```mermaid
erDiagram
    users ||--o{ bookings : places
    events ||--o{ bookings : receives

    users {
        bigint id PK
        varchar name
        varchar email UK
        varchar password_hash
        enum role
        datetime created_at
    }
    events {
        bigint id PK
        varchar event_code UK
        varchar name
        varchar venue
        enum category
        datetime starts_at
        int price_cents
        int total_seats
        int seats_available
        datetime created_at
        datetime updated_at
    }
    bookings {
        bigint id PK
        bigint user_id FK
        bigint event_id FK
        int tickets
        int unit_price_cents
        int total_cents
        enum status
        datetime booked_at
        datetime cancelled_at
        varchar idempotency_key
    }
```

- A user has many bookings. A booking belongs to one user.
- An event has many bookings. A booking belongs to one event.
- Deleting an event with bookings is blocked at the service layer (BR-11). The foreign key uses `ON DELETE RESTRICT` as a database-level backstop.

## 2.5 API design

Base path: `/api`. Content type: `application/json`. Authentication: `HttpOnly` `access_token` cookie (paired with `X-CSRF-Token` for unsafe methods) or `Authorization: Bearer <token>`.

### Conventions

- Success responses return the resource or a list with `items`, `page`, `limit`, and `total`.
- Errors use one shape:

```json
{
  "error": {
    "code": "SEATS_INSUFFICIENT",
    "message": "Only 1 seat(s) left for this event.",
    "details": { "requested": 2, "available": 1 }
  }
}
```

- Amounts are integers in cents.
- Times are ISO 8601 in UTC, e.g. `2026-12-20T18:30:00Z`.

### Error codes

| HTTP status | Code | Used when |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Request body or query fails schema validation |
| 400 | `EVENT_STARTED` | Booking or cancelling after the event start time |
| 400 | `INVALID_TICKET_COUNT` | Tickets not a whole number at least 1 |
| 401 | `UNAUTHENTICATED` | Missing, invalid, or expired token |
| 401 | `INVALID_CREDENTIALS` | Wrong email or password |
| 403 | `FORBIDDEN` | Role not allowed, or booking owned by another user |
| 404 | `NOT_FOUND` | Event or booking does not exist |
| 409 | `EVENT_CODE_EXISTS` | Duplicate event code |
| 409 | `SEATS_INSUFFICIENT` | Not enough seats available |
| 409 | `ALREADY_CANCELLED` | Second cancellation attempt |
| 409 | `EVENT_HAS_BOOKINGS` | Delete blocked by confirmed bookings |
| 409 | `SEATS_BELOW_BOOKED` | Total seats reduced below booked tickets |
| 409 | `IDEMPOTENCY_CONFLICT` | Same key reused with different content |
| 429 | `RATE_LIMITED` | Too many requests |
| 503 | `RATE_LIMITER_UNAVAILABLE` | Auth rate limiter backend unavailable under fail-closed policy |
| 500 | `INTERNAL_ERROR` | Unexpected failure (details logged, not returned) |

### Endpoints

| Method | Path | Auth | Role | Purpose | Success |
|---|---|---|---|---|---|
| POST | `/api/auth/register` | No | Guest | Create a user | 201 |
| POST | `/api/auth/login` | No | Guest | Issue JWT cookie (`HttpOnly`) + CSRF cookie + Bearer token payload | 200 |
| GET | `/api/auth/me` | Yes | User | Return currently authenticated user profile | 200 |
| POST | `/api/auth/logout` | Optional | Any | Clear `access_token` and `csrf_token` cookies | 200 |
| GET | `/api/admin/dashboard/stats` | Yes | Admin | Return database-wide `total_events`, `total_capacity`, `total_booked`, `total_available` | 200 |
| GET | `/api/events` | No | Any | List upcoming events (paginated) | 200 |
| GET | `/api/events/search` | No | Any | Search with filters (name, venue, category, from, to, min_price, max_price) | 200 |
| GET | `/api/events/{id}` | No | Any | Get one event | 200 |
| POST | `/api/events` | Yes | Admin | Create an event | 201 |
| PUT | `/api/events/{id}` | Yes | Admin | Update an event | 200 |
| DELETE | `/api/events/{id}` | Yes | Admin | Delete an event | 204 |
| POST | `/api/events/{id}/add-seats` | Yes | Admin | Add seats, body `{ "seats": n }` | 200 |
| POST | `/api/events/{id}/book` | Yes | User | Book tickets, body `{ "tickets": n }`, optional `Idempotency-Key` header | 201 |
| GET | `/api/bookings/me` | Yes | User | List own bookings (single joined SQL query per page) | 200 |
| POST | `/api/bookings/{id}/cancel` | Yes | Owner | Cancel own booking | 200 |
| GET | `/api/health` | No | Any | Liveness and database check | 200 |

Note: the brief uses the path `/api/events/search`. Routes must be declared before `/api/events/{id}` so that `search` is not captured as an id.

### Example: booking

Request:

```http
POST /api/events/42/book
Authorization: Bearer eyJhbGciOi...
Idempotency-Key: 7f3c2d1e-...
Content-Type: application/json

{ "tickets": 2 }
```

Response (201):

```json
{
  "id": 318,
  "event_id": 42,
  "tickets": 2,
  "unit_price_cents": 4500,
  "total_cents": 9000,
  "status": "confirmed",
  "booked_at": "2026-12-10T09:15:00Z"
}
```

## 2.6 Key flows

### Booking flow

1. Validate the body: `tickets` is an integer and at least 1 (`INVALID_TICKET_COUNT` otherwise).
2. If `Idempotency-Key` is present, look it up in Redis. If a stored response exists for the same user and body, return it. If the key exists with a different body, return `IDEMPOTENCY_CONFLICT`.
3. Begin a transaction.
4. Load the event. If it does not exist, return `NOT_FOUND`.
5. Check the clock: if `starts_at` is not later than now, return `EVENT_STARTED` (BR-03).
6. Run the atomic update:

   ```sql
   UPDATE events
      SET seats_available = seats_available - :tickets
    WHERE id = :event_id
      AND starts_at > :now
      AND seats_available >= :tickets;
   ```

7. If zero rows were affected, roll back and return `SEATS_INSUFFICIENT` with the current available count (BR-02).
8. Insert the booking with `unit_price_cents` copied from the event and `total_cents = unit_price_cents × tickets` (BR-04).
9. Commit. Store the response under the idempotency key for 24 hours.

### Cancellation flow

1. Load the booking. If it does not exist, return `NOT_FOUND`.
2. If the owner is not the current user, return `FORBIDDEN` (BR-05).
3. Begin a transaction. Lock the booking row with `SELECT ... FOR UPDATE`.
4. If status is already `cancelled`, roll back and return `ALREADY_CANCELLED` (BR-08).
5. Load the event. If `starts_at` is not later than now, return `EVENT_STARTED` (BR-06).
6. Set status to `cancelled` and `cancelled_at` to now.
7. Add the booking's tickets back to the event's seats available, with `seats_available = seats_available + :tickets`. The statement is bounded by `total_seats` so the seat count can't exceed capacity (BR-07, BR-10).
8. Commit.

### Authentication flow

1. Register: validate input, hash the password with bcrypt, store the user with role `user`. Duplicate email returns `VALIDATION_ERROR` with a field message, not a database error.
2. Login: look up the user by lower-cased email, verify the hash in constant time, return a signed JWT with `sub`, `role`, `iat`, and `exp`. Failure returns `INVALID_CREDENTIALS` without indicating which field was wrong.
3. Protected routes: a dependency decodes the token, checks the signature and expiry, and loads the role. Role checks run after authentication.

### Event update flow

1. Load the event. Validate the new values.
2. If `event_code` changes, check uniqueness (BR-01).
3. If `total_seats` changes, compute `booked = total_seats - seats_available`. If the new total is less than `booked`, return `SEATS_BELOW_BOOKED` (BR-12). Otherwise set `seats_available = new_total - booked`.
4. Save in one transaction.

## 2.7 Security design

| Threat | Control |
|---|---|
| Stolen or forged tokens | HS256 signature with validated secret (`>= 32` non-placeholder bytes in production). Access tokens stored in `HttpOnly`, `SameSite=Lax` cookies (`Secure` in production) with 60-minute expiry. |
| Cross-site request forgery (CSRF) | Double-submit `csrf_token` cookie validated against `X-CSRF-Token` header on cookie-authenticated unsafe requests (`POST`, `PUT`, `PATCH`, `DELETE`). |
| Password leak | bcrypt hashes only. No password in logs or responses. Seed fails fast in production if `SEED_ADMIN_PASSWORD` is weak and never overwrites an existing admin's password. |
| Brute-force login | Redis-backed rate limit on `/api/auth/*` returning `RATE_LIMITED` (`429`), configured fail-closed in production (`503 RATE_LIMITER_UNAVAILABLE`) with structured warning/error logs on Redis outage. |
| Privilege escalation | Role stored server-side. Admin checks on every admin route. Role is never accepted from the client on registration. |
| IDOR on bookings | Ownership checked on every booking read and cancel. |
| Overselling | Atomic conditional update (ADR-004). |
| Duplicate charges or bookings on retry | Idempotency keys on booking (section 2.6). |
| Injection | Parameterised queries only, through SQLAlchemy. |
| Clickjacking, MIME sniffing | Security headers middleware: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, a restrictive `Content-Security-Policy` for the SPA. |
| Secrets in source | Secrets come from environment variables. `.env` is ignored by Git. CI runs a secret scan. |
| Verbose errors | 500 responses return a generic message. Details go to the log with the request ID. |
| CORS | Not needed for the same-origin deployment. If a separate frontend origin is ever used, only that origin is allowed. |

## 2.8 Configuration

All configuration is read at startup and validated. A missing required variable stops the process with a message that names the variable (NFR-08).

| Variable | Required | Example | Purpose |
|---|---|---|---|
| `APP_ENV` | Yes | `development` | `development`, `test`, or `production` |
| `DATABASE_URL` | Yes | `mysql+pymysql://app:***@db:3306/tickets` | Database connection |
| `REDIS_URL` | Yes | `redis://redis:6379/0` | Rate limits and idempotency keys |
| `JWT_SECRET` | Yes | (32+ random bytes) | Token signing |
| `JWT_TTL_MINUTES` | No | `60` | Access token lifetime |
| `LOG_LEVEL` | No | `INFO` | Logging verbosity |
| `SEED_ADMIN_EMAIL` | No | `admin@example.com` | Seeded admin account |
| `SEED_ADMIN_PASSWORD` | No | (set in platform) | Seeded admin password |
| `ENABLE_DEMO_SEED` | No | `false` (prod) | Explicitly allow seeding demo user & sample events in production |
| `AUTH_RATE_LIMIT_FAIL_CLOSED` | No | `true` (prod) | Reject auth requests with `503` if Redis is unreachable |
| `PORT` | No | `8000` | Port for the web service |

## 2.9 Folder structure

```
event-ticket-booking-system/
├── backend/
│   ├── app/
│   │   ├── main.py                # application factory, middleware, routers
│   │   ├── config.py              # validated settings
│   │   ├── domain/                # pure rules and entities
│   │   │   ├── events.py
│   │   │   ├── bookings.py
│   │   │   ├── money.py
│   │   │   ├── clock.py
│   │   │   └── errors.py
│   │   ├── services/              # use cases
│   │   ├── repositories/          # SQLAlchemy implementations
│   │   ├── models/                # SQLAlchemy ORM models
│   │   ├── schemas/               # Pydantic request and response models
│   │   ├── api/                   # routers and dependencies
│   │   ├── security/              # tokens, password hashing, rate limits
│   │   └── infrastructure/        # logging, Redis, database session
│   ├── migrations/                # Alembic
│   ├── tests/
│   │   ├── unit/                  # domain and service tests, no I/O
│   │   ├── integration/           # repository tests against MySQL
│   │   └── api/                   # HTTP tests with httpx
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/                   # HTTP client and endpoint functions
│   │   ├── components/            # shared UI components
│   │   ├── pages/                 # routed screens
│   │   ├── auth/                  # token context and guards
│   │   └── styles/
│   ├── tests/
│   └── package.json
├── docs/                          # this document set
├── prompts/                       # AI chat history
├── docker-compose.yml
├── render.yaml
├── .github/workflows/ci.yml
└── README.md
```

## 2.10 Frontend design

- **Routes:** `/` (events), `/events/:id`, `/login`, `/register`, `/bookings` (protected), `/admin` (admin only), `/admin/events/new`, `/admin/events/:id`.
- **State:** server data is handled by TanStack Query. Browser authentication relies on backend-set `HttpOnly` session cookies restored on startup via `GET /api/auth/me` and protected on unsafe methods via `X-CSRF-Token` double-submit headers (never `localStorage`).
- **Components:** Button, Input, Card, Badge (`Selling fast`, `Sold out`, `Started`), Modal, ConfirmModal, Pagination, Toast, Skeleton, EmptyState.
- **Booking control:** the quantity picker is bounded between 1 and the seats available. The Book button is disabled when sold out or started (FR-13).
- **Cancel control:** shown only on confirmed bookings for future events (FR-14). Optimistic update with rollback on error.
- **Theme:** Tailwind with a `class` dark mode, defaulting to the system preference.
- **Accessibility:** labelled inputs, visible focus rings, keyboard-operable modals with focus trap, and `aria-live` for toast messages.

## 2.11 Logging and observability

- Every request gets an `X-Request-Id` (generated, or taken from the incoming header when valid). It is returned in the response and included in every log line for that request.
- Logs are JSON in production and human-readable in development.
- Logged fields: timestamp, level, request ID, method, path, status, duration in ms, user ID (when known). Never logged: passwords, tokens, full request bodies.
- `/api/health` checks database connectivity and returns `{ "status": "ok", "database": "ok" }`, or a 503 when a dependency is down.
