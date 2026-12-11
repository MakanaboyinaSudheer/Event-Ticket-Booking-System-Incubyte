/**
 * Shared HTTP client for talking to /api endpoints on the same origin using
 * HttpOnly authentication cookies and double-submit X-CSRF-Token protection.
 */

export class ApiError extends Error {
  constructor({ status, code, message, details = null }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let unauthorizedHandler = null;
let activeSession = false;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function setActiveSession(active) {
  activeSession = Boolean(active);
}

export function getCookie(name) {
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export async function apiRequest(
  path,
  { method = "GET", body = undefined, headers = {}, skipUnauthorizedHook = false } = {},
) {
  const upperMethod = method.toUpperCase();
  const requestHeaders = {
    Accept: "application/json",
    ...headers,
  };
  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json";
  }
  if (MUTATING_METHODS.has(upperMethod) && !requestHeaders["X-CSRF-Token"]) {
    // Double-submit CSRF protection: mirror readable csrf_token cookie into header.
    const csrfToken = getCookie("csrf_token");
    if (csrfToken) {
      requestHeaders["X-CSRF-Token"] = csrfToken;
    }
  }

  const response = await fetch(path, {
    method: upperMethod,
    credentials: "include",
    headers: requestHeaders,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (response.status === 204) {
    return null;
  }

  // Read as text first so non-JSON error responses (e.g. proxy HTML) still throw cleanly.
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const serverError = data?.error ?? {};
    const apiError = new ApiError({
      status: response.status,
      code: serverError.code ?? "REQUEST_FAILED",
      message: serverError.message ?? `Request failed with status ${response.status}.`,
      details: serverError.details ?? null,
    });
    // Only trigger session-expired redirect when an authenticated session dropped (not on /me probe).
    if (
      response.status === 401 &&
      activeSession &&
      !skipUnauthorizedHook &&
      unauthorizedHandler
    ) {
      unauthorizedHandler();
    }
    throw apiError;
  }

  return data;
}
