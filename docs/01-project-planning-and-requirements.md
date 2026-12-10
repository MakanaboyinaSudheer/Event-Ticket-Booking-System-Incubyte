# 1. Project Planning and Requirements

## 1.1 Purpose

The Event Ticket Booking System lets people discover upcoming events, book tickets, and manage their bookings. Administrators publish and manage the events. The system is delivered as a full-stack web application (REST API plus single-page frontend) as a TDD kata submission for Incubyte.

## 1.2 Scope

### In scope (release 1.0)

- User registration and login with token-based authentication.
- Event management by administrators: create, read, update, delete.
- Seat management by administrators: add seats to an event.
- Public and authenticated event listing, with search and filters.
- Ticket booking with validation of quantity, availability, and event start time.
- Booking history for each user and cancellation rules.
- Responsive web interface for users and administrators.
- Automated tests, CI pipeline, and a deployed live instance.

### Out of scope (release 1.0)

- Online payment processing. Bookings are free of charge and the total price is recorded for reporting only.
- Email or SMS notifications.
- Seat selection on a seat map.
- Waitlists, refunds, transfers between users, and promo codes.
- Native mobile applications.
- Multi-tenant venues or multiple currencies.

These items may be considered for later releases. See document 5, section 5.9.

## 1.3 Stakeholders and roles

| Role | Description | Key goals |
|---|---|---|
| Guest | Unauthenticated visitor | Browse events and register or log in |
| User | Registered customer | Search events, book tickets, view and cancel own bookings |
| Administrator | Operator of the events | Create, update, delete events; add seats |
| Assessor | Incubyte reviewer | Verify correctness, code quality, TDD history, documentation, and the live demo |
| Developer and maintainer | Author of the system | Maintain code, tests, deployment, and documentation |

## 1.4 Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | A guest can register with name, email, and password. | Must |
| FR-02 | A registered user can log in with email and password and receive a token. | Must |
| FR-03 | Protected endpoints reject requests without a valid token. | Must |
| FR-04 | An administrator can create an event with code, name, venue, category, date and time, price, and seats. | Must |
| FR-05 | Anyone can list upcoming events (events whose start time is in the future). | Must |
| FR-06 | Users can search events by name, venue, category, date range, and price range. | Must |
| FR-07 | An administrator can update an event's details. | Must |
| FR-08 | An administrator can delete an event. | Must |
| FR-09 | A user can book a number of tickets for an event. Seats available decrease by that number. | Must |
| FR-10 | An administrator can add seats to an event. | Must |
| FR-11 | A user can view their own bookings. | Must |
| FR-12 | A user can cancel their own booking before the event starts. Seats are returned. | Must |
| FR-13 | The frontend shows a Book button that is disabled when the event is sold out or has started. | Must |
| FR-14 | The frontend shows a Cancel button only on bookings that can still be cancelled. | Must |
| FR-15 | The frontend provides admin screens for event create, update, delete, and add seats. | Must |
| FR-16 | Booking and cancellation are stored with user, event, count, total price, timestamp, and status. | Must |

## 1.5 Business rules

| ID | Rule |
|---|---|
| BR-01 | Event codes are unique. Creating or updating an event with an existing code is rejected with a clear error. |
| BR-02 | Ticket count is a whole number, at least 1, and not greater than seats available. Invalid requests are rejected and seats do not change. |
| BR-03 | An event whose start time has passed cannot be booked. |
| BR-04 | A booking stores the unit price at the time of booking. Total price equals unit price multiplied by ticket count. |
| BR-05 | Only the user who made a booking can cancel it. |
| BR-06 | Cancellation is allowed only before the event starts. |
| BR-07 | Cancelling a booking marks it `cancelled` and returns its tickets to seats available. |
| BR-08 | A booking cannot be cancelled twice. |
| BR-09 | Booking status is either `confirmed` or `cancelled`. |
| BR-10 | Seats available can never be negative and can never exceed total seats. *(Added to the brief: see section 1.9.)* |
| BR-11 | An event with confirmed bookings cannot be deleted. The request is rejected with a clear error. *(Design decision: see section 1.9.)* |
| BR-12 | Updating total seats cannot reduce them below the number of tickets already booked. *(Design decision.)* |

## 1.6 Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-01 | Correctness | No booking may oversell an event, including under concurrent requests. |
| NFR-02 | Security | Passwords are stored only as bcrypt hashes. Tokens are signed and expire. Admin endpoints check the role. |
| NFR-03 | Security | Auth endpoints are rate-limited. Security headers are set on every response. |
| NFR-04 | Usability | The interface is responsive from 360 px wide to desktop, and keyboard accessible. |
| NFR-05 | Maintainability | Business rules are isolated from framework code and covered by unit tests. |
| NFR-06 | Testability | Time is injected, so date-based rules can be tested without waiting. |
| NFR-07 | Observability | Every request is logged with a request ID. Errors are logged with context. |
| NFR-08 | Reliability | Application startup fails fast with a clear message if configuration is missing. |
| NFR-09 | Performance | Event listing returns the first page in under 300 ms with 1,000 events on the test database. *(Target, verified in document 4.)* |
| NFR-10 | Portability | The system runs locally with one Docker Compose command for dependencies and one command per service. |
| NFR-11 | Documentation | Every public API endpoint is documented and reachable at `/api/docs`. |
| NFR-12 | Traceability | Each commit that changes behaviour references the requirement or rule it addresses. |

