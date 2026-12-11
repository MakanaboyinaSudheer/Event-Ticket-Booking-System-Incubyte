# 4. Software Testing and Quality Assurance

## 4.1 Purpose

This document defines how the system is tested, what the tests prove, and how defects are recorded and resolved. It maps every business rule and functional requirement to test cases, so a reviewer can check coverage against the requirements.

**Status:** Phases P0–P8 tests (unit, integration, API, concurrency, performance, frontend MSW, `axe-core` accessibility, and local Playwright E2E) are implemented and passing as of 2026-12-11. Live production smoke/E2E runs remain pending live Render deployment.

## 4.2 Quality objectives

| Objective | Measure | Target |
|---|---|---|
| Business rules are correct | Every BR-xx has at least one passing test | 100% of rules covered |
| Requirements are verified | Every FR-xx maps to at least one test case | 100% of Must requirements |
| Overselling cannot happen | Concurrency test passes repeatedly | 0 oversold events in 20 consecutive runs |
| Domain code is well tested | Line coverage on `domain/` and `services/` | At least 95% |
| Overall backend coverage | Line coverage on `backend/app` | At least 85% |
| Frontend coverage | Line coverage on components and pages | At least 75% |
| Accessibility | Automated audit on every page | No critical or serious violations |
| Performance | Event list p95 with 1,000 events | Under 300 ms on the test database |
| Security | Dependency audit and secret scan | No high or critical findings open |

## 4.3 Test strategy

The strategy follows the test pyramid. Most tests are fast and isolated. A small number cover the full system.

```
                  ┌──────────────┐
                  │   E2E (few)  │   Playwright: register → book → cancel
                  ├──────────────┤
                  │  API (some)  │   httpx against the app and a real MySQL
                  ├──────────────┤
                  │ Integration  │   Repositories against a real MySQL
                  │   (some)     │   Redis rate limits against a real Redis
                  ├──────────────┤
                  │  Unit (many) │   Domain rules, services with fakes
                  └──────────────┘
```

### Test levels

| Level | Scope | Dependencies | Speed target | Tool |
|---|---|---|---|---|
| Unit | Domain rules, money, clock, services with in-memory fakes | None | Full run under 5 s | pytest |
| Integration | Repositories, migrations, transactions | MySQL (Docker) | Full run under 60 s | pytest, SQLAlchemy |
| API | HTTP contract, auth, validation, error shapes | App, MySQL, Redis | Full run under 90 s | pytest, httpx |
| Frontend unit | Components, hooks, forms | None (MSW mocks API) | Full run under 30 s | Vitest, Testing Library |
| Frontend flow | Page-level user journeys with mocked API | MSW | Full run under 60 s | Vitest, Testing Library |
| End-to-end | Real browser, real backend, real database | Full stack | Under 3 min | Playwright |
| Accessibility | Automated audit of each page | Running frontend | Under 60 s | axe-core via Vitest or Playwright |
| Non-functional | Concurrency, performance, security headers | Running stack | Under 5 min | pytest, k6 or locust (optional) |

### Test design techniques

- **Equivalence partitioning:** ticket counts split into invalid (0, negative, fractional, non-number), valid (1, between 1 and seats, equal to seats), and too many (above seats).
- **Boundary value analysis:** ticket count at 0, 1, seats, seats + 1; event start at one second before, exactly at, and one second after now; price at 0 and a large value.
- **State transition testing:** booking moves `confirmed → cancelled` only. Any other transition is rejected.
- **Decision tables:** the cancellation decision combines owner, status, and start time (section 4.6).
- **Concurrency testing:** parallel requests against one scarce resource.

## 4.4 Test environment and data

| Environment | Database | Redis | Clock | Purpose |
|---|---|---|---|---|
| Unit | None (fakes) | None (fakes) | Fixed test clock | Fast feedback |
| Integration and API | Dedicated MySQL database `tickets_test`, schema recreated per run | Dedicated Redis database index 1 | Fixed or stepped test clock | Realistic persistence |
| E2E | Seeded `tickets_e2e` database | Redis | System clock with seeded future events | Full-stack verification |
| CI | Service containers on GitHub Actions | Service container | As above | Automated gate |

### Test fixtures

