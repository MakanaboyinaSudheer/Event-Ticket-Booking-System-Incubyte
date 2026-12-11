/**
 * Shared HTTP client for talking to /api endpoints on the same origin.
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

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export async function apiRequest(
  path,
  {
    method = "GET",
    body = undefined,
    token = null,
    headers = {},
    skipUnauthorizedHook = false,
  } = {},
) {
  const requestHeaders = {
    Accept: "application/json",
    ...headers,
  };
  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json";
  }
  if (token) {
    requestHeaders.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, {
    method,
    headers: requestHeaders,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (response.status === 204) {
    return null;
  }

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
    const err = data?.error ?? {};
    const apiError = new ApiError({
      status: response.status,
      code: err.code ?? "REQUEST_FAILED",
      message: err.message ?? `Request failed with status ${response.status}.`,
      details: err.details ?? null,
    });
    if (
      response.status === 401 &&
      token &&
      !skipUnauthorizedHook &&
      unauthorizedHandler
    ) {
      unauthorizedHandler();
    }
    throw apiError;
  }

  return data;
}
