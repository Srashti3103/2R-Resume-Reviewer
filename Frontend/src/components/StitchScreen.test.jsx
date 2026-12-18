import { StrictMode } from 'react';
import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import StitchScreen from './StitchScreen.jsx';
import App from '../App.jsx';
import landing from '../exports/landing_page.html?raw';
import auth from '../exports/authentication.html?raw';
import job from '../exports/job_description_input.html?raw';
import history from '../exports/analysis_history.html?raw';
import settings from '../exports/settings.html?raw';
import results from '../exports/analysis_results_dashboard.html?raw';

function renderRoute(source, screenName, extraRoutes = null) {
  return render(
    <StrictMode>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<StitchScreen source={source} screen={screenName} />} />
          {extraRoutes}
        </Routes>
      </MemoryRouter>
    </StrictMode>,
  );
}

describe('Stitch screen interactions', () => {
  it('does not double-toggle the mobile menu under Strict Mode', async () => {
    const user = userEvent.setup();
    renderRoute(landing, 'landing');
    const menu = document.querySelector('#mobile-menu');
    expect(menu.hasAttribute('hidden')).toBe(true);
    await user.click(screen.getByRole('button', { name: 'Toggle navigation menu' }));
    expect(menu.hasAttribute('hidden')).toBe(false);
  });

  it('validates job details and explains that analysis is not connected', async () => {
    const user = userEvent.setup();
    renderRoute(job, 'job');
    for (const id of ['job-title', 'company-name', 'job-description']) await user.clear(document.getElementById(id));
    await user.click(screen.getByRole('button', { name: /Analyze Resume/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('Add a job title, company, and job description');
    expect(document.getElementById('job-title').getAttribute('aria-invalid')).toBe('true');

    await user.type(document.getElementById('job-title'), 'QA Engineer');
    await user.type(document.getElementById('company-name'), 'Example Co');
    await user.type(document.getElementById('job-description'), 'Build reliable software.');
    await user.click(screen.getByRole('button', { name: /Analyze Resume/ }));
    expect((await screen.findByRole('status')).textContent).toContain('Analysis is not connected');
  });

  it('labels the history search and supports tab arrow-key navigation', () => {
    renderRoute(history, 'history');
    expect(screen.getByRole('searchbox', { name: 'Search analysis history' })).toBeTruthy();

    cleanup();
    renderRoute(results, 'results');
    const tabs = screen.getAllByRole('tab');
    tabs[0].focus();
    fireEvent.keyDown(tabs[0], { key: 'ArrowRight' });
    expect(tabs[1].getAttribute('aria-selected')).toBe('true');
  });

  it('filters the sample history rows by entered text', async () => {
    const user = userEvent.setup();
    renderRoute(history, 'history');
    const rows = [...document.querySelectorAll('.history-row')];
    expect(rows.length).toBeGreaterThan(1);
    await user.type(screen.getByRole('searchbox', { name: 'Search analysis history' }), 'stripe');
    await waitFor(() => expect(rows.some((row) => row.hasAttribute('hidden'))).toBe(true));
  });

  it('supports authentication tabs and password visibility without authenticating', async () => {
    const user = userEvent.setup();
    renderRoute(auth, 'auth');
    await user.click(document.getElementById('tab-signup'));
    expect(document.getElementById('panel-signup').hasAttribute('hidden')).toBe(false);
    const password = document.getElementById('signup-password');
    await user.click(document.querySelector('.pw-toggle[data-toggle-pw="signup-password"]'));
    expect(password.type).toBe('text');
  });

  it('reports login and signup as frontend-only instead of implying authentication', async () => {
    const user = userEvent.setup();
    renderRoute(auth, 'auth');
    expect(document.getElementById('login-form-react-feedback-slot')).toBeTruthy();
    await user.clear(document.getElementById('login-email'));
    await user.clear(document.getElementById('login-password'));
    await user.type(document.getElementById('login-email'), 'person@example.com');
    await user.type(document.getElementById('login-password'), 'long-enough-password');
    await user.click(screen.getByRole('button', { name: /Sign In to SmartHire/ }));
    expect((await screen.findByRole('status')).textContent).toContain('no login occurred');
  });

  it('does not claim that a password-reset email was sent', async () => {
    const user = userEvent.setup();
    renderRoute(auth, 'auth');
    await user.click(document.getElementById('tab-forgot'));
    await user.click(screen.getByRole('button', { name: /Send Reset Link/ }));
    expect((await screen.findByRole('status')).textContent).toContain('No email was sent');
  });

  it('returns focus and closes the delete preview dialog with Escape', async () => {
    const user = userEvent.setup();
    renderRoute(settings, 'settings');
    const opener = screen.getByRole('button', { name: 'Delete Account' });
    expect(opener.getAttribute('aria-expanded')).toBe('false');
    await user.click(opener);
    expect(opener.getAttribute('aria-expanded')).toBe('true');
    const dialog = screen.getByRole('dialog');
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));
    await user.keyboard('{Escape}');
    expect(dialog.hasAttribute('hidden')).toBe(true);
    expect(opener.getAttribute('aria-expanded')).toBe('false');
    expect(document.activeElement).toBe(opener);
  });

  it('routes an exported Stitch link through React Router', async () => {
    const user = userEvent.setup();
    renderRoute(landing, 'landing', <Route path="/upload-resume" element={<h1>Upload route reached</h1>} />);
    await user.click(screen.getByRole('link', { name: /Start Free Resume Analysis/ }));
    expect(await screen.findByRole('heading', { name: 'Upload route reached' })).toBeTruthy();
  });

  it('shows honest save and report feedback instead of claiming completed actions', async () => {
    const user = userEvent.setup();
    renderRoute(results, 'results');
    await user.click(screen.getByRole('button', { name: 'Save Analysis' }));
    expect(await screen.findByText('This preview does not save analyses.')).toBeTruthy();
    await user.click(screen.getByRole('button', { name: /Download Report/ }));
    expect(await screen.findByText('Report downloads are not available in this frontend preview.')).toBeTruthy();
  });

  it('validates selected resume files locally without claiming upload', async () => {
    renderRoute((await import('../exports/resume_upload.html?raw')).default, 'upload');
    const input = document.getElementById('resume-file-input');
    fireEvent.change(input, { target: { files: [new File(['resume'], 'sample.pdf', { type: 'application/pdf' })] } });
    expect((await screen.findByRole('status')).textContent).toContain('sample.pdf selected locally');
  });

  it.each([
    ['/', 'Make Your Resume Stand Out'], ['/login', 'Welcome back'],
  ])('keeps public route %s accessible', async (path, expectedText) => {
    window.history.pushState({}, '', path);
    render(<StrictMode><App /></StrictMode>);
    await waitFor(() => expect(document.body.textContent).toContain(expectedText));
  });

  it.each([
    '/dashboard', '/upload-resume', '/job-description', '/analysis/loading',
    '/analysis/results', '/resumes', '/history', '/settings',
  ])('redirects unauthenticated visitors from %s to login', async (path) => {
    window.history.pushState({}, '', path);
    render(<StrictMode><App /></StrictMode>);
    await waitFor(() => expect(document.body.textContent).toContain('Welcome back'));
    expect(document.body.textContent).not.toContain('Checking your session');
  });
});