- **Factories** build users, events, and bookings with sensible defaults. Each test overrides only the fields it cares about.
- **Fixed clock:** tests set `now` explicitly, for example `2026-12-10T10:00:00Z`. Event start times are relative to that value.
- **Users:** `user@test.local` (role user), `admin@test.local` (role admin), `other@test.local` (role user, used for ownership checks). Passwords are test-only values.
- **Isolation:** each test runs in a transaction that is rolled back, except the concurrency test, which commits and cleans up explicitly.

### Seed data for demos (not for tests)

The seed script creates about a dozen events across the four categories, spread over the next 90 days, with varied prices and a few sold-out events. Seed data is documented in document 5.

## 4.5 Requirement-to-test traceability

Every requirement and rule must appear in at least one row. The matrix is checked during review.

| Requirement or rule | Test case IDs | Level |
|---|---|---|
| FR-01 Register | TC-A01, TC-A02, TC-A03, TC-A04 | API, unit |
| FR-02 Login | TC-A05, TC-A06, TC-A07 | API |
| FR-03 Protected endpoints | TC-A08, TC-A09, TC-A10 | API |
| FR-04 Create event | TC-E01, TC-E02, TC-E03 | API, unit |
| FR-05 List upcoming events | TC-E04, TC-E05 | API |
| FR-06 Search and filter | TC-E06 to TC-E10 | API |
| FR-07 Update event | TC-E11, TC-E12, TC-E13 | API |
| FR-08 Delete event | TC-E14, TC-E15 | API |
| FR-09 Book tickets | TC-B01 to TC-B08 | Unit, API |
| FR-10 Add seats | TC-B10, TC-B11, TC-B12 | API |
| FR-11 My bookings | TC-B13, TC-B14 | API |
| FR-12 Cancel booking | TC-B15 to TC-B20 | Unit, API |
| FR-13 Book button state | TC-F01, TC-F02, TC-F03 | Frontend |
| FR-14 Cancel button state | TC-F04, TC-F05 | Frontend |
| FR-15 Admin screens | TC-F06, TC-F07, TC-F08 | Frontend, E2E |
| FR-16 Booking record | TC-B05, TC-B21 | Unit, integration |
| BR-01 Unique event code | TC-E02, TC-E12 | Unit, API, integration |
| BR-02 Ticket count | TC-B01 to TC-B04 | Unit, API |
| BR-03 No past events | TC-B06, TC-B07 | Unit, API |
| BR-04 Unit price snapshot | TC-B05, TC-B22 | Unit, integration |
| BR-05 Owner-only cancel | TC-B16 | Unit, API |
| BR-06 Cancel before start | TC-B17 | Unit, API |
| BR-07 Seats returned on cancel | TC-B15, TC-B19 | Unit, API |
| BR-08 No double cancel | TC-B18 | Unit, API |
| BR-09 Status values | TC-B21 | Integration |
| BR-10 Seats within capacity | TC-B23, TC-B24 | Unit, integration |
| BR-11 Delete blocked by bookings | TC-E15 | API |
| BR-12 Seats not below booked | TC-E13 | API |
| NFR-01 No overselling | TC-N01, TC-N02 | Non-functional |
| NFR-02 Password hashing and tokens | TC-A11, TC-A12 | Unit, API |
| NFR-03 Rate limit and headers | TC-N03, TC-N04 | API |
| NFR-04 Responsive and keyboard | TC-F09, TC-F10 | Frontend, accessibility |
| NFR-06 Injected clock | TC-U01 | Unit |
| NFR-08 Fail-fast config | TC-U02 | Unit |
| NFR-09 Performance | TC-N05 | Non-functional |
| NFR-11 API documented | TC-A13 | API |

## 4.6 Test cases

Identifiers: `TC-U` unit, `TC-A` authentication, `TC-E` events, `TC-B` bookings, `TC-F` frontend, `TC-N` non-functional. The **Expected** column states the observable outcome.

### Unit tests: domain and services

