# Verified Implementation Checklist

## Backend

- Verified: FastAPI route registration, auth dependencies, HttpOnly cookies, CSRF, and admin guards.
- Verified: MySQL migrations 0001, 0002 and 0003.
- Verified: Existing direct booking, atomic seat deduction, idempotency and cancellation.
- Verified: Reservation hold, test payment, individual ticket and check-in service paths.
- Incomplete: Real Razorpay order/webhook/refund adapter.
- Incomplete: Notification provider implementation and retry worker.
- Incomplete: Attendee export and full admin booking/payment lists.
- Incomplete: Refund provider reconciliation.

## Frontend

- Verified: Event list/detail, search, pagination and existing direct booking modal.
- Verified: My bookings, My tickets and manual admin scanner routes.
- Incomplete: Ticket type selection.
- Incomplete: Reservation countdown and checkout state.
- Incomplete: Ticket QR image rendering and print/download.
- Incomplete: Camera scanning permission flow.
- Incomplete: Browser-refresh recovery for pending holds.

## Data Integrity

- Verified: MySQL remains authoritative for event inventory.
- Verified: Hold expiration and release restore event/ticket-type capacity.
- Verified: Concurrent direct booking protection.
- Partially verified: Hold concurrency under simultaneous ticket-type requests.
- Incomplete: Payment callback recovery against provider records.

## External

- Blocked: Razorpay sandbox credentials and webhook secret.
- Blocked: Real notification provider credentials.
- Blocked: Live Render environment.
- Blocked: Exact-commit public CI.