## 1.7 User stories and acceptance criteria

**US-01: Book tickets.** As a user, I want to book tickets for an upcoming event so that I can attend.

- Given an upcoming event with 10 seats, when I book 2 tickets, then 2 bookings are stored as `confirmed`, seats become 8, and the total is `unit_price × 2`.
- Given an event with 1 seat left, when I request 2 tickets, then the request is rejected with a clear message and seats stay at 1.
- Given an event that started yesterday, when I try to book, then the request is rejected and the Book button is disabled.

**US-02: Cancel a booking.** As a user, I want to cancel my booking before the event starts so that the seats are released.

- Given my confirmed booking for a future event, when I cancel, then the status is `cancelled` and seats increase by the ticket count.
- Given another user's booking, when I try to cancel it, then the request is rejected (403).
- Given a booking already cancelled, when I cancel again, then the request is rejected (409).
- Given a booking for an event that has started, when I try to cancel, then the request is rejected.

**US-03: Manage events.** As an administrator, I want to create, update, and delete events so that the catalogue stays accurate.

- Given an existing event code, when I create another event with it, then the request is rejected (409).
- Given an event with confirmed bookings, when I try to delete it, then the request is rejected (409) and the event remains.

**US-04: Find events.** As a user, I want to search and filter events so that I can find something I like.

- Filtering by category, date range, and price range returns only events that match all supplied filters.
- An invalid date range (end before start) returns a validation error.

## 1.8 Assumptions and constraints

**Assumptions**

- Users have a modern browser with JavaScript enabled.
- One currency is used. Prices are in the same currency across all events.
- Event times are stored in UTC and displayed in the viewer's local time.
- An assessor can access the deployed application and repository without special setup beyond the README.

**Constraints**

- The brief requires a database that is not in memory.
- The brief requires token-based authentication.
- The repository must be new. Code reused from earlier katas is not allowed.
- The commit history must show Red-Green-Refactor cycles.
- The AI usage policy requires co-author trailers and a `prompts/` folder.

## 1.9 Gaps identified in the brief and how they are handled

| Gap | Handling | Reason |
|---|---|---|
| The brief gives seats available but not total seats | Add `total_seats` alongside `seats_available` (BR-10, BR-12) | Needed to prevent seats exceeding capacity and to validate updates |
| The brief does not say what happens when an event with bookings is deleted | Reject deletion while confirmed bookings exist (BR-11) | Protects customers from silent loss of bookings |
| The brief does not define the admin role | `role` column with values `user` and `admin`. One admin is seeded. | Simplest model that satisfies admin-only endpoints |
| Booking time zone is not specified | UTC storage, local display | Avoids ambiguity across regions |

## 1.10 Risks

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | Overselling under concurrent bookings | Medium | High | Atomic conditional update inside a transaction, with a concurrency test (TC-B09) |
| R-02 | Free hosting tiers sleep or expire during review | High | Medium | Note the cold start in the README, keep the seed script ready to rerun, keep a local demo fallback |
| R-03 | Scope creep from optional features | High | Medium | Core requirements first. Extras only after all Must items pass |
| R-04 | Secrets committed to the repository | Low | High | `.env` ignored by Git, `.env.example` committed, secret scanning in CI |
| R-05 | Time-dependent tests are flaky | Medium | Medium | Injected clock (NFR-06) |
| R-06 | Chat history not saved | Medium | High | Save each AI session to `prompts/` as it happens |
| R-07 | Documentation drifts from code | Medium | Medium | Change control rule in `docs/README.md` |

## 1.11 Delivery plan

Phases are sequenced by dependency, not by calendar dates.

| Phase | Goal | Exit criteria |
|---|---|---|
| P0 Setup | Repository, tooling, Docker Compose, CI skeleton, docs | Empty test suite runs in CI |
| P1 Domain | Business rules as pure functions (BR-01 to BR-12) | Unit tests pass, Red-Green history visible |
| P2 Persistence | Schema, migrations, repositories | Migrations apply cleanly to an empty database |
| P3 Auth | Register, login, token checks, roles | Auth test cases pass |
| P4 Events API | Create, list, search, update, delete | Event test cases pass |
| P5 Bookings API | Book, add seats, my bookings, cancel, concurrency | Booking test cases pass, including concurrency |
| P6 Frontend | Screens for guest, user, and admin | Component and flow tests pass |
| P7 Quality | Coverage threshold, accessibility checks, security headers | Coverage target met (document 4) |
| P8 Release | Deployment, seed data, README, screenshots, test report | Acceptance checklist in document 5 complete |

## 1.12 Glossary

| Term | Meaning |
|---|---|
| Booking | A user's reservation of one or more tickets for one event |
| Seats available | Tickets that can still be booked |
| Total seats | Capacity of the event |
| Upcoming event | An event whose start time is later than the current time |
| Sold out | Seats available equals zero |
| Confirmed | Booking status for an active booking |
| Cancelled | Booking status after the user or system cancels it |
| Idempotency key | A client-supplied key that makes a repeated booking request return the original result instead of booking twice |
