import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from '../context/AuthContext.jsx';
import ProtectedRoute from './ProtectedRoute.jsx';
import { requestJson } from '../api/client.js';

const authApi = vi.hoisted(() => ({
  fetchCurrentUser: vi.fn(), loginUser: vi.fn(), registerUser: vi.fn(), updateCurrentUser: vi.fn(),
}));
vi.mock('../api/auth.js', () => authApi);

function LoginHarness() {
  const auth = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const returnTo = location.state?.from;
  return (
    <main>
      <h1>Public login</h1>
      <p data-testid="return-path">{returnTo?.pathname || 'none'}</p>
      <p data-testid="return-search">{returnTo?.search || 'none'}</p>
      <p data-testid="return-hash">{returnTo?.hash || 'none'}</p>
      <button onClick={() => auth.login('person@example.com', 'valid-password').then(() => {
        if (returnTo?.pathname) navigate({
          pathname: returnTo.pathname,
          search: returnTo.search || '',
          hash: returnTo.hash || '',
        });
      }).catch(() => {})}>Complete login</button>
      <button onClick={() => navigate('/private')}>Visit protected page</button>
    </main>
  );
}

function PublicLanding() {
  const navigate = useNavigate();
  return <main><h1>Public landing</h1><button onClick={() => navigate('/private')}>Visit protected page</button></main>;
}

function PrivatePage() {
  const { logout, accessToken, updateProfile } = useAuth();
  return <main>
    <h1>Private content</h1>
    <a href="/">logout Logout</a>
    <button onClick={logout}>Logout by action</button>
    <button onClick={() => requestJson('/api/private', { token: accessToken }).catch(() => {})}>Call private API</button>
    <button onClick={() => requestJson('/api/auth/login', { method: 'POST', body: {} }).catch(() => {})}>Call public API</button>
    <button onClick={() => updateProfile('Updated Person').catch(() => {})}>Update profile</button>
  </main>;
}

function RouteHarness({ initialEntries }) {
  return <MemoryRouter initialEntries={initialEntries}>
    <AuthProvider><Routes>
      <Route path="/" element={<PublicLanding />} />
      <Route path="/login" element={<LoginHarness />} />
      <Route path="/private" element={<ProtectedRoute><PrivatePage /></ProtectedRoute>} />
    </Routes></AuthProvider>
  </MemoryRouter>;
}

function setupApi() {
  authApi.loginUser.mockResolvedValue({ access_token: 'unit-test-token' });
  authApi.fetchCurrentUser.mockResolvedValue({
    id: 3, email: 'person@example.com', display_name: 'Test Person', created_at: '2026-01-01T00:00:00',
  });
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  vi.unstubAllGlobals();
});

describe('ProtectedRoute', () => {
  it('leaves public routes accessible without authentication', () => {
    render(<RouteHarness initialEntries={['/']} />);
    expect(screen.getByRole('heading', { name: 'Public landing' })).toBeTruthy();
  });

  it('preserves the requested pathname, query and hash when redirecting to login', async () => {
    render(<RouteHarness initialEntries={['/private?view=recent#resume']} />);
    expect(await screen.findByRole('heading', { name: 'Public login' })).toBeTruthy();
    expect(screen.getByTestId('return-path').textContent).toBe('/private');
    expect(screen.getByTestId('return-search').textContent).toBe('?view=recent');
    expect(screen.getByTestId('return-hash').textContent).toBe('#resume');
  });

  it('renders protected content after successful login', async () => {
    setupApi();
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();
  });

  it('does not use profile action loading as session initialization', async () => {
    let resolveUpdate;
    setupApi();
    authApi.updateCurrentUser.mockReturnValue(new Promise((resolve) => { resolveUpdate = resolve; }));
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    await user.click(await screen.findByRole('button', { name: 'Update profile' }));
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();
    expect(screen.queryByText(/Checking your session/)).toBeNull();
    resolveUpdate({ id: 3, email: 'person@example.com', display_name: 'Updated Person', created_at: '2026-01-01T00:00:00' });
  });

  it('clears the session through the Stitch logout link and denies protected content', async () => {
    setupApi();
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();
    await user.click(screen.getByRole('link', { name: 'logout Logout' }));
    expect(await screen.findByRole('heading', { name: 'Public login' })).toBeTruthy();
    expect(screen.queryByRole('heading', { name: 'Private content' })).toBeNull();
  });

  it('clears the session on authenticated API 401 and preserves the full destination', async () => {
    setupApi();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 401, json: vi.fn().mockResolvedValue({ detail: 'ignored' }),
    }));
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private?view=recent#resume']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    await user.click(await screen.findByRole('button', { name: 'Call private API' }));
    expect(await screen.findByRole('heading', { name: 'Public login' })).toBeTruthy();
    expect(screen.getByTestId('return-path').textContent).toBe('/private');
    expect(screen.getByTestId('return-search').textContent).toBe('?view=recent');
    expect(screen.getByTestId('return-hash').textContent).toBe('#resume');
  });

  it('does not clear an authenticated session for a public request 401', async () => {
    setupApi();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 401, json: vi.fn().mockResolvedValue({ detail: 'ignored' }),
    }));
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    await user.click(await screen.findByRole('button', { name: 'Call public API' }));
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();
  });
});
