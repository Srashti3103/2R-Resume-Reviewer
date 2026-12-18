import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchCurrentUser, loginUser, registerUser } from './auth.js';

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
});
