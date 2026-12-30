import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AnalysisResultsPage from './AnalysisResultsPage.jsx';
import { ApiError } from '../api/client.js';

const analysesApi = vi.hoisted(() => ({ getAnalysis: vi.fn(), getImprovementSuggestions: vi.fn() }));
vi.mock('../api/analyses.js', () => analysesApi);
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: () => ({ accessToken: 'analysis-token' }), useOptionalAuth: () => null }));

const result = {
  id: 37,
  resume_id: 5,
  job_description_id: 11,
  match_score: '66.67',
  summary: 'Matched 2 of 3 required skills (66.67%).',
  matched_skill_count: 2,
  required_skill_count: 3,
  matched_skills: [
    { skill_id: 1, name: 'Python', category: 'matched' },
    { skill_id: 2, name: 'SQL', category: 'matched' },
  ],
  missing_skills: [{ skill_id: 3, name: 'Docker', category: 'missing' }],
  created_at: '2026-06-20T10:00:00Z',
  updated_at: '2026-06-20T10:00:00Z',
  extracted_text: 'PRIVATE RESUME CONTENT',
  storage_key: 'private/storage/key',
};

const suggestions = {
  analysis_id: 37,
  score_context: 'Required-skill comparison only; not an official ATS score.',
  missing_skill_suggestions: [{
    skill_id: 3,
    skill_name: 'Docker',
    status: 'missing_from_resume',
    job_relevance: 'Docker was classified as a required skill in this saved job analysis.',
    learning_recommendations: ['Practice building and running a small containerized project.'],
    resume_claim_guidance: 'Docker is missing from this resume. Add it only after gaining and being able to support that experience.',
  }],
  statement_suggestions: [{
    issue_code: 'vague_phrase',
    label: 'possible_clarity_issue',
    source_excerpt: 'Worked on backend service.',
    source_excerpt_truncated: true,
    explanation: 'The wording uses a broad phrase without making the specific contribution clear.',
    improvement_guidance: 'Name the action you personally took, using details already supported by your experience.',
    suggested_rewrite: null,
  }],
  statement_scan_truncated: true,
};

function renderResults(id = '37') {
  return render(<MemoryRouter initialEntries={[`/analysis/results/${id}`]}><Routes><Route path="/analysis/results/:analysisId" element={<AnalysisResultsPage />} /><Route path="/analysis/results" element={<AnalysisResultsPage />} /></Routes></MemoryRouter>);
}

