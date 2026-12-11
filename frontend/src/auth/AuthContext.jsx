import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { fetchCurrentUser, logoutRequest } from "../api/auth.js";
import { setActiveSession, setUnauthorizedHandler } from "../api/client.js";

const AuthContext = createContext(null);

export function AuthProvider({ children, initialUser = undefined }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  // Tests inject initialUser (user object or null) to skip the mount /api/auth/me probe.
  const [user, setUser] = useState(initialUser ?? null);
  const [isInitializing, setIsInitializing] = useState(initialUser === undefined);
  const [sessionMessage, setSessionMessage] = useState(null);

  const clearClientAuth = useCallback(() => {
    setUser(null);
    setActiveSession(false);
    // Discard cached personal bookings so another user on the same browser never sees them.
    queryClient.removeQueries({ queryKey: ["bookings"] });
  }, [queryClient]);

  useEffect(() => {
    setActiveSession(Boolean(user));
  }, [user]);

  useEffect(() => {
    if (initialUser !== undefined) {
      return undefined;
    }
    // Ignore stale async results if the provider unmounts (e.g. StrictMode double-effect).
    let cancelled = false;
    fetchCurrentUser()
      .then((me) => {
        if (!cancelled && me) {
          setUser(me);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsInitializing(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [initialUser]);

  const setSession = useCallback((loginData) => {
    setUser(loginData.user);
    setActiveSession(true);
    setSessionMessage(null);
  }, []);

  const logout = useCallback(async () => {
    clearClientAuth();
    try {
      await logoutRequest();
    } catch {
      // Clear client state even if the cookie already expired
    }
  }, [clearClientAuth]);

  const clearSessionMessage = useCallback(() => {
    setSessionMessage(null);
  }, []);

  const handleSessionExpired = useCallback(() => {
    clearClientAuth();
    setSessionMessage("Your session expired. Please log in again.");
    navigate("/login", { replace: true });
  }, [clearClientAuth, navigate]);

  useEffect(() => {
    setUnauthorizedHandler(handleSessionExpired);
    return () => setUnauthorizedHandler(null);
  }, [handleSessionExpired]);

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isAdmin: user?.role === "admin",
      isInitializing,
      sessionMessage,
      setSession,
      logout,
      clearSessionMessage,
      handleSessionExpired,
    }),
    [
      user,
      isInitializing,
      sessionMessage,
      setSession,
      logout,
      clearSessionMessage,
      handleSessionExpired,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return ctx;
}
