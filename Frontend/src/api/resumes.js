import { requestJson } from './client.js';

function paginationQuery(limit, offset) {
  return new URLSearchParams({ limit: String(limit), offset: String(offset) }).toString();
}

/** Upload a PDF or DOCX resume as multipart form data. */
export function uploadResume(file, token) {
  const body = new FormData();
  body.append('file', file);
  return requestJson('/api/resumes/upload', { method: 'POST', body, token });
}

/** List a page of the authenticated user's resume metadata. */
export function getResumes(token, limit = 20, offset = 0) {
  return requestJson(`/api/resumes?${paginationQuery(limit, offset)}`, { token });
}

/** Retrieve metadata for one resume owned by the current user. */
export function getResume(resumeId, token) {
  return requestJson(`/api/resumes/${encodeURIComponent(String(resumeId))}`, { token });
}

/** Delete one resume owned by the current user. */
export function deleteResume(resumeId, token) {
  return requestJson(`/api/resumes/${encodeURIComponent(String(resumeId))}`, {
    method: 'DELETE',
    token,
  });
}