describe('AnalysisResultsPage', () => {
  beforeEach(() => {
    analysesApi.getAnalysis.mockReset().mockResolvedValue(result);
    analysesApi.getImprovementSuggestions.mockReset().mockResolvedValue(suggestions);
  });

  it('fetches the route ID with the current token and renders saved backend results', async () => {
    renderResults();
    expect(await screen.findByText('66.67%')).toBeTruthy();
    expect(screen.getByText('2', { selector: 'p' })).toBeTruthy();
    expect(screen.getByText('3', { selector: 'p' })).toBeTruthy();
    expect(screen.getByText('Python')).toBeTruthy();
    expect(screen.getByText('SQL')).toBeTruthy();
    expect(screen.getAllByText('Docker').length).toBeGreaterThan(0);
    expect(screen.getByText(/Resume ID 5/)).toBeTruthy();
    expect(screen.getByText(/Job description ID 11/)).toBeTruthy();
    expect(screen.getAllByText(/not an official ATS score/).length).toBeGreaterThan(0);
    expect(analysesApi.getAnalysis).toHaveBeenCalledWith('37', 'analysis-token');
    expect(analysesApi.getImprovementSuggestions).toHaveBeenCalledWith('37', 'analysis-token');
    expect(document.body.textContent).not.toContain('PRIVATE RESUME CONTENT');
    expect(document.body.textContent).not.toContain('private/storage/key');
  });

  it('shows a loading state before results arrive', async () => {
    let resolveRequest;
    analysesApi.getAnalysis.mockReturnValue(new Promise((resolve) => { resolveRequest = resolve; }));
    renderResults();
    expect(screen.getByRole('status').textContent).toContain('Loading saved analysis');
    resolveRequest(result);
    expect(await screen.findByText('66.67%')).toBeTruthy();
  });

  it('loads and displays missing-skill guidance and possible statement clarity issues', async () => {
    renderResults();
    expect(await screen.findByText('Resume Improvement Suggestions')).toBeTruthy();
    expect(screen.getByText('Resume Improvement Suggestions')).toBeTruthy();
    expect(screen.getAllByText('Docker').length).toBeGreaterThan(0);
    expect(screen.getByText(/classified as a required skill/)).toBeTruthy();
    expect(screen.getByText(/Practice building and running/)).toBeTruthy();
    expect(screen.getByText('Resume Statement Improvements')).toBeTruthy();
    expect(screen.getByText('Worked on backend service.')).toBeTruthy();
    expect(screen.getByText(/This excerpt was shortened/)).toBeTruthy();
    expect(screen.getByText(/broad phrase without making the specific contribution clear/)).toBeTruthy();
    expect(screen.getByText('Practical Guidance')).toBeTruthy();
    expect(screen.getByText(/Add it only after gaining/)).toBeTruthy();
    expect(screen.getByText(/Name the action you personally took/)).toBeTruthy();
    expect(screen.getByText(/statement scan was limited/)).toBeTruthy();
    expect(screen.queryByText('Suggested rewrite')).toBeNull();
    expect(analysesApi.getImprovementSuggestions).toHaveBeenCalledWith('37', 'analysis-token');
    expect(document.body.textContent).not.toContain('PRIVATE RESUME CONTENT');
    expect(document.body.textContent).not.toContain('private/storage/key');
  });

  it('keeps the analysis visible while suggestions are loading independently', async () => {
    let resolveSuggestions;
    analysesApi.getImprovementSuggestions.mockReturnValueOnce(new Promise((resolve) => { resolveSuggestions = resolve; }));
    renderResults();
    expect(await screen.findByText('66.67%')).toBeTruthy();
    expect(screen.getByRole('status').textContent).toContain('Loading resume improvement suggestions');
    expect(screen.getByText('Resume Improvement Suggestions')).toBeTruthy();
    resolveSuggestions(suggestions);
    expect(await screen.findByText('Worked on backend service.')).toBeTruthy();
  });

  it('shows empty states when the API has no missing-skill or statement suggestions', async () => {
    analysesApi.getImprovementSuggestions.mockResolvedValueOnce({
      analysis_id: 37,
      score_context: 'Required-skill comparison only; not an official ATS score.',
      missing_skill_suggestions: [],
      statement_suggestions: [],
      statement_scan_truncated: false,
    });
    renderResults();
    expect(await screen.findByText('No missing skill recommendations are available for this analysis.')).toBeTruthy();
    expect(screen.getByText('No possible resume statement clarity issues were identified in this analysis.')).toBeTruthy();
    expect(screen.getByText(/only when they reflect your actual experience/)).toBeTruthy();
  });

  it('shows a suggestion error and retries only the suggestions request', async () => {
    const user = userEvent.setup();
    analysesApi.getImprovementSuggestions.mockRejectedValueOnce(new Error('request failed'));
    renderResults();
    expect(await screen.findByText('66.67%')).toBeTruthy();
    expect((await screen.findByRole('alert')).textContent).toContain('Unable to load improvement suggestions');
    analysesApi.getImprovementSuggestions.mockResolvedValueOnce(suggestions);
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Worked on backend service.')).toBeTruthy();
    expect(analysesApi.getAnalysis).toHaveBeenCalledTimes(1);
    expect(analysesApi.getImprovementSuggestions).toHaveBeenCalledTimes(2);
  });

  it('handles expired suggestion authentication and inaccessible analyses safely', async () => {
    analysesApi.getImprovementSuggestions.mockRejectedValueOnce(Object.assign(new Error('unauthorized'), { status: 401 }));
    renderResults();
    expect(await screen.findByText('66.67%')).toBeTruthy();
    expect((await screen.findByRole('alert')).textContent).toContain('Your session has expired');
    expect(screen.getByRole('link', { name: 'Sign in' }).getAttribute('href')).toBe('/login');
  });

  it('shows a safe unavailable message when the suggestions analysis cannot be accessed', async () => {
    analysesApi.getImprovementSuggestions.mockRejectedValueOnce(Object.assign(new Error('not found'), { status: 404 }));
    renderResults();
    expect(await screen.findByText('66.67%')).toBeTruthy();
    expect((await screen.findByRole('alert')).textContent).toContain('Suggestions for this analysis are unavailable');
  });

  it.each([
    [401, 'Your session has expired. Please sign in again.'],
    [404, 'This analysis is unavailable or you do not have access to it.'],
    [0, 'Could not connect to SmartHire. Please try again.'],
    [500, 'The server could not complete the request. Please try again.'],
  ])('shows a safe error for status %s', async (status, message) => {
    analysesApi.getAnalysis.mockRejectedValue(new ApiError(status, message));
    renderResults();
    expect((await screen.findByRole('alert')).textContent).toContain(message);
    expect(screen.getByRole('link', { name: 'Return to selections' }).getAttribute('href')).toBe('/job-description');
    expect(document.body.textContent).not.toContain('Good Match');
  });

  it('does not fetch a missing or malformed analysis ID', async () => {
    renderResults('not-an-id');
    expect((await screen.findByRole('alert')).textContent).toContain('An analysis ID is required');
    expect(analysesApi.getAnalysis).not.toHaveBeenCalled();
    expect(analysesApi.getImprovementSuggestions).not.toHaveBeenCalled();
  });

  it('does not show sample report values while loading', () => {
    let resolveRequest;
    analysesApi.getAnalysis.mockReturnValue(new Promise((resolve) => { resolveRequest = resolve; }));
    renderResults();
    expect(document.body.textContent).not.toContain('8 Matched');
    expect(document.body.textContent).not.toContain('Good Match');
    resolveRequest(result);
  });
});