| ID | Scenario | Input | Expected |
|---|---|---|---|
| TC-U01 | Clock is injected | Service called with a fixed clock | Rule uses the fixed time, not the system time |
| TC-U02 | Missing setting | Config without `JWT_SECRET` | Startup error naming `JWT_SECRET` |
| TC-B01 | Zero tickets | `tickets = 0` | `INVALID_TICKET_COUNT` |
| TC-B02 | Negative tickets | `tickets = -1` | `INVALID_TICKET_COUNT` |
| TC-B03 | Fractional tickets | `tickets = 1.5` | `INVALID_TICKET_COUNT` from the domain. If the HTTP schema rejects the value first, `VALIDATION_ERROR`. Both are acceptable. |
| TC-B04 | More than available | 10 seats, request 11 | `SEATS_INSUFFICIENT`, seats unchanged |
| TC-B05 | Total price | Unit 4500, tickets 3 | Total 13500, unit price stored as 4500 |
| TC-B06 | Event started | `starts_at` = now | `EVENT_STARTED` |
| TC-B07 | Event one second in future | `starts_at` = now + 1 s | Booking allowed |
| TC-B08 | Exactly available | 2 seats, request 2 | Booking allowed, seats become 0 |
| TC-B15 | Cancel returns seats | 10 seats, booking of 3 cancelled | Seats become 10 |
| TC-B16 | Non-owner cancel | Other user cancels | `FORBIDDEN` |
| TC-B17 | Cancel after start | `starts_at` = now | `EVENT_STARTED` |
| TC-B18 | Double cancel | Cancel twice | Second returns `ALREADY_CANCELLED` |
| TC-B19 | Cancel cannot exceed capacity | Seats at total, cancel a booking | Rejected or capped, never above total |
| TC-A11 | Password hash | Register with `secret123` | Stored value is a bcrypt hash, not the plain password |
| TC-A12 | Token expiry | Token issued, clock advanced past TTL | Verification fails with `UNAUTHENTICATED` |

### Integration tests: persistence

| ID | Scenario | Expected |
|---|---|---|
| TC-B21 | Booking stores all required fields | User, event, tickets, total, booked time, status all present |
| TC-B22 | Price change after booking | Existing booking keeps its original unit price |
| TC-B23 | Database rejects negative seats | Constraint violation, no row changed |
| TC-B24 | Database rejects seats above total | Constraint violation, no row changed |
| TC-E02b | Unique index on event code | Second insert with same code fails at database level |
| TC-M01 | Migrations apply to empty database | `alembic upgrade head` succeeds |
| TC-M02 | Migrations downgrade | `alembic downgrade base` then `upgrade head` both succeed |

### API tests: authentication

| ID | Scenario | Request | Expected |
|---|---|---|---|
| TC-A01 | Register succeeds | Valid name, email, password | 201, user role `user`, no password in response |
| TC-A02 | Duplicate email | Same email twice | 409 or `VALIDATION_ERROR` on email |
| TC-A03 | Invalid email | `not-an-email` | 400 `VALIDATION_ERROR` |
| TC-A04 | Weak password | Password under minimum length | 400 `VALIDATION_ERROR` |
| TC-A05 | Login succeeds | Correct credentials | 200 with token |
| TC-A06 | Wrong password | Incorrect password | 401 `INVALID_CREDENTIALS` |
| TC-A07 | Unknown email | Email not registered | 401 `INVALID_CREDENTIALS`, same message as TC-A06 |
| TC-A08 | No token | Call protected route without header | 401 `UNAUTHENTICATED` |
| TC-A09 | Malformed token | Random string as token | 401 `UNAUTHENTICATED` |
| TC-A10 | User calls admin route | User token on `POST /api/events` | 403 `FORBIDDEN` |
| TC-A13 | API docs available | GET `/api/docs` | 200, OpenAPI page |

### API tests: events

| ID | Scenario | Expected |
|---|---|---|
| TC-E01 | Admin creates event | 201 with all required fields |
| TC-E02 | Duplicate event code on create | 409 `EVENT_CODE_EXISTS` |
| TC-E03 | Missing required field | 400 `VALIDATION_ERROR` naming the field |
| TC-E04 | List shows only upcoming events | Past events absent |
| TC-E05 | List is paginated | `items`, `page`, `limit`, `total` present, page size respected |
| TC-E06 | Search by name | Matching events only, case-insensitive |
| TC-E07 | Search by venue | Matching events only |
| TC-E08 | Search by category | Matching events only |
| TC-E09 | Search by date range | Only events in range |
| TC-E10 | Search by price range | Only events within min and max |
| TC-E10b | Invalid date range | `from` after `to` gives 400 `VALIDATION_ERROR` |
| TC-E11 | Admin updates event | 200 with updated values |
| TC-E12 | Update to existing code | 409 `EVENT_CODE_EXISTS` |
| TC-E13 | Reduce seats below booked | 409 `SEATS_BELOW_BOOKED`, event unchanged |
| TC-E14 | Admin deletes event with no bookings | 204, event gone |
| TC-E15 | Delete event with confirmed bookings | 409 `EVENT_HAS_BOOKINGS`, event still present |

