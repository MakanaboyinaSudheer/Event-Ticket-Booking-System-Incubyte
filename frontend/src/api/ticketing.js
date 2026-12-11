import { apiRequest } from "./client.js";

export async function createReservation({
  eventId,
  ticketTypeId = null,
  quantity,
  ttlSeconds = 600,
}) {
  return apiRequest("/api/reservations", {
    method: "POST",
    body: {
      event_id: eventId,
      ticket_type_id: ticketTypeId,
      quantity,
      ttl_seconds: ttlSeconds,
    },
  });
}

export async function releaseReservation(holdPublicId) {
  return apiRequest(`/api/reservations/${holdPublicId}/release`, { method: "POST" });
}

export async function createTestPaymentOrder(holdPublicId) {
  return apiRequest("/api/payments/test/order", {
    method: "POST",
    body: { hold_public_id: holdPublicId },
  });
}

export async function confirmTestPayment(holdPublicId, providerPaymentId) {
  return apiRequest("/api/payments/test/confirm", {
    method: "POST",
    body: {
      hold_public_id: holdPublicId,
      provider_payment_id: providerPaymentId,
    },
  });
}

export async function listBookingTickets(bookingId) {
  return apiRequest(`/api/bookings/${bookingId}/tickets`);
}

export async function checkInTicket(ticketPublicId, eventId) {
  return apiRequest("/api/check-in", {
    method: "POST",
    body: {
      ticket_public_id: ticketPublicId,
      event_id: eventId,
    },
  });
}

export async function createRazorpayOrder(holdPublicId) {
  return apiRequest("/api/payments/razorpay/order", {
    method: "POST",
    body: { hold_public_id: holdPublicId },
  });
}

export async function verifyRazorpayPayment(payload) {
  return apiRequest("/api/payments/razorpay/verify", {
    method: "POST",
    body: payload,
  });
}
