import { requestJson } from './client.js';

/** Register a user. Password text is forwarded only in the HTTPS/JSON request. */
export function registerUser({ email, password, displayName }) {
  const body = { email, password };
  if (displayName !== undefined) body.display_name = displayName;

  return requestJson('/api/auth/register', {
    method: 'POST',
    body,
  });
}

/** Log in and return the backend's bearer-token response. */
export function loginUser({ email, password }) {
  return requestJson('/api/auth/login', {
    method: 'POST',
    body: { email, password },
  });
}

/** Fetch the current profile using a caller-managed access token. */
export function fetchCurrentUser(accessToken) {
  return requestJson('/api/users/me', { token: accessToken });
}
