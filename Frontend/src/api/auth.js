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

/** Update the display name for the authenticated user. */
export function updateCurrentUser(displayName, accessToken) {
  return requestJson('/api/users/me', {
    method: 'PATCH',
    body: { display_name: displayName },
    token: accessToken,
  });
}

/** Change the authenticated user's password without returning password data. */
export function updateCurrentPassword(currentPassword, newPassword, accessToken) {
  return requestJson('/api/users/me/password', {
    method: 'POST',
    body: { current_password: currentPassword, new_password: newPassword },
    token: accessToken,
  });
}

/** Permanently delete the authenticated user's account after password confirmation. */
export function deleteCurrentUser(currentPassword, accessToken) {
  return requestJson('/api/users/me', {
    method: 'DELETE',
    body: { current_password: currentPassword },
    token: accessToken,
  });
}
