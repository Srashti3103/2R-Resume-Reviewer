import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import AnalysisHistoryPage from './AnalysisHistoryPage.jsx';
import { ApiError } from '../api/client.js';

const getAnalyses = vi.hoisted(() => vi.fn());
vi.mock('../api/analyses.js', () => ({ getAnalyses }));
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: () => ({ accessToken: 'history-token' }), useOptionalAuth: () => null }));

const records = [
  { id: 42, job_title: 'Backend Engineer', resume_filename: 'resume-backend.pdf', match_score: '82.50', created_at: '2026-06-20T10:00:00Z' },
  { id: 41, job_title: 'QA Engineer', resume_filename: 'resume-qa.docx', match_score: '65.00', created_at: '2026-06-19T10:00:00Z' },
];

function LocationProbe() {
  const location = useLocation();
  return <p data-testid="current-path">{location.pathname}</p>;
}

function renderHistory() {
  return render(
    <MemoryRouter initialEntries={['/history']}>
      <Routes>
        <Route path="/history" element={<AnalysisHistoryPage />} />
        <Route path="/analysis/results/:analysisId" element={<><h1>Saved report</h1><LocationProbe /></>} />
        <Route path="/login" element={<h1>Sign in</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(cleanup);
beforeEach(() => getAnalyses.mockReset().mockResolvedValue(records));

describe('AnalysisHistoryPage', () => {
  it('loads and displays real analysis history with report links', async () => {
    renderHistory();
    expect(await screen.findByText('Backend Engineer')).toBeTruthy();
    expect(screen.getByText('resume-backend.pdf')).toBeTruthy();
    expect(screen.getByText('82.50%')).toBeTruthy();
    expect(screen.getAllByRole('link', { name: 'View Report' })[0].getAttribute('href')).toBe('/analysis/results/42');
    expect(getAnalyses).toHaveBeenCalledWith('history-token', 20, 0);
    expect(document.body.textContent).not.toContain('Stripe');
  });

  it('shows the empty-history state', async () => {
    getAnalyses.mockResolvedValue([]);
    renderHistory();
    expect(await screen.findByRole('heading', { name: 'No analysis history yet' })).toBeTruthy();
    expect(screen.queryByRole('table')).toBeNull();
  });

  it('shows a recoverable error state and retries the request', async () => {
    const user = userEvent.setup();
    getAnalyses.mockRejectedValueOnce(new ApiError(500, 'Server is unavailable.'));
    renderHistory();
    expect(await screen.findByRole('alert')).toBeTruthy();
    getAnalyses.mockResolvedValueOnce(records);
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Backend Engineer')).toBeTruthy();
  });

  it('shows a loading state while the API request is pending', async () => {
    let resolveRequest;
    getAnalyses.mockReturnValueOnce(new Promise((resolve) => { resolveRequest = resolve; }));
    renderHistory();
    expect(screen.getByRole('status').textContent).toContain('Loading your analysis history');
    resolveRequest(records);
    expect(await screen.findByText('Backend Engineer')).toBeTruthy();
  });

  it('shows an expired-session message and sign-in link', async () => {
    getAnalyses.mockRejectedValueOnce(Object.assign(new Error('Authentication failed.'), { status: 401 }));
    renderHistory();
    expect((await screen.findByRole('alert')).textContent).toContain('Your session has expired');
    expect(screen.getByRole('link', { name: 'Sign in again' }).getAttribute('href')).toBe('/login');
  });

  it('searches job titles and resume filenames and filters by score', async () => {
    const user = userEvent.setup();
    renderHistory();
    await screen.findByText('Backend Engineer');
    await user.type(screen.getByRole('searchbox', { name: 'Search analysis history' }), 'resume-qa');
    await waitFor(() => expect(document.querySelector('[data-title="backend engineer"]').hasAttribute('hidden')).toBe(true));
    await user.clear(screen.getByRole('searchbox', { name: 'Search analysis history' }));
    await user.selectOptions(screen.getByRole('combobox', { name: 'Filter by match score' }), 'high');
    await waitFor(() => expect(document.querySelector('[data-title="qa engineer"]').hasAttribute('hidden')).toBe(true));
  });

  it('uses backend offset pagination and navigates to the selected report', async () => {
    const user = userEvent.setup();
    const firstPage = Array.from({ length: 20 }, (_item, index) => ({
      id: 100 - index,
      job_title: `Engineer ${index}`,
      resume_filename: `resume-${index}.pdf`,
      match_score: '80.00',
      created_at: '2026-06-20T10:00:00Z',
    }));
    getAnalyses.mockResolvedValueOnce(firstPage).mockResolvedValueOnce([records[0]]);
    renderHistory();
    await screen.findByText('Engineer 0');
    await user.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(getAnalyses).toHaveBeenLastCalledWith('history-token', 20, 20));
    await user.click(screen.getByRole('link', { name: 'View Report' }));
    expect(await screen.findByRole('heading', { name: 'Saved report' })).toBeTruthy();
    expect(screen.getByTestId('current-path').textContent).toBe('/analysis/results/42');
  });
});