### API tests: bookings

| ID | Scenario | Expected |
|---|---|---|
| TC-B09 | Concurrent bookings of last seat (see section 4.7) | Exactly one succeeds, others `SEATS_INSUFFICIENT` |
| TC-B10 | Admin adds seats | 200, seats increase by the given amount |
| TC-B11 | User adds seats | 403 `FORBIDDEN` |
| TC-B12 | Add zero or negative seats | 400 `VALIDATION_ERROR` |
| TC-B13 | My bookings lists only own bookings | No other user's bookings appear |
| TC-B14 | My bookings requires login | 401 without token |
| TC-B20 | Cancel another user's booking | 403 `FORBIDDEN` |
| TC-N02 | Idempotent booking retry | Same `Idempotency-Key` and body return the original booking, no second booking created |
| TC-N03b | Idempotency key reused with different body | 409 `IDEMPOTENCY_CONFLICT` |

### Non-functional tests

| ID | Scenario | Expected |
|---|---|---|
| TC-N01 | Concurrency under load | Zero oversold events in 20 runs (section 4.7) |
| TC-N03 | Rate limit on login | After the limit, 429 `RATE_LIMITED` |
| TC-N04 | Security headers | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy` present |
| TC-N05 | Event list performance | p95 under 300 ms with 1,000 events |
| TC-N06 | Request ID | Response includes `X-Request-Id`, matching log line |

### Frontend tests

| ID | Scenario | Expected |
|---|---|---|
| TC-F01 | Book button enabled for available upcoming event | Button enabled |
| TC-F02 | Book button disabled when sold out | Button disabled, label or badge says Sold out |
| TC-F03 | Book button disabled when started | Button disabled, label or badge says Started |
| TC-F04 | Cancel shown for confirmed future booking | Cancel button present |
| TC-F05 | Cancel hidden for cancelled or started booking | No Cancel button |
| TC-F06 | Admin sees admin navigation | Admin link visible only for admin role |
| TC-F07 | Admin create form validation | Empty required fields show messages |
| TC-F08 | Admin delete asks for confirmation | Confirmation dialog before delete request |
| TC-F09 | Keyboard operation of booking modal | Tab order stays inside modal, Escape closes it |
| TC-F10 | Responsive layout | No horizontal scroll at 360 px width |
| TC-F11 | Login error display | Error message shown, password field cleared |
| TC-F12 | Quantity picker bounds | Cannot go below 1 or above seats available |
| TC-F13 | Token persists across reload | User still logged in after reload |
| TC-F14 | Expired token handling | User redirected to login with a message |

### End-to-end flows

| ID | Flow | Expected |
|---|---|---|
| TC-E2E01 | Guest registers, logs in, books two tickets, sees booking in My Bookings | Seats decrease, booking listed as confirmed |
| TC-E2E02 | User cancels a booking | Booking shows cancelled, seats increase |
| TC-E2E03 | Admin creates event, adds seats, user books it | Event visible, seats update, booking succeeds |
| TC-E2E04 | Admin deletes an event with no bookings | Event removed from listing |

## 4.7 Concurrency test specification (TC-B09, TC-N01)

This is the most important quality test in the system. It proves NFR-01.

**Setup:** an event with 5 seats and a future start time. Ten different users, each with a valid token.

**Action:** ten requests to `POST /api/events/{id}/book` with `{ "tickets": 1 }`, sent at the same time using a barrier so they start together.

**Expected:**

- Exactly 5 responses are `201`.
- Exactly 5 responses are `409 SEATS_INSUFFICIENT`.
- Final `seats_available` is 0.
- Exactly 5 bookings with status `confirmed` exist.
- `SUM(tickets)` of confirmed bookings equals `total_seats - seats_available`.

**Repeat:** run 20 times. Any run that oversells is a failure and blocks the release.

**Variant (TC-N01b):** ten requests for two tickets each against seven seats. Exactly three succeed, one is rejected, and seats end at 1.

## 4.8 Frontend accessibility and visual checks

- Automated axe audit runs on the catalogue, login, booking modal, My Bookings, and admin pages. Critical and serious violations fail the build.
- Manual check with keyboard only: every action reachable, focus visible, modals trap focus.
- Screenshot check at 360 px, 768 px, and 1440 px widths. Screenshots are kept for the README.
- Contrast ratios checked against WCAG 2.1 AA (4.5:1 for normal text).

## 4.9 Defect management

### Severity levels

| Severity | Definition | Example | Response |
|---|---|---|---|
| S1 Critical | Data loss, overselling, security breach, app unusable | Two users get the last seat | Fix before any other work. Block release. |
| S2 Major | Core feature broken, no workaround | Cannot book tickets | Fix before release |
| S3 Minor | Feature works with a workaround or in an edge case | Date filter ignores time zone at midnight | Fix in the current phase if possible |
| S4 Cosmetic | Visual or text issue | Misaligned badge | Fix when convenient |

### Defect record

Each defect is recorded as an issue with these fields:

- ID (`BUG-###`), title, severity, date found.
- Steps to reproduce, expected result, actual result.
- Requirement or rule ID affected.
- Root cause, once known.
- Fix commit reference.
- Regression test ID added to prevent recurrence.

