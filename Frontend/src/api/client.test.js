import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, requestJson, setUnauthorizedHandler } from './client.js';

afterEach(() => {
  setUnauthorizedHandler(null);
  vi.unstubAllGlobals();
});

function jsonResponse(payload, { status = 200, ok = status >= 200 && status < 300 } = {}) {
  return { ok, status, json: vi.fn().mockResolvedValue(payload) };
}

describe('requestJson', () => {
  it('keeps the localhost API fallback available in development', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 7 }));
    vi.stubGlobal('fetch', fetchMock);

    await requestJson('/api/example');

    expect(fetchMock.mock.calls[0][0]).toBe('http://127.0.0.1:8000/api/example');
  });

  it('sends JSON with standard headers and no authorization by default', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 7 }));
    vi.stubGlobal('fetch', fetchMock);

    await expect(requestJson('/api/example')).resolves.toEqual({ id: 7 });

    const [, options] = fetchMock.mock.calls[0];
    expect(options.method).toBe('GET');
    expect(options.headers.get('Accept')).toBe('application/json');
    expect(options.headers.has('Authorization')).toBe(false);
    expect(options.body).toBeUndefined();
  });

  it('serializes JSON and attaches an optional bearer token', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ success: true }));
    vi.stubGlobal('fetch', fetchMock);
    const body = { email: 'example@test.invalid', password: 'test-only-password' };

    await requestJson('/api/example', { method: 'POST', body, token: 'test-only-token' });

    const [, options] = fetchMock.mock.calls[0];
    expect(options.headers.get('Content-Type')).toBe('application/json');
    expect(options.headers.get('Authorization')).toBe('Bearer test-only-token');
    expect(options.body).toBe(JSON.stringify(body));
  });

  it('passes FormData through and leaves the multipart Content-Type to the browser', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 8 }));
    vi.stubGlobal('fetch', fetchMock);
    const body = new FormData();
    body.append('file', new Blob(['resume']), 'resume.pdf');

    await requestJson('/api/resumes/upload', {
      method: 'POST',
      body,
      token: 'test-only-token',
      headers: { 'Content-Type': 'multipart/form-data' },
    });

    const [, options] = fetchMock.mock.calls[0];
    expect(options.body).toBe(body);
    expect(options.headers.has('Content-Type')).toBe(false);
    expect(options.headers.get('Authorization')).toBe('Bearer test-only-token');
  });

  it('returns undefined for a successful 204 response without parsing JSON', async () => {
    const json = vi.fn().mockRejectedValue(new Error('no content'));
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 204, json }));

    await expect(requestJson('/api/resumes/8', { method: 'DELETE' })).resolves.toBeUndefined();
    expect(json).not.toHaveBeenCalled();
  });

  it.each([
    [401, 'Authentication failed. Check your credentials or sign in again.'],
    [409, 'An account with this email already exists.'],
    [422, 'Please check the submitted information.'],
    [404, 'The requested item could not be found.'],
    [413, 'The selected upload is too large.'],
    [500, 'The server could not complete the request. Please try again.'],
  ])('maps HTTP %s to a safe ApiError', async (status, expectedMessage) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      jsonResponse({ detail: 'internal database diagnostic' }, { status, ok: false }),
    ));

    await expect(requestJson('/api/example')).rejects.toMatchObject({
      name: 'ApiError',
      status,
      message: expectedMessage,
    });
  });

  it('notifies the active session handler for an authenticated 401 only', async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({}, { status: 401, ok: false }),
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(requestJson('/api/private', { token: 'private-test-token' }))
      .rejects.toMatchObject({ status: 401 });
    await expect(requestJson('/api/auth/login', { method: 'POST', body: {} }))
      .rejects.toMatchObject({ status: 401 });

    expect(handler).toHaveBeenCalledTimes(1);
    expect(handler).toHaveBeenCalledWith('private-test-token');
  });

  it('does not expose backend error details', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      jsonResponse({ detail: 'internal database diagnostic' }, { status: 500, ok: false }),
    ));

    let caughtError;
    try {
      await requestJson('/api/example');
    } catch (error) {
      caughtError = error;
    }

    expect(caughtError).toBeInstanceOf(ApiError);
    expect(caughtError.message).not.toContain('internal database diagnostic');
  });

  it('handles non-JSON error responses with a sanitized status message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 413,
      json: vi.fn().mockRejectedValue(new Error('private proxy response')),
    }));

    await expect(requestJson('/api/resumes/upload')).rejects.toMatchObject({
      status: 413,
      message: 'The selected upload is too large.',
      code: 'HTTP_ERROR',
    });
  });

  it('returns a safe network error when fetch rejects', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network diagnostic')));

    await expect(requestJson('/api/example')).rejects.toMatchObject({
      name: 'ApiError',
      status: 0,
      code: 'NETWORK_ERROR',
      message: 'Could not connect to SmartHire. Please try again.',
    });
  });

  it('reports successful non-JSON responses without exposing response contents', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: vi.fn().mockRejectedValue(new Error('parse diagnostic')),
    }));

    await expect(requestJson('/api/example')).rejects.toMatchObject({
      status: 200,
      code: 'INVALID_RESPONSE',
      message: 'SmartHire returned an unexpected response.',
    });
  });
});
