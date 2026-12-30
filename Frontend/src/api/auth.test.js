import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  fetchCurrentUser,
  loginUser,
  registerUser,
  deleteCurrentUser,
  updateCurrentPassword,
  updateCurrentUser,
} from './auth.js';

afterEach(() => {
  vi.unstubAllGlobals();
});

function jsonResponse(payload) {
  return { ok: true, status: 200, json: vi.fn().mockResolvedValue(payload) };
}

describe('authentication API functions', () => {
  it('registers a user using the backend field names', async () => {
    const profile = { id: 12, email: 'person@example.com', display_name: 'Person' };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(profile));
    vi.stubGlobal('fetch', fetchMock);

    await expect(registerUser({
      email: 'person@example.com',
      password: 'test-only-password',
      displayName: 'Person',
    })).resolves.toEqual(profile);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/auth\/register$/);
    expect(options.method).toBe('POST');
    expect(JSON.parse(options.body)).toEqual({
      email: 'person@example.com',
      password: 'test-only-password',
      display_name: 'Person',
    });
  });

  it('logs in and returns the backend token response', async () => {
    const tokenResult = {
      access_token: 'test-only-access-token',
      token_type: 'bearer',
      expires_in: 1800,
    };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(tokenResult));
    vi.stubGlobal('fetch', fetchMock);

    await expect(loginUser({
      email: 'person@example.com',
      password: 'test-only-password',
    })).resolves.toEqual(tokenResult);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/auth\/login$/);
    expect(options.method).toBe('POST');
    expect(JSON.parse(options.body)).toEqual({
      email: 'person@example.com',
      password: 'test-only-password',
    });
    expect(options.headers.has('Authorization')).toBe(false);
  });

  it('fetches the current profile with the supplied bearer token', async () => {
    const profile = { id: 12, email: 'person@example.com', display_name: 'Person' };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(profile));
    vi.stubGlobal('fetch', fetchMock);

    await expect(fetchCurrentUser('test-only-access-token')).resolves.toEqual(profile);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/users\/me$/);
    expect(options.method).toBe('GET');
    expect(options.headers.get('Authorization')).toBe('Bearer test-only-access-token');
    expect(options.body).toBeUndefined();
  });

  it('updates the current profile with PATCH, the display name, and bearer token', async () => {
    const profile = { id: 12, email: 'person@example.com', display_name: 'Updated Person' };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(profile));
    vi.stubGlobal('fetch', fetchMock);

    await expect(updateCurrentUser('Updated Person', 'test-only-access-token'))
      .resolves.toEqual(profile);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/users\/me$/);
    expect(options.method).toBe('PATCH');
    expect(JSON.parse(options.body)).toEqual({ display_name: 'Updated Person' });
    expect(options.headers.get('Authorization')).toBe('Bearer test-only-access-token');
  });

  it('changes the current password with POST, exact fields, bearer token, and 204 response', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      json: vi.fn().mockRejectedValue(new Error('204 has no body')),
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(updateCurrentPassword(
      'Current password with spaces',
      'NewPassword123',
      'test-only-access-token',
    )).resolves.toBeUndefined();

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/users\/me\/password$/);
    expect(options.method).toBe('POST');
    expect(JSON.parse(options.body)).toEqual({
      current_password: 'Current password with spaces',
      new_password: 'NewPassword123',
    });
    expect(options.headers.get('Authorization')).toBe('Bearer test-only-access-token');
  });

  it('deletes the current account with DELETE, password confirmation, bearer token, and 204 response', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      json: vi.fn().mockRejectedValue(new Error('204 has no body')),
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(deleteCurrentUser(' password with spaces ', 'test-only-access-token'))
      .resolves.toBeUndefined();

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/users\/me$/);
    expect(options.method).toBe('DELETE');
    expect(JSON.parse(options.body)).toEqual({ current_password: ' password with spaces ' });
    expect(options.headers.get('Authorization')).toBe('Bearer test-only-access-token');
  });
});