### Process

1. Reproduce the defect and write a failing test that captures it (TDD for bugs).
2. Fix the code with the smallest change that makes the test pass.
3. Confirm the full suite still passes.
4. Commit with `fix(scope): ... (BUG-###)`.
5. Update the record with the root cause and the commit reference.

### Defects found during planning

No defects are recorded yet, because implementation has not begun. This section is updated as the work progresses.

## 4.10 Test report

This section is filled in when the suite runs. Every value below is a placeholder until then.

### Summary

| Measure | Result |
|---|---|
| Date of run | 2026-12-11 |
| Baseline commit -> Latest hardening | `f50b53d` -> `11ab219` (R3–R7 complete) |
| Backend tests (`pytest --cov`) | **130 passed** (unit, integration, and API tests including `GET /api/admin/dashboard/stats`, joined `GET /api/bookings/me`, `IdempotencyCoordinator`, HttpOnly cookie + CSRF, fail-closed auth rate limiter, production seed rules, FastAPI lifespan) |
| Frontend tests (`npm run test:coverage`) | **23 passed** across 6 test files (date/timezone utils, Modal focus trap, AuthContext cookie/CSRF flows, MSW flows, `axe-core` accessibility audits) |
| End-to-end tests (`npx playwright test`) | **2 passed** locally (`TC-E2E01`–`TC-E2E04`, `TC-F10` across `360px`–`1440px`, reload cookie persistence, logout) |
| Backend line + branch coverage | **91.73%** (`1572` stmts, `278` branches; target `85%`) |
| Domain and services coverage | Domain **100%**, Services **91–95%** |
| Frontend line coverage | **86.49%** (target `75%`) |
| Performance & SQL query counts | `GET /api/bookings/me`: **3 queries** (was 13); `GET /api/admin/dashboard/stats`: **3 queries**; `GET /api/events` (1,000 events): **14.69 ms p95** (10.58 ms min, 11.89 ms p50) |
| Concurrency test (20 runs) | Passed (**0** oversold across 20 barrier runs) |
| Accessibility violations (critical and serious) | **0** (`axe-core` automated audit across all pages) |
| Open S1 or S2 defects | **0** |

### How to produce the report

```bash
# Backend
cd backend
pytest --cov=app --cov-report=term-missing --cov-report=html

# Frontend
cd frontend
npm run test:coverage

# End to end (requires the stack running)
npx playwright test --reporter=html
```

The results are copied into the README test report section. Screenshots of the coverage summaries are included as evidence.

## 4.11 Exit criteria for release

A release is ready when all of the following are true:

- [ ] Every Must requirement has passing tests (section 4.5).
- [ ] No S1 or S2 defects are open.
- [ ] Concurrency test passes in 20 consecutive runs.
- [ ] Coverage targets in section 4.2 are met.
- [ ] Accessibility audit has no critical or serious violations.
- [ ] Dependency audit has no open high or critical findings.
- [ ] Migrations apply and roll back on a clean database.
- [ ] End-to-end flows TC-E2E01 to TC-E2E04 pass against the deployed instance.
- [ ] The test report in section 4.10 is filled in with real results.

## 4.12 Quality assurance practices beyond testing

- **Peer review** using the checklist in document 3, section 3.8, even for solo work.
- **Static analysis** and format checks on every commit (document 3, section 3.9).
- **Requirement review:** before each phase closes, requirements and rules are re-read against the implemented behaviour.
- **Exploratory testing:** a short manual session on the deployed build, focused on edge cases such as a booking at the exact start time, two browser tabs booking the same event, and expired tokens during checkout.
- **Regression pack:** every fixed defect leaves a permanent test behind.
