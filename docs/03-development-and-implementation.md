# 3. Development and Implementation

## 3.1 Purpose

This document describes how the system is built: the development environment, the workflow, coding standards, version control rules, code review, and the AI usage policy. Implementation is done against the requirements in document 1 and the design in document 2.

## 3.2 Development environment

### Required tools

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.12 | Backend runtime |
| Node.js | 20 LTS | Frontend build and tests |
| Docker Desktop | Latest stable | MySQL and Redis for local development |
| Git | 2.40 or later | Version control |
| GitHub CLI (`gh`) | Latest | Repository and pull request management (optional) |

### Environment setup (planned commands)

```bash
# 1. Clone and enter the repository
git clone <repository-url>
cd event-ticket-booking-system

# 2. Create local configuration from the template
cp .env.example .env         # then set JWT_SECRET and passwords

# 3. Start MySQL and Redis
docker compose up -d db redis

# 4. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
python -m app.seed           # creates the admin account and sample events
uvicorn app.main:app --reload

# 5. Frontend, in a second terminal
cd frontend
npm ci
npm run dev
```

The commands above are the target setup. Each one is verified when the scaffolding is created in phase P0 (document 1, section 1.11).

### Environment variables

Variables are listed in document 2, section 2.8. `.env.example` is committed with placeholder values and no secrets. `.env` is listed in `.gitignore`.

## 3.3 Repository conventions

- **Default branch:** `main`. It always builds and passes all tests.
- **Working branches:** `feat/<short-name>`, `fix/<short-name>`, `docs/<short-name>`, `chore/<short-name>`.
- **Merging:** each feature branch is merged into `main` through a pull request, even when the author is also the reviewer. The pull request description lists the requirement IDs it covers.
- **History:** a linear history on `main` is preferred. Use squash merge only when a branch contains fixup commits. Otherwise use a normal merge so the Red-Green history is visible.

## 3.4 Commit conventions

Commits follow Conventional Commits, and the message narrates the change in plain English.

```
<type>(<scope>): <short summary in the imperative, under 72 characters>

<body: what changed and why, wrapped at 72 characters.
Reference requirement or rule IDs, e.g. BR-02, FR-09.>

<AI co-author trailer, when AI was used>
```

Types: `test`, `feat`, `fix`, `refactor`, `docs`, `chore`, `ci`, `build`.

### TDD commit pattern

Each behaviour is built in three commits, so the history shows the cycle:

1. `test(bookings): reject booking when tickets exceed seats available (BR-02)`. The test is written first and fails.
2. `feat(bookings): enforce seat availability on booking (BR-02)`. The minimal code makes it pass.
3. `refactor(bookings): extract seat check into domain rule`. The code is cleaned up while the tests stay green.

A commit that adds a failing test must say so in its message, for example `test(...): add failing test for ...`. Commits must not break the build on `main` after merge. The CI run for the merge commit must be green.

### Example history

```
test(domain): add failing tests for ticket count validation (BR-02)
feat(domain): validate ticket count is whole number at least one (BR-02)
test(domain): add failing test for booking after event start (BR-03)
feat(domain): reject bookings for events that have started (BR-03)
refactor(domain): move time comparison behind injected clock (ADR-009)
test(api): add failing test for concurrent bookings of last seat (NFR-01)
feat(bookings): atomic conditional seat update in transaction (ADR-004)
docs(readme): add My AI Usage section and test report
```

## 3.5 Coding standards

### General

- Functions do one thing. A function longer than about 40 lines is a prompt to split it.
- Names describe intent: `seats_available`, `can_cancel`, not `s`, `flag`, or `check2`.
- No magic numbers. Constants live in the domain layer with names (`MAX_TICKETS_PER_BOOKING`, `IDEMPOTENCY_TTL_SECONDS`).
- Comments explain why, not what. Rule functions carry a docstring that cites the business rule ID.
- No dead code, commented-out code, or unused imports.
- Errors are typed. The domain raises its own exception classes, and the HTTP layer maps them to the error codes in document 2.

### Python (backend)

- Formatter and linter: Ruff (`ruff format` and `ruff check`, with import sorting and pyflakes rules enabled). Ruff's formatter replaces Black, which is blocked by the local Windows Application Control policy.
- Type hints on all public functions. Type checking with `mypy --strict` on the `domain` and `services` packages.
- Domain classes are plain dataclasses or frozen dataclasses. They do not inherit from ORM or framework classes.
- Dependencies are passed in, never imported as globals. Services receive repositories, clock, and settings as arguments.
- Database access happens only in repositories. Routers never build SQL.

### JavaScript (frontend)

- Formatter: Prettier. Linter: ESLint with React and accessibility plugins.
- Function components and hooks only.
- Server data is read through TanStack Query hooks in `src/api/`. Components do not call `fetch` directly.
- No inline styles. Styling comes from Tailwind classes or shared components.
- Every interactive element has an accessible name.

### Shared rules

- Money is an integer in cents on the wire and in the database. Formatting happens only at the display edge.
- Dates are UTC on the wire. Local formatting happens only in the UI.
- Error codes come from one list (document 2, section 2.5). Do not invent new codes inline.

## 3.6 Implementation sequence

The sequence follows the delivery phases in document 1, section 1.11. Each phase finishes with its tests green before the next phase begins.

