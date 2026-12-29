import { requestJson } from './client.js';

function paginationQuery(limit, offset) {
  return new URLSearchParams({ limit: String(limit), offset: String(offset) }).toString();
}

/** Create a new append-only analysis for a resume and job description. */
export function createAnalysis(data, token) {
  return requestJson('/api/analyses', {
    method: 'POST',
    body: {
      resume_id: data.resume_id,
      job_description_id: data.job_description_id,
    },
    token,
  });
}

/** List a page of the authenticated user's analysis history. */
export function getAnalyses(token, limit = 20, offset = 0) {
  return requestJson(`/api/analyses?${paginationQuery(limit, offset)}`, { token });
}

/** Retrieve one owned analysis result and its skill classifications. */
export function getAnalysis(analysisId, token) {
  return requestJson(`/api/analyses/${encodeURIComponent(String(analysisId))}`, { token });
}

/** Generate deterministic improvement suggestions for one owned analysis. */
export function getImprovementSuggestions(analysisId, token) {
  return requestJson(
    `/api/analyses/${encodeURIComponent(String(analysisId))}/improvement-suggestions`,
    { token },
  );
}
