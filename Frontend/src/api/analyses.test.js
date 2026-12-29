import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createAnalysis,
  getAnalyses,
  getAnalysis,
  getImprovementSuggestions,
} from './analyses.js';

afterEach(() => vi.unstubAllGlobals());

function jsonResponse(payload) {
  return { ok: true, status: 200, json: vi.fn().mockResolvedValue(payload) };
}

describe('analysis API functions', () => {
  it('creates an analysis with only backend ID fields', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 18 }));
    vi.stubGlobal('fetch', fetchMock);

    await expect(createAnalysis({ resume_id: 7, job_description_id: 9, ignored: true }, 'analysis-token'))
      .resolves.toEqual({ id: 18 });

    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/analyses$/);
    expect(options.method).toBe('POST');
    expect(options.headers.get('Authorization')).toBe('Bearer analysis-token');
    expect(JSON.parse(options.body)).toEqual({ resume_id: 7, job_description_id: 9 });
  });

  it('lists analyses with pagination', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]));
    vi.stubGlobal('fetch', fetchMock);
    await getAnalyses('analysis-token', 15, 45);
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/analyses\?limit=15&offset=45$/);
    expect(fetchMock.mock.calls[0][1].headers.get('Authorization')).toBe('Bearer analysis-token');
  });

  it('retrieves analysis detail and improvement suggestions using encoded IDs', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ id: 18 }))
      .mockResolvedValueOnce(jsonResponse({ analysis_id: 18 }));
    vi.stubGlobal('fetch', fetchMock);

    await getAnalysis('18/child', 'analysis-token');
    await getImprovementSuggestions(18, 'analysis-token');

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/analyses\/18%2Fchild$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/api\/analyses\/18\/improvement-suggestions$/);
    expect(fetchMock.mock.calls.every(([, options]) => options.method === 'GET')).toBe(true);
    expect(fetchMock.mock.calls.every(([, options]) => options.headers.get('Authorization') === 'Bearer analysis-token')).toBe(true);
  });
});
