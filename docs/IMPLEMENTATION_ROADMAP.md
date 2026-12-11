# Implementation Roadmap

## Execution Order

1. **Event lifecycle and ticket types**
   - Preserve existing events and bookings.
   - Add backward-compatible event status defaults.
   - Add ticket-type inventory and pricing snapshots.

2. **Temporary reservations**
   - Add database-authoritative holds.
   - Implement expiry and atomic inventory accounting.
   - Prove concurrent requests cannot oversell.

3. **Payment boundary**
   - Add provider-independent payment models and service.
   - Add mocked/provider-independent tests.
   - Add Razorpay test-mode scaffold; do not enable it without credentials.

4. **Booking confirmation and QR tickets**
   - Add booking references and item records.
   - Confirm a booking once after verified payment or free reservation.
   - Generate one issued ticket per purchased quantity.

5. **Check-in and staff access**
   - Add staff event authorization.
   - Add atomic ticket check-in.

6. **Cancellation, refunds and notifications**
   - Preserve all-or-nothing policy unless ticket items can safely support partial cancellation.
   - Track refund provider state.
   - Use an outbox for notification delivery.

7. **Admin and frontend integration**
   - Add real admin operational endpoints.
   - Connect existing React conventions to reservation, payment, ticket and check-in workflows.

8. **Security, testing and migration verification**
   - Add ownership and authorization tests.
   - Run all regressions.
   - Verify migrations against existing records.

9. **Documentation and final readiness**
   - Update architecture, API, payment, QR, refund and setup documentation.
   - Run CI and Docker checks.
   - Report external credential blockers honestly.

## External Verification Blockers

The implementation can proceed without these credentials:

- Razorpay test/sandbox credentials
- Razorpay webhook signing secret
- Production SMTP credentials
- Live Render database and Redis credentials

These blockers must remain explicitly documented until credentials are supplied and real sandbox verification is performed.