| Phase | Work | Files primarily touched |
|---|---|---|
| P0 Setup | Repository, Docker Compose, lint and format configuration, CI skeleton, empty test runs | Root config, `docker-compose.yml`, `ci.yml` |
| P1 Domain | Money, clock, event and booking rules, error types | `domain/`, `tests/unit/` |
| P2 Persistence | ORM models, Alembic baseline migration, repositories, integration tests against MySQL | `models/`, `repositories/`, `migrations/`, `tests/integration/` |
| P3 Auth | Password hashing, token issuing and verification, register and login routes, role dependency | `security/`, `api/auth.py`, `tests/api/test_auth.py` |
| P4 Events | Create, list, search, get, update, delete, with uniqueness and deletion rules | `services/events.py`, `api/events.py`, tests |
| P5 Bookings | Book, add seats, my bookings, cancel, idempotency, concurrency test | `services/bookings.py`, `api/bookings.py`, tests |
| P6 Frontend | Shared components, auth pages, catalogue, booking and cancel flows, admin screens | `frontend/src/` |
| P7 Quality | Security headers, rate limits, accessibility pass, coverage threshold | `security/`, `main.py`, tests |
| P8 Release | Seed script, Dockerfile, Render blueprint, README, screenshots, test report | Root and `docs/` |

## 3.7 Data migrations

- Every schema change is an Alembic migration. Hand-editing the database is not allowed.
- Migrations are small and reversible. Each has a working `downgrade`, tested in CI.
- A migration that changes data (for example, back-filling `total_seats`) is separate from a schema-only migration.
- Migration filenames describe the change: `0002_add_total_seats_to_events.py`.

## 3.8 Code review checklist

Every pull request is checked against this list before merging.

**Correctness**

- [ ] The change matches the requirement or rule IDs in the description.
- [ ] Every new rule has a failing test first (visible in the commit history).
- [ ] Edge cases are covered: zero, negative, boundary values, duplicates, expired items.
- [ ] Time-based logic uses the injected clock.
- [ ] Money uses integer cents.

**Security**

- [ ] Every new endpoint declares its auth requirement and role.
- [ ] Ownership is checked for user-owned resources.
- [ ] No secrets, tokens, or personal data are logged or committed.
- [ ] Input is validated at the HTTP layer and again in the domain where a rule applies.

**Design**

- [ ] The domain layer has no framework imports.
- [ ] No business rule lives in a router or a React component.
- [ ] New dependencies are justified in the description.

**Quality**

- [ ] Lint, format, and type checks pass.
- [ ] Tests are meaningful: they assert outcomes, not just that code ran.
- [ ] The public API docs (`/api/docs`) reflect any changed endpoint.
- [ ] Documentation in `docs/` is updated when behaviour or design changes.

**Commit history**

- [ ] Commits follow the convention in section 3.4.
- [ ] Any AI-assisted commit carries the co-author trailer (section 3.10).

## 3.9 Static analysis and automated checks

| Check | Tool | When it runs | Blocks merge |
|---|---|---|---|
| Python lint | Ruff | Pre-commit, CI | Yes |
| Python format | Ruff formatter (check mode) | Pre-commit, CI | Yes |
| Python types | mypy | CI | Yes on `domain` and `services` |
| JS lint | ESLint | Pre-commit, CI | Yes |
| JS format | Prettier (check mode) | Pre-commit, CI | Yes |
| Secret scan | GitHub secret scanning or `gitleaks` | CI | Yes |
| Dependency audit | `pip-audit`, `npm audit --omit=dev` | CI, weekly | Fails on high or critical |
| Tests | pytest, Vitest | CI | Yes |
| Coverage | pytest-cov, Vitest coverage | CI | Yes, below threshold (document 4) |

## 3.10 AI usage policy

The brief requires transparency about AI use. The following rules apply to all work on this project.

1. **Disclosure in commits.** When an AI tool generated code, tests, or documentation in a commit, add the co-author trailer after two blank lines:

   ```
   Co-authored-by: AI Tool Name <AI@users.noreply.github.com>
   ```

   For this project, the trailer names the tool actually used for that commit.

2. **Chat history.** Every AI session used on the project is saved in `prompts/` exactly as the tool exports or saves it. Sessions are not summarised, edited, or converted. Credentials and personal information may be redacted, and local file paths may be redacted.

3. **Human verification.** AI output is read, understood, and tested before it is committed. The developer must be able to explain every line during the interview.

4. **No copied code.** Code from other repositories or developers is not used, including earlier Incubyte katas. AI suggestions are reviewed for licence and origin issues.

5. **Reflection.** The README's **My AI Usage** section records where AI helped, where it was wrong, and how errors were caught.

## 3.11 Definition of done

A task is done when all of the following are true:

- The behaviour is covered by tests that were written before the code, and the commit history shows it.
- All automated checks in section 3.9 pass locally and in CI.
- The change meets the acceptance criteria in document 1, section 1.7, where applicable.
- Public API changes are reflected in `/api/docs` and document 2.
- Documentation affected by the change is updated in the same pull request.
- The commit messages follow section 3.4 and AI co-authorship is recorded.
- The feature works in the local development environment with a fresh database.

## 3.12 Local troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `Missing required setting: JWT_SECRET` at startup | `.env` not created or not loaded | Copy `.env.example` to `.env` and fill it in |
| Migrations fail with access denied | Database user or password mismatch | Check `DATABASE_URL` against the Compose file |
| Tests pass locally, fail in CI | Timezone or locale difference | Use injected clock and UTC in tests |
| Frontend calls return 401 after reload | Token not restored from session storage | Check the auth context initialisation |
| Port already in use | Another process uses 8000 or 3306 | Stop the other process or change the port in `.env` and Compose |
| Redis connection refused | Redis container not running | `docker compose up -d redis` |
