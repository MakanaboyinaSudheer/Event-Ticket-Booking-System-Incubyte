# Event Ticket Booking System: Project Documentation

| Field | Value |
|---|---|
| Project | Event Ticket Booking System (Incubyte TDD Kata) |
| Document set version | 1.0 |
| Date | 2026-12-11 |
| Status | Phases P0–P8 implemented and locally verified (ready for live deployment). |
| Owner | Project developer (candidate) |

## Reading order

The documents follow the software lifecycle. Read them in this order:

| # | Document | Area | Purpose |
|---|---|---|---|
| 1 | [01-project-planning-and-requirements.md](01-project-planning-and-requirements.md) | Project planning and requirements | What we are building, for whom, and the rules it must follow |
| 2 | [02-system-architecture-and-design.md](02-system-architecture-and-design.md) | System architecture and technical design | How the system is structured: components, data model, API, security |
| 3 | [03-development-and-implementation.md](03-development-and-implementation.md) | Development and implementation | How the code is written, organised, versioned, and reviewed |
| 4 | [04-testing-and-quality-assurance.md](04-testing-and-quality-assurance.md) | Software testing and quality assurance | How correctness is proven: test levels, test cases, defect handling |
| 5 | [05-deployment-maintenance-and-handover.md](05-deployment-maintenance-and-handover.md) | Deployment, maintenance, and handover | How the system is released, run, supported, and passed on |
| — | [CODE_WALKTHROUGH.md](CODE_WALKTHROUGH.md) | Developer walkthrough | End-to-end guide covering architecture, folders, auth/CSRF, booking concurrency, DB/Redis, and local setup/testing |
| — | [IMPORTANT_CODE_EXPLANATIONS.md](IMPORTANT_CODE_EXPLANATIONS.md) | Core logic & interview reference | Input/output/step-by-step explanations of critical functions and invariants |

## Related files outside this folder

- `README.md` (repository root): the entry point for reviewers. Setup steps, live demo link, screenshots, test report, and the **My AI Usage** section required by the brief.
- `prompts/`: AI chat history, saved exactly as exported.
- `render.yaml`: deployment definition (planned, see document 5).

## Decisions still open

These are listed here so every document refers to the same open items.

| ID | Decision | Current default | Affects |
|---|---|---|---|
| OD-01 | Where the MySQL database is hosted | Option A: app on Render, MySQL on OCI Always Free. Alternatives in document 5. | Documents 2, 5 |
| OD-02 | Whether Redis runs in production | Local only in Docker Compose. Production use is optional (rate limiting and idempotency keys). | Documents 2, 5 |
| OD-03 | Whether to build optional extras (waitlist, PDF ticket, seat map) | Not in scope for the first release. Added only after the core passes all tests. | Document 1 |

## Document conventions

- Requirement IDs: `FR-` functional, `NFR-` non-functional, `BR-` business rule.
- Test IDs: `TC-` test case, mapped back to requirement IDs in document 4.
- Decision IDs: `ADR-` architecture decisions, recorded in document 2.
- Open decisions use `OD-` and are tracked in the table above.
- Dates use ISO format (YYYY-MM-DD). Times are stored in UTC.

## Change control

Update the affected document in the same commit as the code change it describes. Increase the document set version when a requirement, API contract, or data model changes.

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-10 | Initial planning baseline for all five areas |
| 1.1 | 2026-12-11 | Security hardening (HttpOnly cookies + CSRF, fail-closed auth rate limit, safe prod seeding), N+1 join & admin stats aggregation, Docker healthcheck & CI build verification |
