import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useNavigate } from "react-router-dom";
import { setUnauthorizedHandler } from "../api/client.js";

const STORAGE_KEY = "ticket_auth_session";

function loadInitialSession() {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return { token: null, user: null };
    const parsed = JSON.parse(raw);
    if (parsed?.token && parsed?.user) {
      return { token: parsed.token, user: parsed.user };
    }
  } catch {
    // Ignore corrupted storage entries
  }
  return { token: null, user: null };
}

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const navigate = useNavigate();
  const [session, setSessionState] = useState(loadInitialSession);
  const [sessionMessage, setSessionMessage] = useState(null);

  const setSession = useCallback((loginData) => {
    const next = { token: loginData.access_token, user: loginData.user };
    setSessionState(next);
    setSessionMessage(null);
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  }, []);

  const logout = useCallback(() => {
    setSessionState({ token: null, user: null });
    sessionStorage.removeItem(STORAGE_KEY);
  }, []);

  const clearSessionMessage = useCallback(() => {
    setSessionMessage(null);
  }, []);

  const handleSessionExpired = useCallback(() => {
    setSessionState({ token: null, user: null });
    sessionStorage.removeItem(STORAGE_KEY);
    setSessionMessage("Your session expired. Please log in again.");
    navigate("/login", { replace: true });
  }, [navigate]);

  useEffect(() => {
    setUnauthorizedHandler(handleSessionExpired);
    return () => setUnauthorizedHandler(null);
  }, [handleSessionExpired]);

  const value = useMemo(
    () => ({
      token: session.token,
      user: session.user,
      isAuthenticated: Boolean(session.token && session.user),
      isAdmin: session.user?.role === "admin",
      sessionMessage,
      setSession,
      logout,
      clearSessionMessage,
      handleSessionExpired,
    }),
    [
      session,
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
