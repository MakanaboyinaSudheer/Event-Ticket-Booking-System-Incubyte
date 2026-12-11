import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { buildMswHandlers, createTestFixtures, server } from "./mswServer.js";
import { renderApp } from "./renderWithProviders.jsx";

let state;

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterAll(() => server.close());

beforeEach(() => {
  state = createTestFixtures();
  server.use(...buildMswHandlers(state));
});

afterEach(() => {
  server.resetHandlers();
  sessionStorage.clear();
});

const USER_SESSION = {
  token: "user-jwt",
  user: { id: 10, name: "Regular User", email: "user@test.local", role: "user" },
};

const ADMIN_SESSION = {
  token: "admin-jwt",
  user: { id: 1, name: "Admin User", email: "admin@test.local", role: "admin" },
};

describe("Events catalogue and booking flows (TC-F01 to TC-F03, TC-F12)", () => {
  it("shows enabled Book button for available upcoming events and disabled for sold-out or started", async () => {
    renderApp({ session: USER_SESSION });

    const availableHeading = await screen.findByText("Indie Echoes Live");
    const availableCard = availableHeading.closest("article");
    expect(within(availableCard).getByRole("button", { name: /^book$/i })).toBeEnabled();

    const soldOutCard = screen.getByText("Cloud Conf").closest("article");
    expect(within(soldOutCard).getAllByText(/sold out/i).length).toBeGreaterThanOrEqual(
      1,
    );
    expect(within(soldOutCard).getByRole("button", { name: /sold out/i })).toBeDisabled();

    const startedCard = screen.getByText("Yesterday Derby").closest("article");
    expect(within(startedCard).getAllByText(/started/i).length).toBeGreaterThanOrEqual(1);
    expect(within(startedCard).getByRole("button", { name: /started/i })).toBeDisabled();
  });

  it("bounds the booking quantity picker between 1 and seats_available and completes booking", async () => {
    const user = userEvent.setup();
    renderApp({ session: USER_SESSION });

    const heading = await screen.findByText("Indie Echoes Live");
    const card = heading.closest("article");
    await user.click(within(card).getByRole("button", { name: /^book$/i }));

    const dialog = screen.getByRole("dialog", { name: /book tickets/i });
    const qtyInput = within(dialog).getByRole("spinbutton", { name: /^tickets$/i });
    const decBtn = within(dialog).getByRole("button", { name: /decrease tickets/i });
    const incBtn = within(dialog).getByRole("button", { name: /increase tickets/i });

    expect(qtyInput).toHaveValue(1);
    expect(decBtn).toBeDisabled();

    await user.click(incBtn);
    await user.click(incBtn);
    expect(qtyInput).toHaveValue(3);
    expect(incBtn).toBeDisabled();

    await user.click(within(dialog).getByRole("button", { name: /reserve tickets/i }));
    await within(dialog).findByText(/reservation held/i);
    await user.click(
      within(dialog).getByRole("button", { name: /confirm test payment/i }),
    );

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(state.events[0].seats_available).toBe(0);
  });
});

describe("My Bookings cancellation states (TC-F04, TC-F05)", () => {
  it("shows Cancel button only for confirmed future bookings and cancels after confirmation", async () => {
    const user = userEvent.setup();
    renderApp({ initialEntries: ["/bookings"], session: USER_SESSION });

    await screen.findByText("Indie Echoes Live");

    const cancelButtons = screen.getAllByRole("button", { name: /^cancel booking$/i });
    expect(cancelButtons).toHaveLength(1);

    await user.click(cancelButtons[0]);
    const dialog = screen.getByRole("dialog", { name: /cancel booking/i });
    await user.click(
      within(dialog).getByRole("button", { name: /confirm cancellation/i }),
    );

    await waitFor(() => {
      expect(
        screen.queryByRole("button", { name: /^cancel booking$/i }),
      ).not.toBeInTheDocument();
    });
    expect(state.bookings[0].status).toBe("cancelled");
  });
});

describe("Login error handling (TC-F11)", () => {
  it("displays an error alert and clears password on failed login", async () => {
    const user = userEvent.setup();
    renderApp({ initialEntries: ["/login"] });

    const emailInput = screen.getByLabelText(/email/i);
    const passwordInput = screen.getByLabelText(/password/i);

    await user.type(emailInput, "user@test.local");
    await user.type(passwordInput, "wrong");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /invalid email or password/i,
    );
    expect(passwordInput).toHaveValue("");
  });
});

