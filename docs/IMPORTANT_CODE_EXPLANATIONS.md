# Important Code Explanations (Interview & Architecture Reference)

This document breaks down the most important functions, classes, and security/concurrency mechanisms in the codebase using a structured format suitable for design reviews and technical interviews.

---

## 1. Atomic Ticket Booking (`BookingService.book_tickets`)

- **Function name:** `BookingService.book_tickets` (`backend/app/services/booking_service.py`)
- **Purpose:** Reserve tickets for an upcoming event safely under high concurrency, applying idempotency checks and exact integer pricing inside a single database transaction.
- **Input:** `user_id: int`, `event_id: int`, `tickets: object`, `idempotency_key: str | None`
- **Output:** `BookingRecord` (or raises a typed `DomainError`: `InvalidTicketCountError`, `ValidationError`, `IdempotencyConflictError`, `NotFoundError`, `EventStartedError`, `SeatsInsufficientError`)
- **Step-by-step execution:**
  1. Calls `require_ticket_quantity(tickets)` from `domain/bookings.py` so booleans, floats, strings, and numbers `< 1` are rejected with `InvalidTicketCountError`.
  2. Strips and validates `idempotency_key` (`<= 64` chars) via `_clean_idempotency_key()`. If present, calls `self._idempotency.check(...)` to replay an existing matching booking or raise `409 IDEMPOTENCY_CONFLICT` on parameter mismatch.
  3. Loads the event (`self._event_repo.get_by_id`), checks `ensure_event_is_bookable(event.starts_at, clock)`, checks `validate_ticket_count(...)`, and computes `price_booking(event.price_cents, ticket_count)`.
  4. Executes `self._event_repo.reserve_seats_atomic(event_id=..., tickets=..., now=...)`, which runs a conditional SQL `UPDATE` (`WHERE id = :id AND starts_at > :now AND seats_available >= :tickets`).
  5. If `reserve_seats_atomic` returns `False`, rolls back the transaction (resetting MySQL's `REPEATABLE READ` snapshot), re-reads `latest`, re-runs `ensure_event_is_bookable` (in case start time just passed), and raises `SeatsInsufficientError` with up-to-date availability.
  6. Inserts the booking row (`unit_price_cents` snapshotted from the event) and calls `self._session.commit()`. If two identical idempotent requests raced past step 2 simultaneously and hit MySQL's unique constraint `(user_id, idempotency_key)`, catches `IntegrityError`, rolls back (undoing the uncommitted seat deduction too), and calls `self._idempotency.resolve_unique_violation(...)` to return the winning booking.
  7. Best-effort stores the committed booking in Redis (`self._idempotency.store(...)`).
- **Why the implementation is needed:** Reading `seats_available` in Python and decrementing in two separate queries causes classic lost updates and overselling when 10 users click "Book" simultaneously. The conditional SQL `UPDATE` delegates concurrency safety directly to InnoDB row locks without deadlocks or distributed locks.

---

## 2. Two-Layer Idempotency (`IdempotencyCoordinator`)

- **Function name:** `IdempotencyCoordinator.check`, `store`, `resolve_unique_violation` (`backend/app/services/idempotency.py`)
- **Purpose:** Ensure network retries with the same `Idempotency-Key` return the original booking without charging/reserving twice, while failing loudly if the same key is reused for a different event or ticket count.
- **Input:** `user_id: int`, `event_id: int`, `tickets: int`, `idempotency_key: str` (and `booking: BookingRecord` for `store`)
- **Output:** `BookingRecord | None` (raises `IdempotencyConflictError` if parameters differ)
- **Step-by-step execution:**
  1. Computes a SHA-256 fingerprint (`request_fingerprint(event_id, tickets)`).
  2. Checks Redis key `idempotency:book:{user_id}:{idempotency_key}`. If cached, deserializes and compares fingerprints; logs a `WARNING` and falls through if `RedisError` occurs.
  3. Calls `_lookup_and_verify_db_booking()` to query `bookings` by `(user_id, idempotency_key)`. Returns matching record or raises `IdempotencyConflictError`.
  4. `resolve_unique_violation()` reuses `_lookup_and_verify_db_booking()` whenever a concurrent race triggers MySQL `UNIQUE(user_id, idempotency_key)` on commit.
  5. `store()` caches the JSON payload in Redis for `86,400` seconds (24 hours), logging a warning instead of failing the already-committed booking if Redis write fails.
- **Why the implementation is needed:** Redis provides fast O(1) retry hits, while MySQL's `UNIQUE` index acts as the durable source of truth if Redis restarts, evicts keys, or experiences two requests landing in the same millisecond.

---

## 3. Booking Cancellation (`BookingService.cancel_user_booking` & `cancel_booking`)

- **Function name:** `BookingService.cancel_user_booking` (`backend/app/services/booking_service.py`) + `cancel_booking` (`backend/app/domain/bookings.py`)
- **Purpose:** Allow a booking owner to cancel a future confirmed booking and atomically return its seats to event availability.
- **Input:** `booking_id: int`, `requester_id: int`
- **Output:** Updated `BookingRecord` with `status=BookingStatus.CANCELLED` and `cancelled_at`
- **Step-by-step execution:**
  1. Fetches and row-locks the booking (`get_by_id_for_update` using `SELECT ... FOR UPDATE`). If missing, rolls back and raises `NotFoundError`.
  2. Loads the associated event.
  3. Calls pure domain function `cancel_booking(...)`, which checks in exact priority: ownership (`requester_id == booking.user_id` -> else `ForbiddenError`), status (`CONFIRMED` -> else `AlreadyCancelledError`), and start time (`starts_at > now` -> else `EventStartedError`).
  4. Marks booking cancelled in the session (`mark_cancelled`).
  5. Runs `EventRepository.release_seats_atomic()`, which increments `seats_available` bounded by `WHERE seats_available + :tickets <= total_seats`.
  6. Commits both updates in one transaction.
- **Why the implementation is needed:** Without `SELECT ... FOR UPDATE`, two concurrent cancel tabs could both see `status == CONFIRMED` and return `2 * tickets` seats back to the event. Locking the booking row plus bounding the `UPDATE` against `total_seats` makes double-restoration impossible.

---

## 4. Dual Auth & CSRF Verification (`get_current_user` & `verify_csrf_for_cookie`)

- **Function name:** `get_current_user` & `verify_csrf_for_cookie` (`backend/app/api/dependencies.py`)
- **Purpose:** Authenticate protected requests via either `Authorization: Bearer <token>` or the `HttpOnly` `access_token` cookie, enforcing double-submit CSRF validation for cookie-based mutations.
- **Input:** FastAPI `Request`, `Authorization` header (optional), `access_token` cookie (optional)
- **Output:** Authenticated `UserRecord` (stored on `request.state.user_id` for logging) or `401`/`403` error
- **Step-by-step execution:**
  1. Checks `Authorization` header via `_parse_bearer_token()`. If present and invalid, raises `UnauthenticatedError` (`401`); if valid, uses Bearer auth (`used_cookie = False`).
  2. Otherwise reads the `access_token` cookie (`used_cookie = True`); if neither exists, raises `UnauthenticatedError`.
  3. If `used_cookie` is `True` and `request.method` is in `{"POST", "PUT", "PATCH", "DELETE"}`, calls `verify_csrf_for_cookie(request)`, which checks non-blank `csrf_token` cookie + `X-CSRF-Token` header match via constant-time `hmac.compare_digest`.
  4. Calls `decode_access_token()` (signature + clock-bound `exp` check) and loads the user from MySQL.
- **Why the implementation is needed:** `HttpOnly` cookies protect tokens from XSS scripts, `hmac.compare_digest` + double-submit headers block CSRF on browser mutations, and explicit `Authorization: Bearer` support keeps API clients and integration tests working cleanly without CSRF headers.

---

## 5. Clock-Bound JWT Verification (`decode_access_token`)

- **Function name:** `decode_access_token` (`backend/app/security/tokens.py`)
- **Purpose:** Verify an HS256 JWT's signature, required claims (`sub`, `role`, `exp`), and expiration relative to the application's injected `Clock`.
- **Input:** `token: str`, `secret: str`, `clock: Clock`
- **Output:** `TokenPayload(user_id, role)` or `UnauthenticatedError` (`401`)
- **Step-by-step execution:**
  1. Calls `jwt.decode(..., algorithms=["HS256"], options={"verify_exp": False, "require": ["sub", "role", "exp"]})`. Signature verification runs immediately; only wall-clock `exp` checking is deferred.
  2. Rejects invalid/missing/boolean `exp` values and checks `int(clock.now().timestamp()) >= int(exp)`, raising `UnauthenticatedError` if expired.
  3. Converts `sub` to `int` and `role` to `UserRole`, catching malformed payloads cleanly.
- **Why the implementation is needed:** PyJWT's built-in `verify_exp` always reads the OS clock (`time.time()`), making expiration tests brittle. Disabling only `verify_exp` inside `jwt.decode` while validating `exp` against `Clock` immediately below allows instant, deterministic expiration tests (`FixedClock`) with identical security in production (`SystemClock`).

---

## 6. Fail-Closed Auth Rate Limiter (`enforce_rate_limit`)

- **Function name:** `enforce_rate_limit` (`backend/app/security/rate_limit.py`)
- **Purpose:** Throttle bursts against `/api/auth/*` per client IP per minute and define explicit behavior when Redis is unavailable.
- **Input:** `redis_client: Redis | None`, `key_prefix: str`, `client_ip: str`, `limit_per_minute: int`, `fail_closed: bool`
- **Output:** `None` (raises `RateLimitedError` `429` or `RateLimiterUnavailableError` `503` if configured)
- **Step-by-step execution:**
  1. Computes bucket key `ratelimit:{key_prefix}:{client_ip}:{int(time.time() // 60)}`.
  2. Atomically increments via `redis_client.incr(redis_key)`. On first hit (`current == 1`), sets `expire(redis_key, 65)` to cover the full 60s window plus boundary skew.
  3. On `RedisError` or missing `redis_client`: if `fail_closed=True` (default in `production`), logs an `ERROR` and raises `503 RATE_LIMITER_UNAVAILABLE`; if `fail_closed=False` (dev/test), logs a `WARNING` and allows traffic.
  4. If `current > limit_per_minute`, raises `429 RATE_LIMITED`.
- **Why the implementation is needed:** Silent fail-open during a Redis outage leaves production login endpoints vulnerable to brute-force attacks. Scoped fail-closed only on `/api/auth/*` protects credentials without unnecessarily taking down public event browsing or booking availability.

---

## 7. Single-Query User Booking History (`BookingRepository.list_by_user_with_events`)

- **Function name:** `BookingRepository.list_by_user_with_events` (`backend/app/repositories/booking_repository.py`)
- **Purpose:** Return a paginated page of a user's bookings paired with each booking's event snapshot without triggering N+1 queries.
- **Input:** `user_id: int`, `page: int`, `limit: int`
- **Output:** `(list[tuple[BookingRecord, EventRecord]], total_count)`
- **Step-by-step execution:**
  1. Counts matching `BookingModel` rows for `user_id`.
  2. Executes one `SELECT BookingModel, EventModel ... JOIN EventModel ON BookingModel.event_id = EventModel.id` ordered by `(booked_at DESC, id DESC)` with SQL `OFFSET`/`LIMIT`.
  3. Maps each joined row tuple directly to `(BookingRecord, EventRecord)` domain dataclasses.
- **Why the implementation is needed:** Fetching bookings first and looping over each `booking.event_id` produced `13` queries for 10 distinct events. Joining in SQL keeps `/api/bookings/me` constant at `3` SQL queries total regardless of page size.

---

## 8. Database-Wide Admin Statistics (`EventRepository.get_dashboard_stats`)

- **Function name:** `EventRepository.get_dashboard_stats` (`backend/app/repositories/event_repository.py`)
- **Purpose:** Compute live platform-wide totals for events, seat capacity, booked tickets, and available seats in SQL.
- **Input:** Active SQLAlchemy session
- **Output:** `DashboardStats(total_events, total_capacity, total_booked, total_available)`
- **Step-by-step execution:**
  1. Runs `SELECT COUNT(id), COALESCE(SUM(total_seats), 0), COALESCE(SUM(seats_available), 0) FROM events` and unpacks the single aggregate row.
  2. Runs `SELECT COALESCE(SUM(tickets), 0) FROM bookings WHERE status = 'confirmed'` (excluding cancelled bookings).
  3. Returns the integer values inside `DashboardStats`.
- **Why the implementation is needed:** Calculating dashboard KPIs on the frontend from `GET /api/events?limit=100` under-reports metrics once the catalogue exceeds 100 events and excludes historical totals.

---

## 9. Shared API Client & CSRF / 401 Interception (`apiRequest`)

- **Function name:** `apiRequest` (`frontend/src/api/client.js`)
- **Purpose:** Centralize same-origin cookie requests, double-submit CSRF headers, JSON/non-JSON error normalization, and session-expiration handling.
- **Input:** `path: string`, options `{ method, body, headers, skipUnauthorizedHook }`
- **Output:** Parsed JSON payload (or `null` on `204 No Content`), or throws `ApiError`
- **Step-by-step execution:**
  1. Sets `Accept: application/json`, adds `Content-Type: application/json` when a body is passed, and on `POST`/`PUT`/`PATCH`/`DELETE` copies `getCookie("csrf_token")` into `X-CSRF-Token`.
  2. Sends `fetch(path, { credentials: "include", ... })`.
  3. Reads `response.text()` first and safely parses JSON so reverse-proxy HTML error pages never trigger unhandled syntax errors.
  4. On non-2xx responses, constructs `ApiError`. If `status === 401`, an authenticated session was active (`activeSession === true`), and `!skipUnauthorizedHook` (false on `/api/auth/me` probe and `/api/auth/login`), invokes `unauthorizedHandler()` to clear stale client state and redirect to `/login`.
- **Why the implementation is needed:** Eliminates repeated fetch/header/error boilerplate across every page while preventing false "Your session expired" redirects during guest startup or mistyped login passwords.

---

## 10. Timezone-Safe Local Date Filter Bounds (`dateRangeToUtcBounds`)

- **Function name:** `dateRangeToUtcBounds` (`frontend/src/utils/format.js`)
- **Purpose:** Translate user-entered local calendar dates (`YYYY-MM-DD`) into exact inclusive UTC ISO-8601 filter boundaries (`from` and `to`).
- **Input:** `fromDate: string`, `toDate: string`
- **Output:** `{ from: string, to: string }` (UTC ISO strings ending in `Z`, or `""` when empty/invalid)
- **Step-by-step execution:**
  1. `parseLocalDateParts()` parses `YYYY-MM-DD` and validates against JS `Date` rollover (e.g., rejecting `2026-02-30` rather than wrapping to March).
  2. Converts `fromDate` using local `00:00:00.000` (`new Date(y, m, d, 0, 0, 0, 0).toISOString()`).
  3. Converts `toDate` using local `23:59:59.999` (`new Date(y, m, d, 23, 59, 59, 999).toISOString()`).
- **Why the implementation is needed:** `new Date("2026-12-20")` parses as UTC midnight (shifting days in non-UTC timezones), and string concatenation like `T23:59:59` drops the final `999` milliseconds of the day. Explicit local construction before `.toISOString()` guarantees accurate midnight and end-of-day filtering across timezones and DST shifts.

---

## 11. Accessible Focus-Trapping Dialog (`Modal`)

- **Function name:** `Modal` (`frontend/src/components/Modal.jsx`)
- **Purpose:** Provide keyboard-accessible dialog behavior: focus entry, `Tab`/`Shift+Tab` trapping, `Escape` closing, and focus restoration on close.
- **Input:** `{ isOpen, title, onClose, children }`
- **Output:** Rendered modal portal/overlay or `null` when closed
- **Step-by-step execution:**
  1. Stores the latest `onClose` in `onCloseRef` so parent re-renders never tear down and re-mount the keyboard listener or steal focus while the modal is open.
  2. When `isOpen` flips to `true`, saves `document.activeElement` into `previousFocusRef` and focuses the first focusable element inside `[role="dialog"]` (falling back to the dialog container).
  3. On `keydown`: `Escape` closes the modal; `Tab` re-queries currently enabled focusable elements and wraps focus seamlessly from last -> first (or first -> last on `Shift+Tab`).
  4. On cleanup, removes the listener and returns focus to `previousFocusRef.current`.
- **Why the implementation is needed:** Plain overlay `<div>`s allow keyboard users to tab behind the modal into hidden page links, violating WCAG 2.1 focus-order requirements (`axe-core` & `Modal.test.jsx`).
