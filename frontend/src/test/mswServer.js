import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

export function createTestFixtures() {
  const futureA = new Date(Date.now() + 3 * 86_400_000).toISOString();
  const futureB = new Date(Date.now() + 7 * 86_400_000).toISOString();
  const past = new Date(Date.now() - 86_400_000).toISOString();

  return {
    events: [
      {
        id: 1,
        event_code: "CON-001",
        name: "Indie Echoes Live",
        venue: "Skyline Arena",
        category: "concert",
        starts_at: futureA,
        price_cents: 4500,
        total_seats: 100,
        seats_available: 3,
        created_at: futureA,
        updated_at: futureA,
      },
      {
        id: 2,
        event_code: "TECH-002",
        name: "Cloud Conf",
        venue: "Expo Center",
        category: "conference",
        starts_at: futureB,
        price_cents: 12000,
        total_seats: 50,
        seats_available: 0,
        created_at: futureB,
        updated_at: futureB,
      },
      {
        id: 3,
        event_code: "PAST-003",
        name: "Yesterday Derby",
        venue: "Old Stadium",
        category: "sports",
        starts_at: past,
        price_cents: 2500,
        total_seats: 40,
        seats_available: 10,
        created_at: past,
        updated_at: past,
      },
    ],
    bookings: [
      {
        id: 101,
        user_id: 10,
        event_id: 1,
        tickets: 2,
        unit_price_cents: 4500,
        total_cents: 9000,
        status: "confirmed",
        booked_at: new Date().toISOString(),
        cancelled_at: null,
        event: {
          id: 1,
          event_code: "CON-001",
          name: "Indie Echoes Live",
          venue: "Skyline Arena",
          category: "concert",
          starts_at: futureA,
        },
      },
      {
        id: 102,
        user_id: 10,
        event_id: 2,
        tickets: 1,
        unit_price_cents: 12000,
        total_cents: 12000,
        status: "cancelled",
        booked_at: new Date().toISOString(),
        cancelled_at: new Date().toISOString(),
        event: {
          id: 2,
          event_code: "TECH-002",
          name: "Cloud Conf",
          venue: "Expo Center",
          category: "conference",
          starts_at: futureB,
        },
      },
      {
        id: 103,
        user_id: 10,
        event_id: 3,
        tickets: 1,
        unit_price_cents: 2500,
        total_cents: 2500,
        status: "confirmed",
        booked_at: new Date().toISOString(),
        cancelled_at: null,
        event: {
          id: 3,
          event_code: "PAST-003",
          name: "Yesterday Derby",
          venue: "Old Stadium",
          category: "sports",
          starts_at: past,
        },
      },
    ],
  };
}

