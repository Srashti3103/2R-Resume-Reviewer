import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createJobDescription,
  deleteJobDescription,
  getJobDescription,
  getJobDescriptions,
} from './jobDescriptions.js';

afterEach(() => vi.unstubAllGlobals());

function jsonResponse(payload) {
  return { ok: true, status: 200, json: vi.fn().mockResolvedValue(payload) };
}

describe('job description API functions', () => {
  it('posts the backend field names and bearer token', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 4 }));
    vi.stubGlobal('fetch', fetchMock);
    const data = {
      title: 'Backend Engineer',
      company: 'Example Co',
      description: 'Python required',
      source_url: 'https://example.com/role',
    };

    await expect(createJobDescription(data, 'job-token')).resolves.toEqual({ id: 4 });

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/job-descriptions$/);
    expect(options.method).toBe('POST');
    expect(options.headers.get('Authorization')).toBe('Bearer job-token');
    expect(JSON.parse(options.body)).toEqual(data);
  });

  it('lists with pagination and retrieves one encoded ID', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(jsonResponse({ id: 4 }));
    vi.stubGlobal('fetch', fetchMock);

    await getJobDescriptions('job-token', 30, 60);
    await getJobDescription('job/4', 'job-token');

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/job-descriptions\?limit=30&offset=60$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/api\/job-descriptions\/job%2F4$/);
    expect(fetchMock.mock.calls.every(([, options]) => options.headers.get('Authorization') === 'Bearer job-token')).toBe(true);
  });

  it('deletes with the expected method and accepts a 204 response', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 204, json: vi.fn() });
    vi.stubGlobal('fetch', fetchMock);

    await expect(deleteJobDescription(4, 'job-token')).resolves.toBeUndefined();

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/job-descriptions\/4$/);
    expect(options.method).toBe('DELETE');
    expect(options.headers.get('Authorization')).toBe('Bearer job-token');
  });
});
