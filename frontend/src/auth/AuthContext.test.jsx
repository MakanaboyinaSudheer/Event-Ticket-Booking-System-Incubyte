import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { apiRequest } from "../api/client.js";
import { AuthProvider, useAuth } from "./AuthContext.jsx";

let serverSessionUser = null;
let lastLogoutCsrfHeader = null;

const server = setupServer(
  http.get("/api/auth/me", () => {
    if (!serverSessionUser) {
      return HttpResponse.json(
        { error: { code: "UNAUTHENTICATED", message: "Authentication required." } },
        { status: 401 },
      );
    }
    return HttpResponse.json(serverSessionUser);
  }),
  http.post("/api/auth/logout", ({ request }) => {
    lastLogoutCsrfHeader = request.headers.get("X-CSRF-Token");
    serverSessionUser = null;
    return HttpResponse.json({ status: "ok" });
  }),
  http.get("/api/protected-probe", () => {
    return HttpResponse.json(
      { error: { code: "UNAUTHENTICATED", message: "Expired." } },
      { status: 401 },
    );
  }),
);

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterAll(() => server.close());

function Probe() {
  const { user, isAuthenticated, isInitializing, setSession, logout } = useAuth();
  return (
    <div>
      <span data-testid="init-state">{isInitializing ? "loading" : "ready"}</span>
      <span data-testid="user-email">{user ? user.email : "guest"}</span>
      <span data-testid="auth-state">{isAuthenticated ? "yes" : "no"}</span>
      <button
        type="button"
        onClick={() =>
          setSession({
            user: { id: 1, name: "Alice", email: "alice@test.local", role: "user" },
          })
        }
      >
        Sign In
      </button>
      <button type="button" onClick={() => logout()}>
        Sign Out
      </button>
      <button
        type="button"
        onClick={() => apiRequest("/api/protected-probe").catch(() => {})}
      >
        Trigger 401
      </button>
    </div>
  );
}

function LoginStub() {
  const { sessionMessage } = useAuth();
  return <div>Login Page: {sessionMessage ?? ""}</div>;
}

function renderWithAuth(initialEntries = ["/"]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <Routes>
            <Route path="/" element={<Probe />} />
            <Route path="/bookings" element={<Probe />} />
            <Route path="/login" element={<LoginStub />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AuthContext with HttpOnly cookie & CSRF (TC-F13, TC-F14)", () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    serverSessionUser = null;
    lastLogoutCsrfHeader = null;
    document.cookie = "csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  afterEach(() => {
    server.resetHandlers();
  });

  it("restores authenticated session via /api/auth/me without storing tokens in web storage", async () => {
    serverSessionUser = { id: 1, name: "Alice", email: "alice@test.local", role: "user" };
    renderWithAuth();

    await waitFor(() => {
      expect(screen.getByTestId("init-state")).toHaveTextContent("ready");
    });
    expect(screen.getByTestId("user-email")).toHaveTextContent("alice@test.local");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("sends X-CSRF-Token on logout and clears session", async () => {
    const user = userEvent.setup();
    serverSessionUser = { id: 1, name: "Alice", email: "alice@test.local", role: "user" };
    document.cookie = "csrf_token=csrf-secret-xyz; path=/";

    renderWithAuth();
    await waitFor(() => {
      expect(screen.getByTestId("user-email")).toHaveTextContent("alice@test.local");
    });

    await user.click(screen.getByRole("button", { name: /sign out/i }));
    await waitFor(() => {
      expect(screen.getByTestId("user-email")).toHaveTextContent("guest");
    });
    expect(lastLogoutCsrfHeader).toBe("csrf-secret-xyz");
  });

  it("clears session and redirects to /login with message when a request returns 401", async () => {
    const user = userEvent.setup();
    renderWithAuth(["/bookings"]);
    await waitFor(() => {
      expect(screen.getByTestId("init-state")).toHaveTextContent("ready");
    });

    await user.click(screen.getByRole("button", { name: /sign in/i }));
    await user.click(screen.getByRole("button", { name: /trigger 401/i }));

    await waitFor(() => {
      expect(screen.getByText(/login page:/i)).toHaveTextContent(/session expired/i);
    });
    expect(screen.queryByTestId("user-email")).not.toBeInTheDocument();
  });
});
