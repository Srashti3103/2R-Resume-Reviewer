const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL)
  .replace(/\/+$/, '');

const errorMessages = {
  401: 'Authentication failed. Check your credentials or sign in again.',
  409: 'An account with this email already exists.',
  422: 'Please check the submitted information.',
};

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

/** Send a JSON request and return parsed JSON without exposing server details. */
export async function requestJson(path, { method = 'GET', body, token, headers } = {}) {
  const requestHeaders = new Headers(headers);
  requestHeaders.set('Accept', 'application/json');

  if (body !== undefined) requestHeaders.set('Content-Type', 'application/json');
  if (typeof token === 'string' && token.length > 0) {
    requestHeaders.set('Authorization', `Bearer ${token}`);
  }

  let response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      method,
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'Could not connect to SmartHire. Please try again.', 'NETWORK_ERROR');
  }

  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new ApiError(
      response.status,
      response.ok
        ? 'SmartHire returned an unexpected response.'
        : messageForStatus(response.status),
      response.ok ? 'INVALID_RESPONSE' : 'HTTP_ERROR',
    );
  }

  if (!response.ok) {
    // Deliberately do not forward backend detail strings, which may contain internals.
    throw new ApiError(response.status, messageForStatus(response.status));
  }

  return payload;
}
