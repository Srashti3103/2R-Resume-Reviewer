import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from '../context/AuthContext.jsx';
import ProtectedRoute from '../components/ProtectedRoute.jsx';
import DashboardPage from './DashboardPage.jsx';

const authApi = vi.hoisted(() => ({ fetchCurrentUser: vi.fn(), loginUser: vi.fn(), registerUser: vi.fn() }));
vi.mock('../api/auth.js', () => authApi);

function TestLoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  return <button onClick={() => login('account@example.com', 'test-only-password').then(() => navigate('/dashboard')).catch(() => {})}>Load test profile</button>;
}

function renderDashboard(profile) {
  authApi.loginUser.mockResolvedValue({ access_token: 'dashboard-test-token' });
  authApi.fetchCurrentUser.mockResolvedValue(profile);

  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<><h1>Login route</h1><TestLoginPage /></>} />
          <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe('DashboardPage profile integration', () => {
  it('renders safe placeholders if profile data is not available', () => {
    render(
      <MemoryRouter>
        <AuthProvider><DashboardPage /></AuthProvider>
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { name: 'Welcome back, SmartHire' })).toBeTruthy();
    expect(screen.getByText('Email unavailable')).toBeTruthy();
    expect(document.body.textContent).not.toContain('Aarav');
  });

  it('shows the authenticated user name and email, not the Stitch sample identity', async () => {
    const user = userEvent.setup();
    renderDashboard({
      id: 41, email: 'devika@example.com', display_name: 'Devika Iyer', created_at: '2026-01-01T00:00:00',
    });
    await user.click(await screen.findByRole('button', { name: 'Load test profile' }));

    expect(await screen.findByRole('heading', { name: 'Welcome back, Devika' })).toBeTruthy();
    expect(screen.getByText('Devika Iyer')).toBeTruthy();
    expect(screen.getByText('devika@example.com')).toBeTruthy();
    expect(document.body.textContent).not.toContain('Aarav');
    expect(document.body.textContent).toContain('Sample_Resume.pdf');
  });

  it('uses the email name as a safe fallback when display_name is missing', async () => {
    const user = userEvent.setup();
    renderDashboard({
      id: 42, email: 'riya.sharma@example.com', created_at: '2026-01-01T00:00:00',
    });
    await user.click(await screen.findByRole('button', { name: 'Load test profile' }));

    expect(await screen.findByRole('heading', { name: 'Welcome back, riya.sharma' })).toBeTruthy();
    expect(screen.getByText('riya.sharma@example.com')).toBeTruthy();
  });

  it('identifies dashboard statistics and activity as demo data', async () => {
    const user = userEvent.setup();
    renderDashboard({
      id: 43, email: 'person@example.com', display_name: 'Test Person', created_at: '2026-01-01T00:00:00',
    });
    await user.click(await screen.findByRole('button', { name: 'Load test profile' }));

    expect(await screen.findByText('Sample statistics and activity are demo data; only your account profile is real.')).toBeTruthy();
  });

  it('clears profile details on logout and blocks the dashboard afterward', async () => {
    const user = userEvent.setup();
    renderDashboard({
      id: 44, email: 'person@example.com', display_name: 'Test Person', created_at: '2026-01-01T00:00:00',
    });
    await user.click(await screen.findByRole('button', { name: 'Load test profile' }));
    expect(await screen.findByRole('heading', { name: 'Welcome back, Test' })).toBeTruthy();

    await user.click(screen.getByRole('link', { name: /Logout/ }));
    expect(await screen.findByRole('heading', { name: 'Login route' })).toBeTruthy();
    expect(document.body.textContent).not.toContain('person@example.com');
    expect(document.body.textContent).not.toContain('Test Person');
  });
});
