import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { AuthProvider, useAuth } from "./AuthContext.jsx";

function Probe() {
  const { user, token, setSession, handleSessionExpired } = useAuth();
  return (
    <div>
      <span data-testid="user-email">{user ? user.email : "guest"}</span>
      <span data-testid="token-val">{token ?? "none"}</span>
      <button
        type="button"
        onClick={() =>
          setSession({
            access_token: "jwt-abc",
            user: { id: 1, name: "Alice", email: "alice@test.local", role: "user" },
          })
        }
      >
        Sign In
      </button>
      <button type="button" onClick={() => handleSessionExpired()}>
        Expire
      </button>
    </div>
  );
}

function LoginStub() {
  const { sessionMessage } = useAuth();
  return <div>Login Page: {sessionMessage ?? ""}</div>;
}

describe("AuthContext (TC-F13, TC-F14)", () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  it("persists session in sessionStorage (never localStorage) across reload", async () => {
    const user = userEvent.setup();
    const { unmount } = render(
      <MemoryRouter>
        <AuthProvider>
          <Probe />
        </AuthProvider>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(screen.getByTestId("user-email")).toHaveTextContent("alice@test.local");
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.getItem("ticket_auth_session")).toContain("jwt-abc");

    unmount();

    render(
      <MemoryRouter>
        <AuthProvider>
          <Probe />
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(screen.getByTestId("user-email")).toHaveTextContent("alice@test.local");
    expect(screen.getByTestId("token-val")).toHaveTextContent("jwt-abc");
  });

  it("clears session and redirects to /login with message when token expires", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <AuthProvider>
          <Routes>
            <Route path="/bookings" element={<Probe />} />
            <Route path="/login" element={<LoginStub />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /sign in/i }));
    await user.click(screen.getByRole("button", { name: /expire/i }));

    await waitFor(() => {
      expect(screen.getByText(/login page:/i)).toHaveTextContent(/session expired/i);
    });
    expect(sessionStorage.getItem("ticket_auth_session")).toBeNull();
  });
});
