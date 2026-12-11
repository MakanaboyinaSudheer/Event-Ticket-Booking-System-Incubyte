import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import AppRoutes from "../AppRoutes.jsx";
import { AuthProvider } from "../auth/AuthContext.jsx";
import { ToastProvider } from "../components/ToastContext.jsx";

export function renderApp({ initialEntries = ["/"], session = null } = {}) {
  sessionStorage.clear();
  if (session) {
    sessionStorage.setItem("ticket_auth_session", JSON.stringify(session));
  }

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <ToastProvider>
            <AppRoutes />
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
