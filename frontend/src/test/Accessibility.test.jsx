import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { buildMswHandlers, createTestFixtures, server } from "./mswServer.js";
import { renderApp } from "./renderWithProviders.jsx";

const USER_SESSION = {
  token: "user-jwt",
  user: { id: 10, name: "Regular User", email: "user@test.local", role: "user" },
};

const ADMIN_SESSION = {
  token: "admin-jwt",
  user: { id: 1, name: "Admin User", email: "admin@test.local", role: "admin" },
};

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterAll(() => server.close());

beforeEach(() => {
  server.use(...buildMswHandlers(createTestFixtures()));
});

afterEach(() => {
  server.resetHandlers();
  sessionStorage.clear();
});

async function assertNoSeriousA11yViolations(container) {
  const results = await axe.run(container, {
    rules: {
      // jsdom does not compute visual layout/paint colors; contrast is verified in Playwright/browser.
      "color-contrast": { enabled: false },
    },
  });
  const seriousOrCritical = results.violations.filter((v) =>
    ["serious", "critical"].includes(v.impact),
  );
  expect(seriousOrCritical).toEqual([]);
}

describe("Automated axe-core accessibility audit (section 4.8)", () => {
  it("Events catalogue page has zero critical or serious violations", async () => {
    const { container } = renderApp({ session: USER_SESSION });
    await screen.findByText("Indie Echoes Live");
    await assertNoSeriousA11yViolations(container);
  });

  it("Booking modal has zero critical or serious violations", async () => {
    const user = userEvent.setup();
    const { container } = renderApp({ session: USER_SESSION });
    await screen.findByText("Indie Echoes Live");
    await user.click(screen.getAllByRole("button", { name: /^book$/i })[0]);
    expect(screen.getByRole("dialog", { name: /book tickets/i })).toBeInTheDocument();
    await assertNoSeriousA11yViolations(container);
  });

  it("Login and Register pages have zero critical or serious violations", async () => {
    const loginView = renderApp({ initialEntries: ["/login"] });
    await assertNoSeriousA11yViolations(loginView.container);

    const registerView = renderApp({ initialEntries: ["/register"] });
    await assertNoSeriousA11yViolations(registerView.container);
  });

  it("My Bookings page has zero critical or serious violations", async () => {
    const { container } = renderApp({
      initialEntries: ["/bookings"],
      session: USER_SESSION,
    });
    await screen.findByText("Indie Echoes Live");
    await assertNoSeriousA11yViolations(container);
  });

  it("Admin Dashboard and Event Form pages have zero critical or serious violations", async () => {
    const dash = renderApp({ initialEntries: ["/admin"], session: ADMIN_SESSION });
    await screen.findByText("Indie Echoes Live");
    await assertNoSeriousA11yViolations(dash.container);

    const form = renderApp({
      initialEntries: ["/admin/events/new"],
      session: ADMIN_SESSION,
    });
    await assertNoSeriousA11yViolations(form.container);
  });
});
