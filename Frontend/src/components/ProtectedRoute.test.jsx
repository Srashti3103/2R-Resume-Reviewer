import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from '../context/AuthContext.jsx';
import ProtectedRoute from './ProtectedRoute.jsx';

const authApi = vi.hoisted(() => ({ fetchCurrentUser: vi.fn(), loginUser: vi.fn(), registerUser: vi.fn() }));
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
      <button onClick={() => auth.login('person@example.com', 'valid-password').then(() => {
        if (returnTo?.pathname) navigate(returnTo.pathname);
      }).catch(() => {})}>
        Complete login
      </button>
      <button onClick={() => navigate('/private')}>Visit protected page</button>
    </main>
  );
}

function PublicLanding() {
  const navigate = useNavigate();
  return <main><h1>Public landing</h1><button onClick={() => navigate('/private')}>Visit protected page</button></main>;
}

function PrivatePage() {
  const { logout } = useAuth();
  return <main><h1>Private content</h1><a href="/">logout Logout</a><button onClick={logout}>Logout by action</button></main>;
}

function RouteHarness({ initialEntries }) {
  return (
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <Routes>
          <Route path="/" element={<PublicLanding />} />
          <Route path="/login" element={<LoginHarness />} />
          <Route path="/private" element={<ProtectedRoute><PrivatePage /></ProtectedRoute>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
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
});

describe('ProtectedRoute', () => {
  it('leaves public routes accessible without authentication', () => {
    render(<RouteHarness initialEntries={['/']} />);
    expect(screen.getByRole('heading', { name: 'Public landing' })).toBeTruthy();
  });

  it('redirects unauthenticated visitors to login and preserves their intended path', async () => {
    render(<RouteHarness initialEntries={['/private?view=recent#resume']} />);
    expect(await screen.findByRole('heading', { name: 'Public login' })).toBeTruthy();
    expect(screen.getByTestId('return-path').textContent).toBe('/private');
  });

  it('renders protected content after a successful login', async () => {
    setupApi();
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();
  });

  it('waits while authentication is loading instead of redirecting', async () => {
    let resolveLogin;
    authApi.loginUser.mockReturnValue(new Promise((resolve) => { resolveLogin = resolve; }));
    authApi.fetchCurrentUser.mockResolvedValue({
      id: 3, email: 'person@example.com', display_name: 'Test Person', created_at: '2026-01-01T00:00:00',
    });
    render(<RouteHarness initialEntries={['/login']} />);

    fireEvent.click(screen.getByRole('button', { name: 'Complete login' }));
    fireEvent.click(screen.getByRole('button', { name: 'Visit protected page' }));
    expect(await screen.findByRole('status')).toBeTruthy();
    expect(screen.queryByRole('heading', { name: 'Public login' })).toBeNull();

    resolveLogin({ access_token: 'unit-test-token' });
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();
  });

  it('clears the session through the Stitch logout link and denies protected content', async () => {
    setupApi();
    const user = userEvent.setup();
    render(<RouteHarness initialEntries={['/private']} />);
    await user.click(await screen.findByRole('button', { name: 'Complete login' }));
    expect(await screen.findByRole('heading', { name: 'Private content' })).toBeTruthy();

    await user.click(screen.getByRole('link', { name: 'logout Logout' }));
    expect(await screen.findByRole('heading', { name: 'Public login' })).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Visit protected page' }));
    await screen.findByText('/private');
    expect(screen.queryByRole('heading', { name: 'Private content' })).toBeNull();
  });
});
