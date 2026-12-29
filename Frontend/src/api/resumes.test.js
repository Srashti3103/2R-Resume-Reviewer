import { afterEach, describe, expect, it, vi } from 'vitest';
import { deleteResume, getResume, getResumes, uploadResume } from './resumes.js';

afterEach(() => vi.unstubAllGlobals());

function jsonResponse(payload, status = 200) {
  return { ok: true, status, json: vi.fn().mockResolvedValue(payload) };
}

describe('resume API functions', () => {
  it('uploads a file in the file multipart field with the bearer token', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 7 }));
    vi.stubGlobal('fetch', fetchMock);
    const file = new File(['resume contents'], 'resume.pdf', { type: 'application/pdf' });

    await expect(uploadResume(file, 'resume-token')).resolves.toEqual({ id: 7 });

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/resumes\/upload$/);
    expect(options.method).toBe('POST');
    expect(options.headers.get('Authorization')).toBe('Bearer resume-token');
    expect(options.headers.has('Content-Type')).toBe(false);
    expect(options.body).toBeInstanceOf(FormData);
    expect(options.body.get('file')).toBe(file);
  });

  it('lists resumes with encoded pagination query parameters', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]));
    vi.stubGlobal('fetch', fetchMock);

    await getResumes('resume-token', 25, 50);

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/resumes\?limit=25&offset=50$/);
    expect(options.method).toBe('GET');
    expect(options.headers.get('Authorization')).toBe('Bearer resume-token');
  });

  it('uses default pagination values', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]));
    vi.stubGlobal('fetch', fetchMock);
    await getResumes('resume-token');
    expect(fetchMock.mock.calls[0][0]).toMatch(/limit=20&offset=0$/);
  });

  it('encodes resume IDs for detail and handles successful no-content deletion', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ id: 7 }))
      .mockResolvedValueOnce({ ok: true, status: 204, json: vi.fn() });
    vi.stubGlobal('fetch', fetchMock);

    await expect(getResume('id/with space', 'resume-token')).resolves.toEqual({ id: 7 });
    await expect(deleteResume(7, 'resume-token')).resolves.toBeUndefined();
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/resumes\/id%2Fwith%20space$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/api\/resumes\/7$/);
    expect(fetchMock.mock.calls[1][1].method).toBe('DELETE');
  });
});
