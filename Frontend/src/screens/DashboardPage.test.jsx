import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from '../context/AuthContext.jsx';
import ProtectedRoute from '../components/ProtectedRoute.jsx';
import DashboardPage from './DashboardPage.jsx';

const authApi = vi.hoisted(() => ({ fetchCurrentUser: vi.fn(), loginUser: vi.fn(), registerUser: vi.fn() }));
const dashboardApi = vi.hoisted(() => ({ getAnalyses: vi.fn(), getResumes: vi.fn(), getJobDescriptions: vi.fn() }));
vi.mock('../api/auth.js', () => authApi);
vi.mock('../api/analyses.js', () => ({ getAnalyses: dashboardApi.getAnalyses }));
vi.mock('../api/resumes.js', () => ({ getResumes: dashboardApi.getResumes }));
vi.mock('../api/jobDescriptions.js', () => ({ getJobDescriptions: dashboardApi.getJobDescriptions }));

function TestLoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  return <button onClick={() => login('account@example.com', 'test-only-password').then(() => navigate('/dashboard')).catch(() => {})}>Load test profile</button>;
}

const analyses = [
  { id: 52, resume_id: 3, job_description_id: 9, job_title: 'Platform Engineer', resume_filename: 'platform.pdf', match_score: '80.00', created_at: '2026-06-21T10:00:00Z' },
  { id: 51, resume_id: 3, job_description_id: 8, job_title: 'Backend Engineer', resume_filename: 'platform.pdf', match_score: '60.00', created_at: '2026-06-20T10:00:00Z' },
];
const resumes = [
  { id: 3, original_filename: 'platform.pdf', created_at: '2026-06-21T09:00:00Z' },
  { id: 2, original_filename: 'older-resume.docx', created_at: '2026-06-19T09:00:00Z' },
];
const jobDescriptions = [
  { id: 9, title: 'Platform Engineer', company: 'Example Co', created_at: '2026-06-21T08:00:00Z' },
  { id: 8, title: 'Backend Engineer', company: null, created_at: '2026-06-20T08:00:00Z' },
];

