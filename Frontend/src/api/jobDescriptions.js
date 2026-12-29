import { requestJson } from './client.js';

function paginationQuery(limit, offset) {
  return new URLSearchParams({ limit: String(limit), offset: String(offset) }).toString();
}

/** Create a job description using the backend's public field names. */
export function createJobDescription(data, token) {
  const body = {
    title: data.title,
    description: data.description,
  };
  if (data.company !== undefined) body.company = data.company;
  if (data.source_url !== undefined) body.source_url = data.source_url;
  return requestJson('/api/job-descriptions', { method: 'POST', body, token });
}

/** List a page of the authenticated user's job descriptions. */
export function getJobDescriptions(token, limit = 20, offset = 0) {
  return requestJson(`/api/job-descriptions?${paginationQuery(limit, offset)}`, { token });
}

/** Retrieve one job description owned by the current user. */
export function getJobDescription(jobDescriptionId, token) {
  return requestJson(
    `/api/job-descriptions/${encodeURIComponent(String(jobDescriptionId))}`,
    { token },
  );
}

/** Delete one job description owned by the current user. */
export function deleteJobDescription(jobDescriptionId, token) {
  return requestJson(
    `/api/job-descriptions/${encodeURIComponent(String(jobDescriptionId))}`,
    { method: 'DELETE', token },
  );
}
