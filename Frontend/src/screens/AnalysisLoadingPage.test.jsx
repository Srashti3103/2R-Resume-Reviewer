import { StrictMode } from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useNavigationType, useParams } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AnalysisLoadingPage from './AnalysisLoadingPage.jsx';
import { ApiError } from '../api/client.js';

const createAnalysis = vi.hoisted(() => vi.fn());
vi.mock('../api/analyses.js', () => ({ createAnalysis }));
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: () => ({ accessToken: 'analysis-token' }), useOptionalAuth: () => null }));

function ResultProbe() {
  const { analysisId } = useParams();
  return <p>Result route ID: {analysisId}; navigation: {useNavigationType()}</p>;
}

function renderLoading(state, strict = false) {
  const app = <MemoryRouter initialEntries={[{ pathname: '/analysis/loading', state }]}><Routes><Route path="/analysis/loading" element={<AnalysisLoadingPage />} /><Route path="/analysis/results/:analysisId" element={<ResultProbe />} /></Routes></MemoryRouter>;
  return render(strict ? <StrictMode>{app}</StrictMode> : app);
}

describe('AnalysisLoadingPage', () => {
  beforeEach(() => {
    createAnalysis.mockReset().mockResolvedValue({ id: 37 });
  });

  it('posts the exact selected IDs with the current token and routes using the returned ID', async () => {
    renderLoading({ resumeId: 5, jobDescriptionId: 11 });
    expect(await screen.findByText('Result route ID: 37; navigation: REPLACE')).toBeTruthy();
    expect(createAnalysis).toHaveBeenCalledOnce();
    expect(createAnalysis).toHaveBeenCalledWith({ resume_id: 5, job_description_id: 11 }, 'analysis-token');
  });

  it('does not call the API for missing or invalid route state', async () => {
    const { unmount } = renderLoading(null);
    expect(await screen.findByRole('heading', { name: 'Choose resources first' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Back to selections' }).getAttribute('href')).toBe('/job-description');
    expect(createAnalysis).not.toHaveBeenCalled();
    unmount();
    renderLoading({ resumeId: 0, jobDescriptionId: '11' });
    expect(await screen.findByRole('heading', { name: 'Choose resources first' })).toBeTruthy();
    expect(createAnalysis).not.toHaveBeenCalled();
  });

  it('shows pending feedback and prevents duplicate POSTs under Strict Mode', async () => {
    let resolveRequest;
    createAnalysis.mockReturnValue(new Promise((resolve) => { resolveRequest = resolve; }));
    renderLoading({ resumeId: 5, jobDescriptionId: 11 }, true);
    expect((await screen.findByRole('status')).textContent).toContain('Comparing');
    expect(createAnalysis).toHaveBeenCalledOnce();
    resolveRequest({ id: 37 });
    expect(await screen.findByText('Result route ID: 37; navigation: REPLACE')).toBeTruthy();
  });

  it.each([
    [401, 'Your session has expired. Please sign in again.'],
    [404, 'The selected resume or job description is no longer available.'],
    [422, 'This job description has no recognized required skills'],
    [0, 'Could not connect to SmartHire. Please try again.'],
    [500, 'The server could not complete the request. Please try again.'],
  ])('shows a safe recovery state for HTTP status %s without retrying', async (status, expected) => {
    createAnalysis.mockRejectedValue(new ApiError(status, status === 422 ? 'Please check the submitted information.' : status === 0 ? expected : status === 500 ? expected : 'Safe API message'));
    renderLoading({ resumeId: 5, jobDescriptionId: 11 });
    expect((await screen.findByRole('alert')).textContent).toContain(expected);
    expect(screen.getByRole('link', { name: 'Return to selections' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Retry Analysis/ })).toBeNull();
    expect(createAnalysis).toHaveBeenCalledOnce();
  });

  it('does not expose raw errors and handles an invalid success payload', async () => {
    createAnalysis.mockRejectedValue(new Error('database traceback or secret details'));
    const firstRender = renderLoading({ resumeId: 5, jobDescriptionId: 11 });
    expect((await screen.findByRole('alert')).textContent).toContain('Analysis could not be completed. Return to the selections and try again.');
    expect(document.body.textContent).not.toContain('database traceback');
    firstRender.unmount();

    createAnalysis.mockReset().mockResolvedValue({ id: 0 });
    const { unmount } = renderLoading({ resumeId: 5, jobDescriptionId: 11 });
    expect((await screen.findByRole('alert')).textContent).toContain('unexpected analysis response');
    unmount();
  });
});