function renderDashboard(profile) {
  authApi.loginUser.mockResolvedValue({ access_token: 'dashboard-test-token' });
  authApi.fetchCurrentUser.mockResolvedValue(profile);

  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<><h1>Login route</h1><TestLoginPage /></>} />
          <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
          <Route path="/analysis/results/:analysisId" element={<h1>Saved analysis report</h1>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

async function logInAs(profile = {
  id: 41, email: 'devika@example.com', display_name: 'Devika Iyer', created_at: '2026-01-01T00:00:00',
}) {
  const user = userEvent.setup();
  renderDashboard(profile);
  await user.click(await screen.findByRole('button', { name: 'Load test profile' }));
  return user;
}

function metricValue(label) {
  const heading = screen.getByRole('heading', { name: label });
  return heading.closest('article').querySelector('[data-design-text-token="headline-lg"]').textContent;
}

function setDefaultData() {
  dashboardApi.getAnalyses.mockResolvedValue(analyses);
  dashboardApi.getResumes.mockResolvedValue(resumes);
  dashboardApi.getJobDescriptions.mockResolvedValue(jobDescriptions);
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

beforeEach(setDefaultData);

describe('DashboardPage real data integration', () => {
  it('shows the current profile and latest uploaded resume without sample identity', async () => {
    await logInAs();
    expect(await screen.findByRole('heading', { name: 'Welcome back, Devika' })).toBeTruthy();
    expect(screen.getByText('Devika Iyer')).toBeTruthy();
    expect(screen.getByText('devika@example.com')).toBeTruthy();
    expect(screen.getByText('Latest Resume:')).toBeTruthy();
    await screen.findAllByText('platform.pdf');
    expect(screen.getAllByText('platform.pdf').length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toContain('Aarav');
  });

  it('loads accurate bounded counts, the latest-20 average, and recent analyses', async () => {
    const user = await logInAs();
    expect((await screen.findAllByText('Platform Engineer')).length).toBeGreaterThan(0);
    expect(metricValue('Saved Resumes')).toBe('2');
    expect(metricValue('Average Match Score (latest 20)')).toBe('70.0%');
    expect(metricValue('Saved Job Descriptions')).toBe('2');
    expect(screen.getByText('Based on the latest 2 analyses')).toBeTruthy();
    expect(dashboardApi.getAnalyses).toHaveBeenCalledWith('dashboard-test-token', 100, 0);
    expect(dashboardApi.getResumes).toHaveBeenCalledWith('dashboard-test-token', 100, 0);
    expect(dashboardApi.getJobDescriptions).toHaveBeenCalledWith('dashboard-test-token', 100, 0);
    await user.click(screen.getAllByRole('link', { name: 'View Report' })[0]);
    expect(await screen.findByRole('heading', { name: 'Saved analysis report' })).toBeTruthy();
  });

  it('averages only the latest 20 analyses and displays no more than five recent rows', async () => {
    const latest = Array.from({ length: 21 }, (_item, index) => ({
      id: 100 - index, resume_id: 1, job_description_id: index + 1,
      job_title: `Role ${index + 1}`, resume_filename: 'latest.pdf',
      match_score: index < 20 ? '80.00' : '0.00',
      created_at: new Date(Date.UTC(2026, 5, 21 - index)).toISOString(),
    }));
    dashboardApi.getAnalyses.mockResolvedValue(latest);
    await logInAs();
    expect((await screen.findAllByText('Role 1')).length).toBeGreaterThan(0);
    expect(metricValue('Average Match Score (latest 20)')).toBe('80.0%');
    expect(screen.getAllByRole('link', { name: 'View Report' })).toHaveLength(5);
  });

  it('shows 100+ when the first 100 resume or job records are full', async () => {
    dashboardApi.getResumes.mockResolvedValue(Array.from({ length: 100 }, (_item, index) => ({
      id: index + 1, original_filename: `resume-${index}.pdf`, created_at: '2026-06-21T10:00:00Z',
    })));
    dashboardApi.getJobDescriptions.mockResolvedValue(Array.from({ length: 100 }, (_item, index) => ({
      id: index + 1, title: `Role ${index}`, company: null, created_at: '2026-06-21T10:00:00Z',
    })));
    await logInAs();
    await screen.findByText('Based on the latest 2 analyses');
    expect(metricValue('Saved Resumes')).toBe('100+');
    expect(metricValue('Saved Job Descriptions')).toBe('100+');
    expect(screen.getAllByText('First 100 records; more may exist')).toHaveLength(2);
  });

  it('shows real recent activity and excludes demo activity claims', async () => {
    await logInAs();
    expect((await screen.findAllByText('Analysis completed')).length).toBeGreaterThan(0);
    expect(screen.getByText('Resume uploaded')).toBeTruthy();
    expect(screen.getAllByText('Job description saved').length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toContain('Stripe');
    expect(document.body.textContent).not.toContain('AI bullet recommendations');
    expect(document.body.textContent).not.toContain('Sample statistics and activity');
  });

  it('shows truthful empty states when the account has no dashboard records', async () => {
    dashboardApi.getAnalyses.mockResolvedValue([]);
    dashboardApi.getResumes.mockResolvedValue([]);
    dashboardApi.getJobDescriptions.mockResolvedValue([]);
    await logInAs();
    expect(await screen.findByText('No analyses yet. Start an analysis to see a report here.')).toBeTruthy();
    expect(screen.getByText('No recent activity yet.')).toBeTruthy();
    expect(metricValue('Saved Resumes')).toBe('0');
    expect(metricValue('Average Match Score (latest 20)')).toBe('—');
    expect(metricValue('Saved Job Descriptions')).toBe('0');
    expect(screen.getByText('No resume uploaded')).toBeTruthy();
  });

  it('shows a loading state and does not expose demo values while requests are pending', async () => {
    let resolveAnalyses;
    dashboardApi.getAnalyses.mockReturnValueOnce(new Promise((resolve) => { resolveAnalyses = resolve; }));
    await logInAs();
    expect((await screen.findAllByRole('status')).some((item) => item.textContent.includes('Loading your dashboard'))).toBe(true);
    expect(document.body.textContent).not.toContain('14');
    expect(document.body.textContent).not.toContain('Stripe');
    resolveAnalyses(analyses);
    await waitFor(() => expect(screen.queryByRole('status')).toBeNull());
    expect((await screen.findAllByText('Platform Engineer')).length).toBeGreaterThan(0);
  });

  it('shows a recoverable error and retries the parallel dashboard request', async () => {
    const user = userEvent.setup();
    dashboardApi.getAnalyses.mockRejectedValueOnce(new Error('request failed'));
    renderDashboard({ id: 43, email: 'person@example.com', display_name: 'Test Person', created_at: '2026-01-01T00:00:00' });
    await user.click(await screen.findByRole('button', { name: 'Load test profile' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Unable to load your dashboard data');
    setDefaultData();
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect((await screen.findAllByText('Platform Engineer')).length).toBeGreaterThan(0);
  });

  it('shows an expired-session state with a sign-in link', async () => {
    dashboardApi.getAnalyses.mockRejectedValueOnce(Object.assign(new Error('unauthorized'), { status: 401 }));
    const user = userEvent.setup();
    renderDashboard({ id: 45, email: 'person@example.com', display_name: 'Test Person', created_at: '2026-01-01T00:00:00' });
    await user.click(await screen.findByRole('button', { name: 'Load test profile' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Your session has expired');
    expect(screen.getByRole('link', { name: 'Sign in again' }).getAttribute('href')).toBe('/login');
  });

  it('uses the email name as a safe fallback when display_name is missing', async () => {
    await logInAs({ id: 42, email: 'riya.sharma@example.com', created_at: '2026-01-01T00:00:00' });
    expect(await screen.findByRole('heading', { name: 'Welcome back, riya.sharma' })).toBeTruthy();
    expect(screen.getByText('riya.sharma@example.com')).toBeTruthy();
  });

});