describe("Admin navigation, validation, delete confirmation, and add seats (TC-F06 to TC-F08)", () => {
  it("hides Admin link from regular users and shows it for admins", async () => {
    renderApp({ session: USER_SESSION });
    await screen.findByText("Indie Echoes Live");
    expect(screen.queryByRole("link", { name: /^admin$/i })).not.toBeInTheDocument();
  });

  it("allows admin to validate create form, add seats, and confirm delete", async () => {
    const user = userEvent.setup();
    renderApp({ initialEntries: ["/admin"], session: ADMIN_SESSION });

    expect(screen.getByRole("link", { name: /^admin$/i })).toBeInTheDocument();
    await screen.findByText("Indie Echoes Live");

    // Add seats to event 1
    const row = screen.getByText("Indie Echoes Live").closest("tr");
    await user.click(within(row).getByRole("button", { name: /add seats/i }));
    const addDialog = screen.getByRole("dialog", { name: /add seats/i });
    fireEvent.change(within(addDialog).getByLabelText(/seats to add/i), {
      target: { value: "20" },
    });
    await user.click(within(addDialog).getByRole("button", { name: /save seats/i }));

    await waitFor(() => {
      expect(state.events[0].seats_available).toBe(23);
    });

    // Delete asks for confirmation before deleting
    await user.click(within(row).getByRole("button", { name: /^delete$/i }));
    const delDialog = screen.getByRole("dialog", { name: /delete event/i });
    expect(state.events).toHaveLength(3);
    await user.click(within(delDialog).getByRole("button", { name: /confirm delete/i }));

    await waitFor(() => {
      expect(state.events).toHaveLength(2);
    });

    // Navigate to create event form and check required validation
    await user.click(screen.getByRole("link", { name: /create event/i }));
    await user.click(screen.getByRole("button", { name: /create event/i }));
    expect(await screen.findByText(/event code is required/i)).toBeInTheDocument();

    // Fill out and submit valid event
    await user.type(screen.getByLabelText(/event code/i), "NEW-99");
    await user.type(screen.getByLabelText(/event name/i), "Symphony Gala");
    await user.type(screen.getByLabelText(/venue/i), "Grand Theatre");
    fireEvent.change(screen.getByLabelText(/starts at/i), {
      target: { value: "2026-12-25T19:00" },
    });
    await user.type(screen.getByLabelText(/ticket price/i), "55.00");
    await user.type(screen.getByLabelText(/total seats/i), "80");
    await user.click(screen.getByRole("button", { name: /create event/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /admin studio/i })).toBeInTheDocument();
    });
  });

  describe("Issued tickets and QR scanner", () => {
    it("renders a QR ticket reference and print control", async () => {
      renderApp({ initialEntries: ["/tickets/101"], session: USER_SESSION });
      expect(await screen.findByText("TKT-TEST-1")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /print ticket/i })).toBeInTheDocument();
    });

    it("allows admin to manually validate a ticket reference", async () => {
      const user = userEvent.setup();
      renderApp({ initialEntries: ["/admin/scanner"], session: ADMIN_SESSION });
      await user.type(screen.getByLabelText(/event id/i), "1");
      await user.type(screen.getByLabelText(/ticket reference/i), "TKT-TEST-1");
      await user.click(screen.getByRole("button", { name: /validate ticket/i }));
      expect(await screen.findByText("VALID_TICKET")).toBeInTheDocument();
    });
  });
});

describe("Registration, search filters, event detail, and navigation", () => {
  it("registers a new user and redirects to login", async () => {
    const user = userEvent.setup();
    renderApp({ initialEntries: ["/register"] });

    await user.type(screen.getByLabelText(/full name/i), "Jane Doe");
    await user.type(screen.getByLabelText(/email/i), "jane@test.local");
    await user.type(screen.getByLabelText(/password/i), "StrongPassword123");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(await screen.findByRole("heading", { name: /sign in/i })).toBeInTheDocument();
  });

  it("searches events by name/category, toggles more filters, and views event detail", async () => {
    const user = userEvent.setup();
    renderApp({ session: USER_SESSION });

    await screen.findByText("Indie Echoes Live");

    await user.click(screen.getByRole("button", { name: /date & price/i }));
    expect(screen.getByLabelText(/min price/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/search by event name/i), "nonexistent-show");
    expect(await screen.findByText(/no upcoming events found/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /reset filters/i }));
    await user.click(await screen.findByRole("link", { name: "Indie Echoes Live" }));

    expect(await screen.findByText(/skyline arena/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /book tickets/i })).toBeEnabled();
  });

  it("toggles theme, opens mobile menu, and logs out", async () => {
    const user = userEvent.setup();
    renderApp({ session: USER_SESSION });

    await screen.findByText("Indie Echoes Live");
    const themeButtons = screen.getAllByRole("button", { name: /switch to dark theme/i });
    await user.click(themeButtons[0]);
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    await user.click(screen.getByRole("button", { name: /open menu/i }));
    const mobileNav = screen.getByRole("navigation", { name: /mobile navigation/i });
    expect(
      within(mobileNav).getByRole("link", { name: /my bookings/i }),
    ).toBeInTheDocument();

    await user.click(screen.getAllByRole("button", { name: /log out/i })[0]);
    expect(
      screen.getAllByRole("button", { name: /^log in$/i }).length,
    ).toBeGreaterThanOrEqual(1);
  });
});
