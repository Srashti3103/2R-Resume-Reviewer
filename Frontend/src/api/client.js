const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL)
  .replace(/\/+$/, '');

const errorMessages = {
  401: 'Authentication failed. Check your credentials or sign in again.',
  409: 'An account with this email already exists.',
  422: 'Please check the submitted information.',
  404: 'The requested item could not be found.',
  413: 'The selected upload is too large.',
};

let unauthorizedHandler = null;

/** Register the active app's handler for an authenticated request rejected with 401. */
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = typeof handler === 'function' ? handler : null;
  return () => {
    if (unauthorizedHandler === handler) unauthorizedHandler = null;
  };
}

/** A safe, consistent error returned by the SmartHire API client. */
export class ApiError extends Error {
  constructor(status, message, code = 'API_ERROR') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

function messageForStatus(status) {
  if (errorMessages[status]) return errorMessages[status];
  if (status >= 500) return 'The server could not complete the request. Please try again.';
  return 'The request could not be completed. Please try again.';
}

/** Send a JSON or multipart request without exposing server details. */
export async function requestJson(path, { method = 'GET', body, token, headers } = {}) {
  const requestHeaders = new Headers(headers);
  requestHeaders.set('Accept', 'application/json');

  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;
  if (isFormData) {
    // The browser must add the multipart boundary to this header itself.
    requestHeaders.delete('Content-Type');
  } else if (body !== undefined) {
    requestHeaders.set('Content-Type', 'application/json');
  }
  if (typeof token === 'string' && token.length > 0) {
    requestHeaders.set('Authorization', `Bearer ${token}`);
  }

  let response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      method,
      headers: requestHeaders,
      body: body === undefined ? undefined : (isFormData ? body : JSON.stringify(body)),
    });
  } catch {
    throw new ApiError(0, 'Could not connect to SmartHire. Please try again.', 'NETWORK_ERROR');
  }

  if (response.status === 204) return undefined;

  if (!response.ok) {
    // Status-based messages intentionally ignore backend response details.
    if (response.status === 401 && typeof token === 'string' && token.length > 0) {
      try {
        unauthorizedHandler?.(token);
      } catch {
        // Session cleanup must not replace the safe API error returned below.
      }
    }
    throw new ApiError(response.status, messageForStatus(response.status), 'HTTP_ERROR');
  }

  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new ApiError(
      response.status,
      'SmartHire returned an unexpected response.',
      'INVALID_RESPONSE',
    );
  }

  return payload;
}