export function buildMswHandlers(state) {
  return [
    http.post("/api/auth/login", async ({ request }) => {
      const body = await request.json();
      if (body.password === "wrong") {
        return HttpResponse.json(
          {
            error: { code: "INVALID_CREDENTIALS", message: "Invalid email or password." },
          },
          { status: 401 },
        );
      }
      const isAdmin = body.email === "admin@test.local";
      const user = {
        id: isAdmin ? 1 : 10,
        name: isAdmin ? "Admin User" : "Regular User",
        email: body.email,
        role: isAdmin ? "admin" : "user",
        created_at: new Date().toISOString(),
      };
      state.currentUser = user;
      return HttpResponse.json({
        access_token: isAdmin ? "admin-jwt" : "user-jwt",
        token_type: "bearer",
        user,
      });
    }),
    http.get("/api/auth/me", () => {
      if (!state.currentUser) {
        return HttpResponse.json(
          { error: { code: "UNAUTHENTICATED", message: "Authentication required." } },
          { status: 401 },
        );
      }
      return HttpResponse.json(state.currentUser);
    }),
    http.post("/api/auth/logout", () => {
      state.currentUser = null;
      return HttpResponse.json({ status: "ok" });
    }),
    http.post("/api/auth/register", async ({ request }) => {
      const body = await request.json();
      return HttpResponse.json(
        {
          id: 11,
          name: body.name,
          email: body.email,
          role: "user",
          created_at: new Date().toISOString(),
        },
        { status: 201 },
      );
    }),
    http.get("/api/admin/dashboard/stats", () => {
      const totalCapacity = state.events.reduce((acc, ev) => acc + ev.total_seats, 0);
      const totalAvailable = state.events.reduce(
        (acc, ev) => acc + ev.seats_available,
        0,
      );
      const totalBooked = state.bookings
        .filter((b) => b.status === "confirmed")
        .reduce((acc, b) => acc + b.tickets, 0);
      return HttpResponse.json({
        total_events: state.events.length,
        total_capacity: totalCapacity,
        total_booked: totalBooked,
        total_available: totalAvailable,
      });
    }),
    http.get("/api/events", () => {
      return HttpResponse.json({
        items: state.events,
        page: 1,
        limit: 12,
        total: state.events.length,
      });
    }),
    http.get("/api/events/search", ({ request }) => {
      const url = new URL(request.url);
      const name = url.searchParams.get("name")?.toLowerCase() ?? "";
      const category = url.searchParams.get("category") ?? "";
      const filtered = state.events.filter((ev) => {
        if (name && !ev.name.toLowerCase().includes(name)) return false;
        if (category && ev.category !== category) return false;
        return true;
      });
      return HttpResponse.json({
        items: filtered,
        page: 1,
        limit: 12,
        total: filtered.length,
      });
    }),
    http.get("/api/events/:id", ({ params }) => {
      const ev = state.events.find((e) => e.id === Number(params.id));
      if (!ev) {
        return HttpResponse.json(
          { error: { code: "NOT_FOUND", message: "Not found" } },
          { status: 404 },
        );
      }
      return HttpResponse.json(ev);
    }),
    http.get("/api/events/:id/ticket-types", () => HttpResponse.json([])),
    http.post("/api/events", async ({ request }) => {
      const body = await request.json();
      const created = {
        id: state.events.length + 10,
        ...body,
        seats_available: body.total_seats,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      state.events.push(created);
      return HttpResponse.json(created, { status: 201 });
    }),
    http.delete("/api/events/:id", ({ params }) => {
      state.events = state.events.filter((e) => e.id !== Number(params.id));
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("/api/events/:id/add-seats", async ({ params, request }) => {
      const body = await request.json();
      const ev = state.events.find((e) => e.id === Number(params.id));
      if (!ev) return HttpResponse.json({}, { status: 404 });
      ev.total_seats += body.seats;
      ev.seats_available += body.seats;
      return HttpResponse.json(ev);
    }),
    http.post("/api/events/:id/book", async ({ params, request }) => {
      const body = await request.json();
      const ev = state.events.find((e) => e.id === Number(params.id));
      if (!ev || ev.seats_available < body.tickets) {
        return HttpResponse.json(
          { error: { code: "SEATS_INSUFFICIENT", message: "Not enough seats." } },
          { status: 409 },
        );
      }
      ev.seats_available -= body.tickets;
      const booking = {
        id: Date.now(),
        user_id: 10,
        event_id: ev.id,
        tickets: body.tickets,
        unit_price_cents: ev.price_cents,
        total_cents: ev.price_cents * body.tickets,
        status: "confirmed",
        booked_at: new Date().toISOString(),
        cancelled_at: null,
        event: {
          id: ev.id,
          event_code: ev.event_code,
          name: ev.name,
          venue: ev.venue,
          category: ev.category,
          starts_at: ev.starts_at,
        },
      };
      state.bookings.unshift(booking);
      return HttpResponse.json(booking, { status: 201 });
    }),
    http.post("/api/reservations", async ({ request }) => {
      const body = await request.json();
      const ev = state.events.find((item) => item.id === body.event_id);
      if (!ev || ev.seats_available < body.quantity) {
        return HttpResponse.json(
          { error: { code: "SEATS_INSUFFICIENT", message: "Not enough seats." } },
          { status: 409 },
        );
      }
      ev.seats_available -= body.quantity;
      return HttpResponse.json({
        public_id: "HLD-TEST-1",
        event_id: ev.id,
        ticket_type_id: null,
        quantity: body.quantity,
        status: "held",
        expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
      });
    }),
    http.post("/api/reservations/:id/release", () => {
      return HttpResponse.json({
        public_id: "HLD-TEST-1",
        event_id: 1,
        ticket_type_id: null,
        quantity: 1,
        status: "released",
        expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
      });
    }),
    http.post("/api/payments/test/order", () => {
      return HttpResponse.json({
        payment_id: 1,
        provider: "mock_test",
        provider_order_id: "test_order_1",
        amount_cents: 13500,
        currency: "USD",
        status: "created",
      });
    }),
    http.post("/api/payments/test/confirm", () => {
      return HttpResponse.json({
        booking_id: 201,
        booking_reference: "BK-TEST-1",
        tickets: [
          {
            public_id: "TKT-TEST-1",
            event_id: 1,
            ticket_type_name: "General Admission",
            status: "valid",
          },
          {
            public_id: "TKT-TEST-2",
            event_id: 1,
            ticket_type_name: "General Admission",
            status: "valid",
          },
          {
            public_id: "TKT-TEST-3",
            event_id: 1,
            ticket_type_name: "General Admission",
            status: "valid",
          },
        ].slice(0, 3),
      });
    }),
    http.get("/api/bookings/me", () => {
      return HttpResponse.json({
        items: state.bookings,
        page: 1,
        limit: 20,
        total: state.bookings.length,
      });
    }),
    http.post("/api/bookings/:id/cancel", ({ params }) => {
      const booking = state.bookings.find((b) => b.id === Number(params.id));
      if (!booking) return HttpResponse.json({}, { status: 404 });
      booking.status = "cancelled";
      booking.cancelled_at = new Date().toISOString();
      return HttpResponse.json(booking);
    }),
    http.get("/api/bookings/:id/tickets", ({ params }) => {
      return HttpResponse.json([
        {
          public_id: "TKT-TEST-1",
          booking_id: Number(params.id),
          event_id: 1,
          ticket_type_name: "General Admission",
          status: "valid",
          issued_at: new Date().toISOString(),
          checked_in_at: null,
        },
      ]);
    }),
    http.post("/api/check-in", () => {
      return HttpResponse.json({
        outcome: "VALID_TICKET",
        ticket: {
          public_id: "TKT-TEST-1",
          event_id: 1,
          status: "valid",
        },
      });
    }),
  ];
}

export const server = setupServer();
